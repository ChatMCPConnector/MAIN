# MAIN

Persönliche Multi-Device-Arbeitsumgebung als Code: Dev-Setup, opencode-Config
(mehrere LLM-Provider) und LLM-Proxy — alles versioniert und reproduzierbar
im Repo.

## Was drin ist

| Pfad | Zweck |
|---|---|
| `.devcontainer/` | Dev-Container-Definition + Setup-Skript |
| `.opencode/` | opencode-Config: opencode.json (Provider/MCP), tui.json (v1), plugins/, INSTRUCTIONS.md |
| `config/` | verschlüsseltes Secrets-Bundle + Manifest; `opencode-cli.json` (v2-TUI) |
| `infra/` | Werkzeugkasten: `scripts/`, `mcp/` (opencode-sessions MCP), `docs/` (Changelog, RESTORE) |
| `llm-proxies/` | LLM-Proxy: **antigravity-proxy** (CloudCode OAuth; Code bleibt im Repo, kein Autostart) |

## Dokumentation

Die vollständige Doku — Layout, Betrieb, Proxy, Infrastruktur-Soll — liegt in
**[infrastructure.md](infrastructure.md)**; die Historie in
**[infra/docs/changelog.md](infra/docs/changelog.md)**.

## Quick Start

```bash
./infra/scripts/save.sh status    # Überblick (Repo, Auth, Secrets)
```

Näheres: `infrastructure.md`.