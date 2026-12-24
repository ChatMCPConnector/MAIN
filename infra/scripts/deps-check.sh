#!/usr/bin/env bash
# deps-check.sh: Dependency-Wächter für alle drei Ökosysteme (PLAN Stufe 6).
#
# Zwei Modi mit **unterschiedlicher Strenge** — das ist der Kern der Stufe:
#
#   deps-check.sh            Lockfile-Drift. HART: schlägt fehl, wenn ein
#                            Paketmanager ohne Lockfile-Update gepinnt wurde.
#                            Kostenlos, findet echte Drift, braucht kein Netz.
#
#   deps-check.sh --audit    CVE-Report. WEICH: printet Befunde, beendet sich
#                            immer mit 0. Ein CVE ohne erreichbare Codeposition
#                            darf den Agenten nicht blockieren (PLAN 6a/6c) —
#                            und ein Gate, das man umgeht, ist keins.
#
# Warum überhaupt zwei Werkzeuge statt vier (pip-audit, govulncheck, pnpm
# audit, osv-scanner): osv-scanner liest uv.lock, pnpm-lock.yaml, go.mod und
# npm-Lockfiles selbst. Ein Werkzeug, drei Ökosysteme.
#
# Updates bleiben bewusst manuelle Entscheidung (D-12: Build-Abhängigkeiten
# exakt gepinnt). Kein Update-Bot.
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT" || exit 1

ANTIGRAVITY="llm-proxies/antigravity-proxy"

audit=0
[ "${1:-}" = "--audit" ] && audit=1
fail=0

# --- Lockfile-Drift ---------------------------------------------------------
echo "== Lockfile-Drift =="

# Python (Root-Umgebung). `uv lock --check` ist in uv eingebaut und
# schlaegt genau dann fehl, wenn pyproject.toml und uv.lock auseinanderlaufen —
# die haeufigste Stillstand-Rot-Quelle nach einem `uv add`.
if [ -f uv.lock ] && [ -f pyproject.toml ]; then
  if out="$(uv lock --check 2>&1)"; then
    echo "  OK    uv lock --check (Root)"
  else
    echo "  FEHL  uv lock --check (Root)"
    printf '%s\n' "$out" | tail -3 | sed 's/^/        /'
    echo "        -> 'uv lock' im Repo-Root und das Lockfile mit committen"
    fail=1
  fi
else
  echo "  --    uebersprungen (Root: keine uv.lock/pyproject.toml)"
fi

# Go: `go mod verify` prueft die Prüfsummen der Module im Cache gegen go.sum.
# Es ist **kein** Lockfile-Check — der Go-Pin steckt in go.mod (go 1.25.7),
# der Transitiv-Versionsstand in go.sum. Beides deckt der Job `antigravity`
# in CI ab (go vet/test bei genau der Go-Version aus go.mod).
if [ -f "$ANTIGRAVITY/go.sum" ]; then
  GO="$(command -v go || echo /usr/local/go/bin/go)"
  if [ -x "$GO" ]; then
    if out="$(cd "$ANTIGRAVITY" && "$GO" mod verify 2>&1)"; then
      echo "  OK    go mod verify"
    else
      echo "  FEHL  go mod verify"
      printf '%s\n' "$out" | tail -3 | sed 's/^/        /'
      fail=1
    fi
  else
    echo "  --    uebersprungen (kein go)"
  fi
fi

# --- CVE-Report (weich) -----------------------------------------------------
if [ "$audit" -eq 1 ]; then
  echo ""
  echo "== CVE-Report (osv-scanner) =="
  if ! command -v osv-scanner >/dev/null 2>&1; then
    echo "  osv-scanner fehlt — einmalig: sudo ./infra/scripts/osv-install.sh"
    echo "  (Report-Modus: das ist kein Fehler, nur ein fehlender Befund)"
    exit "$fail"
  fi
  # Scan-Umfang: explizite Liste statt `-r .`.
  # `bun.lock` im antigravity-Verzeichnis wird NICHT gescannt: es gab dort
  # nie ein node_modules, kein bun im Repo.
  SCAN_LIST=(
    uv.lock
    llm-proxies/antigravity-proxy/go.mod
    llm-proxies/antigravity-proxy/package-lock.json
    llm-proxies/antigravity-proxy/npm/package-lock.json
    .opencode/package-lock.json
  )
  IGNORIERT=(
    "llm-proxies/antigravity-proxy/bun.lock|nie installiert (kein node_modules), kein bun im Repo — Vendor-Rest"
  )

  args=()
  for f in "${SCAN_LIST[@]}"; do
    [ -f "$f" ] && args+=(--lockfile "$f")
  done
  if [ "${#args[@]}" -eq 0 ]; then
    echo "  keine Lockfile zum Scannen gefunden"
    exit "$fail"
  fi
  osv_out="$(osv-scanner scan source "${args[@]}" 2>&1)"
  osv_rc=$?

  # Vollstaendigkeitspruefung: committete Lockfiles ohne Einordnung.
  while IFS= read -r lf; do
    listed=no
    for s in "${SCAN_LIST[@]}"; do [ "$lf" = "$s" ] && listed=yes; done
    if [ "$listed" = no ]; then
      for ig in "${IGNORIERT[@]}"; do
        [ "${lf}" = "${ig%%|*}" ] && listed=ignoriert
      done
    fi
    if [ "$listed" = no ]; then
      echo "  NEU: $lf ist weder in SCAN_LIST noch in IGNORIERT"
      echo "       -> entweder in SCAN_LIST aufnehmen (wird mitgescannt) oder in"
      echo "          IGNORIERT mit Grund begruenden. Sonst bleibt sie unbemerkt."
      fail=1
    fi
  done < <(git ls-files | grep -E '(^|/)(uv\.lock|pnpm-lock\.yaml|package-lock\.json|bun\.lock|npm-shrinkwrap\.json)$')
  printf '%s\n' "$osv_out" | grep -vE '^Starting filesystem|^End status|^Scanning dir' | sed 's/^/  /' | tail -40
  echo "  --- osv-scanner beendet mit $osv_rc (0 = keine Befunde) ---"
  if [ "$osv_rc" -ne 0 ] && [ "$fail" -eq 0 ]; then
    # Absichtlich KEIN fail: ein CVE ist ein Hinweis, kein Gate (PLAN 6a).
    echo "  -> Befunde sind ein Hinweis. Updates bleiben manuelle Entscheidung"
    echo "     (D-12). Belegte, erreichbare CVE einzeln in infrastructure.md"
    echo "     vermerken statt pauschal nachzuziehen."
  fi
fi

exit "$fail"