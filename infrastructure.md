# MAIN — Multi-Account Arbeitsumgebung als Code

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/ChatMCPConnector/MAIN?quickstart=1&ref=main)

Geteiltes Multi-Account-Repo (ein User, mehrere GitHub-Accounts, je max. ~60h
Codespaces/Monat): die komplette persönliche Arbeitsumgebung — Dev-Container,
opencode-Config (mehrere LLM-Provider), Secrets-Mechanik und den Code des antigravity-Proxys.
Alles Bleibende liegt im Repo; pro Account einmalig PAT + Passphrase als
Codespaces-Secrets, danach läuft alles automatisch (`postCreateCommand` →
`.devcontainer/setup.sh`).

**Doku-Aufteilung:** `README.md` = kurze öffentliche Übersicht (GitHub).
Diese Datei (`infrastructure.md`) = **vollständige Doku** (Layout + Betrieb +
Secrets-Modell). Die Historie liegt in `infra/docs/changelog.md`. `AGENTS.md` =
Verhaltensregeln für Agenten (wird von opencode automatisch gelesen).

## Layout — was wozu gehört

| Pfad | Zweck |
|---|---|
| `.devcontainer/` | devcontainer.json + setup.sh (läuft automatisch bei jedem Codespace-Bau), start-on-boot.sh. **Kein autosave-daemon** (siehe Changelog) |
| `.opencode/` | opencode-Config: opencode.json (Provider/MCP), plugins/, INSTRUCTIONS.md |
| `config/` | secrets.enc (verschlüsseltes Bundle) + Manifest + passphrase (Klartext, bewusst); `opencode-cli.json` = v2-TUI-Config |
| `infra/` | Werkzeugkasten: `scripts/` (save/auth/secrets/ports/browser-*.sh, aliases.sh, verify-codespace.sh), `mcp/` (opencode-sessions MCP), `docs/` (Changelog, RESTORE) |
| `llm-proxies/` | **antigravity-proxy** (CloudCode OAuth, Port 9878); Code bleibt im Repo, **kein Autostart/Port-Forwarding** |
| `.env`, `.runtime/` | GITIGNORED — Klartext-Secrets (.env), Browser-Profil, Runtime (nie committen) |

## Schnellstart

Codespace bauen → `setup.sh` stellt ALLES automatisch wieder her (Systempakete,
opencode, uv, Secrets-Unlock, Git-Auth, Browser-Runtime, MCP).
Der `antigravity-proxy` liegt als Code unter `llm-proxies/` im Repo, wird aber
**nicht mehr automatisch gestartet** (manuell:
`llm-proxies/antigravity-proxy/scripts/start.sh`). Danach:

```bash
./infra/scripts/save.sh status                       # Überblick (Repo, Auth, Secrets)
./infra/scripts/verify-codespace.sh                  # read-only Check der ganzen Kette
```

Aliase (via `infra/scripts/aliases.sh`, automatisch in .bashrc): `save`, `auth`,
`secrets`, `ports`, `quota`, `gdrive`, `st`, `ll`,
`landscape-diff`, `ocver` (opencode-Versionspin: check/latest/bump/install),
`csecret` (Codespaces-Secrets). `quota` ist manuell
(`infra/scripts/quota.sh`, Antigravity-Kontingente): braucht OAuth-Credentials
aus dem Secrets-Bundle und ein aktives Google-Abo; `make verify` fragt es nur
ab, wenn der Proxy auf 9878 lauscht.

## Enthalten

- Ports 3000/8000 (Apps); `6082` (noVNC, nur nach `browser-start.sh`) ist in VS Code geforwardet; `9878` (antigravity-proxy) nur bei manuellem Start — kein Autostart, kein Port-Forwarding. Kein fester opencode-Server-Port (v2 Managed Service, dynamischer Loopback-Port)
- opencode, Default-Modell `opencode/deepseek-v4.1-flash-free#max` (Free-Modell, Reasoning-Variante `max`; Antigravity ist dort entfernt, der Proxy unter `llm-proxies/` bleibt)
- `config/passphrase`: Entschlüsselungs-Passphrase als Klartext im Repo → jeder
  eigene Codespace entsperrt sich beim Start selbst. Sie ist NUR ein
  Entschlüsselungswort — nie ein Secret/PAT als Passphrase zweckentfremden
  (der alte PAT wurde dadurch geleakt und von GitHub revoked).
- `config/secrets.enc` (+ Manifest): verschlüsseltes Bundle mit
  `pat`, `antigravity-oauth_creds.json`, `env`, `opencode-auth.json`,
  `rclone.conf`, `tokenrouter.key`, `sandbase.key` → landen beim Unlock unter
  `~/.config/landscape/`, `~/.local/share/opencode/auth.json`, `.env` und
  `~/.config/rclone/`.
- `./infra/scripts/secrets.sh lock|unlock|status` verwaltet das Bundle.
  `unlock` probiert **alle** Passphrase-Kandidaten durch, bis einer das Bundle
  tatsächlich entschlüsselt (`LANDSCAPE_PASSPHRASE`, dann `config/passphrase`,
  dann interaktiv); Kandidaten mit PAT-Präfix (`ghp_`, `github_pat_`, `glpat-`, …)
  werden verworfen.
- **Codespaces-Secrets pro Account:** `LANDSCAPE_PAT` (Git-Auth),
  `LANDSCAPE_PASSPHRASE` (optional; muss der Inhalt von `config/passphrase` sein,
  nicht der PAT — sonst greift der Repo-Fallback). Beide sind repo-scoped
  (`visibility=selected`); in einem Fork-Codespace sind sie leer, deshalb im UI
  unter `github.com/settings/codespaces` → Secret → *Selected repositories*
  das Fork-Repo nachtragen (`csecret scope NAME owner/name` versucht es per API;
  ambienter Codespace-Token bekommt 403, Bundle-PAT 404).
  **Setzen per Skript:** `./infra/scripts/codespace-secret.sh set-passphrase`
  (Alias `csecret`) liest den Wert aus `config/passphrase`, verschlüsselt ihn
  libsodium-sealed-box mit dem Public Key aus `GET /user/codespaces/secrets/public-key`
  und speichert ihn per `PUT` mit erhaltenem Repo-Scope. Weitere Befehle:
  `csecret list`, `csecret set NAME DATEI`, `csecret scope NAME owner/name`,
  `csecret delete NAME`. Der ambient Code-Token darf public-key/list/scope-put
  nicht, der Bundle-PAT liefert für `repositories` `total_count: 0` — deshalb
  wird der Ambient-Token bevorzugt und ein unlesbarer Scope nicht geraten,
  sondern mit Fehler abgebrochen.
- **Genau eine `{file:...}`-Referenz:** `opencode.json` liest den
  TokenRouter-Key aus `~/.config/landscape/tokenrouter.key` und den
  SandBase-Key aus `~/.config/landscape/sandbase.key` (beide von
  `secrets.sh lock|unlock` mitgepackt); ein fehlender Key bricht den Start nicht
  ab, nur der jeweilige Provider bleibt unautorisiert. `secrets.sh status` und
  `opencode-version.sh check` liefern ehrliche Exit-Codes (Gate-tauglich).
  **Secret-Rechte:** alle Secret-Dateien (`config/passphrase`, `config/secrets.enc`,
  `config/secrets.manifest`) stehen auf 600, `.runtime` auf 700;
  `infra/scripts/secret-perms.sh` erzwingt das und entfernt die geerbte
  POSIX-Default-ACL (`rwx rwx rwx`), `verify-codespace.sh` prüft die Rechte.

## opencode-Konfiguration (`.opencode/`)

Provider (`opencode.json`, Default `opencode/deepseek-v4.1-flash-free#max`):

| Provider | Modelle | Auth |
|---|---|---|
| **opencode** | native Free-Modelle (u. a. `deepseek-v4.1-flash-free`, Varianten low/high/max; Rest deaktiviert) | opencode-Account (Free-Modelle ohne Login) |
| **tokenrouter-free** | alle Free-Modelle per `-free`/`:free`-Namensmuster (aktuell `deepseek/deepseek-v4.1-flash-1214-free`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`; Varianten low/high/max) | API-Key `~/.config/landscape/tokenrouter.key` per `{file:…}`, liegt im Secrets-Bundle |
| **sandbase-free** | `deepseek/deepseek-v4.1-flash:free`, `deepseek/deepseek-v4.1-flash-1214:free` (Free-Modelle, Varianten low/high/max) | API-Key `~/.config/landscape/sandbase.key` per `{file:…}`, liegt im Secrets-Bundle |

- **Der Provider heißt absichtlich `tokenrouter-free`, nicht `tokenrouter`:**
  models.dev kennt `tokenrouter` mit dem kompletten Pay-as-you-go-Katalog
  (~118 Modelle) — unter dieser ID mischt opencode alles in den Picker, ein
  Fehlgriff wäre kostenpflichtig. Eigene ID = genau ein Modell. Endpoint
  `https://api.tokenrouter.com/v1`, Modell Free-Tier (`$0/1M`). **Key-Pflicht:**
  im TokenRouter-Console **keine IP-Restriction** setzen — sonst
  `403 IP_NOT_ALLOWED`.
- **Free-Modell-Sync (`free-models-sync.py`):** ein Skript hält
  `provider.sandbase-free.models` und `provider.tokenrouter-free.models`
  automatisch aktuell. **SandBase:** Scan über `GET /v1/models?type=llm` plus
  Details je Modell, behält nur `enabled`, `type=llm` und Preis `0` (Prompt und
  Completion). **TokenRouter:** `/models` liefert keine Preise, Free-Erkennung
  daher über das Namensmuster (Modell-ID endet auf `-free` oder `:free`).
  Neue Free-Modelle werden mit Standard-Template ergänzt (`reasoning`,
  Varianten low/high/max, Limits 1.048.576/32.768), weggefallene oder
  kostenpflichtig gewordene entfernt (Kostenschutz), bestehende Einträge
  bleiben unverändert. Bei API-Fehler wird nichts geschrieben (all-or-nothing).
  Läuft best-effort in `setup.sh` und `start-on-boot.sh` (Timeout 45 s, nur
  wenn beide Key-Dateien da sind) sowie manuell per `models-sync` bzw.
  `--provider sandbase|tokenrouter`, `--check` (Exit 1 bei Abweichung),
  `--quiet`.
- **Antigravity ist kein opencode-Provider mehr** (Google-Upstream antwortet
  mit `403 SUBSCRIPTION_REQUIRED`): `provider.antigravity` und der
  Sidebar-Quota-Block sind entfernt. Der Code unter
  `llm-proxies/antigravity-proxy/` (Port 9878) bleibt im Repo, wird aber
  **nicht mehr automatisch gestartet/geforwardet**; manuell:
  `llm-proxies/antigravity-proxy/scripts/start.sh` (Stop: `scripts/stop.sh`).
  `make verify` prüft ihn nur, wenn er auf 9878 lauscht (sonst SKIP); den
  Admin-Key liest der Check aus `scripts/start.sh` (einzige Quelle).
- `mcp.opencode-sessions`: Session-Verwaltung auf der SQLite-DB
  (`infra/mcp/opencode-sessions-mcp.js`, zero deps) — list/preview/delete/search,
  kaskadierende Löschung + Orphan-Event-Cleanup, schützt aktive/aktuelle/geteilte
  Sessions, `confirm:true` Pflicht. **Dual-Schema (v1 + v2):** liest v2 aus
  `session_v2`/`session_message` und entfernt in migrierten DBs auch v1-Altzeilen.
  Details: `infra/mcp/README.md`.
- `plugins/nul-guard/index.ts`: entfernt NUL-Bytes (`U+0000`) aus
  Tool-Ergebnissen, Prompt-Eingaben und ausgehenden Session-Anfragen
  (`context`/`compaction`/`generate`/`title`), ersetzt durch sichtbares `\x00`.
  TokenRouter lehnt NUL sonst mit HTTP 400 ab (`Prompt text cannot contain a
  NUL (U+0000) character`). `plugins/context-sidebar/tui.tsx` rendert den
  Context-Block (der eingebaute `opencode.sidebar.context` ist deaktiviert).
- **TUI-Config (v2):** `config/opencode-cli.json`, von `setup.sh` nach
  `~/.config/opencode/cli.json` installiert. Maus-Capture **aus**
  (`mouse: false`: sonst werden Mausereignisse App-Eingaben, Text markieren
  und kopieren geht nicht mehr — **nicht auf `true` ändern**), Bildvorschau an,
  Halbseiten-Scrollen aktiv. `infra/tests/test_opencode_cli_config.py` prüft
  Struktur und Keybinds.
- **v2 ist der aktive Default** (Managed Service, dynamischer Loopback-Port;
  der frühere v1-Server auf `4096` ist samt Cutover/Rollback-Tool entfernt,
  der Wrapper reicht Aufrufe direkt durch). DB-Schema
  `session_v2`/`session_message`; migrierte DBs behalten v1-Tabellen, Backup:
  `~/.local/share/opencode/opencode.db.pre-v2-backup`.

## Antigravity-Quota (manuell)

`infra/scripts/quota.sh` (Alias `quota`, command `.opencode/command/quota.md`)
fragt live bei Google ab: `retrieveUserQuotaSummary` (Fallback
`fetchAvailableModels`) liefert 2 Pools (Gemini, Claude/GPT) × 2 Fenster
(5h-Sprint, Wochen-Limit) mit `remainingFraction`/`resetTime`. Braucht
`~/.config/antigravity-oauth-proxy/oauth_creds.json` und ein aktives Google-Abo;
`curl` hat `--max-time 20`, der tote v1-SQLite-Block ist entfernt. Im
Proxy-Code bleibt `ensureAntigravityThinkingDefaults` (Budgets 0/1024/2048/4096).
Historie/Befunde (Token-Multiplikator in Tool-Loops): Changelog.

## Infrastruktur-Soll (Details Betrieb)

- **Kanonisch ist:** gepinnte Version im Repo + reproduzierbares Skript.
  PID-/Port-Ausgaben sind ephemeral — vor Wiederverwendung einmal prüfen
  (`pgrep`, `ss`, `curl`), nie als Blocker oder Dauerzustand dokumentieren.
- **Port-Forwarding (1 Port):** `6082` (noVNC). `.devcontainer/devcontainer.json`
  deklariert `forwardPorts` + `portsAttributes`; `.vscode/settings.json` setzt
  `remote.autoForwardPorts: true`, `remote.autoForwardPortsSource: "process"`,
  `remote.restoreForwardedPorts: false` und `remote.portsAttributes`. Der Port
  bleibt permanent geforwardet; temporäre Dev-Server (3000/5173) werden während
  der Laufzeit erkannt und danach entfernt; interne Sockets (2000, 5900, 5920)
  werden ignoriert. `9878` (Proxy) ist nicht geforwardet/automatisch gestartet,
  `4096` (v1-Server) entfernt.
- **Was beim Codespace-Start lauscht:** nichts von den festen Diensten, keine
  Watchdog-Daemons; `setup.sh` installiert nur, `start-on-boot.sh` entsperrt bei
  Bedarf Secrets. opencode v2 startet seinen Managed Service bei Bedarf selbst.
  **Nicht** automatisch gestartet: `antigravity-proxy` (`9878`) und Browser/VNC
  (`6082`/`5920`, nur manuell via `./infra/scripts/browser-start.sh`).
- **Bindung des LLM-Proxys:** antigravity-proxy bindet bei manuellem Start
  **nur auf Loopback** (`127.0.0.1:9878`). Upstream band auf `":" + port`;
  `cmd/antigravity-oauth-proxy/main.go` liest `HOST` (Default `127.0.0.1`,
  `*` = 0.0.0.0), `scripts/start.sh` setzt `HOST` explizit und prüft die
  tatsächliche Bindung nach dem Health-Check per `ss` (ein Health-Check allein
  beweist nichts über Erreichbarkeit).
- **Browser-Runtime:** **Firefox** (Mozilla-Tarball, Version gepinnt in
  `infra/scripts/firefox-install.sh`, Install nach `.runtime/firefox`, gitignored)
  → `./infra/scripts/browser-start.sh [URL]` (Xvfb, x11vnc, noVNC; idempotent).
  Display `:120`, VNC `localhost:5920`, noVNC `6082`. Profil
  `.runtime/firefox-profile/` enthält evtl. Logins — nie committen.
- **Systempakete** via setup.sh (idempotent): nodejs, npm, xvfb, x11vnc, novnc,
  websockify, sqlite3, shellcheck, build-essential, python3-* etc.
- **Commit-Signierung: bewusst AUS.** `setup.sh` und `auth.sh` setzen
  repo-lokal `commit.gpgsign=false`, `save.sh` committet mit
  `git -c commit.gpgsign=false`. Grund: der Codespaces-Signierer
  `/.codespaces/bin/gh-gpgsign` nutzt das App-Token und lehnt jede Signatur ab
  (`403 Author is invalid`). Die frühere SSH-Lösung (inkl.
  `config/git-allowed-signers`) ist entfernt; kein Ersatz, keine Prüfung im
  Verify.
- **Git-Identität folgt dem Account:** `auth.sh setup` leitet Name +
  `<id>+<login>@users.noreply.github.com` aus dem Token ab und setzt sie
  repo-lokal (`auth.sh identity` zeigt sie). `store_token` überschreibt einen
  funktionierenden Token nicht mit einem unauflösbaren. Override:
  `GIT_USER_NAME=… GIT_USER_EMAIL=… auth.sh setup` — MAIN ist öffentlich, echte
  Adresse landet im Commit.
- **Linter automatisch im Commit:** `.githooks/pre-commit` fährt die Checks der
  betroffenen Dateien: infra-Python `ruff`+`mypy`, antigravity-proxy
  `go vet`+`gofmt -l`, MAIN-JS `node --check`, Shell `shellcheck` gegen Baseline,
  Port-Label-Drift (`port-drift-check.py`), Gate-Kommentare
  (`gate-claims-check.py`), bei Makefile/Hook die Kopplungsprüfung. Der Hook
  fasst den Index nicht an (kein `git add`, kein `--fix`); Notausstieg
  `git commit --no-verify`. `setup.sh` setzt `core.hooksPath=.githooks`;
  `verify-codespace.sh` prüft die Verdrahtung.
- **Go-Toolchain:** Go 1.25.7 gepinnt nach `/usr/local/go` via setup.sh; das
  Proxy-Binary liegt nicht im Git und wird pro Codespace gebaut
  (`scripts/start.sh` baut nach, Fallback `/usr/local/go/bin/go`), PATH via
  `aliases.sh`. `mise` ist **nicht** installiert — die `mise.toml`-Tasks sind
  Upstream-Weg; in MAIN laufen `go vet ./...`, `gofmt -l .`, `go test ./...`
  direkt über `make lint-go`/`make test-go` (AGENTS.md §6).
- **opencode ist gepinnt, EINE Quelle:** `@opencode/cli`-Dep in
  `.opencode/package.json` (für alte v1-Stände weiterhin `@opencode-ai/plugin`).
  `.devcontainer/setup.sh` liest die Version und installiert genau sie (ab v2
  `https://opencode.ai/v2/install`, für v1 `https://opencode.ai/install`,
  jeweils `--version`); weicht die Installation ab, aktualisiert setup.sh
  (Vergleich über `opencode-bin`, weil der Multi-Client-Wrapper `opencode`
  ersetzt). **Aktueller Pin: `2.6.7`** (Stand 2026-12-24; Quelle
  `.opencode/package.json` + `package-lock.json`, einzige Versionszahl im Repo).
  `ocver bump` aktualisiert Pin+Lock in einem Commit; `ocver check` zeigt
  Repo-Pin/Lock/installiert/Latest + Urteil; `ocver latest` nur die neueste
  Release. `ocver install` stellt den Wrapper wieder her (Upstream-Installer
  schreibt nach `~/.opencode/bin/opencode`; fehlender Wrapper-Marker →
  Binary nach `opencode-bin`, Wrapper aus dem Repo zurück). Der TUI-Befehl
  `/update` schlägt deshalb bewusst fehl (`Could not detect the installation
  method`; `--method curl` würde den Wrapper überschreiben). `ocver update`
  bumpt Pin+Lock, committet+pusht per `save.sh` (bricht bei unsauberem Baum ab,
  pusht vor der Installation, rollt bei Lock-Fehler zurück), installiert und
  verifiziert; Einzelschritte `ocver bump` + `ocver install`. Bewusst kein
  Auto-Tracking (sonst ungefragte Commits bei jedem Release); ein laufender
  Server nutzt bis zum Neustart seine alte Version.

### Agenten-Anweisungen: nur `AGENTS.md`

Im Repo liegt **nur `AGENTS.md`** als Regelquelle (opencode, Codex u. a. lesen
sie nativ). Client-Kopien (`CLAUDE.md`, `GEMINI.md`, `.cursorrules`,
`.github/copilot-instructions.md`, `AGENT.md`) sind entfernt und würden nur
driftend auseinanderlaufen; `.github/` enthält nur noch
`workflows/checks.yml`. Copilot wird nicht benutzt.
**Gemini CLI** nimmt per Default nur `GEMINI.md` — `infra/scripts/gemini-context.sh`
(`apply|status|unapply`, idempotent, merged in `~/.gemini/settings.json`, legt
`.bak` an, bricht bei kaputter Datei ab) setzt `context.fileName=["AGENTS.md"]`
in `$HOME`, `setup.sh` ruft es bei jedem Start auf.
**Claude Code** braucht nichts: seit v2.1.277 liest es `AGENTS.md` nativ, sobald
keine `CLAUDE.md`/`CLAUDE.local.md` im Baum liegt (Umstellung nur über
`~/.claude/settings.json` → `pluginConfigs."agents-md@builtin".options.instructionFiles`);
eigener Claude-Code-Client wäre mit dem Proxy ohnehin nicht möglich
(`/v1/messages` fehlt). `verify-codespace.sh` prüft: `AGENTS.md` existiert mit
Save-Regel, keine Client-Kopien, nested `AGENTS.md` tragen MAIN-Hinweis,
Gemini-`context.fileName` zeigt auf `AGENTS.md`.

### Google-Drive-Backup

GitHub-Account gebannt / Repo geschlossen → komplettes Repo (History + alle
Branches) liegt als git-bundle auf Drive (5 TB, Google AI Pro). **GitHub Actions
bewusst nicht fürs Backup genutzt** — `checks.yml` prüft nur Code und läuft bei
Bann nicht mehr.

- **`infra/scripts/gdrive-backup.sh`** (`gdrive backup [--force]|status|restore [dir]`,
  Alias `gdrive`): baut `git bundle --all` (~112 MB). **Fail-safe-Reihenfolge:**
  (1) als `MAIN.new.bundle` hochladen, (2) erst nach verifizierter Kopie rotieren
  (`MAIN.bundle` → `MAIN.backup.bundle`, `new` → `MAIN.bundle`), (3) `current`
  erneut prüfen. Jeder Schritt prüft **Zustand** (Datei/Größe/MD5), nicht
  rclones Exitcode. **Fail-closed:** fehlender/unlesbarer `current` ist ein
  Fehler. `status` nennt beide Generationen, `--force` erzwingt Backup, `restore`
  klont aus Backup-Generation (Fallback current). Skip nur wenn kein neuer
  Commit seit letztem Backup **und beide Generationen existieren**
  (`.runtime/gdrive-backup.last`).
- **Trigger:** nur `save.sh` nach jedem erfolgreichen Push (kein Daemon/Timer);
  voller Upload bei jedem Save mit neuem Commit. Fehlt rclone-Auth, meldet
  `save.sh` das nach dem Push per Warnung (`./infra/scripts/gdrive-backup.sh
  backup --force`), der Push-Erfolg wird nie gefährdet. Kein Backup-Timer,
  bewusst: Drive ist so aktuell wie der letzte `save.sh`.
- **rclone** v1.75.1 gepinnt (`infra/scripts/rclone-install.sh`, via `setup.sh`
  nach `/usr/local/bin`, ephemeral). **Auth:** Refresh-Token in
  `~/.config/rclone/rclone.conf`, im Secrets-Bundle (`rclone.conf`) — bewusst
  nicht `~/.config/landscape/` (dort entfernt ein Sanitizer `refresh_token`s).
  Gotcha: rclone verwirft den refresh_token beim Config-Save bei leerem
  `access_token` — Token-Paste immer mit vollem access_token.
- **Erst-Einrichtung:** `rclone authorize "drive"` im Hintergrund (lauscht
  `127.0.0.1:53682`), Firefox via `browser-start.sh "<state-url>"`, im noVNC
  (6082) Google-Login erlauben, Token-JSON als `token = {...}` in
  `~/.config/rclone/rclone.conf` (Remote `gdrive`, type drive, scope drive),
  dann `secrets.sh lock`. Eigener OAuth-Client (Desktop-App, Projekt
  `423042998961`, Consent-Screen **„In production"** — im Testing-Modus laufen
  Refresh-Tokens nach 7 Tagen ab; bei Testing zusätzlich Testnutzer nötig, sonst
  `403 access_denied`). Remote-Layout: `gdrive:MAIN-backup/` mit `MAIN.bundle` +
  `MAIN.backup.bundle`.

### Maus, Copy/Paste & Scrollen in opencode

- Native Keybinding-Config `config/opencode-cli.json` (von `setup.sh` nach
  `~/.config/opencode/cli.json` installiert). `mouse: false` ist Absicht: sonst
  werden Mausereignisse App-Eingaben, Text markieren und kopieren geht nicht
  mehr.
- Pfeiltasten scrollen die Unterhaltung in Halbseiten-Schritten
  (`session.half.page.up/down`: `up`/`down`), `input.move.up`/`input.move.down:
  none` verhindert das Verschieben der Eingabe; Prompt-Historie auf
  `ctrl+up`/`ctrl+down`.
- **Das Mausrad lässt sich in VS Code nicht umleiten.** Ohne Mouse-Reporting
  übersetzt xterm.js das Rad in `up`/`down` (live gemessen: `ESC[A`/`ESC[B`).
  Eine Keybinding auf `mousewheel up/down` ist ungültig (laut VS-Code-Referenz
  enthält die `key`-Liste kein `mousewheel`) und wurde wieder entfernt.

## Account-Wechsel (60h-Limit)

Ein Codespace gehört zu Account+Repo+Branch, nicht übertragbar. Mitkommt 1:1
alles gepushte. Im alten Codespace: `./infra/scripts/save.sh` (+ ggf.
`./infra/scripts/secrets.sh lock`).

**Grundsatz: direkt auf `ChatMCPConnector/MAIN` arbeiten, keine Forks.** Codespace
über die Web-UI (`github.com/codespaces`) auf dem Original-Repo bauen (per API
verweigert der ambient Code-Token 403, der Bundle-PAT hat keine
Codespace-Scope; optional Fine-grained-PAT „Codespaces: Read and write" für
`gh codespace`). Beide Codespaces-Secrets sind auf dieses Repo gescoped und
kommen automatisch an; im Fork wären sie leer und müssten nachgetragen werden
(siehe „Enthalten"). Einmal pro Account Passphrase als Secret setzen:
`./infra/scripts/codespace-secret.sh set-passphrase` (nicht den PAT als
Passphrase — diese Verwechslung passierte 2026-09-26 zweimal). Die
Git-Identität entsteht automatisch aus dem PAT, der opencode-Pin ist im Repo
(`ocver check`). Nachweis: `./infra/scripts/verify-codespace.sh` (read-only;
`--code` nur Quellcode; im Codespace zuletzt 32 PASS/0 FAIL/2 SKIP).
Nicht mitkommen, aber rekonstruierbar: Browser-Profil, Ports; der
antigravity-proxy-Code liegt im Repo.

## Codespace-Lifecycle — wann welcher Mechanismus greift

| Event | Mechanismus | Wirkung |
|---|---|---|
| Codespace-**Neuerstellung** (Rebuild) | `postCreateCommand` → `setup.sh` | Voll-Setup: Pakete, opencode, uv, Secrets-Unlock, Free-Modelle (SandBase + TokenRouter) synchronisieren (best-effort), Git-Auth, Browser, MCP-Registrierung (keine LLM-Proxies, kein opencode-Server, keine Watchdogs) |
| Codespace-**Resume** (Stopp→Start, Idle/Über Nacht) | `postStartCommand` → `start-on-boot.sh` | Secrets-Unlock bei Bedarf (`tokenrouter.key`/`sandbase.key` fehlt) + Free-Modell-Sync (SandBase + TokenRouter, best-effort, max. 45 s); sonst nichts |
| Laufzeit (opencode v2) | Managed Service von opencode | Startet bei Bedarf mit der opencode-CLI/TUI selbst; dynamischer Loopback-Port, kein fester Port, kein Daemon aus diesem Repo |
| Laufzeit (manuelle Dienste) | `llm-proxies/antigravity-proxy/scripts/start.sh` / `infra/scripts/browser-start.sh` | Nur auf ausdrücklichen Aufruf; `antigravity-proxy` (`9878`) und Browser/VNC (`6082`/`5920`) sind unten dokumentiert |

**Boot-Härtung:** `start-on-boot.sh` ruft `secrets.sh unlock` mit
`SECRETS_NO_PROMPT=1` und `</dev/null` auf — sonst kann der Resume-Boot bei
vorhandenem TTY unsichtbar auf die Passphrase warten. **Proxy-Verhalten nach
Stopp:** Prozesse sterben, `/tmp` (Logs) wird geleert — Code in MAIN überlebt
alles; `antigravity-proxy` wird seit 2026-12-24 bei keinem Start mehr
automatisch hochgezogen (manuell via `llm-proxies/antigravity-proxy/scripts/start.sh`).

## Changelog

Die Historie liegt in [`infra/docs/changelog.md`](infra/docs/changelog.md),
neueste zuerst. Ausgelagert am 2026-10-21 (sie machte 81 % dieser Akte aus).
Der Soll-Zustand steht weiter hier; **neue Eintraege gehoeren in die
Changelog-Datei**, nicht in diese.
