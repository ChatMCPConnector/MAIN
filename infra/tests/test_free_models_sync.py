"""Tests für infra/scripts/free-models-sync.py."""

from __future__ import annotations

import importlib.util
import json
import pathlib
from decimal import Decimal

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "free-models-sync.py"


def _load():
    spec = importlib.util.spec_from_file_location("free_models_sync", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sbm = _load()


def _free_detail(model_id: str, name: str = "Free Model") -> dict:
    return {
        "id": model_id,
        "name": model_id,
        "display_name": name,
        "enabled": True,
        "type": "llm",
        "model_card": {
            "prompt_token_price": "0",
            "completion_token_price": "0",
        },
    }


def _document(sandbase: dict | None = None, tokenrouter: dict | None = None) -> dict:
    return {
        "provider": {
            "other": {"models": {"x": {}}},
            "sandbase-free": {
                "options": {"baseURL": "https://api.sandbase.ai/v1"},
                "models": sandbase if sandbase is not None else {},
            },
            "tokenrouter-free": {
                "options": {"baseURL": "https://api.tokenrouter.com/v1"},
                "models": tokenrouter if tokenrouter is not None else {},
            },
        }
    }


# --- Preis-/Free-Erkennung ------------------------------------------------


def test_is_zero_price_erkennt_null_werte():
    assert sbm.is_zero_price(0)
    assert sbm.is_zero_price("0")
    assert sbm.is_zero_price("0.0000")
    assert sbm.is_zero_price(Decimal("0"))
    assert not sbm.is_zero_price(None)
    assert not sbm.is_zero_price(True)
    assert not sbm.is_zero_price("0.000001")
    assert not sbm.is_zero_price("kostenlos")
    assert not sbm.is_zero_price("")


def test_is_free_llm_braucht_enabled_typ_und_beide_preise_null():
    detail = _free_detail("vendor/model:free")
    assert sbm.is_free_llm(detail)

    paid = _free_detail("vendor/paid")
    paid["model_card"]["prompt_token_price"] = "0.1"
    assert not sbm.is_free_llm(paid)

    disabled = _free_detail("vendor/off")
    disabled["enabled"] = False
    assert not sbm.is_free_llm(disabled)

    image = _free_detail("vendor/img")
    image["type"] = "image"
    assert not sbm.is_free_llm(image)

    no_card = _free_detail("vendor/nocard")
    del no_card["model_card"]
    assert not sbm.is_free_llm(no_card)


def test_is_free_model_name_erkennt_suffix_muster():
    assert sbm.is_free_model_name("deepseek/deepseek-v4.1-flash-1214-free")
    assert sbm.is_free_model_name("nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free")
    assert sbm.is_free_model_name("vendor/model-FREE")
    assert sbm.is_free_model_name("free")
    assert not sbm.is_free_model_name("vendor/freedom")
    assert not sbm.is_free_model_name("vendor/free-model")
    assert not sbm.is_free_model_name("vendor/model-free-pro")
    assert not sbm.is_free_model_name("vendor/model")


# --- Template / Sync-Map --------------------------------------------------


def test_default_model_entry_nutzt_display_name():
    entry = sbm.default_model_entry("vendor/model:free", _free_detail("vendor/model:free", "Vendor: Cool (free)"))
    assert entry["name"] == "Vendor: Cool (free)"
    assert entry["reasoning"] is True
    assert entry["limit"] == {"context": 1048576, "output": 32768}
    assert set(entry["variants"]) == {"low", "high", "max"}


def test_default_model_entry_fallback_name_und_id():
    detail = _free_detail("vendor/model:free")
    detail.pop("display_name")
    detail["name"] = "vendor/model:free"
    assert sbm.default_model_entry("vendor/model:free", detail)["name"] == "vendor/model:free"
    detail.pop("name")
    assert sbm.default_model_entry("vendor/model:free", detail)["name"] == "vendor/model:free"


def test_default_model_entry_ist_kopie_des_templates():
    a = sbm.default_model_entry("a", _free_detail("a"))
    b = sbm.default_model_entry("b", _free_detail("b"))
    a["variants"]["low"]["reasoningEffort"] = "changed"
    assert b["variants"]["low"]["reasoningEffort"] == "low"
    assert sbm.DEFAULT_MODEL_TEMPLATE["variants"]["low"]["reasoningEffort"] == "low"


def test_sync_model_map_behaelt_bestehende_ergaenzt_und_entfernt():
    existing = {
        "vendor/old:free": {"name": "Old", "custom": True},
        "vendor/gone:free": {"name": "Gone"},
    }
    free = {
        "vendor/old:free": _free_detail("vendor/old:free"),
        "vendor/new:free": _free_detail("vendor/new:free", "New (free)"),
    }
    updated, added, removed = sbm.sync_model_map(existing, free)
    assert list(updated) == ["vendor/old:free", "vendor/new:free"]
    assert updated["vendor/old:free"] == existing["vendor/old:free"]
    assert updated["vendor/new:free"]["name"] == "New (free)"
    assert added == ["vendor/new:free"]
    assert removed == ["vendor/gone:free"]


def test_sync_model_map_ohne_aenderung():
    existing = {"vendor/a:free": {"name": "A"}}
    free = {"vendor/a:free": _free_detail("vendor/a:free")}
    updated, added, removed = sbm.sync_model_map(existing, free)
    assert updated == existing
    assert added == []
    assert removed == []


# --- Fetch SandBase -------------------------------------------------------


def test_fetch_sandbase_free_models_filtert_und_quotet_urls():
    calls: list[tuple[str, str]] = []

    def fetcher(url: str, key: str):
        calls.append((url, key))
        if url.endswith("/models?type=llm"):
            return {
                "data": [
                    {"id": "vendor/a:free"},
                    {"id": "vendor/b"},
                    {"bad": "no-id"},
                ]
            }
        if url.endswith("/models/vendor%2Fa%3Afree"):
            return _free_detail("vendor/a:free")
        if url.endswith("/models/vendor%2Fb"):
            paid = _free_detail("vendor/b")
            paid["model_card"]["completion_token_price"] = "1"
            return paid
        raise AssertionError(f"unerwartete URL: {url}")

    free = sbm.fetch_sandbase_free_models("https://api.example/v1/", "key", fetcher=fetcher, workers=2)
    assert list(free) == ["vendor/a:free"]
    assert all(key == "key" for _, key in calls)
    assert any("vendor%2Fa%3Afree" in url for url, _ in calls)


def test_fetch_sandbase_free_models_fehlerfaelle():
    def bad_listing(url: str, key: str):
        return {"data": []}

    try:
        sbm.fetch_sandbase_free_models("https://x/v1", "k", fetcher=bad_listing)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "keine Modelle" in str(exc)

    def not_dict(url: str, key: str):
        return []

    try:
        sbm.fetch_sandbase_free_models("https://x/v1", "k", fetcher=not_dict)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "unerwartete /models-Antwort" in str(exc)

    def failing_list(url: str, key: str):
        raise RuntimeError("offline")

    try:
        sbm.fetch_sandbase_free_models("https://x/v1", "k", fetcher=failing_list)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "fehlgeschlagen" in str(exc)

    def bad_detail(url: str, key: str):
        if url.endswith("/models?type=llm"):
            return {"data": [{"id": "vendor/a"}]}
        raise RuntimeError("detail kaputt")

    try:
        sbm.fetch_sandbase_free_models("https://x/v1", "k", fetcher=bad_detail)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "Detail-Abruf" in str(exc)

    def non_dict_detail(url: str, key: str):
        if url.endswith("/models?type=llm"):
            return {"data": [{"id": "vendor/a"}]}
        return []

    try:
        sbm.fetch_sandbase_free_models("https://x/v1", "k", fetcher=non_dict_detail)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "Detail-Antwort" in str(exc)


# --- Fetch TokenRouter ----------------------------------------------------


def test_fetch_tokenrouter_free_models_namensmuster():
    calls: list[tuple[str, str]] = []

    def fetcher(url: str, key: str):
        calls.append((url, key))
        return {
            "data": [
                {"id": "deepseek/deepseek-v4.1-flash-1214-free"},
                {"id": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"},
                {"id": "vendor/paid"},
                {"id": "vendor/freedoom"},
                {"bad": "no-id"},
            ]
        }

    free = sbm.fetch_tokenrouter_free_models("https://api.tokenrouter.com/v1/", "key", fetcher=fetcher)
    assert list(free) == [
        "deepseek/deepseek-v4.1-flash-1214-free",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    ]
    assert calls == [("https://api.tokenrouter.com/v1/models", "key")]


def test_fetch_tokenrouter_free_models_fehlerfaelle():
    def bad_listing(url: str, key: str):
        return {"data": []}

    try:
        sbm.fetch_tokenrouter_free_models("https://x/v1", "k", fetcher=bad_listing)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "keine Modelle" in str(exc)

    def failing(url: str, key: str):
        raise RuntimeError("offline")

    try:
        sbm.fetch_tokenrouter_free_models("https://x/v1", "k", fetcher=failing)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "TokenRouter /models-Abruf fehlgeschlagen" in str(exc)


def test_discover_free_models_dispatch():
    def fetcher(url: str, key: str):
        if "sandbase" in url:
            if url.endswith("/models?type=llm"):
                return {"data": [{"id": "vendor/a:free"}]}
            return _free_detail("vendor/a:free")
        return {"data": [{"id": "vendor/b-free"}]}

    assert list(sbm.discover_free_models("sandbase", "https://api.sandbase.ai/v1", "k", fetcher=fetcher)) == [
        "vendor/a:free"
    ]
    assert list(sbm.discover_free_models("tokenrouter", "https://api.tokenrouter.com/v1", "k", fetcher=fetcher)) == [
        "vendor/b-free"
    ]
    try:
        sbm.discover_free_models("unbekannt", "https://x/v1", "k", fetcher=fetcher)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "unbekannter Provider" in str(exc)


# --- Config-Dokument ------------------------------------------------------


def test_load_config_und_provider_models_fehler(tmp_path):
    path = tmp_path / "opencode.json"
    path.write_text("{kaputt", encoding="utf-8")
    try:
        sbm.load_config(path)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "nicht lesbar" in str(exc)

    path.write_text("[]", encoding="utf-8")
    try:
        sbm.load_config(path)
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "kein JSON-Objekt" in str(exc)

    try:
        sbm.provider_models({}, "sandbase-free")
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "provider-Block" in str(exc)

    try:
        sbm.provider_models({"provider": {}}, "sandbase-free")
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "fehlt in der Config" in str(exc)

    try:
        sbm.provider_models({"provider": {"sandbase-free": {}}}, "sandbase-free")
        assert False, "SyncError erwartet"
    except sbm.SyncError as exc:
        assert "models-Block" in str(exc)


def test_write_config_atomar_und_format(tmp_path):
    path = tmp_path / "opencode.json"
    path.write_text('{"a": 1}\n', encoding="utf-8")
    path.chmod(0o640)
    sbm.write_config(path, {"a": 1, "b": "ü"})
    assert path.read_text(encoding="utf-8") == json.dumps({"a": 1, "b": "ü"}, indent=2, ensure_ascii=False) + "\n"
    assert not (tmp_path / "opencode.json.tmp").exists()
    assert path.stat().st_mode & 0o777 == 0o640


# --- CLI ------------------------------------------------------------------


def _setup(tmp_path, monkeypatch, sandbase=None, tokenrouter=None, sb_key="sb-key", tr_key="tr-key"):
    config = tmp_path / "opencode.json"
    config.write_text(json.dumps(_document(sandbase, tokenrouter), indent=2) + "\n", encoding="utf-8")
    sb_file = tmp_path / "sandbase.key"
    tr_file = tmp_path / "tokenrouter.key"
    sb_file.write_text(sb_key, encoding="utf-8")
    tr_file.write_text(tr_key, encoding="utf-8")
    monkeypatch.setitem(sbm.KEY_FILES, "sandbase", sb_file)
    monkeypatch.setitem(sbm.KEY_FILES, "tokenrouter", tr_file)
    return config, sb_file, tr_file


def _fake_discover(provider: str, base_url: str, api_key: str):
    if provider == "sandbase":
        return {"vendor/new:free": _free_detail("vendor/new:free", "New (free)")}
    return {"vendor/tr-free": {"id": "vendor/tr-free"}}


def test_main_aktualisiert_beide_provider(tmp_path, monkeypatch, capsys):
    config, _, _ = _setup(
        tmp_path,
        monkeypatch,
        sandbase={"vendor/gone:free": {"name": "Gone"}},
        tokenrouter={"vendor/old-free": {"name": "Old"}},
    )
    monkeypatch.setattr(sbm, "discover_free_models", _fake_discover)
    rc = sbm.main(["--config", str(config)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "sandbase (sandbase-free): 1 free models" in out
    assert "tokenrouter (tokenrouter-free): 1 free models" in out
    assert "+ vendor/new:free" in out
    assert "- vendor/gone:free" in out
    assert "+ vendor/tr-free" in out
    assert "- vendor/old-free" in out
    doc = json.loads(config.read_text(encoding="utf-8"))
    assert list(doc["provider"]["sandbase-free"]["models"]) == ["vendor/new:free"]
    assert list(doc["provider"]["tokenrouter-free"]["models"]) == ["vendor/tr-free"]
    assert "other" in doc["provider"]


def test_main_idempotent_quiet(tmp_path, monkeypatch, capsys):
    existing_sb = {"vendor/new:free": {"name": "New"}}
    existing_tr = {"vendor/tr-free": {"name": "TR"}}
    config, _, _ = _setup(tmp_path, monkeypatch, sandbase=existing_sb, tokenrouter=existing_tr)
    monkeypatch.setattr(sbm, "discover_free_models", _fake_discover)
    rc = sbm.main(["--config", str(config), "--quiet"])
    assert rc == 0
    assert capsys.readouterr().out == ""
    doc = json.loads(config.read_text(encoding="utf-8"))
    assert doc["provider"]["sandbase-free"]["models"] == existing_sb
    assert doc["provider"]["tokenrouter-free"]["models"] == existing_tr

    rc = sbm.main(["--config", str(config)])
    assert rc == 0
    out = capsys.readouterr().out
    assert out.count("keine Änderung.") == 2


def test_main_provider_filter(tmp_path, monkeypatch, capsys):
    config, _, _ = _setup(tmp_path, monkeypatch, sandbase={}, tokenrouter={})

    def fake(provider: str, base_url: str, api_key: str):
        if provider == "tokenrouter":
            return {"vendor/tr-free": {"id": "vendor/tr-free"}}
        return {"vendor/new:free": _free_detail("vendor/new:free")}

    monkeypatch.setattr(sbm, "discover_free_models", fake)
    rc = sbm.main(["--config", str(config), "--provider", "tokenrouter"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "tokenrouter (tokenrouter-free)" in out
    assert "sandbase (" not in out
    doc = json.loads(config.read_text(encoding="utf-8"))
    assert doc["provider"]["sandbase-free"]["models"] == {}
    assert list(doc["provider"]["tokenrouter-free"]["models"]) == ["vendor/tr-free"]


def test_main_check_meldet_drift_ohne_zu_schreiben(tmp_path, monkeypatch, capsys):
    config, _, _ = _setup(tmp_path, monkeypatch)
    before = config.read_text(encoding="utf-8")
    monkeypatch.setattr(sbm, "discover_free_models", _fake_discover)
    rc = sbm.main(["--config", str(config), "--check"])
    assert rc == 1
    assert "Änderungen nötig." in capsys.readouterr().out
    assert config.read_text(encoding="utf-8") == before

    monkeypatch.setattr(sbm, "discover_free_models", lambda provider, base, key: {})
    rc = sbm.main(["--config", str(config), "--check", "--quiet"])
    assert rc == 0


def test_main_all_or_nothing_bei_fehler(tmp_path, monkeypatch, capsys):
    config, _, _ = _setup(tmp_path, monkeypatch, sandbase={}, tokenrouter={})
    before = config.read_text(encoding="utf-8")

    def fake(provider: str, base_url: str, api_key: str):
        if provider == "sandbase":
            return {"vendor/new:free": _free_detail("vendor/new:free")}
        raise sbm.SyncError("TokenRouter kaputt")

    monkeypatch.setattr(sbm, "discover_free_models", fake)
    rc = sbm.main(["--config", str(config)])
    assert rc == 2
    assert "TokenRouter kaputt" in capsys.readouterr().err
    assert config.read_text(encoding="utf-8") == before


def test_main_fehlerfaelle(tmp_path, monkeypatch, capsys):
    config, sb_file, _ = _setup(tmp_path, monkeypatch, sb_key="")
    monkeypatch.setattr(sbm, "discover_free_models", _fake_discover)
    rc = sbm.main(["--config", str(config), "--provider", "sandbase"])
    assert rc == 2
    assert "leer" in capsys.readouterr().err

    sb_file.unlink()
    rc = sbm.main(["--config", str(config), "--provider", "sandbase"])
    assert rc == 2
    assert "fehlt" in capsys.readouterr().err

    sb_file.write_text("key", encoding="utf-8")

    def boom(provider, base, key):
        raise sbm.SyncError("API kaputt")

    monkeypatch.setattr(sbm, "discover_free_models", boom)
    rc = sbm.main(["--config", str(config), "--provider", "sandbase"])
    assert rc == 2
    assert "API kaputt" in capsys.readouterr().err
