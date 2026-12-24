# MAIN

Persönliche Multi-Device-Arbeitsumgebung als Code: Dev-Setup, opencode-Config
(mehrere LLM-Provider) und LLM-Proxies — alles versioniert und reproduzierbar
im Repo.

## Was drin ist

| Pfad | Zweck |
|---|---|
| `.devcontainer/` | Dev-Container-Definition + Setup-Skript |
| `.opencode/` | opencode-Config: opencode.json (Provider/MCP), tui.json (v1) |
| `config/` | verschlüsseltes Secrets-Bundle + Manifest; `opencode-cli.json` (v2-TUI) |
| `infra/` | Werkzeugkasten: `scripts/`, `mcp/` (opencode-sessions MCP), `docs/` (Reverse-Engineering-Doku) |
| `llm-proxies/` | LLM-Proxy: **antigravity-proxy** (CloudCode OAuth; Code bleibt im Repo, kein Autostart) |

## Dokumentation

Die vollständige Doku — Layout, Betrieb, Proxies, Infrastruktur-Soll,
Changelog — liegt in **[infra/docs/changelog.md](infra/docs/changelog.md)**.

## Quick Start

```bash
./infra/scripts/save.sh status    # Überblick (Repo, Auth, Secrets)
```

Näheres: `infrastructure.md`.