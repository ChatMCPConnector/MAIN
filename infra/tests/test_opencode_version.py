"""Tests fuer den Komplett-Update-Pfad von opencode-version.sh (update)."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra/scripts/opencode-version.sh"
WRAPPER = ROOT / "infra/scripts/opencode-wrapper.sh"


def write_exe(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(0o755)


def lock_text(version: str, package: str = "@opencode/cli") -> str:
    return json.dumps(
        {
            "name": "opencode",
            "lockfileVersion": 3,
            "packages": {
                f"node_modules/{package}": {"version": version},
            },
        },
        indent=2,
    ) + "\n"


def make_fixture(tmp_path: Path, version: str = "2.5.1") -> dict[str, Path | str]:
    repo = tmp_path / "repo"
    home = tmp_path / "home"
    fakebin = tmp_path / "fakebin"
    log = tmp_path / "fake.log"

    (repo / "infra/scripts").mkdir(parents=True)
    (repo / "infra/scripts/opencode-version.sh").write_text(SCRIPT.read_text())
    (repo / "infra/scripts/opencode-wrapper.sh").write_text(WRAPPER.read_text())
    (repo / ".opencode").mkdir(parents=True)
    (repo / ".opencode/package.json").write_text(
        json.dumps({"dependencies": {"@opencode/cli": version}}, indent=2) + "\n"
    )
    (repo / ".opencode/package-lock.json").write_text(lock_text(version))

    write_exe(
        home / ".opencode/bin/opencode-bin",
        "#!/usr/bin/env bash\n"
        f'if [ "${{1:-}}" = "--version" ]; then printf "opencode v{version}\\n"; exit 0; fi\n'
        "exit 0\n",
    )

    write_exe(
        fakebin / "npm",
        "#!/usr/bin/env bash\n"
        "set -eu\n"
        "ver=\"$(sed -nE 's|.*\"@opencode/cli\"[[:space:]]*:[[:space:]]*\"([^\"]+)\".*|\\1|p' package.json | head -1)\"\n"
        "printf '{\\n  \"lockfileVersion\": 3,\\n  \"packages\": {\\n"
        "    \"node_modules/@opencode/cli\": {\\n      \"version\": \"%s\"\\n    }\\n  }\\n}\\n' \"$ver\" > package-lock.json\n",
    )
    write_exe(
        fakebin / "curl",
        "#!/usr/bin/env bash\n"
        "set -eu\n"
        "log=\"${FAKE_LOG:-/dev/null}\"\n"
        'case "$*" in\n'
        "  *registry.npmjs.org*)\n"
        "    printf '{\"dist-tags\":{\"latest\":\"%s\"}}\\n' \"${FAKE_NEXT_VERSION:-0.0.0}\"\n"
        "    ;;\n"
        "  *opencode.ai/*install*)\n"
        "    echo INSTALL >> \"$log\"\n"
        "    mkdir -p \"$HOME/.opencode/bin\"\n"
        "    printf '#!/usr/bin/env bash\\nif [ \"${1:-}\" = \"--version\" ]; then "
        "printf \"opencode v%s\\\\n\"; exit 0; fi\\nexit 0\\n' \"${FAKE_NEXT_VERSION}\" "
        "> \"$HOME/.opencode/bin/opencode\"\n"
        "    chmod +x \"$HOME/.opencode/bin/opencode\"\n"
        "    ;;\n"
        "  *)\n"
        "    echo \"unexpected curl: $*\" >&2\n"
        "    exit 1\n"
        "    ;;\n"
        "esac\n",
    )
    write_exe(
        repo / "infra/scripts/save.sh",
        "#!/usr/bin/env bash\n"
        "printf 'SAVE %s\\n' \"$*\" >> \"${FAKE_LOG:-/dev/null}\"\n"
        "exit \"${FAKE_SAVE_RC:-0}\"\n",
    )

    git = ["git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run(
        [
            *git,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "init",
        ],
        check=True,
    )
    return {"repo": repo, "home": home, "fakebin": fakebin, "log": log}


def run_update(fixture: dict[str, Path | str], *args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    repo = fixture["repo"]
    assert isinstance(repo, Path)
    home = fixture["home"]
    fakebin = fixture["fakebin"]
    assert isinstance(home, Path) and isinstance(fakebin, Path)
    env = {
        **os.environ,
        "HOME": str(home),
        "PATH": f"{fakebin}:{os.environ['PATH']}",
        "FAKE_LOG": str(fixture["log"]),
        "FAKE_NEXT_VERSION": "2.6.6",
    }
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", str(repo / "infra/scripts/opencode-version.sh"), "update", *args],
        cwd=repo,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )


def test_update_is_idempotent_when_pin_lock_install_match(tmp_path: Path) -> None:
    fx = make_fixture(tmp_path)
    result = run_update(fx, "2.5.1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Bereits aktuell" in result.stdout
    assert not Path(fx["log"]).exists()  # weder save noch install angefasst


def test_update_rejects_invalid_version(tmp_path: Path) -> None:
    fx = make_fixture(tmp_path)
    pkg = Path(fx["repo"]) / ".opencode/package.json"
    before = pkg.read_text()
    result = run_update(fx, "not-a-version")
    assert result.returncode == 1
    assert "ungueltige Version" in result.stdout
    assert pkg.read_text() == before


def test_update_refuses_dirty_worktree(tmp_path: Path) -> None:
    fx = make_fixture(tmp_path)
    repo = Path(fx["repo"])
    pkg = repo / ".opencode/package.json"
    before = pkg.read_text()
    (repo / "fremd.txt").write_text("fremde Aenderung\n")
    result = run_update(fx, "2.6.6")
    assert result.returncode == 1
    assert "nicht sauber" in result.stdout
    assert pkg.read_text() == before


def test_update_bumps_saves_then_installs_and_verifies(tmp_path: Path) -> None:
    fx = make_fixture(tmp_path)
    result = run_update(fx, "2.6.6")
    assert result.returncode == 0, result.stdout + result.stderr
    repo = Path(fx["repo"])
    assert '"2.6.6"' in (repo / ".opencode/package.json").read_text()
    assert "2.6.6" in (repo / ".opencode/package-lock.json").read_text()
    # Reihenfolge: erst save/push, dann install.
    assert Path(fx["log"]).read_text().splitlines() == [
        "SAVE chore(opencode): Pin auf 2.6.6",
        "INSTALL",
    ]
    bin_path = Path(fx["home"]) / ".opencode/bin/opencode-bin"
    version = subprocess.run(
        [str(bin_path), "--version"], text=True, capture_output=True, check=True
    ).stdout
    assert version.strip() == "opencode v2.6.6"
    wrapper = Path(fx["home"]) / ".opencode/bin/opencode"
    assert "opencode system wrapper" in wrapper.read_text()


def test_update_aborts_before_install_when_save_fails(tmp_path: Path) -> None:
    fx = make_fixture(tmp_path)
    result = run_update(fx, "2.6.6", extra_env={"FAKE_SAVE_RC": "1"})
    assert result.returncode == 1
    assert "save.sh fehlgeschlagen" in result.stdout
    assert Path(fx["log"]).read_text().splitlines() == ["SAVE chore(opencode): Pin auf 2.6.6"]
    # Kein neues Binary installiert.
    version = subprocess.run(
        [str(Path(fx["home"]) / ".opencode/bin/opencode-bin"), "--version"],
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    assert version.strip() == "opencode v2.5.1"
