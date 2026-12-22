#!/usr/bin/env bash
# opencode-version.sh: der EINZIGE Ort, an dem die opencode-Version gewechselt wird.
#
#   ./infra/scripts/opencode-version.sh check          # Ist alles konsistent?
#   ./infra/scripts/opencode-version.sh latest         # Neueste Release-Version
#   ./infra/scripts/opencode-version.sh bump [VERSION] # Pin + Lock auf neue Version
#   ./infra/scripts/opencode-version.sh install        # Lokales opencode auf den Pin bringen
#   ./infra/scripts/opencode-version.sh update [VERSION] # Komplett-Update in einem Aufruf
#
# update [VERSION]: Pin+Lock bumpen (ohne VERSION auf die neueste Release),
#   per save.sh committen+pushen, lokal installieren, am Ende pruefen. Bricht
#   bei unsauberem Arbeitsbaum ab (save.sh macht git add -A). Push laeuft VOR
#   der Installation, damit ein Session-Abbruch mitten im Update keinen
#   ungepushten Pin hinterlaesst. Wiederholbar/idempotent.
#
# Warum überhaupt ein Skript: opencode installiert den @opencode-ai/plugin-Dep in
# .opencode/ in SEINER eigenen Version nach. Läuft opencode eine andere Version als
# die im Repo deklarierte, schreibt es den Dep beim ersten TUI-Start um (beobachtet
# 2026-09-26: package.json + package-lock.json, direkt nach `opencode attach`) und
# hinterlässt dauerhaft uncommittete Änderungen. Der Pin ist deshalb genau die
# Version, die opencode selbst nachinstallieren würde — dann ist der Schreibvorgang
# ein No-op. Source of truth ist der Dep in .opencode/package.json; .devcontainer/
# setup.sh liest ihn von dort, es gibt keine zweite Zahl.
#
# Upgrades bleiben bewusst ein Schritt (ein Commit), kein Auto-Tracking: ein
# automatisch nachgeführter Pin würde bei jedem neuen Release ungefragte
# Repo-Aenderungen erzeugen.
#
# Rückweg eines Bumps: ./infra/scripts/opencode-version.sh bump <vorherige Version>
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
PKG="$REPO_ROOT/.opencode/package.json"
LOCK="$REPO_ROOT/.opencode/package-lock.json"
REPO_SLUG="anomalyco/opencode"

declared_version() {
  [ -f "$PKG" ] || return 1
  sed -nE 's/.*"(@opencode\/cli|@opencode-ai\/plugin)"[[:space:]]*:[[:space:]]*"([^"]+)".*/\2/p' "$PKG" | head -1
}

# Auch nach dem Binary greifen, das der Multi-Client-Wrapper (opencode) ersetzt hat.
installed_version() {
  local bin="$HOME/.opencode/bin/opencode-bin"
  command -v opencode >/dev/null 2>&1 && [ ! -x "$bin" ] && bin="$(command -v opencode)"
  [ -x "$bin" ] || return 1
  # v1 liefert "1.18.32", v2 "opencode v2.1.2" — beide auf Semver normalisieren.
  "$bin" --version 2>/dev/null | sed -nE 's/.*v?([0-9]+\.[0-9]+\.[0-9]+).*/\1/p' | head -1
}

latest_version() {
  local d; d="$(declared_version || true)"
  local major; major="$(printf '%s\n' "$d" | sed -nE 's/.*v?([0-9]+)\.[0-9]+\..*/\1/p')"
  if [ -n "$major" ] && [ "$major" -ge 2 ]; then
    curl -fsSL --max-time 10 "https://registry.npmjs.org/@opencode/cli" 2>/dev/null \
      | jq -r '."dist-tags".latest // empty' | head -1
  else
    curl -fsSL --max-time 20 "https://api.github.com/repos/$REPO_SLUG/releases/latest" 2>/dev/null \
      | sed -nE 's/.*"tag_name"[[:space:]]*:[[:space:]]*"v?([^"]+)".*/\1/p' | head -1
  fi
}

lock_version() {
  [ -f "$LOCK" ] || return 1
  grep -E -A3 '"node_modules/(@opencode/cli|@opencode-ai/plugin)"' "$LOCK" 2>/dev/null \
    | grep -m1 '"version"' | sed -nE 's/.*"version": "([^"]+)".*/\1/p'
}

valid_version() {
  printf '%s\n' "${1:-}" | grep -qE '^[0-9]+\.[0-9]+\.[0-9]+([-+][0-9A-Za-z.-]+)?$'
}

refresh_lock() {
  if command -v npm >/dev/null 2>&1; then
    ( cd "$REPO_ROOT/.opencode" && npm install --package-lock-only --ignore-scripts >/dev/null 2>&1 ) \
      && echo "Lock aktualisiert (via npm; 'license'-Zeilen können verschwinden — kosmetisch)." \
      || echo "WARN: npm konnte den Lock nicht aktualisieren — 'npm --prefix .opencode install --package-lock-only' manuell."
  else
    echo "WARN: npm nicht gefunden — Lock kann nicht aktualisiert werden."
  fi
}

set_pin_version() {
  local target="$1" target_major pkg_name
  target_major="$(printf '%s\n' "$target" | sed -nE 's/.*v?([0-9]+)\.[0-9]+\..*/\1/p')"
  pkg_name="@opencode-ai/plugin"
  if [ -n "$target_major" ] && [ "$target_major" -ge 2 ]; then
    pkg_name="@opencode/cli"
  fi
  # 1) Pin in package.json (Paketname und Version)
  sed -i -E "s%\"(@opencode/cli|@opencode-ai/plugin)\"[[:space:]]*:[[:space:]]*\"[^\"]+\"%\"$pkg_name\": \"$target\"%" "$PKG" \
    || { echo "FEHLER: package.json nicht schreibbar."; return 1; }
  # 2) Lock nachziehen (nur der Lock, kein node_modules-Tausch).
  #    Bewusst `npm install --package-lock-only` und keine Hand-Edit: nur npm
  #    berechnet den transitiven Baum korrekt (aendert eine opencode-Version auch
  #    @ai-sdk/provider o. ae., muss der Lock mitziehen). Nebenwirkung: das
  #    System-npm (9.x, Node 18) schreibt keine "license"-Felder, der getrackte
  #    Lock kam aus npm 10+ — der Diff zeigt dann ~8 entfernte license-Zeilen.
  #    Das ist kosmetisch (Versionen + integrity bleiben identisch) und kehrt
  #    nicht zurück, solange nicht ein neueres npm den Lock neu schreibt.
  refresh_lock
}

cmd_check() {
  local d i l k rc=0
  d="$(declared_version || true)"; i="$(installed_version || true)"
  l="$(latest_version || true)"; k="$(lock_version || true)"
  printf '%-14s %s\n' "Repo-Pin" "${d:-FEHLT (.opencode/package.json)}"
  printf '%-14s %s\n' "Lock" "${k:-FEHLT}"
  printf '%-14s %s\n' "Installiert" "${i:-kein opencode gefunden}"
  printf '%-14s %s\n' "Latest" "${l:-nicht ermittelbar (offline?)}"
  echo ""
  if [ -z "$d" ]; then echo "FEHLER: kein Pin im Repo — opencode ist ungepinnt."; return 1; fi
  # Lock != Pin ist ein Repo-Defekt (opencode schreibt den Dep beim TUI-Start
  # um) und muss rot werden.
  if [ "$k" != "$d" ]; then
    echo "WARNUNG: Lock ($k) != Pin ($d) — 'opencode-version.sh bump $d' zieht den Lock nach."
    rc=1
  fi
  if [ -n "$i" ] && [ "$i" != "$d" ]; then
    echo "ACHTUNG: installiert ist $i, gepinnt ist $d."
    echo "          Neuer Codespace: automatisch korrekt (setup.sh installiert den Pin)."
    echo "          Dieser Codespace: './infra/scripts/opencode-version.sh install'"
    echo "          Ursache ohne Pin: opencode überschreibt den Dep beim TUI-Start."
    rc=1
  fi
  # Ein verfügbares Upstream-Update ist KEIN Repo-Defekt — bewusst nur Hinweis.
  # Als FAIL würde der Check nach jedem Release rot und damit ignoriert.
  if [ -n "$l" ] && [ "$l" != "$d" ]; then
    echo "UPDATE verfuegbar: $d -> $l   ('opencode-version.sh bump')"
  fi
  if [ "$rc" -eq 0 ]; then
    echo "Alles konsistent (Pin, Lock und installierte Version)."
  fi
  return "$rc"
}

cmd_bump() {
  local target="${1:-}" cur
  cur="$(declared_version || true)"
  [ -n "$cur" ] || { echo "FEHLER: kein Pin im Repo gefunden."; return 1; }
  if [ -z "$target" ]; then
    target="$(latest_version || true)"
    [ -n "$target" ] || { echo "FEHLER: keine Release-Version ermittelbar (offline?). Aufruf: bump <VERSION>"; return 1; }
    target="${target#v}"
  fi
  target="${target#v}"
  if ! valid_version "$target"; then
    echo "FEHLER: ungueltige Version '$target' (erwartet z. B. 2.6.6)."
    return 1
  fi
  if [ "$target" = "$cur" ]; then echo "Pin ist bereits $cur — nichts zu tun."; return 0; fi
  set_pin_version "$target" || return 1
  # opencode selbst nur, wenn ausdruecklich gewuenscht (brennt Tokens)
  echo ""
  echo "Pin: $cur -> $target"
  cmd_check || true
  echo ""
  echo "Naechster Schritt: './infra/scripts/save.sh \"chore(opencode): Pin auf $target\"'"
  echo "  (brennt Tokens — im laufenden Codespace erst nach dem Push)"
}

cmd_update() {
  local target="${1:-}" cur installed lock
  cur="$(declared_version || true)"
  [ -n "$cur" ] || { echo "FEHLER: kein Pin im Repo gefunden."; return 1; }
  if [ -z "$target" ]; then
    target="$(latest_version || true)"
    [ -n "$target" ] || { echo "FEHLER: keine Release-Version ermittelbar (offline?). Aufruf: update <VERSION>"; return 1; }
  fi
  target="${target#v}"
  if ! valid_version "$target"; then
    echo "FEHLER: ungueltige Version '$target' (erwartet z. B. 2.6.6)."
    return 1
  fi

  installed="$(installed_version || true)"
  lock="$(lock_version || true)"
  if [ "$target" = "$cur" ] && [ "$installed" = "$cur" ] && [ "$lock" = "$cur" ]; then
    echo "Bereits aktuell: Pin, Lock und installiertes opencode sind $cur — nichts zu tun."
    return 0
  fi

  # save.sh committet den gesamten Index (git add -A). Deshalb darf vor dem
  # Update nichts Fremdes im Baum liegen (AGENTS.md §5).
  if [ -n "$(git -C "$REPO_ROOT" status --porcelain)" ]; then
    echo "FEHLER: Arbeitsbaum ist nicht sauber — save.sh wuerde fremde Aenderungen mitcommitten."
    git -C "$REPO_ROOT" status -sb
    echo "Erst fremde/eigene Aenderungen sichern oder wegraeumen, dann erneut: ./infra/scripts/opencode-version.sh update $target"
    return 1
  fi

  local major
  major="$(printf '%s\n' "$target" | sed -nE 's/.*v?([0-9]+)\.[0-9]+\..*/\1/p')"

  if [ "$target" != "$cur" ]; then
    echo "==> Pin + Lock: $cur -> $target"
    set_pin_version "$target" || return 1
    if [ "$(lock_version || true)" != "$target" ]; then
      echo "FEHLER: Lock steht nicht auf $target — Aenderung wird zurueckgerollt."
      git -C "$REPO_ROOT" checkout -- .opencode/package.json .opencode/package-lock.json 2>/dev/null || true
      return 1
    fi
    echo "==> Commit + Push (vor der Installation)"
    if ! bash "$SCRIPT_DIR/save.sh" "chore(opencode): Pin auf $target"; then
      echo "FEHLER: save.sh fehlgeschlagen — Installation uebersprungen (erst Push reparieren)."
      echo "        Danach: ./infra/scripts/opencode-version.sh install"
      return 1
    fi
  else
    echo "==> Pin ist bereits $cur — ziehe Lock/Installation nach"
    if [ "$lock" != "$cur" ]; then
      refresh_lock
      if [ "$(lock_version || true)" != "$cur" ]; then
        echo "FEHLER: Lock steht nicht auf $cur — konnte nicht nachgezogen werden."
        return 1
      fi
      if ! bash "$SCRIPT_DIR/save.sh" "chore(opencode): Lock auf $cur"; then
        echo "FEHLER: save.sh fehlgeschlagen — Installation uebersprungen."
        return 1
      fi
    fi
  fi

  echo "==> Lokales opencode installieren"
  cmd_install || { echo "FEHLER: Installation fehlgeschlagen."; return 1; }
  echo "==> Verifizieren"
  if ! cmd_check; then
    echo "FEHLER: Pruefung nach Installation nicht gruen."
    return 1
  fi

  if [ -n "$major" ] && [ "$major" -ge 2 ]; then
    echo "Fertig. OpenCode v2 (Managed Service): neue Sessions/TUIs nutzen $target, laufende behalten die alte Version."
  else
    echo "Fertig. Hinweis: v1-Server nutzt noch die alte Version — neu starten: ./infra/scripts/opencode-server.sh restart"
  fi
}

cmd_install() {
  local d; d="$(declared_version || true)"
  [ -n "$d" ] || { echo "FEHLER: kein Pin im Repo gefunden."; return 1; }
  local major; major="$(printf '%s\n' "$d" | sed -nE 's/.*v?([0-9]+)\.[0-9]+\..*/\1/p')"
  local bin_dir="$HOME/.opencode/bin"
  if [ -n "$major" ] && [ "$major" -ge 2 ]; then
    echo "Installiere opencode $d (v2 Repo-Pin) ..."
    curl -fsSL https://opencode.ai/v2/install | bash -s -- --version "$d" \
      || { echo "FEHLER: Install fehlgeschlagen."; return 1; }
  else
    echo "Installiere opencode $d (v1 Repo-Pin) ..."
    curl -fsSL https://opencode.ai/install | bash -s -- --version "$d" \
      || { echo "FEHLER: Install fehlgeschlagen."; return 1; }
  fi
  # Der Installer schreibt IMMER nach $bin_dir/opencode — bei uns liegt dort der
  # Multi-Client-Wrapper. Liegt dort kein Wrapper, ist es das frisch geladene
  # Binary und muss nach opencode-bin (sonst ueberschreibt der Wrapper unten das
  # neue Binary und das Update verpufft). Gilt fuer Erstinstallation UND Update.
  if [ -f "$bin_dir/opencode" ] && ! grep -q 'opencode system wrapper' "$bin_dir/opencode" 2>/dev/null; then
    mv -f "$bin_dir/opencode" "$bin_dir/opencode-bin"
  fi
  [ -f "$bin_dir/opencode-bin" ] || mv "$bin_dir/opencode" "$bin_dir/opencode-bin" 2>/dev/null || true
  # Wrapper wiederherstellen (Quelle: Repo) — er ist der Aufrufpfad `opencode`.
  if [ -f "$bin_dir/opencode-bin" ]; then
    cp "$REPO_ROOT/infra/scripts/opencode-wrapper.sh" "$bin_dir/opencode"
    chmod +x "$bin_dir/opencode"
  fi
  echo "Installiert: $(installed_version || echo unbekannt)"
}

case "${1:-check}" in
  check)   cmd_check ;;
  latest)  latest_version ;;
  bump)    shift; cmd_bump "${1:-}" ;;
  install) cmd_install ;;
  update)  shift; cmd_update "${1:-}" ;;
  *) echo "Usage: $0 {check|latest|bump [VERSION]|install|update [VERSION]}"; exit 1 ;;
esac
