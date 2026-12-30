# MAIN-landscape Aliase: werden von .bashrc/.zshrc automatisch gesourced (siehe setup.sh)
export PATH="$HOME/.opencode/bin:$HOME/.local/bin:/usr/local/go/bin:$PATH"
export TZ="Europe/Berlin"

alias save='./infra/scripts/save.sh'
alias auth='./infra/scripts/auth.sh status'
alias secrets='./infra/scripts/secrets.sh status'
alias ports='./infra/scripts/ports.sh'
alias quota='bash /workspaces/MAIN/infra/scripts/quota.sh'
alias st='git status -sb'
alias ll='ls -lah'
alias gdrive='bash /workspaces/MAIN/infra/scripts/gdrive-backup.sh'
alias ocver='bash /workspaces/MAIN/infra/scripts/opencode-version.sh'
alias csecret='bash /workspaces/MAIN/infra/scripts/codespace-secret.sh'
alias sandbase-sync='python3 /workspaces/MAIN/infra/scripts/sandbase-sync-models.py'

# Kein autosave-Alias mehr (Nutzerentscheidung 2026-09-27): er committete und
# pushte unabhaengig vom Arbeitsgang. Gesichert wird jetzt ausdruecklich per
# ./infra/scripts/save.sh am Ende eines Arbeitsgangs (Commit + Push + Drive-Backup).

# opencode Wrapper: liegt nach setup.sh unter ~/.opencode/bin/opencode
# (Quelle: infra/scripts/opencode-wrapper.sh) und wird über den PATH oben
# verwendet. Keine Shell-Funktion mehr — zwei Kopien der Logik konnten
# auseinanderlaufen.

# Praktisch beim Umzug: zeigt was NICHT im Git ist und damit verloren ginge
landscape-diff() {
  local root
  root="$(git rev-parse --show-toplevel 2>/dev/null || echo .)"
  echo "== Im Secrets-Bundle (config/secrets.enc) gesichert, nicht im Git: =="
  if [ -f "$root/config/secrets.manifest" ]; then
    sed 's/^/   /' "$root/config/secrets.manifest"
  else
    echo "   (config/secrets.manifest fehlt)"
  fi
  echo ""
  echo "== opencode-Config lebt im Repo (.opencode/). =="
  echo ""
  echo "== Git-Status: =="
  git -C "$root" status -sb
}
