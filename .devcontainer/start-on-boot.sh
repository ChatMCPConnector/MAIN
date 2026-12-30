#!/usr/bin/env bash
# start-on-boot.sh: läuft bei JEDEM Codespace-Start (postStartCommand, auch Resume).
# Es werden keine Dienste/Daemons mehr automatisch gestartet: opencode v2 startet
# seinen Managed Service bei Bedarf selbst, die LLM-Proxies und der Browser-Stack
# bleiben manuell. Hier wird nur noch bei Bedarf das Secrets-Bundle entsperrt.
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Secrets entsperren, falls nötig (z.B. nach Container-Neustart)
if [ -f "$REPO_ROOT/config/secrets.enc" ] && { [ -n "${LANDSCAPE_PASSPHRASE:-}" ] || [ -f "$REPO_ROOT/config/passphrase" ]; }; then
  if [ ! -f "$HOME/.config/landscape/tokenrouter.key" ] || [ ! -f "$HOME/.config/landscape/sandbase.key" ]; then
    # SECRETS_NO_PROMPT + </dev/null: derselbe Boot-Hang wie in setup.sh — ohne
    # die beiden Flags kann secrets.sh bei vorhandenem TTY interaktiv nach der
    # Passphrase fragen, und der Boot wartet unsichtbar (Ausgabe geht nach
    # /dev/null). Der Unlock ist best-effort: fehlen tokenrouter.key oder
    # sandbase.key, startet opencode trotzdem (nur der jeweilige Provider
    # bleibt unautorisiert).
    SECRETS_NO_PROMPT=1 bash "$REPO_ROOT/infra/scripts/secrets.sh" unlock </dev/null >/dev/null 2>&1 || true
  fi
fi

# Free-Modelle (SandBase + TokenRouter) mit den APIs abgleichen (best-effort,
# blockiert max. 45s; bei API-Fehler bleibt die Config unveraendert).
if [ -f "$REPO_ROOT/.opencode/opencode.json" ] && [ -s "$HOME/.config/landscape/sandbase.key" ] && [ -s "$HOME/.config/landscape/tokenrouter.key" ]; then
  "$REPO_ROOT/infra/scripts/timeout.sh" run 45 python3 "$REPO_ROOT/infra/scripts/free-models-sync.py" --quiet </dev/null >/dev/null 2>&1 || true
fi

# Kein autosave-daemon (siehe setup.sh, Nutzerentscheidung 2026-09-27).
