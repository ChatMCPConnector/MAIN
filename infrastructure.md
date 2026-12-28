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
| `.devcontainer/` | devcontainer.json + setup.sh (läuft automatisch bei jedem Codespace-Bau), start-on-boot.sh. **Kein autosave-daemon** (Nutzerentscheidung 2026-09-27, siehe Changelog) |
| `.opencode/` | opencode-Config: opencode.json (Provider/MCP), plugins/, INSTRUCTIONS.md |
| `config/` | secrets.enc (verschlüsseltes Bundle) + Manifest + passphrase (Klartext, bewusst); `opencode-cli.json` = v2-TUI-Config |
| `infra/` | **Werkzeugkasten:** `scripts/` (save/auth/secrets/ports/browser-*.sh, aliases.sh, verify-codespace.sh), `mcp/` (opencode-sessions MCP), `docs/` (Changelog, RESTORE) |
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
`csecret` (Codespaces-Secrets). `quota` ist ein manuelles Werkzeug
(`infra/scripts/quota.sh`, Antigravity-Kontingente): braucht die
OAuth-Credentials aus dem Secrets-Bundle und ein aktives Google-Abo; `make
verify` fragt es nur ab, wenn der Proxy auf 9878 lauscht.

## Enthalten

- Ports 3000/8000 (Apps); `6082` (noVNC, nur nach `browser-start.sh`) ist in VS Code geforwardet; `9878` (antigravity-proxy) nur bei manuellem Start — kein Autostart, kein Port-Forwarding. Kein fester opencode-Server-Port (v2 Managed Service, dynamischer Loopback-Port)
- opencode, Default-Modell `opencode/deepseek-v4.1-flash-free#max` (Free-Modell, Reasoning-Variante `max`; Antigravity ist dort entfernt, der Proxy unter `llm-proxies/` bleibt)
- `config/passphrase`: Entschlüsselungs-Passphrase als Klartext im Repo → jeder
  eigene Codespace entsperrt sich beim Start selbst. Sie ist NUR ein
  Entschlüsselungswort — nie ein Secret/PAT als Passphrase zweckentfremden
  (der alte PAT wurde dadurch geleakt und von GitHub revoked).
- `config/secrets.enc` (+ Manifest): verschlüsseltes Bundle mit
  `pat`, `antigravity-oauth_creds.json`, `env`, `opencode-auth.json`,
  `rclone.conf`, `tokenrouter.key` → landen beim Unlock unter
  `~/.config/landscape/`, `~/.local/share/opencode/auth.json`, `.env` und
  `~/.config/rclone/`.
- `./infra/scripts/secrets.sh lock|unlock|status` verwaltet das Bundle.
  `unlock` probiert **alle** Passphrase-Kandidaten durch, bis einer das Bundle
  tatsächlich entschlüsselt (`LANDSCAPE_PASSPHRASE`, dann `config/passphrase`,
  dann die interaktive Abfrage). Der erste Versuch gewinnt nicht mehr —
  ein falsch gesetztes Secret kann den Auto-Unlock nicht mehr totlegen.
  Kandidaten mit PAT-Präfix (`ghp_`, `github_pat_`, `glpat-`, …) werden
  verworfen: ein PAT ist keine Passphrase (siehe Changelog 2026-09-26).
- Codespaces-Secrets pro Account: `LANDSCAPE_PAT` (Git-Auth), `LANDSCAPE_PASSPHRASE` (optional).
  `LANDSCAPE_PASSPHRASE` muss der **Inhalt von `config/passphrase`** sein, nicht
  der PAT. Ist das Secret nicht gesetzt, greift der Repo-Fallback automatisch —
  das Secret ist also Komfort, keine Voraussetzung. **Codespaces-Secrets sind
  repo-scoped** (`visibility=selected`) und werden nur in Codespaces **dieses**
  Repos injiziert. Für den Account-Wechsel wird der Codespace aber aus dem
  **Fork** erstellt — und der Fork ist im Scope standardmäßig **nicht**
  enthalten: live am 2026-09-26 geprüft, im Fork-Codespace waren *beide*
  Variablen leer (es lief über Token-Datei und Repo-Fallback, also unauffällig,
  aber ohne Git-Auth aus dem Secret). Nach dem Fork daher einmalig im UI
  `github.com/settings/codespaces` → Secret → *Selected repositories* → Fork
  nachtragen. Per API nicht möglich: der ambient Codespace-Token bekommt 403
  (`not accessible by integration`), der Bundle-PAT 404. `csecret scope NAME
  owner/name` versucht es und sagt dir, wenn es nicht geht.
  **Setzen per Skript statt Web-UI:** `./infra/scripts/codespace-secret.sh set-passphrase` (Alias `csecret`) liest den
  Wert aus `config/passphrase`, verschlüsselt ihn libsodium-sealed-box mit dem
  Public Key aus `GET /user/codespaces/secrets/public-key` und legt ihn per
  `PUT /user/codespaces/secrets/…` mit erhaltenem Repo-Scope ab. Das eliminiert den
  Fehler, der zweimal passiert ist (2026-09-26 stand dort der PAT). Weitere
  Befehle: `csecret list` (alle Secrets inkl. Scope), `csecret set NAME DATEI`,
  `csecret scope NAME owner/name`, `csecret delete NAME`. **Token-Rechte (live geprüft):** der ambient
  Codespace-Token darf public-key/list/scope-put nicht (403), der Bundle-PAT darf
  public-key und list, liefert für `…/repositories` aber `total_count: 0` —
  deshalb wird der Ambient-Token bevorzugt und ein nicht lesbarer Scope **nicht
  geraten**, sondern mit Fehler abgebrochen (sonst würde der PUT den Scope
  stillschweigend auf ein Repo zurücksetzen).
- **Genau eine `{file:...}`-Referenz:** `opencode.json` liest den
  TokenRouter-Key aus `~/.config/landscape/tokenrouter.key`. Die Datei wird von
  `secrets.sh lock|unlock` mitgepackt/-verteilt; ein fehlender Key bricht den
  Start nicht ab (V2 ersetzt eine fehlende Datei durch einen leeren String),
  nur der Provider bleibt unautorisiert. Ein eigenes Key-Subsystem gibt es
  nicht — fuer diese eine Referenz ist es nicht noetig.
  `secrets.sh status` prüft weiterhin, ob das
  Bundle entschlüsselbar ist; `opencode-version.sh check` liefert einen
  ehrlichen Exit-Code (0 nur, wenn wirklich alles stimmt). Beide sind damit
  als Gate in `verify-codespace.sh` brauchbar, statt nur Text auszugeben.
  **Secret-Rechte:** alle Secret-Dateien (`config/passphrase`, `config/secrets.enc`,
  `config/secrets.manifest`) liegen auf 600, `.runtime` auf 700. `infra/scripts/secret-perms.sh` erzwingt das
  und entfernt die geerbte POSIX-Default-ACL (`rwx rwx rwx`), die `umask` aushebelt;
  `verify-codespace.sh` prüft die Rechte („Secrets nicht world-readable").


## opencode-Konfiguration (`.opencode/`)

Provider (`opencode.json`, Default `opencode/deepseek-v4.1-flash-free#max`):

| Provider | Modelle | Auth |
|---|---|---|
| **opencode** | native Free-Modelle (u. a. `deepseek-v4.1-flash-free`, Varianten low/high/max; Rest deaktiviert) | opencode-Account (Free-Modelle ohne Login) |
| **tokenrouter-free** | `deepseek/deepseek-v4.1-flash-1214-free` (Free-Tier, Varianten low/high/max) | API-Key `~/.config/landscape/tokenrouter.key` per `{file:…}`, liegt im Secrets-Bundle |

- **Der Provider heißt absichtlich `tokenrouter-free`, nicht `tokenrouter`:**
  models.dev kennt einen Provider `tokenrouter` mit dem kompletten Katalog
  (~118 Modelle, Pay-as-you-go). Unter dieser ID mischt opencode den ganzen
  Katalog in den Model-Picker — ein Fehlgriff waere eine kostenpflichtige
  Anfrage. Die eigene ID hat genau ein Modell. Der Endpoint ist
  `https://api.tokenrouter.com/v1`, das Modell ist der Free-Tier
  (`deepseek/deepseek-v4.1-flash-1214-free`, $0/1M). **Key-Pflicht:** der Key
  darf im TokenRouter-Console **keine IP-Restriction** tragen — sonst antwortet
  die API `403 IP_NOT_ALLOWED` (am 2026-12-10 aus dem Codespace reproduziert;
  nach dem Entfernen der Restriction läuft der Call durch).

- **Antigravity ist kein opencode-Provider mehr** (Entscheidung 2026-12-10): der
  Google-Upstream antwortet nur noch mit `403 SUBSCRIPTION_REQUIRED`, deshalb
  wurden `provider.antigravity` (gemini-3.8-flash, claude-opus-4-6) und der
  Sidebar-Quota-Block aus opencode entfernt. Der Code unter
  `llm-proxies/antigravity-proxy/` (Port 9878) bleibt unverändert im Repo, wird
  seit 2026-12-24 **nicht mehr automatisch gestartet**
  (kein Start in `setup.sh`/`start-on-boot.sh`, kein Port-Forwarding in
  `devcontainer.json`/`.vscode/settings.json`). Manuell:
  `llm-proxies/antigravity-proxy/scripts/start.sh` (Stop: `scripts/stop.sh`).
  `make verify` prüft ihn nur, wenn er tatsächlich auf 9878 lauscht; sonst SKIP.
  Den Admin-Key liest der Check aus `llm-proxies/antigravity-proxy/scripts/start.sh`
  (einzige Quelle). Rueckweg: Provider-Block aus der Git-Historie zurückholen,
  Default-Modell wieder auf `antigravity/gemini-3.8-flash` setzen; Autostart/
  Watchdog/Forwarding aus der Git-Historie zurückholen.

- `mcp.opencode-sessions`: Session-Verwaltung direkt auf der SQLite-DB
  (`infra/mcp/opencode-sessions-mcp.js`, zero deps) — list/preview/delete/search,
  kaskadierende Löschung + Orphan-Event-Cleanup, schützt aktive/aktuelle/geteilte
  Sessions, `confirm:true` Pflicht. **Dual-Schema (v1 + v2):** erkennt
  `session_v2` automatisch, liest v2 aus `session_v2`/`session_message` und
  entfernt in migrierten DBs auch die v1-Altzeilen. Details: `infra/mcp/README.md`.
- `plugins/nul-guard/index.ts`: entfernt NUL-Bytes (`U+0000`) aus Tool-Ergebnissen
  (vor dem Speichern), Prompt-Eingaben und allen ausgehenden Session-Anfragen
  (`context`/`compaction`/`generate`/`title`). Hintergrund: TokenRouter lehnt
  Prompts mit NUL mit HTTP 400 ab (`Prompt text cannot contain a NUL (U+0000)
  character`); ein einziger Binär-Tool-Output (z. B. `grep` auf `opencode-bin`
  oder ein ZIP-Download) vergiftete sonst die Session-Historie dauerhaft.
  Ersetzt NUL durch sichtbares `\x00`, Historie bleibt unverändert.
- **TUI-Config (v2):** `config/opencode-cli.json`, von `setup.sh` nach
  `~/.config/opencode/cli.json` installiert. Maus-Capture **aus** (`mouse: false`
  ist Absicht: sobald eine App Mouse-Reporting einschaltet, behandelt das Terminal
  Mausereignisse als App-Eingaben — Text markieren und kopieren geht dann nicht
  mehr. **Nicht auf `true` ändern.**) Bildvorschau an, Halbseiten-Scrollen aktiv.
  `infra/tests/test_opencode_cli_config.py` prüft die v2-Struktur und die
  Keybinds (Maus aus, Bildvorschau an).
- **Das Mausrad lässt sich in VS Code nicht umleiten.** Ohne Mouse-Reporting
  übersetzt **xterm.js das Rad in `up`/`down`** (live gemessen: die Testsession
  bekam `ESC[A`/`ESC[B`). Eine
  Keybinding auf `mousewheel up/down` ist **kein gültiges Keybinding** — laut
  VS-Code-Referenz besteht die `key`-Liste aus Buchstaben, Ziffern, Pfeilen,
  `pageup`/`pagedown`, `home`/`end`, `tab`/`enter`/`escape`/`space`/`backspace`/
  `delete` und Nummernblock; `mousewheel` steht nicht darin, wird also nicht
  dispatcht. **Diese Keybinding wurde probeweise eingefügt, hat nie gefeuert und
  wurde wieder entfernt** — der Versuch steht im Changelog, die Lehre unten.

## Antigravity Quota-Architektur & Token-Multiplikator (Befunde)

### 1. Dual-Bucket Quota-Architektur bei Google Antigravity
Google teilt Modelle in zwei getrennte Pools ein:
- **`Gemini Models`** (`gemini-3.8-flash`, `gemini-pro`, `gemini-flash-lite` etc.)
- **`Claude and GPT models`** (`claude-opus-4-6`, `claude-sonnet-4-6`, `gpt-oss-120b` etc.)

Jeder Pool besitzt zwei voneinander unabhängige Kontingente:
1. **5-Stunden-Sprint (`window: "5h"`):** Glättet globale Lastspitzen; setzt sich alle 5 Stunden wieder auf 100% zurück.
2. **Wochen-Limit (`window: "weekly"`):** Das harte vertragliche Tier-Kontingent; setzt sich erst nach 7 Tagen zurück (Rolling-Window).

**Kanonischer Endpunkt:**
`POST https://daily-cloudcode-pa.googleapis.com/v1internal:retrieveUserQuotaSummary`
Liefert die vollständige 2×2-Matrix (beide Fenster mit Restquoten `remainingFraction` und sekundengenauem `resetTime`).
*Hinweis:* Der bisherige Endpunkt `fetchAvailableModels` liefert pro Modell nur ein einzelnes `quotaInfo` (das jeweils restriktivste), was dazu führte, dass das Claude-Wochenlimit irrtümlich als 5h-Sprint interpretiert wurde.

### 2. Der Claude/Opus Token-Multiplikator in Tool-Loops (Befund)
In langen Konversationen kann ein einzelner, scheinbar harmloser Prompt in kürzester Zeit hunderttausende Tokens verbrennen:
- **Live-Messung 1:** Ein Folge-Prompt (*„ist das dokumentiert?“*) in einer Session mit ~32k Historie führte zu 7 Tool-Calls à ~50k Kontext = **333.905 Input-Tokens in 57 Sekunden**.
- **Live-Messung 2:** Ein Folge-Prompt in einer Session mit ~52k Historie führte zu 10 Tool-Calls à ~52k Kontext = **523.966 Input-Tokens in 48 Sekunden** (-18% im 5h-Sprint, -6% im Wochenlimit).
- **Ursache:** Agenten-Frameworks wie opencode senden bei **jedem einzelnen Tool-Call in einer Kette die vollständige bisherige Konversationshistorie** erneut an das Modell.
- **Thinking-Budget-Overhead:** `antigravity-proxy` erzwang bei `claude-opus-4-6-thinking` standardmäßig ein `thinkingBudget: 8192`. Dadurch fielen bei jedem Zwischenschritt bis zu 8k Output-Tokens an.

### 3. Implementierte Gegenmaßnahmen für Claude/Opus
1. **OpenCode-Kontextvertrag (historisch):** Der frühere Antigravity-Provider
   in `.opencode/opencode.json` setzte `claude-opus-4-6` auf 100.000 Context-
   und 16.384 Output-Tokens; mit der Provider-Entfernung am 2026-12-10 ist
   diese Konfiguration entfallen. Aktiv ist inzwischen der TokenRouter-Free-
   sowie der native opencode-Provider (Default `opencode/deepseek-v4.1-flash-free#max`).
2. **Thinking-Budget kalibriert (Proxy-Ebene, Code bleibt im Repo):**
   In `llm-proxies/antigravity-proxy` staffelt `ensureAntigravityThinkingDefaults`
   die Claude-Budgets weiterhin so:
   - `none` / `off`: `budget = 0` (Thinking komplett aus, `ThinkingConfig: nil`)
   - `low` / `minimal`: `budget = 1024` Tokens
   - `medium` (Default): `budget = 2048` Tokens (ausgewogener Sweet-Spot)
   - `high`: `budget = 4096` Tokens (hartes Limit, der 8.192-Overkill ist deaktiviert)
   Die früher in `.opencode/opencode.json` wählbaren Varianten
   (`none`/`low`/`medium`/`high`) sind mit dem Provider entfallen.
3. **Session-Hygiene:**
   In langen Sessions (>40k Tokens) keine kurzen Nachfragen stellen, sondern `/new` oder `/compact` nutzen.

## Infrastruktur-Soll (Details Betrieb)

- **Kanonisch ist:** gepinnte Version im Repo + reproduzierbares Skript.
  PID-/Port-Ausgaben sind ephemeral — vor Wiederverwendung einmal prüfen
  (`pgrep`, `ss`, `curl`), nie als Blocker oder Dauerzustand dokumentieren.
- **Port-Forwarding (1 Port):** `6082` (noVNC Browser). `.devcontainer/devcontainer.json` deklariert `forwardPorts` + `portsAttributes`; `.vscode/settings.json` setzt `remote.autoForwardPorts: true`, `remote.autoForwardPortsSource: "process"`, `remote.restoreForwardedPorts: false` und `remote.portsAttributes`. Der Port bleibt permanent geforwardet; neue temporäre Dev-Server (z.B. Web-Apps auf 3000/5173) werden während ihrer aktiven Laufzeit automatisch erkannt und nach Prozessende sofort wieder sauber aus dem Ports-Panel entfernt. Interne Sockets (2000, 5900, 5920) werden ignoriert. Der Proxy-Port `9878` (antigravity-proxy) ist bewusst nicht mehr geforwardet und wird nicht mehr automatisch gestartet; `4096` (früherer v1-opencode-Server) ist entfernt.
- **Was beim Codespace-Start tatsächlich lauscht:** Nichts von den festen Diensten. Es laufen keine Watchdog-Daemons mehr; `setup.sh` installiert nur und `start-on-boot.sh` entsperrt bei Bedarf Secrets. opencode v2 startet seinen Managed Service bei Bedarf selbst (dynamischer Loopback-Port, kein fester 4096-Listener). **Nicht** automatisch gestartet werden `antigravity-proxy` (`9878`) und der Browser-/VNC-Stack (`6082`/`5920`; nur manuell via `./infra/scripts/browser-start.sh`).
- **Bindung des LLM-Proxys:** antigravity-proxy bindet bei manuellem Start
  **ausschließlich auf Loopback** (`127.0.0.1:9878`). Port-Forwarding
  funktioniert über Loopback genauso, aber der Proxy ist so nicht aus dem
  Netz erreichbar. Upstream band der antigravity hardcoded auf `":" + port`
  (alle Interfaces); `cmd/antigravity-oauth-proxy/main.go` liest deshalb jetzt
  `HOST` (Default `127.0.0.1`, `*` bewusst wieder auf 0.0.0.0), und
  `scripts/start.sh` setzt `HOST` explizit. `start.sh` prüft die tatsächliche
  Bindung nach dem Health-Check per `ss` und warnt bei Abweichung — ein
  erfolgreicher Health-Check beweist nichts über die Erreichbarkeit.
- **Browser-Runtime:** **Firefox** (Mozilla-Tarball, Version gepinnt in
  `infra/scripts/firefox-install.sh`, Install nach `.runtime/firefox`, gitignored)
  → `./infra/scripts/browser-start.sh [URL]` (Xvfb, x11vnc, noVNC; idempotent).
  Dienste: Display `:120`, VNC `localhost:5920`, noVNC Port `6082`.
  Profil `.runtime/firefox-profile/` enthält evtl. Logins — nie committen.
- **Systempakete** via setup.sh (idempotent): nodejs, npm, xvfb, x11vnc, novnc,
  websockify, sqlite3, shellcheck, build-essential, python3-* etc.
- **Commit-Signierung: bewusst AUS** (Nutzerentscheidung 2026-10-21).
  `setup.sh` und `auth.sh` setzen repo-lokal `commit.gpgsign=false`, `save.sh`
  committet mit `git -c commit.gpgsign=false` (gilt auch bei geerbter Config).
  Grund: der Codespaces-Signierer `/.codespaces/bin/gh-gpgsign` (aus
  `/etc/gitconfig`) benutzt den Codespaces-`GITHUB_TOKEN`, ein
  App-/Integrationstoken, und lehnt jede Signatur ab — **`403 Author is
  invalid`** (nicht Identität oder Token-Scope; `gh api user/emails` liefert
  „Resource not accessible by integration"). Die frühere SSH-Lösung
  (2026-09-27 bis 2026-10-21: `gpg.format=ssh`, `user.signingkey`,
  `config/git-allowed-signers`) ist mit `config/git-allowed-signers` entfernt;
  sie brachte auf GitHub nur „signed, unverified", weil der Key pro Codespace
  neu ist. Kein Ersatz, keine Prüfung im Verify — nichts hängt an Signaturen.

- **opencode ist gepinnt, mit EINER Quelle der Wahrheit:** dem
  `@opencode/cli`-Dep in `.opencode/package.json` (der Versions-Helfer
  unterstützt für alte v1-Stände weiterhin `@opencode-ai/plugin`). Das ist
  genau die Version, die opencode selbst nutzt — deshalb ist der Pin auch der
  richtige: laufen beide auseinander, schreibt opencode den Dep beim ersten
  TUI-Start um und der Codespace hinterlässt dauerhaft uncommittete Änderungen.
  `.devcontainer/setup.sh` liest die Version von dort und installiert genau sie
  (ab v2 über `https://opencode.ai/v2/install`, für v1-Stände `https://opencode.ai/install`,
  jeweils `--version`); weicht die vorhandene Installation ab, aktualisiert
  setup.sh (Vergleich über `opencode-bin`, weil der
  Multi-Client-Wrapper `opencode` ersetzt). **Pin wechseln:**
  **Aktueller Pin: `2.6.7`** (Stand 2026-12-24; Quelle `.opencode/package.json`,
  Dep `@opencode/cli` + `package-lock.json`) — die einzige Versionszahl im
  Repo. `./infra/scripts/opencode-version.sh bump` (Alias `ocver`) — updated Pin **und**
  Lock in einem Schritt, ein Commit. `ocver check` zeigt Repo-Pin / Lock /
  installiert / Latest und ein Urteil; `ocver latest` nur die neueste Release.
  **`ocver install` stellt den Wrapper wieder her:** der Upstream-Installer
  schreibt immer nach `~/.opencode/bin/opencode` — also auf den Wrapper-Pfad.
  Das Skript erkennt am fehlenden Wrapper-Marker, dass dort das frisch geladene
  Binary liegt, verschiebt es nach `opencode-bin` und kopiert den Wrapper aus dem
  Repo zurück. Ohne das verpufft ein Update aus einem bestehenden Codespace.
  **Der TUI-Befehl `/update` schlägt hier bewusst fehl** (`Could not detect the
  installation method`), weil die Installation als `opencode-bin` für den Updater
  nicht erkennbar ist — und `--method curl` würde den Wrapper-Pfad überschreiben.
  **Komplett-Update in einem Aufruf:** `ocver update` (bzw.
  `./infra/scripts/opencode-version.sh update [VERSION]`) bumpt Pin+Lock (ohne
  VERSION auf die neueste Release), committet+pusht per `save.sh`, installiert und
  verifiziert am Ende; wiederholbar/idempotent. Es bricht bei unsauberem
  Arbeitsbaum ab (`save.sh` committet per `git add -A`), pusht VOR der
  Installation (Session-Abbruch hinterlässt keinen ungepushten Pin) und rollt bei
  Lock-Fehler zurück. Einzelschritte bleiben `ocver bump` + `ocver install` (z. B.
  wenn der Baum absichtlich nicht sauber ist).
  Bewusst **kein** Auto-Tracking: ein automatisch nachgeführter Pin würde bei jedem
  Release das Repo verändern und ungefragte Commits erzeugen. Ein Codespace, ein
  Build — der laufende Server nutzt bis zum Neustart seine alte Version.

### opencode v2 — Vollzogener Cutover (2026-10-21)

- **v2 ist der aktive Default; der Repo-Pin steht aktuell auf `2.6.7`**
  (`@opencode/cli`).
- **DB-Schema v2:** `session_v2`/`session_message` statt `session`/`message`/`part`.
  Migrierte DBs behalten die v1-Tabellen; neue Sessions schreiben nur v2.
  Eine Sicherung der v1-DB vor dem Cutover liegt unter
  `~/.local/share/opencode/opencode.db.pre-v2-backup`.
- **MCP ist portiert:** `infra/mcp/opencode-sessions-mcp.js` (v2.0.0) erkennt
  beide Schemata, zählt v2-Parts aus `session_message.data.content` und löscht
  in migrierten DBs beide Welten.
- **TUI-Config:** `config/opencode-cli.json` + Setup-Installation nach
  `~/.config/opencode/cli.json`. Maus-Capture bleibt aus (`mouse: false`),
  Bildvorschau und Halbseiten-Scrollen aktiv.
- **Wrapper:** reicht alle Aufrufe direkt durch (Managed Service, kein `attach`
  mehr nötig; der frühere v1-Server auf `4096` ist samt Cutover/Rollback-Tool
  entfernt).
- **Git-Identität folgt dem Account** (siehe Secrets-/Auth-Abschnitt): `auth.sh
  setup` leitet Name + `<id>+<login>@users.noreply.github.com` aus dem Token ab und
  setzt sie **repo-lokal**; `auth.sh identity` zeigt sie. Beim Account-Wechsel
  damit nichts zu tun. `store_token` überschreibt einen funktionierenden Token
  **nicht** mit einem, der sich nicht auflösen lässt (Tippfehler ⇒ Push tot bis
  zum nächsten Codespace). Override: `GIT_USER_NAME=… GIT_USER_EMAIL=… auth.sh setup`
  — nur mit Bedacht, MAIN ist öffentlich und eine echte Adresse landet mit im Commit.
- **Linter automatisch im Commit (seit 2026-10-01):** `.githooks/pre-commit`
  (versioniert im Repo) fährt die Checks der **betroffenen** Sprache/Dateien:
  infra-Python `ruff`+`mypy`, antigravity-proxy `go vet`+`gofmt -l`, MAIN-eigenes
  JS (`infra/**.js`) `node --check`, Shell-Skripte `shellcheck` gegen Baseline,
  Port-Label-Drift (`port-drift-check.py`), Gate-Kommentare
  (`gate-claims-check.py`) und bei geändertem Makefile/Hook die Kopplungsprüfung —
  jeweils **nur** wenn die passenden Dateien gestagt sind, damit Commits an fremde
  Teile nicht ausgebremst werden. `setup.sh` setzt `core.hooksPath=.githooks`
  (vom Repo-Root, relativ). Der Hook fasst den Index **nicht** an (kein `git add`,
  kein `--fix`/`--write`); Notausstieg `git commit --no-verify`.
  `verify-codespace.sh` prüft die Verdrahtung.
- **Go-Toolchain:** Go 1.25.7 (gepinnt, entspricht `mise.toml` im antigravity-proxy)
  nach `/usr/local/go` via setup.sh — das Proxy-Binary liegt nicht im Git und wird
  pro Codespace neu gebaut (`scripts/start.sh` baut automatisch nach, Fallback
  `/usr/local/go/bin/go`). PATH via `aliases.sh`. **Lint seit 2026-10-01:**
  `verify-codespace.sh` prüft `go vet ./...` + `gofmt -l` (read-only) für
  `antigravity-proxy`. `mise` ist **nicht** installiert — die
  `mise.toml`-Tasks (`test`/`format`) sind der Upstream-Weg; in MAIN laufen
  `go vet ./...`, `gofmt -l .` und `go test ./...` direkt über `make lint-go`/
  `make test-go` (AGENTS.md §6).
- **Getrackte Ausnahme — am 2026-10-01 beendet:** `antigravity-proxy/auth`
  (ELF, ~9,8 MB) war ein 2026-09-28 bewusst geduldetes, versehentlich
  committetes Binary — kein Skript referenzierte es, das eigentliche Proxy-Binary
  `antigravity-oauth-proxy` liegt korrekt außerhalb des Git (`.gitignore`) und
  wird pro Codespace gebaut. Auf Nutzerwunsch entfernt (Blindlast raus, kein
  Nutzen). Zusammen mit den vier toten `setup_oauth*.sh`-Varianten, siehe
  Changelog 2026-10-01.

### Agenten-Anweisungen: die Save-Regel muss jeder Client kennen

**Nutzervorgabe (2026-09-27):** Der Nutzer arbeitet nie selbst unter `MAIN`; er
sagt einem Agenten „commite/pushe“ und erwartet, dass **jeder** Agent das ohne
Nachfrage tut. Damit das nicht vom jeweiligen Client abhängt, liegt die Regel in
den Client-Dateien, die der Client liest:

| Datei | Client |
|---|---|
| `AGENTS.md` | **Referenz und einzige Quelle** — opencode, Codex, jeder Agent, der `AGENTS.md` liest |
| `~/.gemini/settings.json` | Gemini CLI — kein Repo-File, sondern `context.fileName=["AGENTS.md"]` (siehe unten) |

**Nutzervorgabe (2026-09-27, später als die Client-Dateien):** Im Repo liegt
**nur `AGENTS.md`** — und damit ist der Punkt erreicht, an dem es nichts mehr
zu pflegen gibt. `CLAUDE.md` und `.cursorrules` waren zuerst raus, dann
`GEMINI.md`, zuletzt `.github/copilot-instructions.md` (Copilot wird nicht
benutzt). Grund ist nicht Geschmack, sondern die Fehlerquelle selbst: jede Kopie
ist ein zweiter Regeltext, der auseinanderdriftet (in der Historie standen
`AGENTS.md`/`CLAUDE.md`/`GEMINI.md` als 104-Zeilen-Duplikate mit einem Port, den
drei andere Dateien anders nannten). Ein Cursor, eine komplett neue Regel oder
ein geändertes `save.sh` erreicht eine Kopie nur, wenn sie jemand mitdenkt.
**Und der Preis dieser Regel ist ehrlich benannt:** ein Client, der
`AGENTS.md` nicht von selbst liest und keine User-Config dafür kennt, ist in
dieser Landschaft nicht abgedeckt — für Gemini und Claude ist das geprüft und
gelöst, für Copilot ist es irrelevant, weil der Client nicht verwendet wird.

**Gemini CLI liest `AGENTS.md` — über die User-Config, nicht über eine Kopie.**
Gemini CLI nimmt per Default **nur** `GEMINI.md` als Kontextdatei. Der PR, der
`AGENTS.md` als Default aufnehmen wollte (google-gemini/gemini-cli#24913), wurde
am 2026-05-12 **ohne Merge** geschlossen; Issue #28227 bestätigt den aktuellen
Stand (`DEFAULT_CONTEXT_FILENAME = 'GEMINI.md'` in
`packages/core/src/tools/memoryTool.ts`). Wer `GEMINI.md` einfach löscht,
bekommt also **leeren Kontext** — keine Warnung, keine Fehlermeldung, nur ein
Agent ohne Repo-Regeln und ohne Save-Pflicht. Der dokumentierte Ausweg ist
`context.fileName` in `~/.gemini/settings.json` (geminicli.com/docs/cli/gemini-md/).
`infra/scripts/gemini-context.sh` (neu, idempotent, `apply|status|unapply`)
setzt genau das, `setup.sh` ruft es bei jedem Codespace-Start auf. Damit ist die
Client-Zuordnung **Konfiguration in `$HOME`** statt Datei im Repo — dort gehört
sie hin, weil sie sich nicht mit dem Code ändert.

Das Skript merged über Python in die bestehende Datei (andere Schlüssel bleiben),
legt vorher ein `.bak` an und überschreibt **nichts**, wenn die Datei kaputt ist.
Getestet: frische Datei, Doppelaufruf, Merge mit bestehendem `"theme"`,
`unapply`, kaputte Datei (Exit 1, Datei unverändert).

**Copilot ist raus, weil der Client nicht benutzt wird (Nutzerentscheidung
2026-09-27).** `.github/copilot-instructions.md` war zwar nur ein 25-Zeilen-Zeiger
auf `AGENTS.md` und damit kein Duplikat — aber eine Zeigerdatei für einen Client,
den es in dieser Landschaft nicht gibt, ist nur noch ein Pflegeposten ohne
Nutzen. Der Unterschied zu Gemini ist der entscheidende: bei Gemini war der
Default-Dateiname falsch, den man nicht wegkriegt, ohne es zu ersetzen; Copilot
liest die Datei nativ, also **behebt das Löschen hier nichts und bricht nichts**,
es räumt nur auf. `.github/copilot-instructions.md` ist damit entfernt;
`.github/` enthält heute nur noch den CI-Workflow (`workflows/checks.yml`,
seit 2026-10-01).

**Claude braucht nichts — weder eine Datei im Repo noch eine Config in `$HOME`.**
Die Claude-Modelle liefen früher über den antigravity-Proxy **innerhalb von
opencode** (`antigravity/claude-opus-4-6`, `claude-sonnet-4-6`); dieser Provider
ist seit 2026-12-10 aus opencode entfernt. Für die Kontextfrage gilt weiterhin:
Kontext stellt der **Client** zusammen, nicht das Modell, ein Modellname ändert
daran nichts. Ein *eigener* Claude-Code-Client wäre mit dem antigravity-Proxy
ohnehin nicht möglich: er spricht nur Gemini-nativ (`/v1beta`) und
OpenAI-kompatibel (`/v1/chat/completions`, `server.go:132-135`) und hat **kein**
Anthropic-Messages-Endpoint — `/v1/messages` existiert nicht, und es gibt keinen
Catch-all. Genau den braucht Claude Code.

**Falls Claude Code später doch als eigener Client dazukommt, ist es trotzdem
konfigurationsfrei:** seit **v2.1.277** liest er `AGENTS.md` nativ, und der
Default (`claude-md-or-agents-md`) nimmt `AGENTS.md`, sobald keine `CLAUDE.md`
oder `CLAUDE.local.md` im Arbeitsverzeichnis oder darüber liegt — in diesem Repo
ist genau das der Fall. Umstellen lässt sich das nur in `~/.claude/settings.json`
unter `pluginConfigs."agents-md@builtin".options.instructionFiles` (in Projekt-
und Local-Settings wird der Wert ignoriert). Ausnahmen, in denen Claude nur
`CLAUDE.md` liest: Versionen vor v2.1.277, die erste Session nach einem Upgrade
von ≤ v2.1.276, ein deaktiviertes `agents-md`-Plugin sowie einzelne Sessions
vor v2.1.281 (Bedrock oder Telemetrie aus). **Dafür wird hier bewusst keine
`CLAUDE.md` angelegt** — sie wäre genau die Kopie, die es nicht mehr geben soll,
und sie wird nur für Altstände gebraucht, nicht für den Normalbetrieb.

Komplett entfernt, weil die zweite Kopie die Fehlerquelle war — gestrichen ist
dabei die **Drift-Gefahr**, nicht die Information. Die drei Zusätze, die
diese Sitzung in `AGENTS.md` selbst erzwungen hat, stehen dort nach wie vor:
**nur eigene Pfade committen** (`git commit -- <pfad>`, weil `save.sh` vorher
`git add -A` macht und das Repo shared ist), **kein Autosave-Daemon** (womit der
Save-Aufruf der einzige Auslöser für Commit *und* Backup ist) und **Testläufe
nicht committten**.

**Gegen das Auseinanderlaufen gibt es einen Check:** `verify-codespace.sh`
prüft, dass `AGENTS.md` existiert und die Save-Regel enthält, dass **keine**
Client-Kopien zurückgekommen sind (`GEMINI.md`/`CLAUDE.md`/`.cursorrules`/
`AGENT.md`/`.github/copilot-instructions.md`) und dass Gemini CLIs
`context.fileName` wirklich auf `AGENTS.md` zeigt. Ein Client, der `AGENTS.md`
nicht von selbst liest, braucht **keine** Kopie, sondern eine User-Config
(wie Gemini) — eine Kopie im Repo ist ab jetzt der Fehlerfall, kein Muster.

### Drive-Backup: Fehler werden nicht mehr verschluckt

`save.sh` rief das Backup mit `|| true` auf — ein fehlgeschlagenes Backup sah
unverändert wie ein erfolgreicher Save aus. Da Drive die **einzige** Kopie
außerhalb von GitHub ist, war das der teuerste stille Fehler der Repo-Sicherung.
Seit 2026-09-27 meldet `save.sh` den Fehler nach dem erfolgreichen Push:

```
WARNUNG: Push ok, aber das Google-Drive-Backup ist FEHLGESCHLAGEN.
         Drive ist damit die veraltete Generation — nicht vergessen:
         ./infra/scripts/gdrive-backup.sh backup --force
```

**Der Push-Erfolg wird weiterhin nie gefährdet** (der Backup-Hook läuft nach
dem Push und beendet `save.sh` nicht mit Fehler). Verifiziert mit absichtlich
kaputtem Backup-Skript — die Warnung erscheint, der Save meldet Erfolg.

**Kein periodischer Backup-Timer, bewusst** (Nutzerentscheidung): es wird nur
gesichert, wenn ein Agent etwas committen will. Der Preis ist dokumentiert: fällt
der Codespace zwischen zwei Arbeitsgängen weg, ist der Drive-Stand so alt wie der
letzte `save.sh`.

### Maus, Copy/Paste & Scrollen in opencode

- Opencode nutzt die native Keybinding-Config in `config/opencode-cli.json`
  (von `setup.sh` nach `~/.config/opencode/cli.json` installiert). `mouse: false`
  ist Absicht: sobald eine App Mouse-Reporting einschaltet, behandelt das Terminal
  Mausereignisse als App-Eingaben — Text markieren und kopieren geht dann nicht
  mehr.
- Pfeiltasten scrollen die Unterhaltung in Halbseiten-Schritten
  (`session.half.page.up/down`: `up`/`down`), `input.move.up`/`input.move.down:
  none` verhindert, dass sie die Eingabe verschieben; die Prompt-Historie liegt
  auf `ctrl+up`/`ctrl+down`.
- **Das Mausrad lässt sich in VS Code nicht umleiten.** Ohne Mouse-Reporting
  übersetzt xterm.js das Rad in `up`/`down` (live gemessen: die Testsession bekam
  `ESC[A`/`ESC[B`). Eine Keybinding auf `mousewheel up/down` ist **kein gültiges
  Keybinding** — laut VS-Code-Referenz besteht die `key`-Liste aus Buchstaben,
  Ziffern, Pfeilen, `pageup`/`pagedown`, `home`/`end`, `tab`/`enter`/`escape`/
  `space`/`backspace`/`delete` und Nummernblock; `mousewheel` steht nicht darin,
  wird also nicht dispatcht. Die probeweise eingefügte `.vscode/keybindings.json`
  wurde wieder entfernt; der Versuch steht im Changelog.

## Google-Drive-Backup (Repo-Sicherung unabhängig von GitHub)

Szenario: GitHub-Account wird gebannt / Repo geschlossen → komplettes Repo
(inkl. History, aller Branches) liegt dann als git-bundle auf Google Drive
(5 TB, Google AI Pro). **GitHub Actions bewusst nicht fürs Backup genutzt** —
der Workflow (`checks.yml`) prüft nur den Code und läuft bei einem Bann nicht
mehr; genau dann wird das Backup gebraucht.

- **`infra/scripts/gdrive-backup.sh`** (`gdrive backup [--force]|status|restore [dir]`,
  Alias `gdrive`): baut `git bundle --all` (~112 MB). **Fail-safe-Reihenfolge**
  (2026-09-26 umgebaut): (1) Bundle bauen und als `MAIN.new.bundle` hochladen,
  (2) **erst jetzt** rotieren: `MAIN.bundle` → `MAIN.backup.bundle`, `MAIN.new.bundle`
  → `MAIN.bundle`, (3) `current` nach der Rotation erneut prüfen. Die alten
  Generationen werden also erst angefasst, wenn eine geprüfte neue Kopie existiert —
  bricht der Upload ab, bleibt alles unangetastet. Jeder Schritt wird über den
  **Zustand** geprüft (existiert die Datei, stimmt Größe und MD5), nicht über
  rclones Exitcode: `rclone moveto` hat am 2026-09-26 erfolgreich gearbeitet und
  trotzdem nonzero geliefert. **Fail-closed:** ein fehlender oder unlesbarer
  `current` ist ein Fehler, kein „OK (verifiziert)". `status` benennt beide
  Generationen und warnt explizit, wenn eine fehlt; `--force` erzwingt ein Backup
  (z. B. zur Reparatur nach unterbrochener Rotation). Restore: `gdrive restore`
  klont aus der Backup-Generation (Fallback current). Skip nur wenn kein neuer
  Commit seit letztem Backup **und beide Generationen existieren** (State-File
  `.runtime/gdrive-backup.last`).
- **Keine Drosselung — bewusst.** Ein Zeitintervall zwischen den Backups wurde
  implementiert und wieder verworfen. Das Bundle ist ~111 MB; der Upload dauerte
  gemessen zwischen **5,3 s und 40 s** (≈21 MB/s bis ≈5,5 MB/s, je nach
  Codespace-Netz) — also Schwankung, keine Google-Drosselung, und in der
  schnellsten Variante vernachlässigbar. Zwei parallele Uploads zusammen
  kamen nur auf ~5,5 MB/s gesamt, es ist also eine Gesamt-Bandbreite-Begrenzung
  der Codespace-Egress, die sich mit Parallelität nicht umgehen lässt. Weder
  Speicher noch Bandbreite sind der Engpass: Drive meldet 5 TiB, davon
  4,988 TiB frei, belegt sind zwei Bundle-Generationen (~222 MB).
  Der maßgebliche Grund für den Verzicht ist ohnehin nicht die Zeit: Der
  Schutzzweck ist Account-Bann ODER Repo-Löschung, und dann zählt nicht
  Traffic, sondern Aktualität. Ein Backup, das 6 h alt ist, verliert im
  Worst Case (GitHub-Account gebannt UND Codespace im selben Fenster verloren)
  bis zu 6 h Commits unwiederbringlich, weil der Codespace selbst ephemer ist.
  Das ist echter Datenverlust, kein Tuning. Also: **voller Upload bei jedem
  Save mit neuem Commit.**
  **Eigener Google-`client_id` (2026-10-01): erledigt.** rclone nutzte den
  *geteilten* Client, den Google 2026 abschaltet (und warnte bei jedem Upload).
  Jetzt liegt ein eigener OAuth-Client (Typ **Desktop-App**, Projekt
  `423042998961`) in `~/.config/rclone/rclone.conf` (`client_id` +
  `client_secret`), der Token ist darauf neu ausgestellt, und die Warnung ist
  weg. Der Consent-Screen steht auf **„In production"** (unverifiziert, nur
  Selbstnutzung; Startseite/Datenschutz = öffentliches Repo bzw. `PRIVACY.md`).
  Grund: bei **„Testing"** lässt Google die **Refresh-Tokens nach 7 Tagen**
  ablaufen, in Production nicht — deshalb wurde nach dem Veröffentlichen einmal
  neu autorisiert. Beim Einrichten (noch im Testing-Modus) war zusätzlich ein
  **Testnutzer**-Eintrag nötig, sonst `403 access_denied` (live erlebt).
- **Trigger:** `save.sh` ruft nach jedem erfolgreichen Push den Backup-Hook
  auf — ein anderer Auslöser existiert nicht (kein Daemon, kein Timer). Fehlt
  die rclone-Auth, meldet `save.sh` das nach dem Push (der Push-Erfolg wird
  nie gefährdet).
- **rclone** v1.75.1 (gepinnt): `infra/scripts/rclone-install.sh`, automatisch
  via `setup.sh` nach `/usr/local/bin` (ephemeral, wird je Codespace neu
  installiert).
- **Auth:** OAuth-Refresh-Token in `~/.config/rclone/rclone.conf`, im
  Secrets-Bundle (`rclone.conf`) mitgeschleift. **Bewusst NICHT
  `~/.config/landscape/`** — dort werden `refresh_token`s von einem
  Sanitizer aus Dateien entfernt (2026-09-11 2x beobachtet: 333→212 Bytes
  nach cp); `~/.config/rclone/` bleibt unangetastet. Gotcha bei der
  Einrichtung: rclone verwirft den refresh_token beim Config-Save wenn
  `access_token` leer ist — Token-Paste immer mit vollem access_token
  (`rclone authorize "drive"` im noVNC-Firefox, siehe unten).
- **Erst-Einrichtung (neu/erneuert):** `rclone authorize "drive"` im
  Hintergrund starten (lauscht 127.0.0.1:53682), Firefox via
  `browser-start.sh "<auth-url>"` auf die state-URL schicken, im noVNC
  (Port 6082) Google-Login + Zugriff erlauben, dann das Token-JSON aus dem
  Log als `token = {...}` in `~/.config/rclone/rclone.conf` (Remote `gdrive`,
  type drive, scope drive) und `secrets.sh lock`.
- Remote-Layout: `gdrive:MAIN-backup/` mit `MAIN.bundle` (aktuell) +
  `MAIN.backup.bundle` (vorherige Generation).

## Account-Wechsel (60h-Limit)

Ein Codespace gehört zu Account+Repo+Branch, nicht übertragbar. Mitkommt 1:1
alles gepushte. Im alten Codespace: `./infra/scripts/save.sh` (+ ggf.
`./infra/scripts/secrets.sh lock`).

**Grundsatz: immer direkt auf `ChatMCPConnector/MAIN` arbeiten, keine Forks.**
Der geprüfte Weg ist genau der:

1. **Codespace auf dem Original-Repo bauen** — über die **Web-UI**
   (`github.com/codespaces`). Per API geht es nicht: der ambient
   Codespace-Token bekommt 403 (`you cannot create codespaces with that
   repository`), der Bundle-PAT 404 (keine `codespace`-Scope). Die UI
   akzeptiert es als Kollaborator mit Push — live am 2026-09-26 so geschehen.
   Optional: dem Fine-grained-PAT **Codespaces: Read and write** geben, dann
   funktioniert auch `gh codespace`; der Token-Wert bleibt dabei gleich, Bundle
   und Secret bleiben gültig.
2. **Passphrase als Secret setzen** (einmal pro Account, als Gewohnheit):
   `./infra/scripts/codespace-secret.sh set-passphrase` — nimmt den Wert sicher
   aus `config/passphrase` statt aus dem Kopf. Der PAT ist keine Passphrase,
   und diese Verwechslung ist am 2026-09-26 zweimal passiert (einmal als
   Secret, einmal als `LANDSCAPE_PASSPHRASE`).

**Beide Codespaces-Secrets sind auf `ChatMCPConnector/MAIN` gescoped**, deshalb
kommen `LANDSCAPE_PAT` und `LANDSCAPE_PASSPHRASE` in jedem Codespace dieses
Repos automatisch an — der Passphrase-Wert wird also nicht mehr aus dem Repo
geraten, sondern injiziert. Das ist der Grund, warum ohne Fork gearbeitet wird:
beim Fork (anderes Repo) wären beide Variablen leer, und es müsste zusätzlich
das Fork-Repo in den Secret-Scope nachgetragen werden. Kontrolle in einem neuen
Codespace: `./infra/scripts/verify-codespace.sh` zeigt `LANDSCAPE_PAT gesetzt
(93 B)` und `LANDSCAPE_PASSPHRASE gesetzt (40 B)`.

Die Git-Identität des neuen Accounts entsteht automatisch aus dem PAT
(`auth.sh setup`), der opencode-Pin ist im Repo (`ocver check`).

**Nachweis, dass die Kette steht:** `./infra/scripts/verify-codespace.sh`
(read-only; prüft im Codespace die ganze Kette, `--code` nur den Quellcode).
Am 2026-12-24: **32 PASS, 0 FAIL, 2 SKIP** (im `--code`-Modus 20 PASS, 0 FAIL,
14 SKIP). Zwei Boot-Fehler wurden am 2026-09-26 in einem frischen Codespace
gefunden und behoben: `opencode` war im interaktiven Terminal nicht im PATH
(setzt `setup.sh` jetzt selbst) und der Unlock konnte bei fehlender Passphrase
endlos auf eine Eingabe warten (jetzt non-interaktiv, `SECRETS_NO_PROMPT=1`).

Nicht mitkommen, aber rekonstruierbar: Browser-Profil, Ports.
Der antigravity-proxy-Code liegt im Repo.

## Codespace-Lifecycle — wann welcher Mechanismus greift

| Event | Mechanismus | Wirkung |
|---|---|---|
| Codespace-**Neuerstellung** (Rebuild) | `postCreateCommand` → `setup.sh` | Voll-Setup: Pakete, opencode, uv, Secrets-Unlock, Git-Auth, Browser, MCP-Registrierung (keine LLM-Proxies, kein opencode-Server, keine Watchdogs) |
| Codespace-**Resume** (Stopp→Start, Idle/Über Nacht) | `postStartCommand` → `start-on-boot.sh` | Secrets-Unlock bei Bedarf (`tokenrouter.key` fehlt); sonst nichts |
| Laufzeit (opencode v2) | Managed Service von opencode | Startet bei Bedarf mit der opencode-CLI/TUI selbst; dynamischer Loopback-Port, kein fester Port, kein Daemon aus diesem Repo |
| Laufzeit (manuelle Dienste) | `llm-proxies/antigravity-proxy/scripts/start.sh` / `infra/scripts/browser-start.sh` | Nur auf ausdrücklichen Aufruf; `antigravity-proxy` (`9878`) und Browser/VNC (`6082`/`5920`) sind unten dokumentiert |

**Boot-Härtung (2026-10-01):** `start-on-boot.sh` ruft `secrets.sh unlock` mit
`SECRETS_NO_PROMPT=1` und `</dev/null` auf — identisch zu `setup.sh`, sonst kann
der Resume-Boot bei vorhandenem TTY unsichtbar auf die Passphrase warten (Ausgabe
geht nach `/dev/null`, der Hang bleibt ungesehen).

**Proxy-Verhalten nach Stopp:** Prozesse sterben, `/tmp` (Logs) wird geleert —
Code in MAIN überlebt alles. Der `antigravity-proxy` wird seit 2026-12-24 bei
keinem Start mehr automatisch hochgezogen (Code bleibt im Repo; manuell via
`llm-proxies/antigravity-proxy/scripts/start.sh`).

## Changelog

Die Historie liegt in [`infra/docs/changelog.md`](infra/docs/changelog.md),
neueste zuerst. Ausgelagert am 2026-10-21 (sie machte 81 % dieser Akte aus).
Der Soll-Zustand steht weiter hier; **neue Eintraege gehoeren in die
Changelog-Datei**, nicht in diese.
