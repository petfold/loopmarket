"""Documentation guards: claims in the docs that a test can check."""


def test_readme_states_the_current_test_count(request):
    """The README quotes a test count, and a quoted number goes stale in silence.

    Enforced **only in CI**, where the environment is the same every time
    (`tests.yml` installs `.[test,sig]`, `chain.yml` and `publish.yml`
    `.[test,sig,evm]`; a test that lacks its extra is skipped, and a
    skipped test is still collected, so all three collect one number). A
    developer machine may collect another through no fault of the README,
    and failing there would be noise. Publication is gated on CI, which is
    where this needs to hold.
    """
    import os
    import re
    from pathlib import Path

    import pytest

    if not os.environ.get("CI"):
        pytest.skip("enforced in CI, where the environment is canonical")
    readme = (Path(__file__).resolve().parent.parent / "README.md").read_text()
    m = re.search(r"(\d{2,4}) (?:tests|passed)", readme)
    assert m, "the README no longer quotes a test count — drop this guard, or restore it"
    claimed, collected = int(m.group(1)), request.session.testscollected
    assert collected == claimed, (
        f"README says {claimed} tests, CI selects {collected}. "
        "Update the README (this is the reminder that docs drift silently)."
    )


def test_the_guides_first_offer_is_the_one_the_software_makes(env, monkeypatch):
    """The guide's tutorial prints what `loop` printed once: the versions
    an offer pins and the ids that follow from them. When ontodag's
    registry moved from 5.0 to 6.0 the guide kept the old blocks for a
    release, and no reader could get its ids (the 2026-11 review's D1
    F06). The first offer of §3, typed under the guide's clock, must come
    out as the guide prints it: when this fails, run the tutorial again
    and replace the blocks of §3 to §7.

    Under the ontodag this release depends on. Ontodag's release gate runs
    this suite against its next candidates, and there the guide is not
    wrong yet."""
    import importlib.metadata
    import io
    import re
    from pathlib import Path

    import pytest
    from packaging.specifiers import SpecifierSet

    from loopmarket import cli

    root = Path(__file__).resolve().parent.parent
    pinned = re.search(r'"ontodag([^"]+)"', (root / "pyproject.toml").read_text()).group(1)
    installed = importlib.metadata.version("ontodag")
    if not SpecifierSet(pinned).contains(installed, prereleases=True):
        pytest.skip(f"ontodag {installed} is not the one the guide is written for ({pinned})")
    guide = (root / "docs" / "USER-GUIDE.md").read_text()
    monkeypatch.setenv("LOOP_NOW", "2026-10-01T06:00:00Z")
    session, out = cli.Session(), io.StringIO()
    for line in (["place", "home", "46.05,14.50+-5km"], ["set", "terms", "home"], ["give", "piano-lesson", "100"]):
        assert cli.dispatch(line, session, out, io.StringIO()) == 0
    block = out.getvalue().splitlines()
    assert block[0] == "give     geo(46.005033..46.094967,14.435157..14.564843) piano-lesson"
    for start in ("  pins ", "  nonce ", "  offer_id "):
        printed = next(line for line in block if line.startswith(start))
        assert printed in guide, f"the guide does not print {printed!r}"
