#!/usr/bin/env bash
# opencode system wrapper: reicht alle Aufrufe an das echte Binary durch.
# opencode v2 nutzt seinen internen Managed Service (kein zentraler Server und
# kein `attach` auf Port 4096 mehr). Der Wrapper bleibt als stabiler Einstieg
# unter ~/.opencode/bin/opencode erhalten, waehrend das echte Binary als
# ~/.opencode/bin/opencode-bin daneben liegt.
set -u

REAL_OPENCODE="${OPENCODE_BIN:-/home/vscode/.opencode/bin/opencode-bin}"
exec "$REAL_OPENCODE" "$@"
