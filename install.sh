#!/usr/bin/env bash
# loopmarket's installer: puts `loop` (and `odag`) on your PATH and starts
# its setup. One line:
#
#   curl -fsSL https://raw.githubusercontent.com/petfold/loopmarket/main/install.sh | bash
#
# Needs no sudo. It installs uv (https://docs.astral.sh/uv/) for you if you
# lack it; loop runs on your system's Python when that can run it, and uv
# fetches one for loop alone only when it cannot (your system's Python is
# left as it is either way). If a Swarm (Bee) node answers at $BEE_API (default
# http://localhost:1633) it installs the Swarm version; otherwise the local
# one, whose offers stay on this machine until you add a node.
#
#   install.sh --uninstall    removes loop (asking before it deletes your key)
#
# For testing: LOOPMARKET_REF=main installs from GitHub instead of PyPI, and
# LOOP_SETUP=0 skips the setup at the end.
#
# Everything below is functions, and the one call is the last line: a
# download cut short under `curl ... | bash` then runs nothing, where a
# script of plain commands ran the part that had arrived.
set -euo pipefail

BEE_API="${BEE_API:-http://localhost:1633}"
LOOP_HOME_DIR="${LOOP_HOME:-$HOME/.loopmarket}"

say() { printf 'loop install: %s\n' "$*"; }

# Questions come from the terminal even when this script is piped into bash;
# without one (a script, a container) every question takes its default.
have_tty() { ( exec </dev/tty ) 2>/dev/null; }
ask() {
    local answer=""
    if have_tty; then read -r -p "$1" answer </dev/tty || true; fi
    printf '%s' "$answer"
}

find_uv() {
    for uv in "$(command -v uv 2>/dev/null || true)" "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv"; do
        if [ -n "$uv" ] && [ -x "$uv" ]; then printf '%s' "$uv"; return 0; fi
    done
    return 1
}

uninstall() {
    if UV="$(find_uv)"; then "$UV" tool uninstall loopmarket || true; fi
    if [ -d "$LOOP_HOME_DIR" ]; then
        say "your settings, books and loop key are in $LOOP_HOME_DIR"
        say "whoever holds the key in $LOOP_HOME_DIR/config can act as you: keep a copy if you may want it again"
        case "$(ask "Delete $LOOP_HOME_DIR? [y/N] ")" in
            y|Y|yes) rm -rf "$LOOP_HOME_DIR"; say "deleted $LOOP_HOME_DIR" ;;
            *) say "kept $LOOP_HOME_DIR" ;;
        esac
    fi
    say "loop is uninstalled (uv stays; 'uv self uninstall' removes it if you installed it for loop)"
}

# An `odag` already on the PATH that is not the one an earlier run of this
# script put there: where it is, or nothing.
other_odag() {
    local found real
    found="$(command -v odag 2>/dev/null || true)"
    [ -n "$found" ] || return 0
    real="$(readlink -f "$found" 2>/dev/null || printf '%s' "$found")"
    case "$real" in
        "$("$UV" tool dir 2>/dev/null)/loopmarket/"*) ;;
        *) printf '%s' "$found" ;;
    esac
}

main() {
if [ "${1:-}" = "--uninstall" ]; then
    uninstall
    exit 0
fi

# 1. uv
if ! UV="$(find_uv)"; then
    say "installing uv, the tool that gives loop its own Python..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    UV="$(find_uv)" || { say "uv did not install; see https://docs.astral.sh/uv/"; exit 1; }
fi
# A uv found installed is used as it is, and an old one has no
# --with-executables-from: asked here, where the answer can name the fix.
if ! "$UV" tool install --help 2>/dev/null | grep -q -- '--with-executables-from'; then
    say "the uv at $UV is too old for this installer (its 'tool install' has no --with-executables-from)"
    say "update it ('$UV self update', or the way you installed it), then run this again"
    exit 1
fi

# 2. a Swarm node? And which Pythons can run loop: any from 3.11; the Swarm
# version below 3.14 while coincurve, its secp256k1 library, has no release
# for 3.14 (loopmarket CLAUDE.md, "Upstream to watch").
if curl -fsS -m 3 "$BEE_API/health" >/dev/null 2>&1; then
    EXTRAS="[swarm,chain,sig]"
    PYTHONS="${LOOP_PYTHON:->=3.11,<3.14}"
    say "a Swarm (Bee) node answers at $BEE_API: installing the Swarm version"
else
    EXTRAS=""
    PYTHONS="${LOOP_PYTHON:->=3.11}"
    say "no Swarm (Bee) node at $BEE_API: installing the local version (your offers stay on this machine until you add a node; then run this again)"
fi

# 3. loop, and odag beside it
if [ -n "${LOOPMARKET_REF:-}" ]; then
    SPEC="loopmarket${EXTRAS} @ git+https://github.com/petfold/loopmarket@${LOOPMARKET_REF}"
else
    # 0.17.0 brought `loop setup`: an index that lags just after a release
    # then fails here, instead of installing a loop without it
    SPEC="loopmarket${EXTRAS}>=0.17.0"
fi
# A Python already installed that can run loop is used; uv fetches one only
# when none can.
if PY="$("$UV" python find --python-preference system "$PYTHONS" 2>/dev/null)"; then
    say "loop runs on the Python at $PY"
elif [ -n "$EXTRAS" ]; then
    say "no installed Python can run the Swarm version (it needs 3.11 to 3.13 until coincurve supports 3.14): fetching one for loop alone"
else
    say "no installed Python can run loop (it needs 3.11 or later): fetching one for loop alone"
fi
# loop's odag is the ontodag version loop is built on, and one catalogue
# is read by both; an odag of the user's own in uv's directory is replaced.
OTHER="$(other_odag)"
if [ -n "$OTHER" ]; then
    say "an odag is already installed at $OTHER: loop installs the one of its own ontodag version beside loop, in $("$UV" tool dir --bin), replacing an odag there"
fi
say "installing $SPEC..."
"$UV" tool install --force --python-preference system --python "$PYTHONS" \
    --with-executables-from ontodag "$SPEC"
"$UV" tool update-shell >/dev/null 2>&1 || true
BIN="$("$UV" tool dir --bin)"

# 4. the setup
if [ "${LOOP_SETUP:-1}" != "0" ]; then
    if have_tty; then
        "$BIN/loop" setup </dev/tty
    else
        "$BIN/loop" setup --defaults
    fi
fi
say "done. Open a new terminal (so loop is on your PATH), then:  loop give apple 5"
}

main "$@"
