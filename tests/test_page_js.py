"""The page's own scripts under node. Its announcement (browser/announce.js)
against eth_account: the call data for announce(book, role) and the signed
transaction, byte for byte (browser/test/announce_vector.json, made by
make_announce_vector.py). Its registry reader (browser/registry.js) on the
logs an RPC may answer with. The page's other scripts are ontodag's, copied
in by browser/build.py; this assembles the same, so it skips without node
or without ontodag's checkout beside this one."""

import os
import shutil
import subprocess
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
BROWSER = os.path.join(os.path.dirname(HERE), "browser")
ONTODAG_PAGE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "ontodag", "demo", "freedom")


needs_node = pytest.mark.skipif(not shutil.which("node") or not os.path.isdir(ONTODAG_PAGE),
                                reason="needs node and ontodag's checkout beside this one")


def run_under_node(test, *args):
    """One of browser/test/'s scripts, beside the page's scripts as
    browser/build.py assembles them."""
    with tempfile.TemporaryDirectory() as tmp:
        for f in ("announce.js", "registry.js"):
            shutil.copy(os.path.join(BROWSER, f), tmp)
        for f in ("publish.js", "swarm.js"):
            shutil.copy(os.path.join(ONTODAG_PAGE, f), tmp)
        shutil.copytree(os.path.join(ONTODAG_PAGE, "vendor"), os.path.join(tmp, "vendor"))
        os.makedirs(os.path.join(tmp, "test"))
        shutil.copy(os.path.join(BROWSER, "test", test), os.path.join(tmp, "test"))
        run = subprocess.run(["node", os.path.join(tmp, "test", test), *args], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "all passed" in run.stdout


@needs_node
def test_an_announcement_is_signed_as_loop_announce_signs_it():
    run_under_node("test_announce.mjs", os.path.join(BROWSER, "test", "announce_vector.json"))


@needs_node
def test_the_page_takes_only_the_registrys_own_events():
    # A log is the RPC's word. Another contract's Retract removed a maker's
    # announcement, and a log with one topic stopped the page (the 2026-11
    # review's BR-10).
    run_under_node("test_registry.mjs")
