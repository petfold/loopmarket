"""`install.sh`, run as `curl ... | bash` runs it: the script on standard
input, a stand-in `uv` first on the PATH that writes down what it is asked
and installs nothing, no Swarm node, no setup, a scratch home, and no
`odag` on the PATH until a test puts one there."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "install.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None or shutil.which("curl") is None,
                                reason="install.sh needs bash and curl")

UV = """#!/usr/bin/env bash
echo "$*" >> "$UV_ASKED"
case "$1 $2" in
    "tool install") if [ "${3:-}" = "--help" ]; then echo "      ${UV_FLAG:---with-executables-from <PKG>}"; fi ;;
    "tool dir") if [ "${3:-}" = "--bin" ]; then echo "$HOME/.local/bin"; else echo "$HOME/.local/share/uv/tools"; fi ;;
    "python find") echo /usr/bin/python3 ;;
esac
"""


def _path_with_no_odag() -> str:
    """The PATH of whoever runs the tests, less each directory that holds
    an `odag`: where ontodag is installed with pip (CI, a developer's venv
    once activated) the script would name that one in every test."""
    return os.pathsep.join(d for d in os.environ["PATH"].split(os.pathsep)
                           if d and not (Path(d) / "odag").exists())


@pytest.fixture
def machine(tmp_path):
    """run(text, **env) -> (exit code, output, what uv was asked)."""
    path = _path_with_no_odag()
    if shutil.which("bash", path=path) is None or shutil.which("curl", path=path) is None:
        pytest.skip("an odag is installed beside bash or curl: no PATH has them and not it")
    home, bin_ = tmp_path / "home", tmp_path / "bin"
    home.mkdir()
    bin_.mkdir()
    (bin_ / "uv").write_text(UV)
    (bin_ / "uv").chmod(0o755)
    asked = tmp_path / "asked"

    def run(text: str, *args, **env):
        asked.write_text("")
        # a session of its own: no terminal to ask, whoever runs the tests
        done = subprocess.run(
            ["bash", "-s", "--", *args], input=text, capture_output=True, text=True, timeout=60,
            start_new_session=True,
            env={"PATH": f"{bin_}:{path}", "HOME": str(home), "UV_ASKED": str(asked),
                 "BEE_API": "http://127.0.0.1:1", "LOOP_SETUP": "0", **env})
        return done.returncode, done.stdout + done.stderr, asked.read_text().splitlines()

    run.bin, run.home, run.path = bin_, home, path
    return run


def test_the_whole_script_installs(machine):
    code, said, asked = machine(SCRIPT.read_text())
    assert code == 0 and "done." in said, said
    installs = [line for line in asked if line.startswith("tool install --force")]
    assert len(installs) == 1 and "--with-executables-from ontodag loopmarket>=0.17.0" in installs[0]
    assert "odag is already installed" not in said


def test_a_download_cut_short_installs_nothing(machine):
    """Under `curl ... | bash` a download that stops leaves bash the part
    that arrived, and a script of plain commands ran it: uv installed, then
    nothing after (the 2026-11 review's R5b-25). Cut at any line, and
    inside the last one, the script installs nothing and says nothing of
    having done it."""
    lines = SCRIPT.read_text().splitlines(keepends=True)
    assert lines[-1].strip() == 'main "$@"'
    cuts = ["".join(lines[:n]) for n in range(1, len(lines))] + ["".join(lines)[:-len('in "$@"\n')]]
    for text in cuts:
        code, said, asked = machine(text)
        assert asked == [] and "installing" not in said and "done." not in said, (len(text), said, asked)


def test_an_old_uv_is_named_before_anything_is_installed(machine):
    """A uv found installed is used as it is; one from before
    `--with-executables-from` failed at the install with uv's usage error."""
    code, said, asked = machine(SCRIPT.read_text(), UV_FLAG="--with <PKG>")
    assert code == 1 and "too old for this installer" in said and "self update" in said
    assert not any(line.startswith("tool install --force") for line in asked)


def test_an_odag_of_the_users_own_is_named_before_it_is_replaced(machine):
    """`--with-executables-from ontodag` puts loop's odag in uv's
    directory, over one already there, and said nothing of it."""
    own = machine.home / ".local" / "bin"
    own.mkdir(parents=True)
    (own / "odag").write_text("#!/bin/sh\n")
    (own / "odag").chmod(0o755)
    code, said, asked = machine(SCRIPT.read_text(), PATH=f"{machine.bin}:{own}:{machine.path}")
    assert code == 0 and f"an odag is already installed at {own / 'odag'}" in said, said
    assert said.index("an odag is already installed") < said.index("installing loopmarket")
    # the odag an earlier run of this script installed is loop's own: no word
    tool = machine.home / ".local" / "share" / "uv" / "tools" / "loopmarket" / "bin"
    tool.mkdir(parents=True)
    (tool / "odag").write_text("#!/bin/sh\n")
    (tool / "odag").chmod(0o755)
    (own / "odag").unlink()
    (own / "odag").symlink_to(tool / "odag")
    code, said, asked = machine(SCRIPT.read_text(), PATH=f"{machine.bin}:{own}:{machine.path}")
    assert code == 0 and "odag is already installed" not in said, said


def test_uninstall_keeps_the_home_without_a_terminal(machine):
    home = machine.home / ".loopmarket"
    home.mkdir()
    (home / "config").write_text("maker = amara\n")
    code, said, asked = machine(SCRIPT.read_text(), "--uninstall")
    assert code == 0 and asked == ["tool uninstall loopmarket"] and f"kept {home}" in said
    assert (home / "config").exists()
