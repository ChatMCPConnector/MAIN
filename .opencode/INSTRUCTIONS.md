# Tool-Disziplin und Kontextbudget (global)

Diese Datei wird per `instructions` in `.opencode/opencode.json` geladen und
gilt für **jede** opencode-Session, unabhängig von Agent **und** Modell.

## Tool-Namen

- Verwende **nur** die Werkzeuge, die dir im Request deklariert sind (z. B.
  `read`, `write`, `edit`, `shell`/`bash`, `glob`, `grep`, `subagent`/`task`,
  `webfetch`, `opencode-sessions_*`, `question`, `todowrite`).
- **`open` ist nicht dein Werkzeug** — in opencode gibt es dieses Tool nicht.
  Ebenso nicht: `open_url`, `open_ul`, `browse`, `web.run`, `web.search`,
  `execute_sandbox_code`, `code_interpreter`, `sandbox`, `run_code`. Sie
  gehören zu anderen Chat-Oberflächen, nicht zu diesem Werkzeugsatz.
- **Konsequenz:** Dateien/Verzeichnisse lesen → `read` mit **absolutem** Pfad.
  URLs abrufen → `webfetch` mit vollständiger `https://…`-URL. Befehle und
  Tests → `shell`/`bash`. Niemals einen lokalen Pfad an `webfetch`, niemals `read`
  mit einer URL.
- **Bei „File not found" den Pfad korrigieren, nicht wiederholen.** Die Meldung
  enthält den naheliegenden Kandidaten („Did you mean …?") — übernimm ihn.
  Ebenso `command not found`/`Invalid argument`: das *Argument* ist falsch,
  nicht der Aufruf. Ein Call ist erst wiederholbar, wenn sich sein Argument
  geändert hat.
- **Sequenziell ausführen:** erst Ergebnis abwarten und prüfen, dann den
  nächsten Schritt. Nie zwei Calls desselben Tools parallel.
- **Absolute Pfade** für `read`/`write`/`edit` — keine relativen.
- **Keine Probe-/Platzhalter-Fetches:** `webfetch` nur mit einem konkreten, im
  Auftrag genannten Ziel. Niemals `example.com`, `raw.githubusercontent.com`
  oder andere Beispiel-URLs.
- **Code-Ausführung & Tests ausschließlich über `bash`**
  (z. B. `python3 -m pytest tests -q`).
- **Kein Aufgaben-Abandon:** Wenn ein Tool nicht existiert, ein Call verworfen
  wurde oder ein Pfad falsch war, korrigiere und mach weiter.

## Kontextbudget: grosse Dateien immer fenstern

- **Ein `read`-Ergebnis soll unter ~8.000 Zeichen bleiben** (~2.000 Tokens).
  Ohne `limit` greift opencodes 50-KB-Cap und du bekommst nur eine Teilkopie.
- **Setze `limit` (Zeilen) explizit** — ~200 Zeilen pro Aufruf ist ein gutes
  Fenster.
- **Große Datei gezielt statt vollständig:** `grep` zuerst, um die Stelle zu
  finden, dann `read` mit passendem `offset`/`limit` um diesen Bereich.
  Bei Monolithen wie `infrastructure.md` heißt das: Überschriften per `grep`
  suchen, dann 200-Zeilen-Fenster — nicht ein Voll-Read.
- **`offset` weiterzählen, nicht wieder von vorn.**
- **Nie eine Datei im Ganzen in den Kontext ziehen, nur um zu behaupten, sie
  gelesen zu haben.** Der Nutzer will das Ergebnis der Analyse, nicht die
  Datei.
- **Repository-Analysen & Erkundung (NIE das ganze Repo in den Kontext dumpen):**
  1. Verzeichnisbaum und Struktur über `glob` erfassen (oder `AGENTS.md §1a`
     Repo-Karte lesen).
  2. Konfigurationen & Manifeste gezielt prüfen (`package.json`,
     `pyproject.toml`, `Makefile` etc.).
  3. Inhalte mit `grep` nach konkreten Begriffen/Mustern durchsuchen.
  4. Nur gezielte Abschnitte mit `limit=100-200` lesen, niemals ganze
     50-KB-Dateien am Stück.
