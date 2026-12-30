#!/usr/bin/env python3
"""sandbase-sync-models.py — Free-Modelle von SandBase in opencode.json nachführen.

SandBase listet seinen Katalog dynamisch: `GET /v1/models?type=llm` liefert
nur IDs, die Details je Modell (`GET /v1/models/{id}`) bringen `enabled`,
`type` und die Preise (`model_card.prompt_token_price`,
`model_card.completion_token_price`). Der Provider `sandbase-free` in
`.opencode/opencode.json` soll genau die aktuell freien LLMs enthalten:

  - neue free Modelle (enabled, type=llm, beide Preise 0) werden ergänzt,
  - weggefallene oder nicht mehr freie Modelle werden entfernt (Kostenschutz),
  - bestehende Einträge bleiben unverändert erhalten,
  - bei API-Fehlern bleibt die Config unangetastet (kein Löschen auf Verdacht).

Aufruf:
  sandbase-sync-models.py             # Config aktualisieren (idempotent)
  sandbase-sync-models.py --check     # nur prüfen, Exit 1 bei Abweichung
  sandbase-sync-models.py --quiet     # nur Fehler ausgeben (Boot/Setup)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import copy
import json
import os
import shutil
import sys
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable

REPO = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG = REPO / ".opencode" / "opencode.json"
DEFAULT_KEY_FILE = Path.home() / ".config" / "landscape" / "sandbase.key"
DEFAULT_BASE_URL = "https://api.sandbase.ai/v1"
PROVIDER_ID = "sandbase-free"
MAX_WORKERS = 6
HTTP_TIMEOUT = 15

# Standard-Template für neu entdeckte Free-Modelle. Aktuell sind das
# DeepSeek-V4.1-Flash-Varianten (1M Kontext / 32k Output, wie tokenrouter-free).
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
    """Free-Prüfung: enabled, Typ llm, Prompt- UND Completion-Preis 0."""
    if detail.get("enabled") is not True or detail.get("type") != "llm":
        return False
    card = detail.get("model_card")
    if not isinstance(card, dict):
        return False
    return is_zero_price(card.get("prompt_token_price")) and is_zero_price(
        card.get("completion_token_price")
    )


def default_model_entry(model_id: str, detail: dict[str, Any]) -> dict[str, Any]:
    """Eintrag für ein neu entdecktes Free-Modell."""
    entry = copy.deepcopy(DEFAULT_MODEL_TEMPLATE)
    display_name = detail.get("display_name")
    if isinstance(display_name, str) and display_name.strip():
        entry["name"] = display_name.strip()
    elif isinstance(detail.get("name"), str) and str(detail["name"]).strip():
        entry["name"] = str(detail["name"]).strip()
    else:
        entry["name"] = model_id
    return entry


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


def fetch_free_models(
    base_url: str,
    api_key: str,
    fetcher: Fetcher = fetch_json,
    workers: int = MAX_WORKERS,
) -> dict[str, dict[str, Any]]:
    """Alle aktuell freien LLMs als {model_id: detail} in API-Reihenfolge."""
    base = base_url.rstrip("/")
    try:
        listing = fetcher(f"{base}/models?type=llm", api_key)
    except Exception as exc:  # noqa: BLE001 - Aufrufer bekommt SyncError
        raise SyncError(f"/models-Abruf fehlgeschlagen: {exc}") from exc
    if not isinstance(listing, dict) or not isinstance(listing.get("data"), list):
        raise SyncError("unerwartete /models-Antwort (data-Liste fehlt)")
    ids: list[str] = []
    for item in listing["data"]:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            ids.append(item["id"])
    if not ids:
        raise SyncError("/models liefert keine Modelle")

    def get_detail(model_id: str) -> dict[str, Any]:
        url = f"{base}/models/{urllib.parse.quote(model_id, safe='')}"
        try:
            detail = fetcher(url, api_key)
        except Exception as exc:  # noqa: BLE001
            raise SyncError(f"Detail-Abruf für {model_id} fehlgeschlagen: {exc}") from exc
        if not isinstance(detail, dict):
            raise SyncError(f"unerwartete Detail-Antwort für {model_id}")
        return detail

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, len(ids))) as pool:
        details = list(pool.map(get_detail, ids))

    free: dict[str, dict[str, Any]] = {}
    for model_id, detail in zip(ids, details):
        if is_free_llm(detail):
            free[model_id] = detail
    return free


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


def provider_models(document: dict[str, Any]) -> dict[str, Any]:
    providers = document.get("provider")
    if not isinstance(providers, dict):
        raise SyncError("Config enthält keinen provider-Block")
    provider = providers.get(PROVIDER_ID)
    if not isinstance(provider, dict):
        raise SyncError(f"Provider {PROVIDER_ID} fehlt in der Config")
    models = provider.get("models")
    if not isinstance(models, dict):
        raise SyncError(f"Provider {PROVIDER_ID} hat keinen models-Block")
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
    parser.add_argument("--key-file", type=Path, default=DEFAULT_KEY_FILE)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument(
        "--check",
        action="store_true",
        help="nur prüfen; Exit 1, wenn die Config abweichen würde",
    )
    parser.add_argument("--quiet", action="store_true", help="nur Fehler ausgeben")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if not args.key_file.is_file():
            raise SyncError(f"API-Key-Datei fehlt: {args.key_file}")
        api_key = args.key_file.read_text(encoding="utf-8").strip()
        if not api_key:
            raise SyncError(f"API-Key-Datei ist leer: {args.key_file}")
        document = load_config(args.config)
        existing = provider_models(document)
        free_details = fetch_free_models(args.base_url, api_key)
        updated, added, removed = sync_model_map(existing, free_details)
        changed = updated != existing
        if not args.quiet:
            print(f"SandBase free models: {len(free_details)}")
            for model_id in added:
                print(f"  + {model_id}")
            for model_id in removed:
                print(f"  - {model_id}")
            if not changed:
                print("  keine Änderung.")
        if changed and not args.check:
            document["provider"][PROVIDER_ID]["models"] = updated
            write_config(args.config, document)
            if not args.quiet:
                print(f"aktualisiert: {args.config}")
        if args.check and changed:
            if not args.quiet:
                print("Änderungen nötig.")
            return 1
        return 0
    except SyncError as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
