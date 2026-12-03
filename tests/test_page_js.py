"""The page's own scripts under node. Its announcement (browser/announce.js)
against eth_account: the call data for announce(book, role) and the signed
transaction, byte for byte (browser/test/announce_vector.json, made by
make_announce_vector.py). Its registry reader (browser/registry.js) on the
logs an RPC may answer with. Where it loads its Python runtime from
(ontodag's runtime.js, and the page itself in Chromium where playwright is
installed). The page's other scripts are ontodag's, copied in by
browser/build.py; this assembles the same, so it skips without node or
without ontodag's checkout beside this one."""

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


def page_folder(folder):
    """The page as browser/build.py assembles it, without the wheels."""
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location("loop_page_build", os.path.join(BROWSER, "build.py"))
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    build.copy_page(folder)
    os.makedirs(os.path.join(folder, "wheels"))
    with open(os.path.join(folder, "wheels", "manifest.json"), "w") as fh:
        json.dump({"wheels": []}, fh)


@needs_node
def test_no_link_names_the_runtimes_address():
    """Question 62 of the 2026-11 review (BR-4), decided 2026-12-03: the
    address of the page's Python runtime is ontodag's runtime.js's to say,
    from where the page itself came, and app.js reads no `?pyodide=`.
    ontodag's own test of that file, given this page's app.js too."""
    run = subprocess.run(["node", os.path.join(ONTODAG_PAGE, "test", "test_runtime.mjs"),
                          os.path.join(BROWSER, "app.js")], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "all passed" in run.stdout and run.stdout.count("takes the address from runtime.js") == 2


@pytest.mark.skipif(not os.path.isdir(ONTODAG_PAGE), reason="needs ontodag's checkout beside this one")
def test_the_page_asks_no_site_a_link_names_for_its_runtime(tmp_path):
    """The page itself, in Chromium, opened by a link that names another
    site as `?pyodide=` and as `?gateway=`: from a web address and as a
    node serves it. A link was enough to have that site's script run in
    the page, where a maker opens their key file. The site is never asked,
    and the page asks for the pinned folder: from the public gateway, or
    from the node that served it."""
    import functools
    import http.server
    import re
    import threading
    sync_api = pytest.importorskip("playwright.sync_api")
    asked = []

    class Other(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            asked.append(self.path)
            self.send_response(404)
            self.end_headers()

    class Page(http.server.SimpleHTTPRequestHandler):
        """The folder at / and, as a node serves a reference, under /bzz/REF/."""
        def log_message(self, *args):
            pass

        def translate_path(self, path):
            return super().translate_path(re.sub(r"^/bzz/[0-9a-f]{64}/", "/", path))

    servers = []

    def serve(handler):
        servers.append(http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler))
        threading.Thread(target=servers[-1].serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{servers[-1].server_port}"

    page_folder(str(tmp_path / "page"))
    try:
        here, other = serve(functools.partial(Page, directory=str(tmp_path / "page"))), serve(Other)
        with sync_api.sync_playwright() as p:
            try:
                browser = p.chromium.launch()
            except sync_api.Error:
                pytest.skip("needs playwright's Chromium (playwright install chromium)")
            pinned = r"/bzz/[0-9a-f]{64}/pyodide/pyodide\.js$"
            for page_url, source in ((f"{here}/index.html", r"https://api\.gateway\.ethswarm\.org"),
                                     (f"{here}/bzz/{'cd' * 32}/index.html", re.escape(here))):
                del asked[:]
                wanted = []

                def route(r):
                    # nothing leaves this machine: what the page asks elsewhere is refused
                    if r.request.url.startswith("http://127.0.0.1"):
                        r.continue_()
                    else:
                        r.abort()
                page = browser.new_page()
                page.on("request", lambda r: wanted.append(r.url))
                page.route("**/*", route)
                page.goto(f"{page_url}?pyodide={other}/&gateway={other}")
                page.wait_for_function("document.getElementById('status').textContent.startsWith('Could not start')")
                assert asked == [], f"{page_url}: the site the link names was asked for {asked}"
                runtime = [u for u in wanted if u.endswith("/pyodide.js")]
                assert runtime and all(re.fullmatch(source + pinned, u) for u in runtime), runtime
                page.close()
            browser.close()
    finally:
        for server in servers:
            server.shutdown()


@needs_node
def test_the_page_takes_only_the_registrys_own_events():
    # A log is the RPC's word. Another contract's Retract removed a maker's
    # announcement, and a log with one topic stopped the page (the 2026-11
    # review's BR-10).
    run_under_node("test_registry.mjs")
