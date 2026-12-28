"""v2-TUI-Config `config/opencode-cli.json`.

Die Datei wird von setup.sh nach ~/.config/opencode/cli.json installiert.
Der Test haelt Maus-Capture, Bildvorschau und die Keybinds fest.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI_V2 = ROOT / "config/opencode-cli.json"

EXPECTED_KEYBINDS = {
    "session.page.up": "pageup,ctrl+alt+b",
    "session.page.down": "pagedown,ctrl+alt+f",
    "session.half.page.up": "up,ctrl+alt+u",
    "session.half.page.down": "down,ctrl+alt+d",
    "session.line.up": "ctrl+alt+y",
    "session.line.down": "ctrl+alt+e",
    "prompt.history.previous": "ctrl+up",
    "prompt.history.next": "ctrl+down",
    "variant.cycle": "ctrl+t,ctrl+o",
    "open.menu": "ctrl+l",
    "input.move.up": "none",
    "input.move.down": "none",
    "session.parent": "<leader>up",
    "session.child.first": "<leader>down",
}


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def test_v2_cli_config_has_expected_shape() -> None:
    cli = load(CLI_V2)
    assert cli["$schema"] == "https://opencode.ai/v2/cli.json"
    assert cli["mouse"] is False
    assert cli["prompt"]["image_preview"] is True
    assert cli["session"]["image_preview"] is True
    assert cli["keybinds"] == EXPECTED_KEYBINDS
