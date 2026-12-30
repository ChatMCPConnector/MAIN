#!/usr/bin/env python3
"""free-models-sync.py — Free-Modelle von SandBase und TokenRouter in opencode.json nachführen.

Ein Skript für beide Provider, damit die Config genau die aktuell freien
Modelle listet und keine kostenpflichtigen:

SandBase (`sandbase-free`):
  `GET /v1/models?type=llm` + Detail je Modell (`GET /v1/models/{id}`) mit
  `enabled`, `type` und Preisen (`model_card.prompt_token_price`,
  `completion_token_price`). Free = enabled, type=llm, beide Preise 0.

TokenRouter (`tokenrouter-free`):
  Die `/models`-Liste enthält keine Preise. Free-Erkennung daher über das
  Namensmuster: Modell-ID endet auf `-free` oder `:free` (z. B.
  `deepseek/deepseek-v4.1-flash-1214-free`, `.../x:free`).

Gemeinsames Verhalten:
  - neue free Modelle werden ergänzt (Standard-Template),
  - weggefallene / nicht mehr freie Modelle werden entfernt (Kostenschutz),
  - bestehende Einträge bleiben unverändert erhalten,
  - bei API-Fehlern bleibt die Config komplett unangetastet (all-or-nothing).

Aufruf:
  free-models-sync.py                    # beide Provider aktualisieren
  free-models-sync.py --provider sandbase
  free-models-sync.py --check            # nur prüfen, Exit 1 bei Abweichung
  free-models-sync.py --quiet            # nur Fehler ausgeben (Boot/Setup)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import copy
import json
import os
import re
import shutil
import sys
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable

REPO = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG = REPO / ".opencode" / "opencode.json"
KEY_FILES: dict[str, Path] = {
    "sandbase": Path.home() / ".config" / "landscape" / "sandbase.key",
    "tokenrouter": Path.home() / ".config" / "landscape" / "tokenrouter.key",
}
BASE_URLS: dict[str, str] = {
    "sandbase": "https://api.sandbase.ai/v1",
    "tokenrouter": "https://api.tokenrouter.com/v1",
}
PROVIDER_IDS: dict[str, str] = {
    "sandbase": "sandbase-free",
    "tokenrouter": "tokenrouter-free",
}
MAX_WORKERS = 6
HTTP_TIMEOUT = 15

# TokenRouter: Free-Modelle enden auf -free oder :free (Groß/Klein egal).
FREE_NAME_PATTERN = re.compile(r"(?:^|[-_:/])free$", re.IGNORECASE)

# Standard-Template für neu entdeckte Free-Modelle (1M Kontext / 32k Output,
# Reasoning-Varianten low/high/max wie bei den bisherigen Free-Modellen).
DEFAULT_MODEL_TEMPLATE: dict[str, Any] = {
    "reasoning": True,
    "limit": {
        "context": 1048576,
        "output": 32768,
    },
    "options": {
        "reasoningEffort": "high",
    },
    "variants": {
        "low": {"reasoningEffort": "low"},
        "high": {"reasoningEffort": "high"},
        "max": {"reasoningEffort": "max"},
    },
}

Fetcher = Callable[[str, str], Any]


class SyncError(Exception):
    """Fehler beim Abruf oder in der Config — Config bleibt dann unverändert."""


def is_zero_price(value: Any) -> bool:
    """True nur für einen echten Nullpreis (0, "0", "0.0000"); None/Text = nein."""
    if value is None or isinstance(value, bool):
        return False
    try:
        return Decimal(str(value)) == 0
    except (InvalidOperation, ValueError):
        return False


def is_free_llm(detail: dict[str, Any]) -> bool:
    """SandBase-Free-Prüfung: enabled, Typ llm, Prompt- UND Completion-Preis 0."""
    if detail.get("enabled") is not True or detail.get("type") != "llm":
        return False
    card = detail.get("model_card")
    if not isinstance(card, dict):
        return False
    return is_zero_price(card.get("prompt_token_price")) and is_zero_price(
        card.get("completion_token_price")
    )


def is_free_model_name(model_id: str) -> bool:
    """TokenRouter-Free-Erkennung über das Namensmuster (`-free` / `:free`)."""
    return FREE_NAME_PATTERN.search(model_id) is not None


def default_model_entry(model_id: str, detail: dict[str, Any]) -> dict[str, Any]:
    """Eintrag für ein neu entdecktes Free-Modell."""
    display_name = detail.get("display_name")
    if isinstance(display_name, str) and display_name.strip():
        name = display_name.strip()
    elif isinstance(detail.get("name"), str) and str(detail["name"]).strip():
        name = str(detail["name"]).strip()
    else:
        name = model_id
    return {"name": name, **copy.deepcopy(DEFAULT_MODEL_TEMPLATE)}


def fetch_json(url: str, api_key: str) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as response:
        return json.load(response)


def _listing_ids(listing: Any, provider_name: str) -> list[str]:
    if not isinstance(listing, dict) or not isinstance(listing.get("data"), list):
        raise SyncError(f"unerwartete /models-Antwort von {provider_name} (data-Liste fehlt)")
    ids: list[str] = []
    for item in listing["data"]:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            ids.append(item["id"])
    if not ids:
        raise SyncError(f"/models von {provider_name} liefert keine Modelle")
    return ids


def fetch_sandbase_free_models(
    base_url: str,
    api_key: str,
    fetcher: Fetcher = fetch_json,
    workers: int = MAX_WORKERS,
) -> dict[str, dict[str, Any]]:
    """Alle aktuell freien SandBase-LLMs als {model_id: detail} in API-Reihenfolge."""
    base = base_url.rstrip("/")
    try:
        listing = fetcher(f"{base}/models?type=llm", api_key)
    except Exception as exc:  # noqa: BLE001 - Aufrufer bekommt SyncError
        raise SyncError(f"SandBase /models-Abruf fehlgeschlagen: {exc}") from exc
    ids = _listing_ids(listing, "SandBase")

    def get_detail(model_id: str) -> dict[str, Any]:
        url = f"{base}/models/{urllib.parse.quote(model_id, safe='')}"
        try:
            detail = fetcher(url, api_key)
        except Exception as exc:  # noqa: BLE001
            raise SyncError(f"SandBase Detail-Abruf für {model_id} fehlgeschlagen: {exc}") from exc
        if not isinstance(detail, dict):
            raise SyncError(f"unerwartete SandBase Detail-Antwort für {model_id}")
        return detail

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, len(ids))) as pool:
        details = list(pool.map(get_detail, ids))

    free: dict[str, dict[str, Any]] = {}
    for model_id, detail in zip(ids, details):
        if is_free_llm(detail):
            free[model_id] = detail
    return free


def fetch_tokenrouter_free_models(
    base_url: str,
    api_key: str,
    fetcher: Fetcher = fetch_json,
) -> dict[str, dict[str, Any]]:
    """Freie TokenRouter-Modelle über das Namensmuster (`-free` / `:free`)."""
    base = base_url.rstrip("/")
    try:
        listing = fetcher(f"{base}/models", api_key)
    except Exception as exc:  # noqa: BLE001
        raise SyncError(f"TokenRouter /models-Abruf fehlgeschlagen: {exc}") from exc
    ids = _listing_ids(listing, "TokenRouter")
    return {model_id: {"id": model_id} for model_id in ids if is_free_model_name(model_id)}


def discover_free_models(
    provider: str,
    base_url: str,
    api_key: str,
    fetcher: Fetcher = fetch_json,
) -> dict[str, dict[str, Any]]:
    if provider == "sandbase":
        return fetch_sandbase_free_models(base_url, api_key, fetcher=fetcher)
    if provider == "tokenrouter":
        return fetch_tokenrouter_free_models(base_url, api_key, fetcher=fetcher)
    raise SyncError(f"unbekannter Provider: {provider}")


def sync_model_map(
    existing: dict[str, Any],
    free_details: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Bestehende Einträge erhalten, neue ergänzen, weggefallene entfernen."""
    updated: dict[str, Any] = {}
    for model_id, entry in existing.items():
        if model_id in free_details:
            updated[model_id] = entry
    added: list[str] = []
    for model_id, detail in free_details.items():
        if model_id not in updated:
            updated[model_id] = default_model_entry(model_id, detail)
            added.append(model_id)
    removed = [model_id for model_id in existing if model_id not in free_details]
    return updated, added, removed


def load_config(path: Path) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SyncError(f"Config nicht lesbar ({path}): {exc}") from exc
    if not isinstance(document, dict):
        raise SyncError(f"Config ist kein JSON-Objekt ({path})")
    return document


def provider_models(document: dict[str, Any], provider_id: str) -> dict[str, Any]:
    providers = document.get("provider")
    if not isinstance(providers, dict):
        raise SyncError("Config enthält keinen provider-Block")
    provider = providers.get(provider_id)
    if not isinstance(provider, dict):
        raise SyncError(f"Provider {provider_id} fehlt in der Config")
    models = provider.get("models")
    if not isinstance(models, dict):
        raise SyncError(f"Provider {provider_id} hat keinen models-Block")
    return models


def write_config(path: Path, document: dict[str, Any]) -> None:
    """Atomar schreiben, Formatierung von opencode.json (2 Spaces) erhalten."""
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        shutil.copymode(path, tmp)
    except OSError:
        pass
    os.replace(tmp, path)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument(
        "--provider",
        choices=("all", *PROVIDER_IDS),
        default="all",
        help="welchen Provider synchronisieren (Standard: all)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="nur prüfen; Exit 1, wenn die Config abweichen würde",
    )
    parser.add_argument("--quiet", action="store_true", help="nur Fehler ausgeben")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    names = list(PROVIDER_IDS) if args.provider == "all" else [args.provider]
    try:
        document = load_config(args.config)
        pending: list[tuple[str, str, dict[str, Any], dict[str, Any], dict[str, Any], list[str], list[str]]] = []
        for name in names:
            provider_id = PROVIDER_IDS[name]
            existing = provider_models(document, provider_id)
            key_file = KEY_FILES[name]
            if not key_file.is_file():
                raise SyncError(f"API-Key-Datei fehlt: {key_file}")
            api_key = key_file.read_text(encoding="utf-8").strip()
            if not api_key:
                raise SyncError(f"API-Key-Datei ist leer: {key_file}")
            free_details = discover_free_models(name, BASE_URLS[name], api_key)
            updated, added, removed = sync_model_map(existing, free_details)
            pending.append((name, provider_id, free_details, existing, updated, added, removed))

        changed_any = any(updated != existing for _, _, _, existing, updated, _, _ in pending)
        if not args.quiet:
            for name, provider_id, free_details, existing, updated, added, removed in pending:
                print(f"{name} ({provider_id}): {len(free_details)} free models")
                for model_id in added:
                    print(f"  + {model_id}")
                for model_id in removed:
                    print(f"  - {model_id}")
                if updated == existing:
                    print("  keine Änderung.")
        if changed_any and not args.check:
            for _, provider_id, _, _, updated, _, _ in pending:
                document["provider"][provider_id]["models"] = updated
            write_config(args.config, document)
            if not args.quiet:
                print(f"aktualisiert: {args.config}")
        if args.check and changed_any:
            if not args.quiet:
                print("Änderungen nötig.")
            return 1
        return 0
    except (SyncError, OSError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
