"""The `loop` command line: docs/plans/cli.md's gates G1-G6 and the rules
around them (price memory, the batch-confirm ruling, names in the catalogue,
withdrawal, record streams, settings)."""

import io
import json
import os
import re
import shlex

import pytest
from ontodag import CONTRACT_VERSION, OntoDAG
from ontodag.dimensions import REGISTRY_VERSION
from ontodag.prelude import DECLARATIONS as PRELUDE_DECLARATIONS
from ontodag.prelude import apply as apply_prelude
from ontodag import surface
from recordstore import MemoryBytesStore, RecordStore

from loopmarket import (
    BookClearing, OfferRegistry, Ontology, SolverAgent, Thing,
    TimeWindow, give, want,
)
from loopmarket import cli

from places import square

NOW = 1_789_171_200                     # 2026-09-12T00:00:00Z
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRIANGLE_OD = os.path.join(ROOT, "examples", "triangle.od")
TRIANGLE_LOOP = os.path.join(ROOT, "examples", "triangle.loop")

# The catalogue the tests speak: ontodag's prelude (so `geo`/`time` exist),
# `geo`/`time` marked as handover coordinates (the v3 record's spacetime — the
# CLI knows no head, the catalogue declares them), and the triangle's trades.
CATALOGUE = {
    **{name: list(parents) for name, parents in PRELUDE_DECLARATIONS},
    "handover": [], "geo": ["rectangle-dimension", "handover"],
    "time": ["calendar-dimension", "handover"],
    "service": [], "lesson": ["service"], "music-lesson": ["lesson"],
    "piano-lesson": ["music-lesson"], "repair": ["service"],
    "bicycle-repair": ["repair"], "food": [], "produce": ["food"],
    "local": [], "weekly": [], "vegetable-box": ["produce", "local", "weekly"],
    "fruit": ["food"], "apple": ["fruit"], "bicycle": [],
    "money": [], "xdai": ["money"], "stablecoin-eur": ["money"], "btc": ["money"],
}


def write_od(path, edges):
    with open(path, "w", encoding="utf-8") as fh:
        for name, parents in edges.items():
            fh.write(" ".join([name, *parents]) + "\n")


class Runner:
    def __init__(self):
        self.session = cli.Session()

    def __call__(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = cli.dispatch(list(argv), self.session, out, err)
        return code, out.getvalue(), err.getvalue()

    def ok(self, *argv):
        code, out, err = self(*argv)
        assert code == 0, err
        return out

    def batch(self, text):
        out, err = io.StringIO(), io.StringIO()
        tokens = [cli._OUT.set(out), cli._ERR.set(err)]
        try:
            code = cli.run_stream(self.session, io.StringIO(text), False)
        finally:
            for t in reversed(tokens):
                t.var.reset(t)
        return code, out.getvalue(), err.getvalue()


@pytest.fixture
def loop(env):
    run = Runner()
    run.ok("place", "home", "41.90,12.50±5km")
    return run


# ---------------------------------------------------------------- G1: triangle

def _api_triangle(nonces):
    """The same six offers built through the API under the CLI's rules:
    unit `unit`, indivisible, windows from the fixed clock, pins from an
    unpinned catalogue, nonce = now*1000 + the maker's offer count."""
    ont = Ontology().load({k: v for k, v in CATALOGUE.items()})
    pins = dict(ontology_root="", registry_version=REGISTRY_VERSION,
                contract_version=CONTRACT_VERSION)
    W = dict(valid=TimeWindow(NOW, NOW + 30 * 86_400), **pins)
    # v3: the place is a term — the square around each point, in ontodag's
    # bounds; no `when` on the triangle's lines, so the offers are any time
    flat = f"geo({square('41.90,12.50±5km')})"
    farm = f"geo({square('41.95,12.55±15km')})"
    shop = f"geo({square('41.91,12.51±3km')})"
    t = lambda *c: Thing(tuple(c))  # noqa: E731
    offers = [
        give("amara", t("piano-lesson", flat), 100, nonce=nonces[0], **W),
        want("amara", t("produce", "local", "weekly", flat), 104, nonce=nonces[1], **W),
        give("bruno", t("vegetable-box", farm), 50, nonce=nonces[0], **W),
        want("bruno", t("bicycle-repair", farm), 52, nonce=nonces[1], **W),
        give("chen", t("bicycle-repair", shop), 80, nonce=nonces[0], **W),
        want("chen", t("music-lesson", shop), 83, nonce=nonces[1], **W),
    ]
    reg = OfferRegistry(RecordStore(MemoryBytesStore()))
    reg.publish_many(offers)
    reg.commit()
    agent = SolverAgent(reg, ont, BookClearing(reg, ont, clock=lambda: NOW))
    _, loops = agent.find_loops(now=NOW)
    assert len(loops) == 1
    return loops[0].loop_id


def test_g1_triangle_as_text_reproduces_the_python_loop_id(env, monkeypatch):
    monkeypatch.setenv("LOOP_CATALOGUE", TRIANGLE_OD)
    monkeypatch.delenv("LOOP_MAKER")
    monkeypatch.delenv("LOOP_NOW")
    run = Runner()
    with open(TRIANGLE_LOOP, encoding="utf-8") as fh:
        code, out, err = run.batch(fh.read())
    assert code == 0, err
    m = re.search(r"cleared ([0-9a-f]{16})", out)
    assert m, out
    expected = _api_triangle([NOW * 1000, NOW * 1000 + 1])
    assert expected.startswith(m.group(1))
    # the fills landed: the book is empty for a second pass
    code, out, err = run("loops")
    assert code == 1 and out == ""
    # and `set` was durable, as odag's is
    assert cli._read_config()["maker"] == "chen"


# ---------------------------------------------------------------- G2: grammar

CANONICAL_TERMS = [
    "mass(10kg)", "mass(10kg..21/2kg)", "mass(10kg..)", "mass(..11kg)",
    "time(2026-10-01T00:00:00Z..2026-12-31T23:59:59Z)", "count(3)",
    "duration(7200s)", "geo(48.1..48.3,16.1..16.3)", "length(10/33m)", "temperature(300K)",
]


def test_g2_canonical_terms_pass_the_tokenizer_unchanged():
    dag = OntoDAG()
    apply_prelude(dag)
    for term in CANONICAL_TERMS:
        line = f"give apple {term} 5"
        tokens = cli.PARSER.parse_args(__import__("shlex").split(line)).tokens
        parsed = cli.parse_offer_tokens(tokens)
        assert parsed.concepts == ("apple", term)
        assert parsed.price == 5
        # and the surface law holds across the boundary
        assert surface.elaborate(surface.render(term, dag), dag) == term


def test_g2_two_conventions_and_nothing_else():
    p = cli.parse_offer_tokens(["10kg", "apple", "100"])
    assert (p.qty, p.unit, p.divisible, p.price) == (10, "kg", True, 100)
    assert all(isinstance(v, int) for v in (p.qty, p.price))   # not 10.0 (U2)
    p = cli.parse_offer_tokens(["2.5kg", "apple", "12.5"])
    assert (p.qty, p.price) == (2.5, 12.5)
    p = cli.parse_offer_tokens(["3", "bicycle"])
    assert (p.qty, p.unit, p.divisible, p.price) == (3, "unit", False, None)
    p = cli.parse_offer_tokens(["apple"])
    assert (p.qty, p.price, p.concepts) == (None, None, ("apple",))
    p = cli.parse_offer_tokens(["ride", "home", "time(today..+7d)", "5"])
    assert p.concepts == ("ride", "home", "time(today..+7d)")   # terms, all
    assert p.heads == {}
    p = cli.parse_offer_tokens(["ride", "valid(2h)", "5"])
    assert p.concepts == ("ride",) and p.heads == {"valid": "2h"}     # the one field
    with pytest.raises(ValueError, match="name what is exchanged"):
        cli.parse_offer_tokens(["100"])
    with pytest.raises(ValueError, match="name what is exchanged"):
        cli.parse_offer_tokens(["3", "100"])
    with pytest.raises(ValueError, match="given twice"):
        cli.parse_offer_tokens(["ride", "valid(2h)", "valid(3h)"])


def test_relative_time_elaborates_to_fixed_utc():
    w = cli.window("..+90d", NOW)
    assert (w.start, w.end) == (NOW, NOW + 90 * 86_400)
    w = cli.window("today..+7d", NOW + 3600)
    assert (w.start, w.end) == (NOW, NOW + 3600 + 7 * 86_400)
    w = cli.window("2026-10-01..2026-12-31", NOW)
    assert cli._iso(w.start) == "2026-10-01T00:00:00Z"
    assert cli._iso(w.end) == "2027-01-01T00:00:00Z"
    w = cli.window("2026-10", NOW)
    assert cli._iso(w.end) == "2026-11-01T00:00:00Z"
    assert cli.duration_s("2h") == 7200 and cli.duration_s("30d") == 30 * 86_400
    assert cli.coords("41.90,12.50±2.5km") == "41.90,12.50±2.5km"   # ontodag reads it
    with pytest.raises(ValueError, match="window"):
        cli.window("+2h", NOW)
    with pytest.raises(ValueError, match="not a time"):
        cli.window("soonish..+2d", NOW)


def test_a_time_term_reads_as_odag_reads_it(loop):
    """ontodag's question 31 (decided by Peter 2026-10-11): a time term in
    `loop` is read by ontodag's code, so `..` is an open end — `..+90d` is
    everything up to 90 days from now, `now..+90d` the next 90 days — and
    `today` is the UTC day. `valid(..B)`, the offer's own field, still
    stands from now."""
    def concepts(line):
        return cli.offer_from_line(line, loop.session).thing.concepts
    assert "time(..2026-12-10T23:59:59Z)" in concepts("want apple time(..+90d) 9")
    assert "time(2026-09-12T00:00:00Z..2026-12-10T23:59:59Z)" in \
        concepts("want apple now..+90d 9")
    assert "time(2026-09-12T00:00:00Z..2026-09-12T23:59:59Z)" in concepts("want apple today 9")
    o = cli.offer_from_line("want apple valid(..+90d) 9", loop.session)
    assert (o.valid.start, o.valid.end) == (NOW, NOW + 90 * 86_400)


def test_durations_and_relative_times_read_in_ontodags_units():
    """Review item 11 (decided by Peter 2026-10-10): `loop` reads a duration
    or a relative time in ontodag's units — `s`, `min`, `h`, `d`, `wk` —
    through ontodag's own duration arithmetic, and keeps no unit table of
    its own. A bare `m` or `w` is refused with the fix named rather than
    read as minutes or a week: `90m` is 90 metres in ontodag, which has no
    `w` at all. Nor is any other quantity read as seconds (`5km` was 5000)."""
    from loopmarket.cli import spellings
    assert not hasattr(spellings, "_UNIT_S")
    assert cli.duration_s("90min") == 5400 and cli.duration_s("1wk") == 7 * 86_400
    assert cli.duration_s("2h") == 7200 and cli.duration_s("30d") == 30 * 86_400
    assert cli.duration_s("45s") == 45 and cli.duration_s("1/2d") == 43_200
    assert cli.duration_s("1.5h") == 5400
    with pytest.raises(ValueError, match=r"^90m is metres in ontodag; write 90min$"):
        cli.duration_s("90m")
    with pytest.raises(ValueError, match=r"W is watts.*write 1wk$"):
        cli.duration_s("1w")
    for not_a_duration in ("5km", "3kg", "90", "1h..2h", "soon"):
        with pytest.raises(ValueError, match="duration"):
            cli.duration_s(not_a_duration)
    w = cli.window("now..+90min", NOW)
    assert (w.start, w.end) == (NOW, NOW + 5400)
    assert cli.window("today..+1wk", NOW).end == NOW + 7 * 86_400
    assert cli.window("-2h..+2h", NOW).start == NOW - 7200
    with pytest.raises(ValueError, match=r"write \+90min$"):
        cli.window("now..+90m", NOW)
    with pytest.raises(ValueError, match=r"write -1wk$"):
        cli.window("-1w..now", NOW)
    # `--until`: a duration from now, else an instant; a refused duration
    # says why instead of failing as a malformed date
    assert spellings._until("3d", NOW) == NOW + 3 * 86_400
    assert spellings._until("2026-10-01", NOW) == cli.parse_now("2026-10-01")
    with pytest.raises(ValueError, match="write 90min"):
        spellings._until("90m", NOW)


def test_durations_print_in_ontodags_units(loop):
    """What `loop` prints it spells as ontodag does — ontodag's renderer
    picks the largest unit the value is whole in — so a printed duration
    reads back to the same seconds in `loop` and in `odag`; the estimates
    in notes round in the same units."""
    from loopmarket.cli import render
    spelled = {45: "45s", 5400: "90min", 36 * 3600: "36h", 14 * 86_400: "2wk", 30 * 86_400: "30d"}
    for seconds, text in spelled.items():
        assert render._duration_text(seconds) == text
        assert cli.duration_s(text) == seconds
        assert surface.elaborate(f"duration({text})", kind="linear-dimension") == f"duration({seconds}s)"
    assert render._age(120) == "2min" and render._duration_approx(100) == "1.67min"
    loop.ok("set", "claim_max", "90min")
    assert "claim_max 90min" in loop.ok("give", "apple", "home", "5")


def test_a_duration_setting_is_read_when_set(env):
    """`set` reads every duration setting as it writes it, so `90m` is
    refused where it is typed, with the fix named, not at the next command
    that reads the setting."""
    run = Runner()
    for key in ("valid", "interval", "escrow_claim", "claim_max", "require_claim",
                "claim_min_challenge", "claim_min_ruling", "option_window"):
        code, _out, err = run("set", key, "90m")
        assert code == 1 and "90m is metres in ontodag; write 90min" in err, (key, err)
        run.ok("set", key, "90min")
    code, _out, err = run("set", "valid", "1w")
    assert code == 1 and "write 1wk" in err


# ---------------------------------------------------------------- G4: approve = show

def test_g4_approval_block_is_the_show_renderer(loop):
    out = loop.ok("give", "10kg", "apple", "home", "100")
    oid = out.strip().splitlines()[-1]
    block = out.split("\n  note")[0]
    shown = loop.ok("show", oid[:12])
    assert shown.startswith(block)
    assert "state    open" in shown
    assert "up to 10 kg, divisible" in block
    assert "10/kg" in block
    assert "note     home → geo(" in out       # a private place: its rectangle


def test_want_reading_names_the_point(loop):
    out = loop.ok("want", "10kg", "apple", "home", "90")
    assert "10 kg — the point" in out


# ---------------------------------------------------------------- G5: nothing reserved

def test_g5_setting_and_head_names_are_ordinary_categories(env, tmp_path,
                                                          monkeypatch):
    names = {name: [] for name in list(cli._SETTINGS) + list(cli._INTERPRETED_HEADS)}
    od = tmp_path / "reserved.od"
    write_od(od, names)
    monkeypatch.setenv("LOOP_CATALOGUE", str(od))
    run = Runner()
    run.ok("place", "home", "41.90,12.50±5km")
    monkeypatch.setenv("LOOP_WHERE", "home")
    for name in names:
        oid = run.ok("give", name, "1").strip().splitlines()[-1]
        assert re.fullmatch(r"[0-9a-f]{64}", oid), name
    rows = run.ok("mine", "--raw").splitlines()
    assert len(rows) == len(names)


def test_g5_interpreted_head_declared_as_dimension_fires(env, tmp_path,
                                                        monkeypatch):
    dag = OntoDAG()
    apply_prelude(dag)
    dag.put("valid", ["calendar-dimension"])
    dag.put("apple", [])
    lines = []
    for name, item in dag.nodes.items():
        if name == "*":
            continue
        parents = [p.name for p in item.parents if p.name != "*"]
        lines.append(" ".join([name, *parents]))
    (tmp_path / "shadow.od").write_text("\n".join(lines) + "\n")
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "shadow.od"))
    run = Runner()
    code, out, err = run("give", "apple", "1")
    assert code == 1 and "declares `valid` as a dimension" in err


# ---------------------------------------------------------------- G6: quantities, floors, steps

@pytest.mark.parametrize("spelling", ["10kg..", "..11kg"])
def test_g6_a_floor_or_ceiling_alone_names_no_quantity(loop, spelling):
    parsed = cli.parse_offer_tokens([spelling, "apple", "5"])
    assert parsed.band == spelling
    code, out, err = loop("give", spelling, "apple", "home", "5")
    assert code == 1 and "names no quantity" in err and "`" in err


def test_the_quantity_token_carries_floor_and_step(loop):
    """`[MIN..]QTY[UNIT][:STEP]` (v4, 2026-09-14): the give-side floor before
    `..`, the step after `:`; rendered back the same way; a want names the
    point and refuses both."""
    p = cli.parse_offer_tokens(["50kg..100kg:25", "flour", "90"])
    assert (p.qty, p.unit, p.min, p.step, p.band) == (100, "kg", 50, 25, None)
    p = cli.parse_offer_tokens(["1000:1", "apple", "500"])
    assert (p.qty, p.unit, p.min, p.step, p.divisible) == (1000, "unit", 0, 1, True)
    assert cli.parse_offer_tokens(["10kg", "apple", "5"]).step == 0
    assert cli.parse_offer_tokens(["3", "apple", "5"]).step is None      # indivisible
    out = loop.ok("give", "50kg..100kg:25", "apple", "home", "90")
    assert "quantity 100 kg — up to 100 kg, in steps of 25 kg, at least 50 kg" in out
    out = loop.ok("give", "1000:1", "apple", "home", "500")
    assert "quantity 1000 unit — up to 1000, in steps of 1" in out
    out = loop.ok("give", "9kg..11kg", "apple", "home", "5")
    assert "up to 11 kg, divisible, at least 9 kg" in out
    o = cli.offer_from_line("give 50kg..100kg:25 apple home 90", loop.session)
    assert (o.thing.qty, o.thing.min, o.thing.step) == (100, 50, 25)
    line = cli.line_for(o)
    assert line.startswith("give 50kg..100kg:25 apple geo(")
    assert cli.offer_from_line(line, loop.session).thing == o.thing
    assert cli.line_for(cli.offer_from_line("give 1000:1 apple home 5", loop.session)).startswith("give 1000:1 apple")
    assert cli.line_for(cli.offer_from_line("give 3 apple home 5", loop.session)).startswith("give 3 apple")
    assert cli.line_for(cli.offer_from_line("give 10kg apple home 5", loop.session)).startswith("give 10kg apple")
    for bad in (("want", "50kg..100kg", "apple", "home", "5"), ("want", "10:1", "apple", "home", "5")):
        code, out, err = loop(*bad)
        assert code == 1 and "a floor or a step is the give's" in err
    assert "the point" in loop.ok("want", "10kg", "apple", "home", "5")


def test_g6_dimension_terms_refuse_until_quantities_are_terms(env, tmp_path,
                                                             monkeypatch):
    dag = OntoDAG()
    apply_prelude(dag)
    dag.put("apple", [])
    lines = [" ".join([n, *[p.name for p in i.parents if p.name != "*"]])
             for n, i in dag.nodes.items() if n != "*"]
    (tmp_path / "dims.od").write_text("\n".join(lines) + "\n")
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "dims.od"))
    run = Runner()
    code, out, err = run("give", "apple", "mass(10kg..10.5kg)", "5")
    assert code == 1 and "quantity term" in err and "ontodag-coupling.md" in err
    # a time term is a catalogue term like any other since the v3 record
    out = run.ok("give", "apple", "time(2026-10)", "5")
    # stored in the catalogue's canonical spelling, like a bare `2026-10`
    assert "give     apple time(2026-10-01T00:00:00Z..2026-10-31T23:59:59Z)" in out
    assert "time(2026-10) → time(2026-10-01T00:00:00Z..2026-10-31T23:59:59Z)" in out


def test_unknown_category_fails_closed(loop):
    code, out, err = loop("give", "durian", "home", "5")
    assert code == 1 and "unknown category: durian" in err and "U7" in err


def test_a_term_of_an_undeclared_head_is_refused_as_it_was_typed(loop, env):
    """A `head(value)` token whose head the catalogue does not declare is an
    unknown category under its own spelling, whatever its value looks
    like. With a range in it (`via(41.3..41.5,2.0..2.3)`) the token was
    read as a bare time and refused as `time(via(...))`, a term nobody
    typed. What is missing is the head, so the hint says so and names the
    line that declares it, not a `put` of the whole term."""
    for value in ("41.3..41.5,2.0..2.3", "today..+7d", "home"):
        code, out, err = loop("give", "apple", f"via({value})", "5")
        assert code == 1 and f"unknown category: via({value}) " in err, err
        assert "time(via" not in err and f"put via({value})" not in err
        assert "`via` is no head in the catalogue" in err
        assert f"`odag -f {env / 'cat.od'} put via PARENT`" in err
        assert "no offer of yours matches theirs" in err
    # a term of a head that is there keeps the hint for a word
    code, out, err = loop("give", "apple", "apple(5)", "5")
    assert code == 1 and f"`odag -f {env / 'cat.od'} put apple(5) PARENT`" in err


def test_a_bare_time_with_no_handover_head_names_the_lines_that_mark_one(env, tmp_path, monkeypatch):
    """A bare time or place goes under the head the catalogue marks as a
    handover coordinate. Where it marks none, the refusal names the lines
    that mark one: for the kind that was typed (it named `geo` for a time),
    in the catalogue loop reads (question 36), and `handover` first where
    the catalogue has no such word (odag refuses a parent it does not
    know). The lines are run here as they are printed."""
    import ontodag.__main__ as odag_cli

    def odag(line):
        """One printed line, run by odag's own command line."""
        try:
            assert not odag_cli.main(shlex.split(line)[1:])
        except SystemExit as stop:
            assert not stop.code
        finally:
            odag_cli._OVERRIDES.clear()     # its `-f` is for this line, not for the tests after

    od = tmp_path / "bare.od"
    write_od(od, {**{name: list(parents) for name, parents in PRELUDE_DECLARATIONS}, "apple": []})
    monkeypatch.setenv("LOOP_CATALOGUE", str(od))

    def advised(*line):
        code, out, err = Runner()(*line)
        assert code == 1 and "handover coordinate" in err, err
        return err, re.findall(r"`(odag [^`]+)`", err)

    err, lines = advised("give", "apple", "today..+7d", "5")
    assert "no calendar-dimension head" in err and "a bare time" in err
    assert lines == [f"odag -f {od} put handover", f"odag -f {od} put time calendar-dimension handover"]
    for line in lines:
        odag(line)
    assert "give     apple time(2026-09-12T00:00:00Z..2026-09-18T23:59:59Z)" in Runner().ok(
        "give", "apple", "today..+7d", "5")
    # `handover` is there now, so a place needs its own line alone
    err, lines = advised("give", "apple", "41.90,12.50±5km", "5")
    assert "no rectangle-dimension head" in err and "a bare coordinate" in err
    assert lines == [f"odag -f {od} put geo rectangle-dimension handover"]
    for line in lines:
        odag(line)
    assert "give     apple geo(41.855033..41.944967,12.439544..12.560456)" in Runner().ok(
        "give", "apple", "41.90,12.50±5km", "5")


def test_the_unknown_word_hint_names_loops_catalogue_and_the_near_words(loop, env):
    """Question 36 (Peter, 2026-10-11): after the setup, loop's catalogue is
    not odag's active store, so `odag put WORD PARENT` added the word where
    loop never looks. The hint names the catalogue loop reads, the words
    near the unknown one, `loop categories`, and what a word of one's own
    costs: a root no one else has, so no offer matches theirs."""
    code, out, err = loop("give", "aple", "home", "5")
    assert code == 1 and "unknown category: aple" in err
    assert "near it: apple" in err and "`loop categories`" in err
    assert f"`odag -f {env / 'cat.od'} put aple PARENT`" in err
    assert "no offer of yours matches theirs" in err


def test_categories_shows_what_is_above_and_below_a_word(loop):
    out = loop.ok("categories", "fruit")
    assert out.splitlines() == ["above\tfood", "below\tapple\t0"]
    rendered = loop.ok("categories", "food", "--render")
    assert "food is at the top of the catalogue" in rendered
    assert "  fruit  (1 below)" in rendered and "  produce  (1 below)" in rendered


def test_categories_alone_is_the_top_of_the_catalogue(env, monkeypatch):
    from ontodag import native
    from loopmarket import Ontology
    # built by put, as the setup's catalogue is: a hand-written line with no
    # parents loads unattached to the root, as ontodag always loaded it
    native.save(Ontology().load(dict(CATALOGUE)).dag, str(env / "put.od"))
    monkeypatch.setenv("LOOP_CATALOGUE", str(env / "put.od"))
    out = Runner().ok("categories")
    assert {"below\tfood\t4", "below\tservice\t5"} <= set(out.splitlines())
    assert not any(line.startswith("above") for line in out.splitlines())


def test_categories_of_an_unknown_word_names_the_near_ones(loop):
    code, out, err = loop("categories", "frut")
    assert code == 1 and "frut is not in the catalogue; near it: fruit" in err
    code, out, err = loop("categories", "zzzz")
    assert code == 1 and "nothing near it" in err


# ---------------------------------------------------------------- price memory

def test_omitted_price_is_my_last_unit_price_scaled_and_marked(loop):
    loop.ok("give", "10kg", "apple", "home", "100")
    out = loop.ok("give", "5kg", "apple", "home")
    assert "price    50 (10/kg" in out
    assert re.search(r"note     price 50 reused: unit price 10/kg from offer "
                     r"[0-9a-f]{12} \(0min ago\)", out)


def test_price_memory_is_keyed_by_side_and_bare_categories(loop):
    loop.ok("give", "10kg", "apple", "home", "100")
    # a want for the same thing is a different price: no memory to reuse
    code, out, err = loop("want", "5kg", "apple", "home")
    assert code == 1 and "no price, and no earlier want of apple" in err
    # a broader category is never consulted
    code, out, err = loop("give", "5kg", "fruit", "home")
    assert code == 1 and "no earlier give of fruit" in err
    # a parametric term does not change the key
    out = loop.ok("give", "5kg", "apple", "time(today..+3d)", "home")
    assert "price    50" in out


def test_price_memory_never_reads_other_makers(loop, monkeypatch):
    loop.ok("give", "10kg", "apple", "home", "100")
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    code, out, err = loop("give", "5kg", "apple", "home")
    assert code == 1 and "by bruno to reuse" in err


def test_a_reused_price_is_exact_when_no_quantity_is_typed(loop):
    """`give 3 apple 100`, then `give apple`: the reused price is 100/3.
    With no quantity typed the thing's quantity is the float 1.0, and a
    Fraction times a float is a float, so the offer held the decimal that
    float prints as (U9; the 2026-11 review, R5a F8)."""
    from fractions import Fraction
    loop.ok("give", "3", "apple", "home", "100")
    loop.ok("give", "apple", "home")
    amounts = sorted(o.tokens.amount for o in cli.Session().book.offers(include_filled=True))
    assert amounts == [Fraction(100, 3), Fraction(100)]


def test_a_number_is_printed_as_it_is_however_long():
    """`_num` divided through a binary float, so a decimal of more than
    about 16 digits printed as another number, and two offers showed one
    price (U9; the 2026-11 review, R5a F7)."""
    from fractions import Fraction
    from loopmarket.cli.render import _num
    for text in ("12345678901234567.89", "9007199254740993.5", "1.0000000000000001", "12.5", "0.05"):
        assert _num(Fraction(text)) == text


def test_reused_price_refuses_in_a_batch_under_confirm_auto(loop, monkeypatch):
    """Peter's ruling, 2026-09-12: a script that omits a price publishes a
    number nobody saw — refuse the line, name the way out."""
    loop.ok("give", "10kg", "apple", "home", "100")
    monkeypatch.setenv("LOOP_CONFIRM", "auto")
    before = len(loop.ok("mine", "--raw").splitlines())
    code, out, err = loop("give", "5kg", "apple", "home")
    assert code == 1
    assert "refused: the price was reused" in err and "set confirm off" in err
    assert "note     price 50 reused" in out       # the block was still shown
    assert len(loop.ok("mine", "--raw").splitlines()) == before
    # a typed price proceeds in a batch
    assert loop("give", "5kg", "apple", "home", "40")[0] == 0


# ---------------------------------------------------------------- names in the catalogue

def test_places_are_catalogue_nodes_with_coordinates(env, tmp_path):
    run = Runner()
    run.ok("place", "home", "41.90,12.50±5km")
    dag = run.session.personal_session.dag
    cell = square('41.90,12.50±5000m')
    assert [p.name for p in dag.nodes["home"].parents] == [f"geo({cell})"]
    assert not dag.nodes["home"].metadata            # no disc anywhere (v3)
    # the node persisted through the store (a fresh session reads it back)
    fresh = Runner()
    out = fresh.ok("give", "apple", "home", "5")
    # the catalogue is a separate store here, so the place is private and
    # publishes as its rectangle (a catalogue name would stand as spelled, #15)
    assert f"give     apple geo({cell})" in out
    assert f"note     home → geo({cell})" in out
    # a place is optional: an offer with none is anywhere
    out = fresh.ok("give", "apple", "5")
    assert out.startswith("give     apple\n")


def test_place_under_a_pinned_rs_catalogue_gets_its_rectangle_edge(env, tmp_path,
                                                                  monkeypatch):
    """rs: catalogue with the prelude: the place hangs under its geo rectangle
    and the metadata survives the commit; offers pin the root."""
    import ontodag
    spec = f"rs:{tmp_path / 'cat'}"
    session = ontodag.open(spec)
    apply_prelude(session.dag)
    for name, parents in CATALOGUE.items():
        for p in parents:
            if p not in session.dag.nodes:
                session.dag.put(p, [])
        session.dag.put(name, parents)
    session.save()
    monkeypatch.setenv("LOOP_CATALOGUE", spec)
    # ...and the personal layer is odag's default store, which is separate
    run = Runner()
    run.ok("place", "home", "41.90,12.50±5km")
    personal = run.session.personal_session.dag
    # the personal .od store had no prelude: `place` adopted it (by merge,
    # idempotent) so the place hangs under its rectangle — that edge is what
    # lets ontodag interpret the name
    assert any(p.name.startswith("geo(") for p in personal.nodes["home"].parents)
    out = run.ok("give", "apple", "home", "5")
    root = run.session.catalogue.root
    assert root and f"catalogue {root[:16]}" in out
    # the pinned catalogue itself is untouched by the private name, and
    # the offer cannot carry a name that root does not hold: a private
    # place publishes as its rectangle, the name stays private (cli.md §12)
    assert "home" not in run.session.catalogue.dag.nodes
    cell = square('41.90,12.50±5000m')
    assert f"give     apple geo({cell})" in out
    assert f"note     home → geo({cell})" in out
    # a place written INTO the prelude'd rs: store commits (metadata too)
    monkeypatch.setenv("ONTODAG_STORE", spec)
    monkeypatch.delenv("LOOP_CATALOGUE")
    run2 = Runner()
    run2.ok("place", "shop", "41.91,12.51±400m")
    dag = run2.session.personal_session.dag
    assert any(p.name.startswith("geo(") for p in dag.nodes["shop"].parents)
    assert dag.store.root != root                     # a real commit
    shop = Runner().session.personal_session.dag.nodes["shop"]
    assert [p.name for p in shop.parents] == [f"geo({square('41.91,12.51±400m')})"]


def test_place_says_once_that_it_adopted_the_prelude(env):
    """`place` adopts ontodag's prelude into a personal store that lacks it
    (`Ontology.declare_place`) and says so once, before the place is
    written: a place that cannot be filed still leaves the note."""
    write_od(env / "cat.od", {"apple": []})      # a catalogue without the prelude: `dimension` is no word of it
    run = Runner()
    code, _, err = run("place", "dimension", "41.90,12.50±5km")     # a cycle under its own rectangle
    note = "adopted ontodag's prelude into the personal store"
    assert code == 1 and err.index(note) < err.index("would create a cycle")
    code, _, err = run("place", "home", "41.90,12.50±5km")
    assert code == 0 and note not in err                              # adopted in this session already
    run2 = Runner()
    code, _, err = run2("place", "shop", "41.91,12.51±400m")
    assert code == 0 and note not in err                              # the saved store has it


def test_place_refuses_a_word_the_catalogue_holds(env):
    """Question 58 (Peter, 2026-12-03, option 1). On an offer line a word
    of the catalogue is the catalogue's, so a place filed under one was the
    category in every offer that named it: no rectangle, no handoff
    address, and two makers a country apart matched. `place` refuses the
    name, writes nothing and says what to type."""
    run = Runner()
    code, out, err = run("place", "bicycle", "41.90,12.50+-5km", "Via", "Cavour", "12")
    assert code == 1 and out == ""
    assert "`bicycle` is a word of the catalogue, and on an offer line it means that" in err
    assert "`loop place my_bicycle 41.90,12.50+-5km Via Cavour 12`" in err
    assert "bicycle" not in Runner().session.personal_session.dag.nodes
    code, out, err = run("place", "apple", "41.90,12.50+-5km")
    assert code == 1 and "`apple` is a word of the catalogue (under fruit)" in err
    # the name it suggests is free, and is the place
    run.ok("place", "my_bicycle", "41.90,12.50+-5km", "Via", "Cavour", "12")
    out = run.ok("give", "apple", "my_bicycle", "5")
    assert f"give     apple geo({square('41.90,12.50±5km')})" in out and "handoff my_bicycle: Via Cavour 12" in out
    # ...so it is not suggested twice: a name that is taken is not offered
    write_od(env / "cat.od", {**CATALOGUE, "my_food": []})
    code, out, err = Runner()("place", "food", "41.90,12.50+-5km")
    assert code == 1 and "`food` is a word of the catalogue" in err and "my_food" not in err


def test_place_refuses_a_category_where_the_personal_store_is_the_catalogue(env, tmp_path, monkeypatch):
    """Where one store is both, `place` writes vocabulary: a category put
    under a rectangle would be a place for everyone who reads that root. A
    place filed there earlier is a word of the catalogue too, and its own
    place still (what a second `place` of it does is question 77)."""
    _od_with_prelude(tmp_path / "one.od", [("ride", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "one.od"))
    monkeypatch.setenv("ONTODAG_STORE", str(tmp_path / "one.od"))
    run = Runner()
    code, out, err = run("place", "ride", "41.90,12.50±5km")
    assert code == 1 and "`ride` is a word of the catalogue" in err
    assert not any(p.name.startswith("geo(") for p in Runner().session.catalogue.dag.nodes["ride"].parents)
    run.ok("place", "my_home", "41.90,12.50±500m")
    run.ok("place", "my_home", "41.90,12.50±500m")


def test_a_place_the_catalogue_came_to_name_is_noted_on_the_line(env):
    """Question 58's note: a place filed before the catalogue gained the
    word. The line is the catalogue's word, as it was, and the block says
    that it is not the place."""
    run = Runner()
    run.ok("place", "stall", "41.90,12.50±5km", "Via", "Cavour", "12")
    cell = square("41.90,12.50±5km")
    assert f"give     apple geo({cell})" in run.ok("give", "apple", "stall", "5")
    write_od(env / "cat.od", {**CATALOGUE, "stall": []})          # the catalogue gains the word
    out = Runner().ok("give", "apple", "stall", "5")
    assert out.startswith("give     apple stall\n") and "handoff" not in out
    assert (f"  note     stall is the catalogue's word here, not your place stall (geo({cell})): "
            "`loop place` it under another name to say where\n") in out
    # a word of the catalogue that is no place of mine has no note
    assert "note" not in Runner().ok("give", "apple", "local", "5")


def test_offers_written_under_another_catalogue_match_nothing_until_reposted(env, tmp_path, monkeypatch):
    """Question 57, at the prompt (the review's R5b-5). Under root A an
    apple is not a fruit, so `give apple` and `want fruit` do not pair. The
    catalogue gains the edge and its root moves to B; nobody re-posts. A
    session under B used to clear the two, judging offers pinned to A under
    knowledge their makers never saw. Now nothing pairs them: `offers` and
    `mine` say "another catalogue", `show` says what to do, and the same
    lines typed again under B clear."""
    import ontodag
    spec = f"rs:{tmp_path / 'cat'}"
    store = ontodag.open(spec)
    apply_prelude(store.dag)
    for name in ("apple", "fruit", "pear"):
        store.dag.put(name, [])
    Ontology(store.dag).declare_handover(["geo", "time"])
    store.save()
    monkeypatch.setenv("LOOP_CATALOGUE", spec)

    def post():
        for maker, lines in (("amara", (("give", "apple", "5"), ("want", "pear", "6"))),
                             ("bruno", (("want", "fruit", "6"), ("give", "pear", "5")))):
            monkeypatch.setenv("LOOP_MAKER", maker)
            for line in lines:
                Runner().ok(*line)

    post()
    first = Runner()
    root_a = first.session.catalogue.root
    assert root_a and first("loops")[0] == 1                       # an apple is no fruit under A
    assert all(row.split("\t")[6] == "open" for row in first.ok("offers", "--raw").splitlines())
    store = ontodag.open(spec)
    store.dag.put("apple", ["fruit"])
    store.save()
    run = Runner()
    root_b = run.session.catalogue.root
    assert root_b and root_b != root_a
    assert run("loops")[0] == 1 and run("clearing")[0] == 1 and run("matches")[0] == 1
    rows = [row.split("\t") for row in run.ok("offers", "--raw").splitlines()]
    assert len(rows) == 4 and all(row[6] == "open, another catalogue" for row in rows)
    assert all(row.split("\t")[6] == "open, another catalogue" for row in run.ok("mine", "--raw").splitlines())
    shown = run.ok("show", rows[0][0])
    assert f"pins catalogue root {root_a[:12]}" in shown and f"is {root_b[:12]}" in shown and "re-posted" in shown
    post()                                                           # the same lines, under B
    run = Runner()
    states = sorted(row.split("\t")[6] for row in run.ok("offers", "--raw").splitlines())
    assert states == ["open"] * 4 + ["open, another catalogue"] * 4
    assert "cleared" in run.ok("clearing")
    assert "note " not in run.ok("show", next(r.split("\t")[0] for r in run.ok("mine", "--raw").splitlines()
                                              if r.split("\t")[6] == "filled"))


def _od_with_prelude(path, extra_puts):
    """The prelude, `extra_puts`, then `geo`/`time` and any route heads
    marked as handover coordinates (catalogue vocabulary, not the CLI's)."""
    dag = OntoDAG()
    apply_prelude(dag)
    for name, parents in extra_puts:
        dag.put(name, parents)
    Ontology(dag).declare_handover(
        [h for h in ("geo", "time", "from", "to", "depart", "arrive") if h in dag.nodes])
    lines = [" ".join([n, *[p.name for p in i.parents if p.name != "*"]])
             for n, i in dag.nodes.items() if n != "*"]
    path.write_text("\n".join(lines) + "\n")


def test_role_terms_carry_the_name_and_match_by_the_graph(
        env, tmp_path, monkeypatch):
    """ontodag #15 (2026-09-12): a role head takes the base dimension's
    nodes as parameters, so a catalogue name in a role term stands as
    spelled — `from(my_home)` is the published term, and the graph orders
    it (`my_home ⊑ geo(48.2..48.25,16.2..16.25)`), the London→Rome pattern with the name
    kept. Here the personal store is the catalogue, so `place` writes
    vocabulary."""
    # `from`/`to` as roles OF `geo` (a head under a head, #15): only a
    # role head reads a parameter as a node
    _od_with_prelude(tmp_path / "roles.od",
                     [("from", ["geo"]), ("to", ["geo"]), ("ride", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "roles.od"))
    monkeypatch.setenv("ONTODAG_STORE", str(tmp_path / "roles.od"))
    run = Runner()
    run.ok("place", "my_home", "41.90,12.50±500m")
    around, near = "41.85..41.95,12.4..12.6", "41.89..41.91,12.49..12.51"   # both hold it
    out = run.ok("give", "ride", "from(my_home)", "my_home", "5")
    assert "give     from(my_home) my_home ride" in out and "→" not in out
    oid = out.strip().splitlines()[-1]
    rec = run.session.book.store.get(f"offer/{oid}")
    assert rec["gives"]["concepts"] == ["from(my_home)", "my_home", "ride"]
    # a want anywhere in a rectangle holding it matches by the graph's order
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    run.ok("want", "ride", f"from(geo({around}))", "my_home", "6")
    code, out, err = run("matches")
    assert code == 0 and "amara gives" in out and "bruno" in out
    # a rectangle by geo's name is the same value, written bare...
    assert f"from({near})" in run.ok("want", "ride", f"from(geo({near}))", "my_home", "6")
    # ...a bare word that is no place is refused, naming the way to file it
    # (in a role of geo a bare word is a place)...
    code, out, err = run("want", "ride", "from(nowhere)", "my_home", "6")
    assert code == 1 and "no place the catalogue" in err and "loop place nowhere" in err
    # ...an undeclared role head is an unknown category (U7)...
    code, out, err = run("want", "ride", "via(my_home)", "my_home", "6")
    assert code == 1 and "unknown category: via(my_home)" in err
    # ...under its own spelling whatever its value looks like, with the
    # heads near it
    code, out, err = run("want", "ride", "frm(41.3..41.5,2.0..2.3)", "my_home", "6")
    assert code == 1 and "unknown category: frm(41.3..41.5,2.0..2.3) " in err and "near it: from" in err
    # ...and a name outside the dimension is refused by ontodag, in its
    # own words
    code, out, err = run("want", "ride", "from(ride)", "my_home", "6")
    assert code == 1 and "names a category outside the 'geo' dimension" in err
    # `offers` filters through the same order
    assert len(run.ok("offers", f"from(geo({around}))", "--raw").splitlines()) == 3
    assert run.ok("offers", "from(zzzz)", "--raw") == ""
    # coordinates in a role become its rectangle, written bare, and a word
    # by geo's name is no rectangle
    out = run.ok("want", "ride", "from(41.90,12.50±5km)", "my_home", "6")
    assert f"from(41.90,12.50±5km) → from({square('41.90,12.50±5km')})" in out
    code, out, err = run("want", "ride", "from(geo(london))", "my_home", "6")
    assert code == 1 and "'london' is no rectangle" in err


def test_regions_and_floors_are_names_in_role_terms(env, tmp_path, monkeypatch):
    """A region above rectangles and a floor under a building (ontodag
    #15's two shapes beyond a place) are catalogue nodes a role term names
    as spelled; matching is containment by the graph: a give on the fourth
    floor of a building fits a want for the region covering its rectangle."""
    _od_with_prelude(tmp_path / "city.od",
                     [("delivery", []),
                      ("my_home", ["geo(48.2..48.25,16.2..16.25)"]), ("my_home_4th", ["my_home"]),
                      ("rome", ["geo"]), ("geo(48.1..48.3,16.1..16.3)", ["rome"]),
                      ("geo(48.5..48.7,16.1..16.3)", ["rome"])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "city.od"))
    run = Runner()
    out = run.ok("give", "delivery", "my_home_4th", "5")
    assert "give     delivery my_home_4th" in out
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    out = run.ok("want", "delivery", "rome", "6")
    assert "want     delivery rome" in out
    code, out, err = run("matches")
    assert code == 0 and "amara gives delivery my_home_4th to bruno" in out
    # the give is the narrower cone: a want at the floor is not served by a
    # give to the whole region, and a want elsewhere by neither
    monkeypatch.setenv("LOOP_MAKER", "chen")
    run.ok("give", "delivery", "rome", "5")
    run.ok("want", "delivery", "geo(49.5..50.5,14..15)", "6")
    matches = run.ok("matches")
    assert "to chen" not in matches                         # nothing in that rectangle
    assert "chen gives delivery rome to bruno" in matches   # equal
    assert "chen gives delivery rome to amara" not in matches
    # `offers geo(48.1..48.3,16.1..16.3)`: the floor is inside it, and the region
    # contains it — handover coordinates match when one contains the other
    assert len(run.ok("offers", "geo(48.1..48.3,16.1..16.3)", "--raw").splitlines()) == 3
    assert "rome" not in run.ok("offers", "geo(49.5..50.5,14..15)", "--raw")   # chen's want only


def test_time_names_need_nothing_from_loopmarket(env, tmp_path, monkeypatch):
    """`odag put autumn 'time(...)'` then time(autumn): the name's value is
    the time term it hangs under, carried into the role the person typed
    — the same device as a place's rectangle; containment is ontodag's."""
    _od_with_prelude(tmp_path / "t.od",
                     [("apple", []), ("autumn", ["time(2026-09-22..2026-12-20)"])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "t.od"))
    run = Runner()
    out = run.ok("give", "apple", "autumn", "5")
    # the name stands as spelled (ontodag #15); the graph orders it
    assert "give     apple autumn" in out and "→" not in out
    assert run.session.catalogue.covers(
        "time(2026-09-01T00:00:00Z..2026-12-31T00:00:00Z)", "autumn")
    # relative spellings are input vocabulary, elaborated to fixed UTC
    out = run.ok("give", "apple", "today..+1d", "5")
    assert "note     today..+1d → time(" in out and "T00:00:00Z.." in out


# ---------------------------------------------------------------- the rest of the surface

def test_withdraw_tombstones_only_my_open_offers(loop, monkeypatch):
    oid = loop.ok("give", "apple", "home", "5").strip().splitlines()[-1]
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    code, out, err = loop("withdraw", oid[:10])
    assert code == 1 and "no such offer of yours" in err
    monkeypatch.setenv("LOOP_MAKER", "amara")
    loop.ok("withdraw", oid[:10])
    assert "withdrawn" in loop.ok("show", oid[:10])
    assert loop("withdraw", oid[:10])[2].strip().endswith("already withdrawn")
    assert loop.ok("offers", "--raw") == ""      # not active any more
    assert oid[:12] in loop.ok("mine", "--raw")  # but still mine, all states


def test_an_empty_id_names_no_offer(loop):
    """`loop withdraw "$ID"` with ID unset withdrew my only offer, for
    good: every id starts with the empty prefix (the 2026-11 review,
    R5a F18)."""
    oid = loop.ok("give", "apple", "home", "5").strip().splitlines()[-1]
    for command in ("withdraw", "show", "option"):
        code, out, err = loop(command, "")
        assert code == 1 and "an empty offer id names no offer" in err
    assert "withdrawn" not in loop.ok("show", oid[:10])
    assert oid[:12] in loop.ok("offers", "--raw")


def test_offers_filters_through_satisfies(loop):
    loop.ok("give", "apple", "home", "5")
    loop.ok("give", "piano-lesson", "home", "100")
    rows = loop.ok("offers", "--raw").splitlines()
    assert len(rows) == 2
    assert len(loop.ok("offers", "food", "--raw").splitlines()) == 1
    assert len(loop.ok("offers", "lesson", "--raw").splitlines()) == 1
    assert loop.ok("offers", "bicycle", "--raw") == ""
    assert loop.ok("offers", "unknown-thing", "--raw") == ""   # U7, fails closed
    # a table at a "terminal" (forced render), tab-separated in a pipe
    table = loop.ok("offers", "--render")
    assert table.splitlines()[0].startswith("id")
    assert "\t" in rows[0]


def test_export_import_round_trip_keeps_ids(loop, tmp_path, monkeypatch):
    ids = {loop.ok("give", "apple", "home", "5").strip().splitlines()[-1],
           loop.ok("want", "bicycle", "home", "50").strip().splitlines()[-1]}
    dump = loop.ok("export")
    records = [json.loads(line) for line in dump.splitlines()]
    assert len(records) == 2
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'other'}")
    other = Runner()
    (tmp_path / "in.jsonl").write_text(dump)
    code, out, err = other("import", str(tmp_path / "in.jsonl"))
    assert code == 0 and err.strip() == "2"
    assert {o.offer_id for o in other.session.book.offers()} == ids


def test_export_is_my_open_offers_so_an_import_reopens_nothing(loop, tmp_path, monkeypatch):
    """Question 60 (Peter, 2026-12-03, option 1). `export` wrote every
    offer record of the book and nothing else, so in a new book a
    withdrawn offer and a filled one came back open, and another maker's
    offers came along into mine. It writes my offers that are neither
    withdrawn nor filled, by the fold, as `mine` reads them. `import`
    still takes what a file holds, and says when a record is another
    maker's: no fold admits that without its maker's signature, which a
    file does not carry."""
    run = loop
    last = lambda out: out.strip().splitlines()[-1]                 # noqa: E731
    kept = last(run.ok("give", "apple", "home", "5"))
    gone = last(run.ok("give", "apple", "home", "9"))
    sold = last(run.ok("give", "bicycle", "home", "7"))
    paid = last(run.ok("want", "vegetable-box", "home", "12"))
    run.ok("withdraw", gone[:12])
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    theirs = [last(run.ok("give", "vegetable-box", "home", "10")), last(run.ok("want", "bicycle", "home", "11"))]
    assert "cleared" in run.ok("clearing")
    monkeypatch.setenv("LOOP_MAKER", "amara")
    states = {r.split("\t")[0]: r.split("\t")[6] for r in run.ok("mine", "--raw").splitlines()}
    assert states == {kept[:12]: "open", gone[:12]: "withdrawn", sold[:12]: "filled", paid[:12]: "filled"}
    dump = run.ok("export")
    assert [json.loads(line)["nonce"] for line in dump.splitlines()] == [run.session.book.get(kept).nonce]
    assert all(oid[:12] not in dump for oid in theirs)
    (tmp_path / "mine.jsonl").write_text(dump)
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'moved'}")
    moved = Runner()
    code, out, err = moved("import", str(tmp_path / "mine.jsonl"))
    assert code == 0 and err.strip() == "1"
    assert [r.split("\t")[0::6] for r in moved.ok("mine", "--raw").splitlines()] == [[kept[:12], "open"]]
    # a file with another maker's record: taken as before, and said
    (tmp_path / "theirs.jsonl").write_text(
        json.dumps(run.session.book.get(theirs[0]).to_record()) + "\n" + dump)
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'mixed'}")
    code, out, err = Runner()("import", str(tmp_path / "theirs.jsonl"))
    assert code == 0 and err.splitlines()[0] == "2"
    assert "1 of them is another maker's (bruno)" in err and "signature" in err


def test_loops_and_clear_are_predicates(loop):
    assert loop("loops")[0] == 1
    assert loop("clear")[0] == 1
    assert loop("matches")[0] == 1


def test_an_option_is_not_published_where_the_catalogue_has_no_option_head(env, tmp_path, monkeypatch):
    """The 2026-11 review's R5a F3. `give` and `want` refuse a term the
    catalogue does not know. `loop option` built `option(<concepts>)` and
    asked nobody: under a catalogue where `option` is an everyday word, as
    in the default one, it published a give no want can name, and `set
    options on` added one to every give. It is refused now, and a give
    under `options on` goes alone and says why."""
    od = tmp_path / "plain.od"
    _od_with_prelude(od, [("apple", []), ("option", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(od))
    run = Runner()
    plain = run.ok("give", "10kg", "apple", "100").strip().splitlines()[-1]
    assert run("give", "apple", "option(apple)", "5")[0] == 1          # the same term typed on a line
    code, out, err = run("option", plain[:12], "--until", "3d", "--premium", "5")
    assert code == 1 and out == "" and "no `option` head" in err
    monkeypatch.setenv("LOOP_OPTIONS", "on")
    out = Runner().ok("give", "3kg", "apple", "30")
    assert "no option (options on)" in out and "no `option` head" in out
    offers = list(Runner().session.book.offers())
    assert len(offers) == 2 and all(o.thing.concepts == ("apple",) for o in offers)


def test_an_option_that_could_never_clear_is_not_written(env, tmp_path, monkeypatch):
    """The 2026-11 review's R5a F11. An option is for the give's whole
    quantity, held from now. `loop option` wrote one, with exit 0 and no
    note, over a give part of which was gone (the gate then finds no free
    capacity for the hold), over a give that stands only later than the
    hold begins, and `--for` a want of less than the whole, which the
    option cannot fill though `show` named that want as demand. Each is
    refused now, and only a want of the whole counts as demand."""
    _od_with_prelude(tmp_path / "town.od", [("apple", []), ("bicycle-repair", []), ("painting", []),
                                            ("graph-dimension", ["dimension"]), ("option", ["graph-dimension"])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "town.od"))
    run = Runner()

    def as_(maker):
        monkeypatch.setenv("LOOP_MAKER", maker)

    as_("amara")
    whole = run.ok("give", "10kg", "apple", "100").strip().splitlines()[-1]
    later = run.ok("give", "5kg", "apple", "valid(+2d..+30d)", "50").strip().splitlines()[-1]
    code, _out, err = run("option", later[:12], "--until", "3d", "--premium", "5")
    assert code == 1 and "does not stand through the hold" in err
    as_("bruno")
    less = run.ok("want", "4kg", "option(apple)", "3").strip().splitlines()[-1]
    as_("amara")
    assert "demand" not in run.ok("show", whole[:12])                 # a want of less is none an option here meets
    code, _out, err = run("option", whole[:12], "--for", less[:12], "--until", "3d", "--premium", "2")
    assert code == 1 and "not an open want of an option this offer's would meet" in err
    as_("chen")
    fits = run.ok("want", "10kg", "option(apple)", "6").strip().splitlines()[-1]
    as_("amara")
    assert f"--for {fits[:12]}" in run.ok("show", whole[:12])
    spare = run.ok("give", "8kg", "apple", "80").strip().splitlines()[-1]
    run.ok("want", "bicycle-repair", "45")
    as_("bruno")
    run.ok("give", "bicycle-repair", "40")
    run.ok("want", "4kg", "apple", "44")
    assert "cleared" in run.ok("clearing")                            # four of some give of apples are gone
    as_("amara")
    taken = next(o for o in run.session.book.offers(include_filled=True)
                 if o.offer_id in (whole, spare) and run.session.book.taken(o.offer_id))
    code, _out, err = run("option", taken.offer_id[:12], "--until", "3d", "--premium", "5")
    assert code == 1 and "it could never clear" in err and "is left" in err
    untouched = spare if taken.offer_id == whole else whole
    assert "give     option(apple)" in run.ok("option", untouched[:12], "--until", "3d", "--premium", "5")


def test_a_step_on_a_want_is_refused_whatever_it_is(loop):
    """The 2026-11 review's R5a F10. "A step or floor on a want refuses",
    says the reference; the check let step 0 and step = quantity through.
    `want 10kg:10 …` made an indivisible want where `want 10kg …` is
    continuous, the two cleared differently, and their approval blocks were
    the same but for the id. Any step other than the one the bare spelling
    means is refused; spelled as the bare one means, it is the same offer;
    and a want made elsewhere with another step says so when shown."""
    from loopmarket.cli.render import reading_for
    run = loop
    for line in (("want", "10kg:10", "vegetable-box", "45"), ("want", "5:0", "apple", "9"),
                 ("want", "10kg:5", "vegetable-box", "45"), ("want", "2kg..10kg", "vegetable-box", "45")):
        code, out, err = run(*line)
        assert code == 1 and out == "" and "is the give's" in err, line
    run.ok("want", "10kg", "vegetable-box", "45")
    run.ok("want", "10kg:0", "vegetable-box", "45")                  # the bare spelling's own step: the same thing
    run.ok("want", "5", "apple", "9")
    run.ok("want", "5:5", "apple", "9")
    things = [o.thing for o in run.session.book.offers()]
    assert len(things) == 4 and len(set(things)) == 2
    assert reading_for(Thing(("apple",), 10, "kg", step=0), "want") == "10 kg — the point"
    assert reading_for(Thing(("apple",), 5), "want") == "5, indivisible"
    assert "recorded with step 10" in reading_for(Thing(("apple",), 10, "kg", step=10), "want")
    assert "recorded with step 0" in reading_for(Thing(("apple",), 5, step=0), "want")


def test_a_longitude_range_typed_the_long_way_round_is_refused(loop):
    """The 2026-11 review's R5a F2. ontodag reads a longitude range as the
    arc east from its first bound, so `12.6..12.4` is 359.8 degrees wide:
    all the world but the strip the person meant, and the natural slip
    with west longitudes (`-122.3..-122.5`). The give was published with a
    note that read as a small box, never matched by the index, and matched
    by the exact check a want in Japan and not one next door. A place of
    half the circle or more is refused when typed, with the range the
    other way round; a rectangle that really crosses the antimeridian
    stands."""
    run = loop
    for typed, meant in (("41.85..41.95,12.6..12.4", "41.85..41.95,12.4..12.6"),
                         ("37.7..37.8,-122.3..-122.5", "37.7..37.8,-122.5..-122.3")):
        for argv in (("give", "apple", typed, "5"), ("want", "apple", typed, "5"),
                     ("give", "apple", f"geo({typed})", "5"), ("place", "strip", typed)):
            code, out, err = run(*argv)
            assert code == 1 and out == "" and "° wide" in err and meant in err, (argv, err)
    code, _out, err = run("give", "apple", "41.85..41.95,-100..100", "5")          # 200 degrees, typed as meant
    assert code == 1 and "200° wide" in err and "half the circle" in err
    assert list(run.session.book.offers()) == []
    assert "give     apple geo(-17..-16,170..-170)" in run.ok("give", "apple", "-17..-16,170..-170", "5")   # Fiji


def test_a_price_is_a_limit_for_quantities_with_a_unit_too(env, monkeypatch):
    """Question 56, at the prompt: every quantity with a unit is divisible,
    and a loop of such legs skipped the per-node check. Anna gives 10 kg
    she prices at 10 and wants an hour she prices at 5; Ben prices her
    10 kg at 100. The product is 50 and nothing clears, since she would
    hand over twice her own limit; with her hour at 12 it clears."""
    monkeypatch.setenv("LOOP_CATALOGUE", TRIANGLE_OD)
    run = Runner()
    for maker, lines in (("anna", (("give", "10kg", "vegetable-box", "10"), ("want", "1h", "piano-lesson", "5"))),
                         ("ben", (("give", "1h", "piano-lesson", "1"), ("want", "10kg", "vegetable-box", "100")))):
        monkeypatch.setenv("LOOP_MAKER", maker)
        for line in lines:
            run.ok(*line)
    assert run("loops")[0] == 1 and run("clearing")[0] == 1
    monkeypatch.setenv("LOOP_MAKER", "anna")
    run.ok("want", "1h", "piano-lesson", "12")
    assert "cleared" in run.ok("clearing")


def test_no_listing_and_no_error_line_prints_a_key_or_an_rpc_url(loop, monkeypatch):
    """The 2026-11 review's R5b-14, and this repository's own rule: never
    print key material, and never an RPC URL from the configuration, which
    can carry a provider's key. `set` and `status` printed `registry`,
    `beat`, `escrow` and `auction` whole; an unreachable RPC's error line
    carried the URL's path; and `bee_signer` was shown by its last four
    hex digits, sixteen bits of the key."""
    run = loop
    secret = "MY-SECRET-API-KEY"
    rpc = f"https://gnosis.rpc-provider.invalid/v2/{secret}"
    monkeypatch.setenv("LOOP_REGISTRY", f"chain:{rpc}@0xD4379E494a488411D964BebDb210C0bf628d97af")
    run.ok("set", "beat", f"chain:{rpc}@0x4A35ee6e86C266de94134BaD5523A8D7C8fA5cF4")
    run.ok("set", "escrow", f"chain:https://user:{secret}@rpc.example/@0xddDB7276F705671673F0885aEf93B99b890Eb5A9")
    monkeypatch.setenv("BEE_SIGNER", "0x" + "ab" * 30 + "c0de")
    for command in (("set",), ("set", "registry"), ("set", "beat"), ("set", "escrow"), ("set", "bee_signer")):
        out = run.ok(*command)
        assert secret not in out and "c0de" not in out, command
    listing = run.ok("set")
    assert "registry = chain:https://gnosis.rpc-provider.invalid/…@0xD4379E494a488411D964BebDb210C0bf628d97af" in listing
    assert "escrow = chain:https://rpc.example/…@0xddDB7276F705671673F0885aEf93B99b890Eb5A9" in listing
    assert "bee_signer = <hidden>" in listing
    monkeypatch.delenv("BEE_SIGNER")

    def unreachable(session):
        raise OSError(f"HTTPSConnectionPool(host='gnosis.rpc-provider.invalid', port=443): Max retries exceeded "
                      f"with url: /v2/{secret} (Caused by NameResolutionError)")
    monkeypatch.setattr(cli.clients, "_escrow_client", unreachable)
    code, out, err = run("deposit", "--check")
    assert code == 1 and "gnosis.rpc-provider.invalid" in err and secret not in err
    monkeypatch.setattr(cli.stores.Session, "standing", lambda self: (_ for _ in ()).throw(OSError(f"cannot reach {rpc}")))
    code, out, err = run("offers")
    assert secret not in out + err
    out = run.ok("status") if run("status")[0] == 0 else ""
    assert secret not in out
    # a public endpoint with nothing to hide is shown as it is
    monkeypatch.setenv("LOOP_REGISTRY", "chain:https://rpc.gnosischain.com@0xD4379E494a488411D964BebDb210C0bf628d97af")
    assert "registry = chain:https://rpc.gnosischain.com@0xD437" in run.ok("set", "registry")


def test_status_reports_roots_and_settings(loop):
    out = loop.ok("status")
    assert "book = rs:" in out and "catalogue root = (unpinned)" in out
    assert "maker = amara" in out and "now = 2026-09-12T00:00:00Z" in out
    assert "categories = " in out


def test_status_says_what_the_other_commands_say(loop, monkeypatch):
    """`status` printed `maker = (unset)` where the identity in force was
    the key's address, and counted the catalogue's root among its
    categories, one more than `categories` says (the 2026-11 review's D1
    F19)."""
    import loopmarket.sigs
    count = re.search(r"\((\d+) categories in all\)", loop.ok("categories", "--render")).group(1)
    assert f"categories = {count}\n" in loop.ok("status")
    monkeypatch.delenv("LOOP_MAKER")
    assert "maker = (unset)\n" in loop.ok("status")
    monkeypatch.setenv("BEE_SIGNER", "0x" + "11" * 32)
    monkeypatch.setattr(loopmarket.sigs, "maker_address", lambda key: "0x" + "ab" * 20)
    assert f"maker = 0x{'ab' * 20} (bee_signer's address)\n" in loop.ok("status")


def test_set_is_durable_validated_and_fails_closed(env):
    run = Runner()
    code, out, err = run("set", "alias", "x")
    assert code == 1 and "unknown setting: alias" in err
    assert run("set", "confirm", "maybe")[0] == 1
    assert run("set", "terms", "apple(")[0] == 1               # not a term
    assert run("set", "terms", "today..yesterday-ish")[0] == 1  # not a time
    assert run("set", "book", "/plain/path")[0] == 1
    run.ok("set", "valid", "2h")
    run.ok("set", "terms", "home")
    assert cli._read_config() == {"valid": "2h", "terms": "home"}
    assert oct(os.stat(cli._config_path()).st_mode)[-3:] == "600"
    assert run.ok("set", "valid").strip() == "valid = 2h"
    listing = run.ok("set")
    assert "bee_signer = \n" in listing or "bee_signer = <hidden" in listing
    # precedence: env outranks config
    os.environ["LOOP_VALID"] = "1d"
    try:
        assert run.ok("set", "valid").strip() == "valid = 1d"
    finally:
        del os.environ["LOOP_VALID"]


def test_odag_config_is_inherited_for_shared_settings(env, tmp_path, monkeypatch):
    monkeypatch.delenv("BEE_API", raising=False)   # the shell may carry the live node; this test is about precedence below env
    monkeypatch.delenv("LOOP_CATALOGUE")
    odag_home = tmp_path / "odag"
    odag_home.mkdir(exist_ok=True)
    (odag_home / "config").write_text("bee_api = http://bee.local:1633\n"
                                      "store = rs:" + str(tmp_path / "shared") + "\n")
    assert cli._configured("bee_api") == "http://bee.local:1633"
    assert cli._configured("catalogue") == "rs:" + str(tmp_path / "shared")
    cli._write_config({"bee_api": "http://mine:1633"})
    assert cli._configured("bee_api") == "http://mine:1633"


def test_main_global_flags_and_version(env, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == cli.__version__
    with pytest.raises(SystemExit) as exc:
        cli.main(["--maker", "zed", "--confirm", "off", "set", "maker"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == "maker = zed"
    with pytest.raises(SystemExit) as exc:
        cli.main(["--maker"])
    assert exc.value.code == 2


def test_every_advertised_flag_is_accepted(env, capsys):
    # `loop help` prints a flag for every setting; each must be one `main`
    # accepts (30 were not, until 2026-10-09).
    for key, setting in cli._SETTINGS.items():
        if setting.flag and "/" not in setting.flag:
            assert setting.flag.split()[0] in cli._GLOBAL_FLAGS, key
    with pytest.raises(SystemExit) as exc:
        cli.main(["--trust", "0xabc", "set", "trust"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == "trust = 0xabc"


def test_retract_takes_my_book_off_the_registry(tmp_path, env, monkeypatch):
    """`loop retract` (Peter, 2026-10-11): announcing had no way back from
    the command line. After it, readers of the registry no longer fold my
    book; with nothing standing it refuses rather than send a transaction."""
    monkeypatch.setenv("LOOP_REGISTRY", f"file:{tmp_path / 'registry'}")
    for maker in ("amara", "bruno"):
        monkeypatch.setenv("LOOP_MAKER", maker)
        monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / maker}")
        run = Runner()
        run.ok("give", "piano-lesson" if maker == "amara" else "apple", "5")
        run.ok("announce")
    assert len(run.ok("offers", "--raw").splitlines()) == 2       # bruno folds amara's book
    monkeypatch.setenv("LOOP_MAKER", "amara")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'amara'}")
    out = Runner().ok("retract")
    assert out.startswith("retracted amara rs:") and out.rstrip().endswith("(maker)")
    code, _, err = Runner()("retract")
    assert code == 1 and "nothing to retract: amara has no standing announcement" in err
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'bruno'}")
    run = Runner()
    assert [l.split()[0] for l in run.ok("announced").splitlines()] == ["bruno"]
    assert len(run.ok("offers", "--raw").splitlines()) == 1       # amara's book is not folded


def test_the_version_loop_prints_is_the_packages():
    """`loop --version` printed 0.14.5 from 0.15.0 to 0.16.1: the string in
    `__init__.py` was not bumped with pyproject.toml."""
    import tomllib
    import loopmarket
    root = os.path.join(os.path.dirname(__file__), "..")
    with open(os.path.join(root, "pyproject.toml"), "rb") as fh:
        assert loopmarket.__version__ == tomllib.load(fh)["project"]["version"]


def test_help_starts_with_the_user_guide(env):
    """Peter, 2026-10-11: the help page starts with a link to the User
    Guide, the place that explains what the commands below are for."""
    first = Runner().ok("help").splitlines()[0]
    assert first == "User Guide: https://github.com/petfold/loopmarket/blob/main/docs/USER-GUIDE.md"


def test_help_lists_every_setting_under_its_name_and_flag(env):
    """One row a setting, padded for a short name and a short flag: half
    the flags ran into their text (`--arbitrator ADDRESSthe arbitrator my
    gives name`) and most rows ran off the screen (the 2026-11 review's D1
    F14). A setting is its name and flag on one line, its text wrapped
    under them."""
    lines = Runner().ok("help").splitlines()
    table = lines[next(i for i, line in enumerate(lines) if line.startswith("Settings (")) + 1:]
    assert max(len(line) for line in table) <= 80
    heads = [i for i, line in enumerate(table) if not line.startswith("      ")]
    assert [table[i].split()[0] for i in heads] == sorted(cli._SETTINGS)
    for i, end in zip(heads, heads[1:] + [len(table)]):
        name, flag = table[i].split(None, 1)
        s = cli._SETTINGS[name]
        assert table[i].startswith(f"  {name}  ") and flag == s.flag
        assert " ".join(line.strip() for line in table[i + 1:end]) == " ".join(s.help.split())


def test_set_catalogue_keeps_the_store_from_any_directory(env, tmp_path, monkeypatch):
    """`set catalogue market.od` wrote the words as typed, and the config
    is read from every directory: from the next one the catalogue was
    another file or none, empty without a word, and a give answered
    `unknown category` (the 2026-11 review's D1 F15). The config holds the
    store, as ontodag's own does."""
    monkeypatch.delenv("LOOP_CATALOGUE")
    work = tmp_path / "work"
    work.mkdir()
    write_od(work / "market.od", CATALOGUE)
    monkeypatch.chdir(work)
    code, out, err = Runner()("set", "catalogue", "market.od")
    assert code == 0 and err == ""
    assert cli._read_config()["catalogue"] == str(work / "market.od")
    monkeypatch.chdir(tmp_path)
    assert Runner().ok("give", "apple", "5")
    # a record store's path too; a name on Swarm is no path
    Runner().ok("set", "catalogue", "rs:work/store")
    assert cli._read_config()["catalogue"] == f"rs:{tmp_path / 'work' / 'store'}"
    Runner().ok("set", "catalogue", "swarm:market")
    assert cli._read_config()["catalogue"] == "swarm:market"
    # and a store that is not there is said: a mistyped name was an empty catalogue
    code, out, err = Runner()("set", "catalogue", "work/markte.od")
    assert code == 0 and f"nothing at {work / 'markte.od'}" in err
    Runner().ok("set", "catalogue", "")
    assert cli._read_config()["catalogue"] == ""
    # every other setting that holds a path: from the next directory a
    # book kept as `rs:book` was a new and empty one
    run = Runner()
    run.ok("set", "book", "rs:work/book")
    run.ok("set", "peers", "rs:work/theirs, swarm:loop@0xabc")
    run.ok("set", "registry", "file:work/announced.jsonl")
    run.ok("set", "registers", "0xabc=rs:work/register")
    cfg = cli._read_config()
    assert cfg["book"] == f"rs:{work / 'book'}" and cfg["peers"] == f"rs:{work / 'theirs'},swarm:loop@0xabc"
    assert cfg["registry"] == f"file:{work / 'announced.jsonl'}"
    assert cfg["registers"] == f"0xabc=rs:{work / 'register'}"
    for key in ("registry", "peers"):
        run.ok("set", key, "none" if key == "registry" else "")


def test_batch_skips_comments_and_reports_shell_errors(env):
    run = Runner()
    code, out, err = run.batch("# a comment\n\nset maker bruno\ngive 'unbalanced\nset maker amara\n")
    assert code == 1 and "No closing quotation" in err and "stopped at line 4" in err
    assert cli._read_config()["maker"] == "bruno"       # the comment and the blank line were passed over


def test_a_batch_stops_at_the_first_line_that_fails(env, monkeypatch):
    """Question 61 (the 2026-11 review's R5b-17), decided 2026-12-03. A
    batch ran every line and exited with its last command's code: a line
    that failed in the middle was invisible to whoever called the script,
    and the lines after it published on a state the script did not intend.
    It stops at the first line that fails, says which, and exits with that
    line's code. A command's own 1 is its answer ("none"), no failure: the
    batch goes on, and with no failure the code is the last command's. At
    the prompt a person reads the error and types the next line."""
    from types import SimpleNamespace
    from loopmarket import beat as beat_module
    things = lambda: sorted(r.split("\t")[4] for r in Runner().ok("offers", "--raw").splitlines())   # noqa: E731
    code, _out, err = Runner().batch("# two gives\n\ngive durian 5\ngive apple 5\n")
    assert code == 1 and "durian" in err and "stopped at line 3" in err, err
    assert things() == []                                   # the give after the refused one is not published
    code, _out, err = Runner().batch("frobnicate\ngive apple 5\n")
    assert code == 2 and "stopped at line 1" in err and things() == []     # a line that does not parse

    code, _out, err = Runner().batch("loops\ngive apple 5\n")
    assert code == 0 and "stopped" not in err and things() == ["apple"]    # "none" in the middle: an answer
    code, _out, err = Runner().batch("set maker amara\nloops\n")
    assert code == 1 and "stopped" not in err               # and at the end, the batch's own answer

    # A command that ends with 2 did its act in part, and says what is
    # missing: here a finalized beat whose loop record no book holds.
    monkeypatch.setenv("LOOP_BEAT", "chain:test@0x" + "be" * 20)
    monkeypatch.setenv("LOOP_ESCROW", "chain:test@0x" + "ee" * 20)
    beat = SimpleNamespace(beat=lambda n: {"beat": n, "cancelled": False, "finalized": True, "fills": 2,
                                           "book_root": "00" * 32, "submitter": "0x" + "11" * 20})
    monkeypatch.setattr(cli.clients, "_beat_client", lambda session: beat)
    monkeypatch.setattr(beat_module, "find_evidence", lambda state, books, **kw: None)
    code, _out, err = Runner().batch("finalize 1\nset maker chen\n")
    assert code == 2 and "nothing reserved" in err and "stopped at line 1" in err, err
    assert cli._read_config().get("maker") == "amara"
    for var in ("LOOP_BEAT", "LOOP_ESCROW"):
        monkeypatch.delenv(var)

    typed = iter(["give durian 5", "give fruit 7"])

    def answer(prompt):
        try:
            return next(typed)
        except StopIteration:
            raise EOFError from None
    monkeypatch.setattr("builtins.input", answer)
    assert cli.run_stream(Runner().session, None, True) == 0
    assert things() == ["apple", "fruit"]                   # the prompt went on after the refused line


def test_peers_fold_into_every_answer_and_clear_rebases(env, tmp_path, monkeypatch):
    """`peers`: read-only books folded into offers/matches/loops; `clear`
    first re-bases my book on the fold (P1 §1's clearing pattern)."""
    monkeypatch.setenv("LOOP_CATALOGUE", TRIANGLE_OD)
    amara = Runner()
    amara.ok("place", "home", "41.90,12.50±5km")
    amara.ok("give", "piano-lesson", "home", "100")
    amara.ok("want", "produce", "local", "weekly", "home", "104")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'bruno'}")
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    bruno = Runner()
    bruno.ok("give", "vegetable-box", "home", "50")
    bruno.ok("want", "bicycle-repair", "home", "52")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'chen'}")
    monkeypatch.setenv("LOOP_MAKER", "chen")
    chen = Runner()
    chen.ok("give", "bicycle-repair", "home", "80")
    chen.ok("want", "music-lesson", "home", "83")
    assert chen("loops")[0] == 1                       # alone, nothing
    monkeypatch.setenv("LOOP_PEERS", f"rs:{tmp_path / 'book'},rs:{tmp_path / 'bruno'}")
    assert len(chen.ok("offers", "--raw").splitlines()) == 6
    assert chen("loops")[0] == 0
    code, out, err = chen("clearing")
    assert code == 0 and "cleared" in out and "re-based on the fold" in err
    assert "filled 6" in chen.ok("status")
    # a bad peer spec is refused at set time
    assert chen("set", "peers", "/no/scheme")[0] == 1


# ---------------------------------------------------------------- composed wants (cli.md §13)

def test_plus_separates_parts_of_a_want_and_nothing_else():
    c = cli.parse_want_line(["ticket", "hamlet", "+", "2", "transport", "from(home)", "60"])
    assert isinstance(c, cli.Composed) and c.price == 60
    assert [p.concepts for p in c.parts] == [("ticket", "hamlet"),
                                             ("transport", "from(home)")]
    assert c.parts[1].qty == 2 and c.parts[1].heads == {}
    assert c.parts[0].price is None and c.parts[1].price is None
    # a line without `+` is an ordinary want
    assert isinstance(cli.parse_want_line(["ticket", "60"]), cli.Parsed)
    with pytest.raises(ValueError, match="parts carry no prices"):
        cli.parse_want_line(["ticket", "5", "+", "transport", "60"])
    with pytest.raises(ValueError, match="no validity of its own"):
        cli.parse_want_line(["ticket", "valid(2h)", "+", "transport", "60"])
    with pytest.raises(ValueError, match="empty part"):
        cli.parse_want_line(["ticket", "+", "+", "transport", "60"])
    with pytest.raises(ValueError, match="want.*only"):
        cli.parse_offer_tokens(["bicycle", "+", "helmet", "900"])


@pytest.fixture
def stage(env, tmp_path, monkeypatch):
    """A catalogue with role heads, two places, and the maker amara."""
    _od_with_prelude(tmp_path / "stage.od",
                     [("from", ["geo"]), ("to", ["geo"]),
                      ("theatre-ticket", []), ("hamlet", ["theatre-ticket"]),
                      ("transport", []), ("person", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "stage.od"))
    monkeypatch.setenv("LOOP_TERMS", "home")     # the default place
    run = Runner()
    run.ok("place", "home", "41.90,12.50±5km")
    run.ok("place", "venue", "41.901,12.506±100m")
    return run


TICKET = ["theatre-ticket", "hamlet",
          "time(2026-10-05T19:00:00Z..2026-10-05T22:00:00Z)", "venue"]
RIDE = ["transport", "person", "from(home)", "to(venue)",
        "time(2026-10-05T17:00:00Z..2026-10-05T19:00:00Z)"]


def test_drafts_named_numbered_canonical_and_never_in_the_book(stage):
    home = square('41.90,12.50±5000m')
    venue = square('41.901,12.506±100m')
    out = stage.ok("draft", "ticket", "want", *TICKET)
    assert out.startswith(f"ticket  want geo({venue}) hamlet theatre-ticket "
                          "time(2026-10-05T19:00:00Z..2026-10-05T22:00:00Z)")
    stage.ok("draft", "ride", "want", *RIDE)
    stage.ok("draft", "want", "hamlet", "5")                # unnamed, priced
    listing = stage.ok("drafts")
    assert f"ride  want from({home}) geo({home}) person time(" in listing
    assert "   typed ride want transport person from(home) to(venue)" in listing
    assert f"   note  from(home) → from({home})" in listing   # a private place
    assert re.search(r"^3  want geo\(.*\) hamlet 5$", listing, re.M)  # price last
    assert stage.ok("mine", "--raw") == "" and stage.ok("offers", "--raw") == ""
    assert os.path.exists(os.path.join(os.environ["LOOP_HOME"], "drafts"))
    # the canonical line re-parses to the same window and place
    line = listing.splitlines()[0].split(" ", 3)[3].split()
    out = stage.ok("want", *line, "5")
    assert (f"want     geo({venue}) hamlet theatre-ticket "
            "time(2026-10-05T19:00:00Z..2026-10-05T22:00:00Z)") in out
    # re-drafting a name replaces it and keeps its number
    stage.ok("draft", "ticket", "want", "hamlet", "venue")
    assert stage.ok("drafts").startswith(f"ticket  want geo({venue}) hamlet")
    # names: not `+`, not numbers (a leading verb starts an unnamed draft)
    for bad in ("+", "7"):
        assert "cannot name a draft" in stage("draft", bad, "want", "hamlet")[2]
    assert "unknown category: want" in stage("draft", "want", "want", "hamlet")[2]
    assert "a draft has no validity" in stage("draft", "want", "hamlet", "valid(2h)")[2]
    stage.ok("draft", "want", "hamlet")
    assert f"\n4  want geo({home}) hamlet" in stage.ok("drafts")
    # discard by name and number; discard alone empties
    stage.ok("discard", "ticket", "4")
    names = [l.split()[0] for l in stage.ok("drafts").splitlines() if not l.startswith(" ")]
    assert names == ["ride", "3"]
    code, out, err = stage("discard")
    assert code == 0 and err.strip() == "2 discarded" and stage("drafts")[0] == 1


def test_a_draft_keeps_a_decimal_price_and_a_failed_write_keeps_the_drafts(env, monkeypatch):
    """The 2026-11 review's R5a F4. A price such as 12.5 is exact once
    read, a `Fraction`, which the drafts file could not hold as a number:
    `draft NAME want ... 12.5` raised `TypeError`, and since the file had
    been opened for writing first, every draft sorted after the failing
    one was gone. The price is kept as the record spells a number, and the
    file is replaced whole or not at all."""
    import json
    run = Runner()
    run.ok("draft", "a", "want", "piano-lesson", "12")
    out = run.ok("draft", "b", "want", "music-lesson", "12.5")
    assert out.strip() == "b  want music-lesson 12.5"
    run.ok("draft", "c", "want", "piano-lesson", "0.1")
    run.ok("draft", "a", "want", "piano-lesson", "7.25")              # the first name again, a decimal price
    assert [line for line in run.ok("drafts").splitlines() if not line.startswith(" ")] == [
        "a  want piano-lesson 7.25", "b  want music-lesson 12.5", "c  want piano-lesson 0.1"]
    with open(cli.drafts._drafts_path(), encoding="utf-8") as fh:
        assert [json.loads(line)["price"] for line in fh] == ["29/4", "25/2", "1/10"]
    out = run.ok("offer", "b")
    assert "price    12.5 (" in out
    # a write that fails half way leaves the file as it was
    before = open(cli.drafts._drafts_path(), encoding="utf-8").read()
    monkeypatch.setattr(cli.settings.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    assert run("draft", "d", "want", "piano-lesson", "3")[0] == 1
    assert open(cli.drafts._drafts_path(), encoding="utf-8").read() == before
    assert [name for name in os.listdir(os.path.dirname(cli.drafts._drafts_path())) if name.endswith(".tmp")] == []


def test_watch_reads_a_seen_file_that_was_cut_short_as_empty(loop):
    """The 2026-11 review's R5b-24. `watch` keeps what it has reported in
    a small file, written in place: cut short (a kill between the open and
    the write), it made every later pass fail with "Expecting value" until
    someone removed it. It is now written whole or not at all, and one that
    does not read is taken as empty, with a line saying so."""
    run = loop
    run.ok("give", "piano-lesson", "home", "100")
    os.makedirs(os.path.dirname(cli.watch._seen_path()), exist_ok=True)
    for damaged in ("", "{", "[]", '{"fills": 5}'):
        with open(cli.watch._seen_path(), "w", encoding="utf-8") as fh:
            fh.write(damaged)
        code, _out, err = run("watch", "--once")
        assert code in (0, 1) and "does not read" in err and "Expecting value" not in err
        assert run("watch", "--once")[2] == ""                  # and the next pass finds a whole file


def test_plus_between_drafts_composes_and_offer_publishes_the_v4_want(stage, monkeypatch):
    stage.ok("draft", "ticket", "want", *TICKET)
    stage.ok("draft", "ride", "want", *RIDE)
    out = stage.ok("draft", "evening", "ticket", "+", "ride")
    assert out.startswith("evening  want geo(") and " + from(" in out
    assert "   typed evening ticket + ride" in stage.ok("drafts")
    assert "   note  part 2: from(home) →" in stage.ok("drafts")
    # composition flattens
    stage.ok("draft", "seat", "want", "person", "transport", "home")
    out = stage.ok("draft", "night", "evening", "+", "seat")
    assert out.count(" + ") == 2
    # a copy keeps its parts (and its price, if any)
    stage.ok("draft", "ticket2", "ticket")
    assert stage.ok("drafts").count("ticket2  want geo(") == 1
    # offering the composed draft renders every part and publishes the one
    # v4 want (since 2026-09-14); the draft is consumed
    out = stage.ok("offer", "night", "60")
    assert out.startswith("want     hamlet theatre-ticket + ")
    assert "  part 1   geo(" in out and " hamlet theatre-ticket" in out
    assert "  part 3   geo(" in out and " person transport" in out
    assert "price    60 (the lot, on amara's scale; split across the parts" in out
    assert "note     part 2: from(home) →" in out
    oid = out.strip().splitlines()[-1]
    assert re.fullmatch(r"[0-9a-f]{64}", oid) and "v4" in out
    assert "night  want" not in stage.ok("drafts")                 # consumed
    shown = stage.ok("show", oid[:12])
    assert "  part 3   " in shown and "price    60 (the lot" in shown
    stage.ok("draft", "night2", "evening", "+", "seat")
    assert "needs its price" in stage("offer", "night2")[2]
    # parts carry no prices; gives do not compose; one maker
    stage.ok("draft", "priced", "want", "hamlet", "venue", "20")
    assert "carries a price" in stage("draft", "x", "priced", "+", "ride")[2]
    stage.ok("draft", "kit", "give", "hamlet", "venue", "9")
    assert "is a give: composition is want-side only" in stage("draft", "x", "kit", "+", "ride")[2]
    assert "joined as A + B" in stage("draft", "x", "+", "ride")[2]
    assert "no such draft: nope" in stage("draft", "x", "nope", "+", "ride")[2]
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    assert "was drafted as amara" in stage("offer", "priced")[2]
    assert "was drafted as amara" in stage("draft", "y", "ticket", "+", "ride")[2]
    monkeypatch.setenv("LOOP_MAKER", "amara")
    assert len(stage.ok("mine", "--raw").splitlines()) == 1        # the composed want


def test_offer_publishes_a_simple_draft_and_removes_it(stage):
    stage.ok("draft", "ticket", "want", *TICKET)                  # unpriced
    stage.ok("draft", "seat", "want", "person", "transport", "home", "20")
    # an unpriced draft needs a price at offer (or the price memory)
    assert "no price, and no earlier want" in stage("offer", "ticket")[2]
    out = stage.ok("offer", "ticket", "45")
    oid = out.strip().splitlines()[-1]
    assert re.fullmatch(r"[0-9a-f]{64}", oid) and "price    45" in out
    assert "ticket  want" not in stage.ok("drafts")                  # consumed
    # a priced draft offers as is; a given price shows in the block instead
    out = stage.ok("offer", "seat", "25")
    assert "price    25" in out and stage("drafts")[0] == 1
    rows = stage.ok("mine", "--raw").splitlines()
    assert len(rows) == 2
    # the price memory serves a later unpriced draft of the same thing
    stage.ok("draft", "again", "want", *TICKET)
    out = stage.ok("offer", "again")
    assert "price    45" in out and "reused: unit price 45/unit" in out
    assert "offer NAME [PRICE]" in stage("offer")[2]
    assert "no such draft: zzz" in stage("offer", "zzz", "5")[2]


def test_one_line_composed_want_is_the_same_block(stage):
    out = stage.ok("want", *TICKET, "+", *RIDE, "60")
    assert out.startswith("want     hamlet theatre-ticket + ")
    assert "  part 2   from(" in out and "price    60" in out
    assert stage("drafts")[0] == 1                       # the line staged nothing
    assert len(stage.ok("mine", "--raw").splitlines()) == 1    # it published
    # a coordinate literal is the spelling `place` takes: the square that
    # many metres either way, in ontodag's bounds, is what the offer says
    out = stage.ok("want", "hamlet", "41.95,12.6±2km", "5")
    cell = square('41.95,12.6±2000m')
    assert f"want     geo({cell}) hamlet" in out
    assert f"note     41.95,12.6±2km → geo({cell})" in out


def test_a_composed_want_takes_its_nonce_from_the_sessions_clock(stage, tmp_path, monkeypatch):
    """Under a set clock the same line makes the same offer: a simple
    offer's nonce is the session's clock and the count of the maker's
    offers. A composed want took the wall clock, so a script's ids changed
    with every run (the 2026-11 review's D1 F12)."""
    line = ["want", *TICKET, "+", *RIDE, "60"]
    first = stage.ok(*line).strip().splitlines()[-1]
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'again'}")
    again = Runner()
    assert again.ok(*line).strip().splitlines()[-1] == first
    assert again.session.book.get(first).nonce == NOW * 1000
    # and the same line a second time is another offer, as for a simple one
    second = again.ok(*line).strip().splitlines()[-1]
    assert second != first and again.session.book.get(second).nonce == NOW * 1000 + 1


def test_clearing_is_the_verb_and_clear_its_alias(loop):
    assert loop("clearing")[0] == 1 and loop("clear")[0] == 1
    assert "loop clearing" in loop.ok("help") and "loop clear " not in loop.ok("help")


def test_offer_line_is_pythons_offer_literal(loop):
    o = cli.offer_from_line("want 2kg apple home time(2026-10-01..2026-10-03) 9",
                            loop.session)
    assert o.kind == "want" and o.thing.qty == 2 and o.tokens.amount == 9
    line = cli.line_for(o)
    home = square('41.90,12.50±5000m')
    assert line.startswith(f"want 2kg apple geo({home}) "
                           f"time(2026-10-01T00:00:00Z..2026-10-03T23:59:59Z) valid(")
    assert line.endswith(" 9")
    again = cli.offer_from_line(line, loop.session)
    assert cli.line_for(again) == line
    assert again.thing == o.thing and again.valid == o.valid and again.v == 4
    assert loop.ok("mine", "--raw") == ""                # a literal publishes nothing
    with pytest.raises(ValueError, match="starts with give or want"):
        cli.offer_from_line("apple 5", loop.session)
    composed = cli.offer_from_line("want apple home + 2kg apple home 9", loop.session)
    assert composed.composed and len(composed.parts) == 2 and composed.tokens.amount == 9
    assert cli.line_for(composed).startswith("want apple geo(") and " + 2kg apple geo(" in cli.line_for(composed)
    again = cli.offer_from_line(cli.line_for(composed), loop.session)
    assert again.wants == composed.wants and again.valid == composed.valid


def test_an_operator_argument_spans_tokens_and_matches_reversed(env, tmp_path, monkeypatch):
    """`give transport(small-item mass(..8kg)) from(geo(…)) to(geo(…))`: the
    line splits on spaces, the tokens rejoin while a parenthesis is open,
    the constituents are stored sorted (one offer id, U2), and the wanter
    who names the bicycle matches the courier who names the class — the
    argument is the courier's want (Peter, 2026-09-13)."""
    _od_with_prelude(tmp_path / "city.od",
                     [("operator", []), ("graph-dimension", ["dimension"]),
                      ("transport", ["graph-dimension", "operator"]),
                      ("operator-input", []), ("operator-output", []),
                      ("from", ["geo", "operator-input"]),
                      ("to", ["geo", "operator-output"]),
                      ("small-item", []), ("bicycle", ["small-item"]),
                      ("piano", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "city.od"))
    run = Runner()
    out = run.ok("give", "transport(small-item", "mass(..8000g))", "from(geo(48.1..48.3,16.1..16.3))", "to(geo(48.1..48.3,16.1..16.3))", "5")
    assert "transport(mass(..8kg) small-item)" in out   # the catalogue's spelling, constituents included
    code, out, err = run("give", "transport(small-item", "5")
    assert code == 1 and "unbalanced" in err
    code, out, err = run("give", "transport(unicorn)", "from(geo(48.1..48.3,16.1..16.3))", "to(geo(48.1..48.3,16.1..16.3))", "5")
    assert code == 1 and "'unicorn' is neither a category" in err   # ontodag's reason; fails closed, U7
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    run.ok("want", "transport(bicycle mass(5kg))", "from(geo(48.2..48.25,16.2..16.25))", "to(geo(48.12..48.15,16.12..16.15))", "6")
    out = run.ok("matches")
    assert "amara gives from(48.1..48.3,16.1..16.3) to(48.1..48.3,16.1..16.3) transport(mass(..8kg) small-item) to bruno" in out
    monkeypatch.setenv("LOOP_MAKER", "chen")
    run.ok("want", "transport(piano)", "from(geo(48.2..48.25,16.2..16.25))", "to(geo(48.12..48.15,16.12..16.15))", "6")
    assert "chen" not in run.ok("matches")                  # the courier takes no pianos


def test_announced_books_are_the_read_path(env, tmp_path, monkeypatch):
    """Three makers, three `rs:` books, one file registry: each announces
    their book, and every session's fold is the announced set folded under
    the U8 admission rules — no `peers`, no aggregator trusted. The triangle
    clears from any of them; `fold` prints the root all agree on."""
    registry = f"file:{tmp_path / 'registry'}"
    monkeypatch.setenv("LOOP_REGISTRY", registry)
    roots = {}
    for maker, line in (("amara", ("give", "piano-lesson", "100")),
                        ("bruno", ("give", "vegetable-box", "50")),
                        ("chen", ("give", "bicycle-repair", "80"))):
        monkeypatch.setenv("LOOP_MAKER", maker)
        monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / maker}")
        run = Runner()
        run.ok(*line)
        out = run.ok("announce")
        assert out.startswith(f"announced {maker} rs:")
    monkeypatch.setenv("LOOP_MAKER", "amara"); monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'amara'}")
    run = Runner()
    run.ok("want", "produce", "104")
    monkeypatch.setenv("LOOP_MAKER", "bruno"); monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'bruno'}")
    Runner().ok("want", "bicycle-repair", "52")
    monkeypatch.setenv("LOOP_MAKER", "chen"); monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'chen'}")
    run = Runner()
    run.ok("want", "music-lesson", "83")
    listed = run.ok("announced").splitlines()
    assert [l.split()[0] for l in listed] == ["amara", "bruno", "chen"]
    assert len(run.ok("offers", "--raw").splitlines()) == 6      # the fold sees every book
    for maker in ("amara", "bruno", "chen"):
        monkeypatch.setenv("LOOP_MAKER", maker); monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / maker}")
        roots[maker] = Runner().ok("fold")
    assert len(set(roots.values())) == 1 and roots["amara"].startswith("book root ")
    out = run.ok("loops")
    assert "surplus" in out
    # a register's book is announced under its own role, and is never folded as offers
    monkeypatch.setenv("LOOP_MAKER", "chamber"); monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'chamber'}")
    run = Runner()
    run.ok("register", "heartbeat")
    assert run.ok("announce", "--role", "register").startswith("announced chamber rs:")
    assert any(l.split()[0] == "chamber" and l.split()[-1] == "register" for l in run.ok("announced").splitlines())
    assert "registry = file:" in run.ok("status")
    # the registry is the channel: a book a stranger writes into the file
    # under another maker's name is folded as THAT owner's, so its offers
    # signed by nobody and spoken for someone else are refused (U8)
    from loopmarket.announce import open_announcements
    stranger = OfferRegistry(cli._open_book(f"rs:{tmp_path / 'stranger'}").store)
    stranger.publish(give("amara", Thing(("apple",)), 1, valid=TimeWindow(0)))
    stranger.commit()
    open_announcements(registry).announce(f"rs:{tmp_path / 'stranger'}", owner="mallory")
    assert len(run.ok("offers", "--raw").splitlines()) == 6      # mallory's forged amara offer is not in


def test_the_fold_rejects_an_invented_loop_and_says_why(env, tmp_path, monkeypatch):
    """Review item 9 (decided by Peter 2026-10-10): every session's fold
    re-checks each loop of an announced clearing book against the maker
    books, under its own catalogue, as clearing would. A clearing book
    anyone announces with an invented loop — amara's piano lesson filling
    bruno's bicycle-repair want — hides nothing, and `loop fold` says what
    it rejected and why."""
    registry = f"file:{tmp_path / 'registry'}"
    monkeypatch.setenv("LOOP_REGISTRY", registry)
    monkeypatch.setenv("LOOP_CATALOGUE", TRIANGLE_OD)
    ids = {}
    for maker, lines in (("amara", (("give", "piano-lesson", "100"), ("want", "produce", "local", "weekly", "104"))),
                         ("bruno", (("give", "vegetable-box", "50"), ("want", "bicycle-repair", "52"))),
                         ("chen", (("give", "bicycle-repair", "80"), ("want", "music-lesson", "83")))):
        monkeypatch.setenv("LOOP_MAKER", maker)
        monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / maker}")
        run = Runner()
        for line in lines:
            ids[(maker, line[0])] = run.ok(*line).strip().splitlines()[-1]
        run.ok("announce")
    from loopmarket.announce import open_announcements
    piano, wanted, lid = ids[("amara", "give")], ids[("bruno", "want")], "ab" * 32
    fake = cli._open_book(f"rs:{tmp_path / 'mallory'}")
    fake.mark_filled({wanted: {"loop": lid, "gives": [{"offer": piano, "qty": "1"}]},
                      piano: {"loop": lid, "qty": "1"}}, lid,
                     {"v": 1, "loop_id": lid, "found_at": NOW,
                      "legs": [{"give": piano, "gives": [piano], "taken": ["1"], "want": wanted}]})
    fake.commit()
    open_announcements(registry).announce(f"rs:{tmp_path / 'mallory'}", "clearing", owner="mallory")
    run = Runner()
    assert len(run.ok("offers", "--raw").splitlines()) == 6          # it hides nothing
    code, out, err = run("fold")
    assert code == 0 and f"rejected mallory loop/{lid}: leg fails re-verification" in err
    assert "surplus" in run.ok("loops")                               # the real loop is still there


def _three_makers_announced(tmp_path, monkeypatch):
    """Amara, Bruno and Chen each in an `rs:` book of their own, the
    triangle's six offers, every book announced on a file registry."""
    monkeypatch.setenv("LOOP_REGISTRY", f"file:{tmp_path / 'registry'}")
    monkeypatch.setenv("LOOP_CATALOGUE", TRIANGLE_OD)
    for maker, lines in (("amara", (("give", "piano-lesson", "100"), ("want", "produce", "local", "weekly", "104"))),
                         ("bruno", (("give", "vegetable-box", "50"), ("want", "bicycle-repair", "52"))),
                         ("chen", (("give", "bicycle-repair", "80"), ("want", "music-lesson", "83")))):
        monkeypatch.setenv("LOOP_MAKER", maker)
        monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / maker}")
        run = Runner()
        for line in lines:
            run.ok(*line)
        run.ok("announce")


def test_a_maker_sees_the_loop_that_cleared_its_own_offers(env, tmp_path, monkeypatch):
    """A clearing house clears the three makers' triangle in a book of its
    own and announces it. Every reader's fold re-checks that loop against
    the maker books, and a maker's own book is one of them: left out of
    the re-check, each of the three found the loop over its offers
    rejected ("in no maker book") and its offers still open, while a
    stranger saw them filled, so the parties were the ones who never
    heard."""
    _three_makers_announced(tmp_path, monkeypatch)
    monkeypatch.setenv("LOOP_MAKER", "house")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'house'}")
    monkeypatch.setenv("LOOP_PEERS", ",".join(f"rs:{tmp_path / m}" for m in ("amara", "bruno", "chen")))
    house = Runner()
    assert "cleared" in house.ok("clearing")
    house.ok("announce", "--role", "clearing")
    monkeypatch.delenv("LOOP_PEERS")
    for reader in ("dana", "amara", "bruno", "chen"):
        monkeypatch.setenv("LOOP_MAKER", reader)
        monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / reader}")
        run = Runner()
        code, _out, err = run("fold")
        assert code == 0 and "rejected" not in err, reader
        assert run.ok("offers", "--raw") == "", reader                 # all six filled, for a party too
        if reader != "dana":
            assert len([row for row in run.ok("watch", "--once").splitlines() if row.startswith("filled")]) == 2


def test_rival_clearing_books_are_recorded_under_a_chain_and_a_line_without_one(env, tmp_path, monkeypatch):
    """Question 25 through the command line (the 2026-11 review's R5b-2).
    Two announced clearing books each hold a valid loop over Bruno's
    offers: the triangle, and a pair with Dana. Under a chain the fold
    records them as rivals and goes on; it committed the folded book with
    the plain U11 check first, so every folding command of every reader
    ended in a traceback. Without a chain the fold fails, as decided, and
    says so in one line."""
    from fractions import Fraction
    _three_makers_announced(tmp_path, monkeypatch)
    monkeypatch.setenv("LOOP_MAKER", "dana")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'dana'}")
    dana = Runner()
    dana.ok("give", "bicycle-repair", "40")
    dana.ok("want", "vegetable-box", "60")
    dana.ok("announce")
    for house, makers in (("house1", ("amara", "bruno", "chen")), ("house2", ("bruno", "dana"))):
        monkeypatch.setenv("LOOP_MAKER", house)
        monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / house}")
        monkeypatch.setenv("LOOP_PEERS", ",".join(f"rs:{tmp_path / m}" for m in makers))
        monkeypatch.setenv("LOOP_REGISTRY", "none")
        assert "cleared" in Runner().ok("clearing")
        monkeypatch.delenv("LOOP_PEERS")
        monkeypatch.setenv("LOOP_REGISTRY", f"file:{tmp_path / 'registry'}")
        Runner().ok("announce", "--role", "clearing")
    monkeypatch.setenv("LOOP_MAKER", "reader")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'reader'}")
    code, out, err = Runner()("fold")                                   # no chain: U11 fails the fold, in a line
    assert code == 1 and out == "" and err.startswith("loop: the books do not fold: ") and "U11" in err
    assert Runner()("offers", "--raw")[0] == 1

    class Chain:                                                        # nothing finalized yet
        def filled(self, offer_id):
            return Fraction(0)

        def beats(self):
            return []

        def pending_fills(self, beat):
            return []
    monkeypatch.setenv("LOOP_BEAT", "chain:test@0x" + "be" * 20)
    monkeypatch.setattr(cli.clients, "_beat_client", lambda session: Chain())
    run = Runner()
    code, out, err = run("fold")
    assert code == 0 and out.startswith("book root ")
    rivals = [line for line in err.splitlines() if line.startswith("rival ")]
    assert len(rivals) == 2 and all("house1" in line and "house2" in line and "the chain decides" in line
                                    for line in rivals)
    assert "rejected" not in err
    assert len(run.ok("offers", "--raw").splitlines()) == 8             # the chain has recorded nothing: all open
    assert run("watch", "--once")[0] in (0, 1)                          # a reader with no offers: no traceback


def test_an_offer_filled_in_another_book_is_filled_for_its_maker_too(env, tmp_path, monkeypatch):
    """The 2026-11 review's R5a F5. A cleared offer's fill is in the
    clearing's book or on the chain, never in its maker's. `withdraw`,
    `option` and `mine` asked my own book alone: for a give another book
    had cleared, `show` said filled and `mine` said open, `withdraw` wrote
    the tombstone and `option` wrote an option on it. They ask the fold
    now, as `show` does."""
    _od_with_prelude(tmp_path / "town.od", [("apple", []), ("bicycle-repair", []), ("graph-dimension", ["dimension"]),
                                            ("option", ["graph-dimension"])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "town.od"))
    a, b = f"rs:{tmp_path / 'a'}", f"rs:{tmp_path / 'b'}"

    def session(maker, book, peers):
        monkeypatch.setenv("LOOP_MAKER", maker)
        monkeypatch.setenv("LOOP_BOOK", book)
        monkeypatch.setenv("LOOP_PEERS", peers)
        return Runner()

    amara = session("amara", a, "")
    given = amara.ok("give", "10kg", "apple", "100").strip().splitlines()[-1]
    amara.ok("want", "bicycle-repair", "105")
    spare = amara.ok("give", "3kg", "apple", "30").strip().splitlines()[-1]
    bruno = session("bruno", b, a)                      # Bruno folds Amara's book and clears in his own
    bruno.ok("give", "bicycle-repair", "100")
    bruno.ok("want", "10kg", "apple", "110")
    assert "cleared" in bruno.ok("clearing")
    amara = session("amara", a, b)                      # Amara reads Bruno's book
    assert "state    filled" in amara.ok("show", given[:12])
    states = {row.split("\t")[0]: row.split("\t")[6] for row in amara.ok("mine", "--raw").splitlines()}
    assert states[given[:12]] == "filled" and states[spare[:12]] == "open"
    code, _out, err = amara("withdraw", given[:12])
    assert code == 1 and "is filled: a cleared leg is an obligation" in err
    assert not amara.session.book.is_withdrawn(given)
    code, _out, err = amara("option", given[:12], "--until", "3d", "--premium", "1")
    assert code == 1 and "no longer open" in err
    amara.ok("withdraw", spare[:12])                    # what is still open can be withdrawn
    assert amara.session.book.is_withdrawn(spare)


def test_a_second_commit_in_a_beat_leaves_the_first_ones_salt(env, monkeypatch):
    """The 2026-11 review's R5b-8. `loop commit` keeps the sealed bundle
    and its salt, then sends the commitment. A second `commit` in the same
    beat was refused by the sealed beat, after it had written a fresh salt
    over the kept one: `reveal` then failed with "not the committed
    proposal", and the solver was out of the beat. The second commit is
    refused before anything is written; one that the beat itself refuses
    keeps nothing and may be tried again."""
    import json
    monkeypatch.setenv("LOOP_CATALOGUE", TRIANGLE_OD)
    monkeypatch.setenv("LOOP_AUCTION", "memory:")
    monkeypatch.setattr(cli.clients, "_MEMORY_SEALED", None)
    run = Runner()
    for maker, lines in (("amara", (("give", "piano-lesson", "100"), ("want", "produce", "local", "weekly", "104"))),
                         ("bruno", (("give", "vegetable-box", "50"), ("want", "bicycle-repair", "52"))),
                         ("chen", (("give", "bicycle-repair", "80"), ("want", "music-lesson", "83")))):
        monkeypatch.setenv("LOOP_MAKER", maker)
        for line in lines:
            run.ok(*line)
    kept = os.path.join(os.environ["LOOP_HOME"], "sealed", "0.json")
    sealed = cli.clients._sealed_client(run.session)
    real_commit = sealed.commit
    monkeypatch.setattr(sealed, "commit", lambda commitment: (_ for _ in ()).throw(ValueError("the node is down")))
    code, _out, err = run("commit")
    assert code == 1 and "the node is down" in err and not os.path.exists(kept)       # refused: nothing kept
    monkeypatch.setattr(sealed, "commit", real_commit)
    assert "committed beat 0" in run.ok("commit")
    salt = json.load(open(kept, encoding="utf-8"))["salt"]
    code, _out, err = run("commit")
    assert code == 1 and "already sealed a bundle for beat 0" in err
    assert json.load(open(kept, encoding="utf-8"))["salt"] == salt
    sealed.mine(5)                                                    # the reveal phase
    assert "revealed beat 0: 1 loop(s)" in run.ok("reveal")


def test_clearing_under_a_clearing_contract_says_nothing_is_filled_until_a_beat_records_it(env, monkeypatch):
    """Question 65 (Peter, 2026-12-04). With `beat` set every read of the
    fold asks the chain what is filled, so the fills `clearing` writes
    into my book hide no offer: it printed `cleared …` and exited 0, the
    six offers stayed open and `watch` had nothing to report, with not a
    word. It says so now, and names `propose`."""
    from fractions import Fraction
    monkeypatch.setenv("LOOP_CATALOGUE", TRIANGLE_OD)
    monkeypatch.delenv("LOOP_MAKER")
    monkeypatch.delenv("LOOP_NOW")
    with open(TRIANGLE_LOOP, encoding="utf-8") as fh:
        script = fh.read()
    run = Runner()
    code, out, err = run.batch(script)                                  # no contract: the book's fills stand
    assert code == 0 and "cleared " in out and "beat" not in err
    assert run("offers", "--raw")[1] == ""

    class Chain:                                                        # a contract that has recorded none of them
        def filled(self, offer_id):
            return Fraction(0)

        def beats(self):
            return []

        def pending_fills(self, beat):
            return []
    for var, home in (("LOOP_HOME", "loop2"), ("ONTODAG_HOME", "odag2")):
        monkeypatch.setenv(var, str(env / home))
    monkeypatch.setenv("LOOP_BOOK", f"rs:{env / 'book2'}")
    monkeypatch.setenv("LOOP_BEAT", "chain:test@0x" + "be" * 20)
    monkeypatch.setattr(cli.clients, "_beat_client", lambda session: Chain())
    run = Runner()
    code, out, err = run.batch(script)
    assert code == 0 and "cleared " in out
    assert "nothing is filled until a finalized beat records it" in err and "`loop propose`" in err
    assert len(run.ok("offers", "--raw").splitlines()) == 6             # which is why: every offer is still open


def test_clearing_says_what_it_clears_over_and_propose_asks_for_its_contract_first(env, tmp_path, monkeypatch):
    """The 2026-11 review's R5b-15. With the announced books of a registry
    and no peers, `loops` finds a loop over the fold and `clearing`, which
    runs over my own book, exited 1 with not a word. It says so now. And
    `propose` with no clearing contract set failed only after it had
    copied every maker's offers into my book and committed them."""
    _three_makers_announced(tmp_path, monkeypatch)
    monkeypatch.setenv("LOOP_MAKER", "house")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'house'}")
    run = Runner()
    assert "surplus" in run.ok("loops")
    code, out, err = run("clearing")
    assert code == 1 and out == "" and "the announced books are not cleared over here" in err
    code, out, err = run("propose")
    assert code == 1 and "no clearing contract" in err
    assert list(Runner().session.book.offers(include_filled=True)) == []    # my book was not touched


def test_finalize_reserves_what_is_missing_and_says_when_it_could_not(env, monkeypatch):
    """The 2026-11 review's R5b-9, the command's own steps with stand-ins
    for the two contracts (a finalized beat cannot be finalized again, as
    in `BeatClearing.sol`). `loop finalize` sent the transaction first and
    exited 0 whatever the escrow answered: with every reservation refused
    a script saw success; a reservation lost to an RPC error could never
    be made, since the second run reverted before reaching it; and once
    anyone else had finalized the beat, the clearing's own run reserved
    nothing. It reads the beat's state first, reserves what the escrow does
    not hold yet, and exits 2 when a reservation was refused."""
    from types import SimpleNamespace
    from loopmarket import beat as beat_module
    from loopmarket import escrow as escrow_module
    address = "0x" + "ee" * 20
    monkeypatch.setenv("LOOP_BEAT", "chain:test@0x" + "be" * 20)
    monkeypatch.setenv("LOOP_ESCROW", f"chain:test@{address}")

    class Beat:
        def __init__(self, finalized=False):
            self.finalized, self.sent = finalized, 0

        def finalize(self, n):
            if self.finalized:
                raise ValueError("execution reverted: no open beat")
            self.finalized, self.sent = True, self.sent + 1
            return {"gasUsed": 90_000, "status": 1}

        def beat(self, n):
            return {"beat": n, "cancelled": False, "finalized": self.finalized, "fills": 2, "book_root": "00" * 32,
                    "submitter": "0x" + "11" * 20}

    class Escrow:
        def __init__(self, refuse):
            self.address, self.refuse, self.reserved = address, refuse, []

        def account(self):
            return SimpleNamespace(address="0x" + "c1" * 20)

        def reservation(self, offer_id, loop_id):
            return {"amount": 10 ** 18 if offer_id in self.reserved else 0}

        def reserve(self, offer_id, loop_id, wanter, resolver, amount, **kw):
            if self.refuse(offer_id):
                raise ValueError(self.refuse(offer_id))
            self.reserved.append(offer_id)
            return {"gasUsed": 120_000}

    wanted = [dict(offer_id=c * 64, loop_id="1f" * 32, wanter="0x" + "aa" * 20, resolver="0x" + "bb" * 20,
                   amount=10 ** 18, window=(0, 1), claim_seconds=604_800, ladder=[], claim_only=False, min_challenge=0,
                   deductible=0, covers="", min_ruling=0) for c in "ab"]
    monkeypatch.setattr(beat_module, "find_evidence", lambda state, books, **kw: SimpleNamespace(
        record={"loop_id": "1f" * 32}, snapshot=OfferRegistry(RecordStore(MemoryBytesStore()))))
    monkeypatch.setattr(beat_module, "proposal_from_record", lambda record, snapshot: None)
    monkeypatch.setattr(escrow_module, "reservations_for", lambda proposal, **kw: wanted)

    def finalize(chain, escrow):
        monkeypatch.setattr(cli.clients, "_beat_client", lambda session: chain)
        monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: escrow)
        return Runner()("finalize", "1")

    chain, escrow = Beat(), Escrow(lambda oid: "execution reverted: not the clearing")
    code, out, err = finalize(chain, escrow)                        # every reservation refused
    assert code == 2 and "finalized beat 1" in out and "2 of 2 reservations not made" in err
    down = {"b": True}
    chain, escrow = Beat(), Escrow(lambda oid: "the RPC timed out" if oid.startswith("b") and down["b"] else "")
    code, out, err = finalize(chain, escrow)                        # one of two lost
    assert code == 2 and escrow.reserved == ["a" * 64] and "1 of 2 reservations not made" in err
    down["b"] = False
    code, out, err = finalize(chain, escrow)                        # again: no transaction, the missing one made
    assert code == 0 and chain.sent == 1 and "already finalized" in out and "reserved already behind aaaa" in out
    assert escrow.reserved == ["a" * 64, "b" * 64] and err == ""
    chain, escrow = Beat(finalized=True), Escrow(lambda oid: "")    # someone else finalized first
    code, out, err = finalize(chain, escrow)
    assert code == 0 and chain.sent == 0 and len(escrow.reserved) == 2


def test_two_makers_under_one_swarm_topic_see_each_other(env, tmp_path, monkeypatch):
    """A book is mine when the announcement is mine: its owner is my
    identity and its book my spec. Another maker's book under the same
    topic name is that maker's (the 2026-11 review, R5b-18: it was taken
    for my own, my book was folded under their name, and their offers
    never reached my fold). No node: a `swarm:` book is a directory per
    owner here."""
    real_open = cli.stores._open_book

    def a_directory_per_owner(spec):
        if not spec.startswith("swarm:"):
            return real_open(spec)
        topic, _, owner = spec[len("swarm:"):].partition("@")
        return real_open(f"rs:{tmp_path / 'feeds' / (owner or os.environ['LOOP_MAKER']) / topic}")
    monkeypatch.setattr(cli.stores, "_open_book", a_directory_per_owner)
    monkeypatch.setenv("LOOP_REGISTRY", f"file:{tmp_path / 'registry'}")
    monkeypatch.setenv("LOOP_CATALOGUE", TRIANGLE_OD)
    monkeypatch.setenv("LOOP_BOOK", "swarm:offers")
    for maker, thing in (("amara", "piano-lesson"), ("bruno", "vegetable-box")):
        monkeypatch.setenv("LOOP_MAKER", maker)
        run = Runner()
        run.ok("give", thing, "50")
        run.ok("announce")
    for maker in ("amara", "bruno"):
        monkeypatch.setenv("LOOP_MAKER", maker)
        rows = [line.split("\t") for line in Runner().ok("offers", "--raw").splitlines()]
        assert sorted((row[2], row[4]) for row in rows) == [("amara", "piano-lesson"), ("bruno", "vegetable-box")]


def test_an_announced_book_that_cannot_be_read_does_not_stop_the_fold(env, tmp_path, monkeypatch):
    """Anyone may announce a book, and one whose bytes do not read (its
    root names a blob that is not there, or its blobs are not what their
    names say) is a rejection with its owner's name. Read before the fold's
    own guard, it ended `offers`, `fold`, `loops` and `watch` for every
    reader of the registry."""
    import shutil
    from loopmarket.announce import open_announcements
    _three_makers_announced(tmp_path, monkeypatch)
    channel = open_announcements(f"file:{tmp_path / 'registry'}")
    gone = tmp_path / "gone"
    (gone / "blobs").mkdir(parents=True)
    (gone / "root").write_text("ab" * 32)                              # an expired chunk, say
    channel.announce(f"rs:{gone}", owner="mallory")
    garbled = tmp_path / "garbled"
    shutil.copytree(tmp_path / "amara", garbled)
    for blob in (garbled / "blobs").rglob("*"):
        if blob.is_file():
            blob.write_bytes(b"\xff\xfe not what its name says")
    channel.announce(f"rs:{garbled}", owner="mallet")
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'bruno'}")
    run = Runner()
    assert len(run.ok("offers", "--raw").splitlines()) == 6            # the honest books stand
    code, _out, err = run("fold")
    assert code == 0
    assert "rejected mallory *: unreadable book" in err and "rejected mallet *: unreadable book" in err
    assert "surplus" in run.ok("loops")                                # and the triangle is still found


def test_an_announced_book_of_one_node_at_many_places_is_rejected(env, tmp_path, monkeypatch, one_node_book):
    """Question 55: a book of five blobs that reads as 65,536 records is a
    rejection line with its owner's name, refused before the command line
    copies a record of it, and the honest books stand."""
    from recordstore import DirBytesStore
    from loopmarket.announce import open_announcements
    _three_makers_announced(tmp_path, monkeypatch)
    hostile = tmp_path / "hostile"
    (hostile / "blobs").mkdir(parents=True)
    (hostile / "root").write_text(one_node_book(DirBytesStore(str(hostile / "blobs"))))
    open_announcements(f"file:{tmp_path / 'registry'}").announce(f"rs:{hostile}", owner="mallory")
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'bruno'}")
    run = Runner()
    assert len(run.ok("offers", "--raw").splitlines()) == 6
    code, _out, err = run("fold")
    assert code == 0
    assert "rejected mallory *: holds one trie node at two places" in err
    assert "surplus" in run.ok("loops")


def test_where_a_clearing_contract_is_set_book_fills_hide_nothing(loop, monkeypatch):
    """Review item 9: with a clearing contract set, an offer counts as
    filled only by what its finalized beats recorded, so a fill in a book
    — which any clearing book can write — hides nothing from `offers`,
    `show`, `mine` or the hunt; what the chain recorded does."""
    run = loop
    for maker, line in (("amara", ("give", "piano-lesson", "home", "100")),
                        ("amara", ("want", "produce", "local", "weekly", "home", "104")),
                        ("bruno", ("give", "vegetable-box", "home", "50")),
                        ("bruno", ("want", "bicycle-repair", "home", "52")),
                        ("chen", ("give", "bicycle-repair", "home", "80")),
                        ("chen", ("want", "music-lesson", "home", "83"))):
        monkeypatch.setenv("LOOP_MAKER", maker)
        run.ok(*line)
    assert "cleared" in run.ok("clearing")
    assert run.ok("offers", "--raw") == ""                            # no chain: the book's fills decide
    recorded = {}
    monkeypatch.setattr(cli.clients, "_chain_fills", lambda session: lambda oid: recorded.get(oid, 0))
    rows = run.ok("offers", "--raw").splitlines()
    assert len(rows) == 6 and all(r.endswith("\topen") for r in rows)
    assert "surplus" in run.ok("loops")
    piano = next(o for o in run.session.book.offers(include_filled=True)
                 if o.kind == "give" and o.maker == "amara")
    recorded[piano.offer_id] = 1
    assert len(run.ok("offers", "--raw").splitlines()) == 5
    assert "state    filled" in run.ok("show", piano.offer_id[:12])
    monkeypatch.setenv("LOOP_MAKER", "amara")
    states = {r.split("\t")[1]: r.split("\t")[-1] for r in run.ok("mine", "--raw").splitlines()}
    assert states == {"give": "filled", "want": "open"}


def test_a_fold_is_computed_under_the_books_addressing(env, tmp_path, monkeypatch):
    """A Swarm-addressed book folds under Swarm addressing, so the fold's
    root is the book's own once it absorbs the fold — the root a sealed
    proposal pins and the clearing book resolves (live finding 2026-09-18:
    a memory fold's sha256 root beside the Swarm book's BMT root of the
    same content). Skips without swarmfs (Swarm addressing needs its
    keccak chunk tree; CI installs the test and sig extras only)."""
    import importlib.util
    if importlib.util.find_spec("swarmfs") is None:
        pytest.skip("Swarm addressing needs swarmfs: pip install 'swarmfs[feeds]'")
    from recordstore import DirBytesStore, FilePointer, RecordStore
    from loopmarket import OfferRegistry, Thing, TimeWindow, give

    def swarm_book(path):
        return OfferRegistry(RecordStore(DirBytesStore(str(path / "blobs"), addressing="swarm"),
                                         pointer=FilePointer(str(path / "root"))))
    mine, peer = swarm_book(tmp_path / "mine"), swarm_book(tmp_path / "peer")
    peer.publish(give("farm", Thing(("apple",), 3), 9, valid=TimeWindow(0))); peer.commit()
    monkeypatch.setattr(cli.stores, "_open_book",
                        lambda spec: mine if spec.endswith("mine") else peer)
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'mine'}")
    monkeypatch.setenv("LOOP_PEERS", f"rs:{tmp_path / 'peer'}")     # a book that is read is there to read
    fold = cli.Session().fold()
    assert cli._addressing_of(fold) == "swarm" and cli._addressing_of(peer) == "swarm"
    mine.absorb(fold); mine.commit()
    assert mine.store.root == fold.store.root                 # equal content, equal reference
    # and a sha256 book still folds in memory
    plain = OfferRegistry(RecordStore(DirBytesStore(str(tmp_path / "plain"))))
    assert cli._addressing_of(plain) == "sha256"


def test_guarantee_settings_make_a_v5_offer(loop, monkeypatch):
    """`set bond` declares my deposit by the offer grammar with its worth to
    me last, `set escrow` where it is held: on my gives. `set require_point`,
    `require_cancel`, `ladder` and `require_accepts` are my requirement of
    whoever gives to me: on my wants (question 59), the ladder derived over
    the lead to the offer's time term. Either makes a v5 record and the
    render says so."""
    run = loop
    run.ok("set", "bond", "60EUR stablecoin-eur 45")
    run.ok("set", "escrow", "0xE")
    run.ok("set", "require_point", "50")
    run.ok("set", "require_cancel", "5")
    run.ok("set", "ladder", "late")
    run.ok("set", "require_accepts", "btc sat 1/2000; stablecoin-eur EUR 1")
    code, out, err = run("set", "require_point", "-1")
    assert code != 0 and "non-negative" in err
    code, out, err = run("set", "ladder", "steep")
    assert code != 0 and "linear, late, early or flat" in err
    out = run.ok("give", "apple", "home", "time(2026-09-19T00:00:00Z..2026-09-19T12:00:00Z)", "5")
    assert "bond 60EUR stablecoin-eur worth 45 in 0xE" in out and "v5" in out
    assert "requires" not in out and "not applied to a give" in out
    offer = next(o for o in run.session.book.offers(include_filled=True))
    assert offer.v == 5 and offer.bond.asset.qty == 60 and offer.bond.value == 45 and offer.bond.escrow == "0xE"
    assert offer.requires.empty
    out = run.ok("want", "apple", "home", "time(2026-09-19T00:00:00Z..2026-09-19T12:00:00Z)", "8")
    assert "requires point 50" in out and "v5" in out and "bond 60EUR" not in out
    assert "accepts btc sat 0.0005; stablecoin-eur EUR 1" in out and "ladder " in out
    timed = next(o for o in run.session.book.offers(include_filled=True) if o.kind == "want")
    req = timed.requires
    assert timed.bond is None and req.point == 50 and [a.unit for a in req.accepts] == ["sat", "EUR"]
    lead = 1789776000 - NOW                                             # to the window's start
    assert req.ladder == ((lead, 5), (lead // 4, 5), (0, 50))          # late: flat, then rising
    # no time term: no ladder, the point at every lead
    out = run.ok("want", "apple", "home", "6")
    offer2 = next(o for o in run.session.book.offers(include_filled=True)
                  if o.kind == "want" and o.tokens.amount == 6)
    assert offer2.requires.ladder == () and offer2.requires.at(0) == 50
    for key in ("bond", "escrow", "require_point", "require_cancel", "require_accepts"):
        monkeypatch.setenv("LOOP_" + key.upper(), ""); run.ok("set", key, "")
    out = run.ok("want", "apple", "home", "7")
    assert "v4" in out and "requires" not in out


def test_v6_settings_make_a_v6_offer_and_the_gate_matches_the_claim_period(loop, monkeypatch):
    """E2 (2026-09-29): `set claim_max` on my gives, `set require_claim`
    and `set require_resolvers` on my wants, `set arbitrator` naming my
    gives' resolver — each makes a v6 record and the render says so; a
    want asking a longer claim than a give carries is never matched, one
    within it is, and a resolver acceptance admits only the arbitrator it
    names."""
    from loopmarket.matching import check_match
    run = loop
    judge = "0x" + "77" * 20
    run.ok("set", "claim_max", "60d")
    run.ok("set", "arbitrator", judge)
    out = run.ok("give", "apple", "home", "5")
    assert "v6" in out and "claim_max 60d" in out and f"arbitrator {judge}" in out
    g = next(o for o in run.session.book.offers(include_filled=True) if o.kind == "give")
    assert g.v == 6 and g.claim_max == 60 * 86_400 and g.arbitrator == judge
    for key in ("claim_max", "arbitrator"):
        monkeypatch.setenv("LOOP_" + key.upper(), ""); run.ok("set", key, "")
    run.ok("set", "require_claim", "30d")
    run.ok("set", "require_resolvers", judge)
    out = run.ok("want", "apple", "home", "6")
    assert "v6" in out and "claim 30d" in out and f"resolvers {judge}" in out
    w = next(o for o in run.session.book.offers(include_filled=True) if o.kind == "want")
    assert w.v == 6 and w.requires.claim_period == 30 * 86_400 and w.requires.resolvers.keys == (judge,)
    ont = run.session.catalogue
    from loopmarket import give as make_give

    def other(**kw):                                            # a counterparty's give, not my own
        fields = dict(valid=g.valid, nonce=g.nonce, ontology_root=g.ontology_root,
                      registry_version=g.registry_version, contract_version=g.contract_version,
                      claim_max=g.claim_max, arbitrator=g.arbitrator)
        return make_give("0x" + "99" * 20, g.thing, 5, **dict(fields, **kw))
    assert check_match(other(), w, ont, now=NOW) is not None
    assert check_match(other(claim_max=7 * 86_400), w, ont, now=NOW) is None
    assert check_match(other(arbitrator="0x" + "78" * 20), w, ont, now=NOW) is None
    for key in ("require_claim", "require_resolvers"):
        monkeypatch.setenv("LOOP_" + key.upper(), ""); run.ok("set", key, "")
    out = run.ok("want", "apple", "home", "7")
    assert "v4" in out


def test_require_resolvers_accepts_by_key_and_by_property_on_both_sides(loop, monkeypatch):
    """§7a (2026-09-29): `require_resolvers` takes keys and `root:`, `min:`,
    `clean:` tokens; the render prints them back; a deposit floor on my
    scale needs my price for the deposit's asset; my gives state the same
    acceptance (both sides accept); an unknown token is refused."""
    run = loop
    judge, assoc = "0x" + "77" * 20, "0x" + "a5" * 20
    run.ok("set", "require_resolvers", f"{judge} root:{assoc} clean:365d")
    out = run.ok("want", "apple", "home", "6")
    assert f"resolvers {judge} root:{assoc} clean:365d" in out
    w = next(o for o in run.session.book.offers(include_filled=True) if o.kind == "want")
    acc = w.requires.resolvers
    assert w.v == 6 and acc.keys == (judge,) and acc.roots == (assoc,) and acc.clean_for == 365 * 86_400
    out = run.ok("give", "apple", "home", "5")
    g = next(o for o in run.session.book.offers(include_filled=True) if o.kind == "give")
    assert g.v == 6 and g.requires.resolvers == acc                  # my gives accept the same resolvers
    run.ok("set", "require_resolvers", "min:10")
    code, out, err = run("want", "apple", "home", "7")
    assert code != 0 and "default_asset" in err                     # a floor on my scale needs my price
    run.ok("set", "default_asset", "xdai xDAI 2")
    out = run.ok("want", "apple", "home", "7")
    assert "resolvers min:10" in out and "accepts xdai xDAI 2" in out
    code, out, err = run("set", "require_resolvers", "judge:0x1")       # `set` reads it as a want does
    assert code != 0 and "root:ID, min:AMOUNT or clean:DURATION" in err
    monkeypatch.setenv("LOOP_REQUIRE_RESOLVERS", "judge:0x1")
    code, out, err = run("want", "apple", "home", "8")
    assert code != 0 and "root:ID, min:AMOUNT or clean:DURATION" in err
    for key in ("require_resolvers", "default_asset"):
        monkeypatch.setenv("LOOP_" + key.upper(), ""); run.ok("set", key, "")


def test_the_default_asset_has_no_default_price_and_must_be_in_the_catalogue(loop, monkeypatch):
    """A bare-number `bond` (on a give) deposits `default_asset` and a
    `require_point` (on a want) with nothing named accepts it — at MY price, which has no default
    (2026-09-29, Peter: the price is my judgement): unset, a bare amount is
    refused, saying what to set; an asset category the catalogue lacks is
    refused at publish rather than matching nothing."""
    run = loop
    run.ok("set", "bond", "5")
    run.ok("set", "require_point", "20")
    code, out, err = run("give", "apple", "home", "5")
    assert code != 0 and "set default_asset 'xdai xDAI PRICE'" in err
    run.ok("set", "default_asset", "doge DOGE 1")
    code, out, err = run("give", "apple", "home", "5")
    assert code != 0 and "asset category 'doge' is not in the catalogue" in err
    run.ok("set", "default_asset", "xdai xDAI 1")
    out = run.ok("give", "apple", "home", "5")
    assert "bond 5xDAI xdai worth 5" in out and "requires" not in out
    out = run.ok("want", "bicycle", "home", "9")
    assert "requires point 20" in out and "accepts xdai xDAI 1" in out and "bond 5xDAI" not in out
    offer = next(o for o in run.session.book.offers(include_filled=True) if o.tokens.amount == 5)
    assert offer.bond.asset.concepts == ("xdai",) and offer.bond.value == 5
    # the bare amount is on my scale: at 2 per xDAI, 5 on my scale is 2.5 xDAI
    run.ok("set", "default_asset", "xdai xDAI 2")
    out = run.ok("give", "apple", "home", "6")
    offer = next(o for o in run.session.book.offers(include_filled=True) if o.tokens.amount == 6)
    assert offer.bond.asset.qty == 5 / 2 and offer.bond.value == 5
    run.ok("want", "bicycle", "home", "10")
    asks = next(o for o in run.session.book.offers(include_filled=True) if o.tokens.amount == 10)
    assert asks.requires.point == 20 and asks.requires.accepts[0].price == 2
    monkeypatch.setenv("LOOP_DEFAULT_ASSET", ""); run.ok("set", "default_asset", "")
    for key in ("bond", "require_point"):
        monkeypatch.setenv("LOOP_" + key.upper(), ""); run.ok("set", key, "")


def test_the_approval_block_says_who_would_rule_a_claim_on_a_deposit(loop, monkeypatch):
    """2026-10-01 (Peter): the default resolver is one named arbitrator both
    sides accept, final. A bonded give naming none is told the clearing's
    own resolver would rule; naming one silences it; a want relying on a
    deposit with no acceptance is told it takes whichever the give names."""
    run = loop
    run.ok("set", "default_asset", "xdai xDAI 1")
    run.ok("set", "bond", "5")
    out = run.ok("give", "apple", "home", "5")
    assert "no arbitrator named: a claim on my deposit would be ruled by the clearing's own resolver" in out
    run.ok("set", "arbitrator", "0x" + "77" * 20)
    out = run.ok("give", "apple", "home", "6")
    assert "no arbitrator named" not in out
    for key in ("bond", "arbitrator"):
        monkeypatch.setenv("LOOP_" + key.upper(), ""); run.ok("set", key, "")
    run.ok("set", "require_point", "20")
    out = run.ok("want", "apple", "home", "7")
    assert "I accept whichever arbitrator the giver names" in out
    run.ok("set", "require_resolvers", "0x" + "77" * 20)
    assert "I accept whichever arbitrator" not in run.ok("want", "apple", "home", "8")
    for key in ("require_point", "require_resolvers", "default_asset"):
        monkeypatch.setenv("LOOP_" + key.upper(), ""); run.ok("set", key, "")


def test_deposit_funds_the_declared_bond_on_the_escrow_contract(loop, monkeypatch):
    """`set escrow chain:RPC@CONTRACT` names the escrow in the record (the
    address only, so the id is the same under any RPC) and `deposit` funds
    each of my gives' declared bond there in the chain's native coin —
    `--check` reports, a held bond is not deposited twice (P3 §5a,
    2026-09-19). Skips without the evm extra."""
    import importlib.util
    if not all(importlib.util.find_spec(m) for m in ("solcx", "eth_tester", "web3")):
        pytest.skip("needs the evm extra")
    import os
    import solcx
    from web3 import EthereumTesterProvider, Web3
    from loopmarket.escrow import EscrowClient
    solcx.install_solc("0.8.24")
    contracts = os.path.join(os.path.dirname(__file__), "..", "contracts")
    compiled = solcx.compile_files([os.path.join(contracts, "LoopEscrow.sol")], output_values=["abi", "bin"],
                                   solc_version="0.8.24", optimize=True, optimize_runs=200, via_ir=True,
                                   allow_paths=contracts)
    art = next(v for k, v in compiled.items() if k.endswith(":LoopEscrow"))
    w3 = Web3(EthereumTesterProvider())
    w3.eth.default_account = w3.eth.accounts[0]
    receipt = w3.eth.wait_for_transaction_receipt(
        w3.eth.contract(abi=art["abi"], bytecode=art["bin"]).constructor(w3.eth.accounts[1], 2).transact())
    address = receipt["contractAddress"]
    key = "0x" + "7a" * 32                       # a funded throwaway key: the giver
    giver = w3.eth.account.from_key(key).address
    w3.eth.wait_for_transaction_receipt(w3.eth.send_transaction({"to": giver, "value": 10 ** 20}))
    client = EscrowClient("", address, key=key, client=w3)
    monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: client)
    run = loop
    run.ok("set", "escrow", f"chain:http://x@{address}")
    run.ok("set", "default_asset", "xdai xDAI 1")
    run.ok("set", "bond", "5")
    run.ok("give", "apple", "home", "5")
    offer = next(o for o in run.session.book.offers(include_filled=True))
    assert offer.bond.escrow == address and offer.bond.asset.qty == 5
    out = run.ok("deposit", "--check")
    assert f"{offer.offer_id[:16]}… 5xDAI xdai: 5 to deposit" in out
    assert client.held(offer.offer_id) == 0
    out = run.ok("deposit")
    assert "deposited" in out and client.held(offer.offer_id) == 5 * 10 ** 18
    assert "held" in run.ok("deposit", offer.offer_id[:8])
    code, out, err = run("deposit", "ffff")
    assert code != 0 and "no such offer of yours" in err
    for k in ("escrow", "bond"):
        monkeypatch.setenv("LOOP_" + k.upper(), ""); run.ok("set", k, "")


class _RecordingEscrow:
    """An escrow client that holds nothing and records what `deposit` asks
    it to send."""

    def __init__(self, address):
        self.address, self.sent = address, []

    def held(self, offer_id):
        return 0

    def deposit(self, offer_id, amount, token=None):
        self.sent.append((offer_id, amount, token))
        return {"gasUsed": 50_000, "status": 1}


def test_deposit_never_sends_the_coin_for_a_bond_in_another_asset(env, tmp_path, monkeypatch):
    """The 2026-11 review's R5b-4. `deposit` sends the chain's coin. A bond
    stated by the grammar may be in any asset, and its quantity was sent
    as the coin whatever it named: `1000sat btc` asked the key for 1000
    xDAI and printed "1000sat btc: deposited". A bond that is not the coin
    (the default asset's categories and unit) is refused when named, left
    out of the sweep with a line, and never reaches the client."""
    od = tmp_path / "town.od"
    _od_with_prelude(od, [("apple", []), ("pear", []), ("money", []), ("btc", ["money"]), ("xdai", ["money"])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(od))
    address = "0x" + "ee" * 20
    monkeypatch.setenv("LOOP_ESCROW", f"chain:test@{address}")
    fake = _RecordingEscrow(address)
    monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: fake)
    monkeypatch.setenv("LOOP_BOND", "1000sat btc 5")
    run = Runner()
    run.ok("give", "10kg", "apple", "100")
    (btc,) = [o for o in run.session.book.offers() if o.bond is not None]
    for argv in (("deposit",), ("deposit", "--check")):
        code, out, err = run(*argv)
        assert code == 1 and out == "" and "1000sat btc: not deposited" in err and "xDAI" in err
    code, out, err = run("deposit", btc.offer_id[:12])
    assert code == 1 and "not deposited" in err
    assert fake.sent == []
    # beside a bond in the coin, the sweep funds that one and says why it left the other
    monkeypatch.setenv("LOOP_DEFAULT_ASSET", "xdai xDAI 1")
    monkeypatch.setenv("LOOP_BOND", "2")
    run = Runner()
    run.ok("give", "3kg", "pear", "7")
    (coin,) = [o for o in run.session.book.offers() if o.bond is not None and o.bond.asset.unit == "xDAI"]
    code, out, err = run("deposit")
    assert code == 0 and f"{coin.offer_id[:16]}… 2xDAI xdai: deposited" in out and "1000sat btc: not deposited" in err
    assert fake.sent == [(coin.offer_id, 2 * 10 ** 18, None)]
    # the default asset names the coin: a bond in the same unit under another category is not it
    monkeypatch.setenv("LOOP_BOND", "4xDAI btc 4")
    Runner().ok("give", "5kg", "pear", "9")
    fake.sent.clear()
    code, out, err = Runner()("deposit")
    assert code == 0 and "4xDAI btc: not deposited" in err and [s[0] for s in fake.sent] == [coin.offer_id]


def test_clearing_weighs_what_the_escrow_holds_as_loops_does(env, tmp_path, monkeypatch):
    """The 2026-11 review's R5b-3. Amara's want asks a deposit covering her
    neutral point; Bruno's give declares one on the escrow and pays nothing
    in. With `escrow` set, `loops` weighed what the contract holds and
    found no loop, while `clearing` built its solver and its checklist
    without those reads and cleared on the declaration: fills in a book,
    which without a chain are the truth for every reader. Both now refuse
    until the deposit is held, and clear once it is."""
    od = tmp_path / "town.od"
    _od_with_prelude(od, [("apple", []), ("pear", []), ("money", []), ("xdai", ["money"])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(od))
    address = "0x" + "ee" * 20
    monkeypatch.setenv("LOOP_ESCROW", f"chain:test@{address}")
    monkeypatch.setenv("LOOP_DEFAULT_ASSET", "xdai xDAI 1")
    paid = {}

    class Escrow:
        def held(self, offer_id):
            return paid.get(offer_id, 0)

        def free(self, offer_id):
            return paid.get(offer_id, 0)
    Escrow.address = address
    monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: Escrow())
    for maker, line, environ in (("amara", ("want", "apple", "6"), {"LOOP_REQUIRE_POINT": "5"}),
                                 ("amara", ("give", "pear", "5"), {}),
                                 ("bruno", ("give", "apple", "5"), {"LOOP_BOND": "5"}),
                                 ("bruno", ("want", "pear", "6"), {})):
        monkeypatch.setenv("LOOP_MAKER", maker)
        for key, value in environ.items():
            monkeypatch.setenv(key, value)
        Runner().ok(*line)
        for key in environ:
            monkeypatch.delenv(key)
    run = Runner()
    (bonded,) = [o for o in run.session.book.offers() if o.v >= 5 and o.bond is not None]
    assert run("loops")[0] == 1
    assert run("clearing")[0] == 1 and not list(run.session.book.store.keys("fill/"))
    paid[bonded.offer_id] = 5 * 10 ** 18                                # Bruno pays the deposit in
    run = Runner()
    assert run("loops")[0] == 0 and "cleared" in run.ok("clearing")


def test_deposit_names_one_offer_as_withdraw_does(env, tmp_path, monkeypatch):
    """The 2026-11 review's R5b-16. `deposit PREFIX` funded every give of
    mine the prefix matched, where `withdraw PREFIX` says "ambiguous". An
    id names one offer or none: an ambiguous prefix and an empty one (a
    script's unset variable, which swept every give) send nothing."""
    od = tmp_path / "town.od"
    _od_with_prelude(od, [("pear", []), ("money", []), ("xdai", ["money"])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(od))
    address = "0x" + "ee" * 20
    monkeypatch.setenv("LOOP_ESCROW", f"chain:test@{address}")
    monkeypatch.setenv("LOOP_DEFAULT_ASSET", "xdai xDAI 1")
    monkeypatch.setenv("LOOP_BOND", "1")
    fake = _RecordingEscrow(address)
    monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: fake)
    run, ids = Runner(), []
    while True:                                           # gives until two ids share their first digit
        run.ok("give", f"{len(ids) + 1}kg", "pear", "7")
        ids = sorted(o.offer_id for o in run.session.book.offers())
        shared = next((d for d in "0123456789abcdef" if sum(i[0] == d for i in ids) > 1), None)
        if shared:
            break
    code, out, err = run("deposit", shared)
    assert code == 1 and "ambiguous" in err and fake.sent == []
    code, out, err = run("deposit", "")
    assert code == 1 and "an empty offer id names no offer" in err and fake.sent == []
    code, out, err = run("deposit", "0" * 64)
    assert code == 1 and "no such offer of yours" in err and fake.sent == []
    one = next(i for i in ids if i[0] == shared)
    assert "deposited" in run.ok("deposit", one[:16])
    assert [s[0] for s in fake.sent] == [one]
    fake.sent.clear()
    run.ok("deposit")                                     # no id: the sweep, every give
    assert sorted(s[0] for s in fake.sent) == ids


def test_the_escrow_acts_are_verbs(loop, monkeypatch):
    """C6 (2026-09-29 night): `reservations` lists what the escrow holds
    behind my legs; `extend-claim` (the giver), `assign` (the wanter),
    `settle SPLIT` (each party signs, the second settles), `countersign`,
    `cancel` and `collect` are the escrow's acts under my key, a
    reservation named by its offer's prefix and, where the book knows one
    loop, no loop at all. Skips without the evm extra."""
    import importlib.util
    if not all(importlib.util.find_spec(m) for m in ("solcx", "eth_tester", "web3")):
        pytest.skip("needs the evm extra")
    import os
    import solcx
    from web3 import EthereumTesterProvider, Web3
    from loopmarket import BookClearing, SolverAgent, give as make_give, want as make_want
    from loopmarket.escrow import EscrowClient
    solcx.install_solc("0.8.24")
    contracts = os.path.join(os.path.dirname(__file__), "..", "contracts")
    compiled = solcx.compile_files([os.path.join(contracts, "LoopEscrow.sol")], output_values=["abi", "bin"],
                                   solc_version="0.8.24", optimize=True, optimize_runs=200, via_ir=True,
                                   allow_paths=contracts)
    art = next(v for k, v in compiled.items() if k.endswith(":LoopEscrow"))
    w3 = Web3(EthereumTesterProvider())
    w3.eth.default_account = w3.eth.accounts[0]
    keys = {name: "0x" + c * 32 for name, c in (("giver", "7a"), ("wanter", "7b"), ("heir", "7c"), ("clearing", "7d"))}
    addr = {name: w3.eth.account.from_key(k).address for name, k in keys.items()}
    for a in addr.values():
        w3.eth.wait_for_transaction_receipt(w3.eth.send_transaction({"to": a, "value": 10 ** 20}))
    receipt = w3.eth.wait_for_transaction_receipt(
        w3.eth.contract(abi=art["abi"], bytecode=art["bin"]).constructor(addr["clearing"], 2).transact())
    address = receipt["contractAddress"]
    as_ = {name: EscrowClient("", address, key=k, client=w3) for name, k in keys.items()}
    me = {"who": "giver"}
    monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: as_[me["who"]])
    run = loop
    run.ok("set", "escrow", f"chain:http://x@{address}")
    run.ok("set", "default_asset", "xdai xDAI 1")
    run.ok("set", "bond", "5")
    run.ok("give", "apple", "home", "5")
    bonded = next(o for o in run.session.book.offers(include_filled=True))
    run.ok("deposit")
    # the rest of a two-leg loop, cleared into my book
    V = dict(valid=bonded.valid, ontology_root=bonded.ontology_root, registry_version=bonded.registry_version,
             contract_version=bonded.contract_version)
    others = [make_want("bruno", bonded.thing, 9, nonce=2, **V),
              make_give("bruno", Thing(("lesson",), 1, "unit"), 3, nonce=3, **V),
              make_want(run.session.maker, Thing(("lesson",), 1, "unit"), 8, nonce=4, **V)]
    run.session.book.publish_many(others)
    run.session.book.commit()
    ont = run.session.catalogue
    (r,) = SolverAgent(run.session.book, ont, clearing=BookClearing(run.session.book, ont, clock=lambda: NOW),
                       solver_id="t", min_surplus=0.0).step(now=NOW)
    assert r.accepted
    loop_id, oid = r.loop_id, bonded.offer_id
    now = w3.eth.get_block("latest")["timestamp"]
    for lid in (loop_id, "c1" * 32, "c2" * 32):
        as_["clearing"].reserve(oid, lid, addr["wanter"], addr["clearing"], 10 ** 18,
                                window=(now + 86_400, now + 90_000), claim_seconds=3_600)
    out = run.ok("reservations")
    assert f"{oid[:16]}… loop {loop_id[:16]}… (I am the giver): 1 for {addr['wanter']}" in out and ": open" in out
    before = as_["giver"].reservation(oid, loop_id)["claim_until"]
    run.ok("extend-claim", oid[:10], "1d")                     # one loop in the book: no --loop needed
    assert as_["giver"].reservation(oid, loop_id)["claim_until"] == before + 86_400
    me["who"] = "wanter"
    run.ok("assign", oid[:10], addr["heir"])
    assert as_["giver"].reservation(oid, loop_id)["wanter"] == addr["heir"]
    me["who"] = "giver"
    code, out, err = run("settle", oid[:10], "2xDAI")
    assert code != 0 and "beyond the reservation" in err
    assert "waiting for the other party's" in run.ok("settle", oid[:10], "25%")
    me["who"] = "heir"
    got = w3.eth.get_balance(addr["heir"])
    assert "both signed, settled" in run.ok("settle", oid[:10], "0.25xDAI")
    assert w3.eth.get_balance(addr["heir"]) > got + 24 * 10 ** 16      # 0.25, less gas
    # a loop the book does not know, by its whole id: countersigned by the wanter, cancelled by the giver
    me["who"] = "wanter"
    assert "countersigned" in run.ok("countersign", oid[:10], "--loop", "c1" * 32)
    me["who"] = "giver"
    assert "cancelled" in run.ok("cancel", oid[:10], "--loop", "c2" * 32)
    assert all(as_["giver"].reservation(oid, lid)["settled"] for lid in (loop_id, "c1" * 32, "c2" * 32))
    assert "no open reservation" in run.ok("reservations")
    assert "settled" in run.ok("reservations", "--all")
    assert "nothing owed" in run.ok("collect", "--check")
    for k in ("escrow", "bond", "default_asset"):
        monkeypatch.setenv("LOOP_" + k.upper(), ""); run.ok("set", k, "")


def test_the_settings_table_names_each_setting_once():
    """A dict literal keeps the last of two equal keys without a word: an
    older copy of six settings sat below the current ones until 2026-09-23,
    so `bond` and `require_cancel` showed their pre-v5 help and the retired
    `require_bond` was still accepted. Each name once, or this fails."""
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(cli.settings))       # where the table is written
    table = next(n.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
                 and any(getattr(t, "id", None) == "_SETTINGS" for t in n.targets))
    names = [k.value for k in table.keys]
    assert len(names) == len(set(names)), sorted(n for n in names if names.count(n) > 1)
    assert "require_bond" not in names
    assert "deposit I hold against my performance" in cli._SETTINGS["bond"].help


def test_an_option_is_written_held_and_exercised_from_the_command_line(env, tmp_path, monkeypatch):
    """C7 (2026-09-29): `option ID --until T --premium X` writes an option on
    my own offer; once it clears, `holds` shows the hold for its holder;
    `exercise OPTION PRICE` wants the offer as the holder, and only the
    holder, and that loop clears too."""
    _od_with_prelude(tmp_path / "flats.od",
                     [("graph-dimension", ["dimension"]), ("option", ["graph-dimension"]),
                      ("apartment", []), ("flat", ["apartment"]), ("cleaning", []), ("painting", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "flats.od"))
    monkeypatch.delenv("LOOP_MAKER")                   # `set maker` switches between the makers
    run = Runner()
    run.ok("set", "maker", "lena")
    p = run.ok("give", "flat", "1000").strip().splitlines()[-1]
    code, out, err = run("option", "ffffffffffff", "--premium", "20")
    assert code != 0 and "no such offer of yours" in err
    out = run.ok("option", p[:12], "--until", "3d", "--premium", "20")
    assert "v6" in out and f"option on {p[:16]}" in out
    o = out.strip().splitlines()[-1]
    run.ok("want", "cleaning", "30")
    run.ok("set", "maker", "mia")
    code, out, err = run("exercise", o[:12], "1500")
    assert code != 0 and "you hold no such option" in err                  # not before the option clears
    run.ok("want", "option(apartment)", "30")
    run.ok("give", "cleaning", "5")
    run.ok("clearing")
    out = run.ok("holds")
    assert run("options")[0] != 0                                          # renamed 2026-09-29
    assert "holder mia" in out and "active yes" in out and p[:16] in out
    out = run.ok("exercise", o[:12], "1500")
    assert f"exercising {o[:12]}" in out
    run.ok("give", "painting", "10")
    run.ok("set", "maker", "lena")
    run.ok("want", "painting", "1100")
    run.ok("clearing")
    assert run.session.book.is_filled(p)
    run.ok("set", "maker", "noa")
    code, out, err = run("exercise", o[:12], "1500")
    assert code != 0 and "you hold no such option" in err


def test_matches_lists_the_legs_the_hunt_goes_through(env, tmp_path, monkeypatch):
    """`matches` asked the offers with no reads and no gate, and matching
    refuses an option without a gate: the leg `loops` went through was in
    no listing (the 2026-11 review's D1 F13). Both ask one solver now."""
    _od_with_prelude(tmp_path / "flats.od",
                     [("graph-dimension", ["dimension"]), ("option", ["graph-dimension"]),
                      ("apartment", []), ("flat", ["apartment"]), ("cleaning", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "flats.od"))
    monkeypatch.delenv("LOOP_MAKER")
    run = Runner()
    run.ok("set", "maker", "lena")
    flat = run.ok("give", "flat", "1000").strip().splitlines()[-1]
    option = run.ok("option", flat[:12], "--until", "3d", "--premium", "20").strip().splitlines()[-1]
    run.ok("want", "cleaning", "30")
    run.ok("set", "maker", "mia")
    want = run.ok("want", "option(apartment)", "30").strip().splitlines()[-1]
    run.ok("give", "cleaning", "5")
    assert "lena gives option(" in run.ok("loops")
    listed = run.ok("matches").splitlines()
    assert len(listed) == 2
    leg = next(line for line in listed if line.startswith("lena gives option("))
    assert "to mia (wants option(apartment))" in leg and leg.endswith(f"{option[:12]}>{want[:12]}")
    # and what the hunt no longer goes through is no longer listed
    run.ok("clearing")
    assert run("matches")[0] == 1


def test_several_options_are_exercised_as_one_composed_want(env, tmp_path, monkeypatch):
    """`exercise O1 O2 PRICE` (2026-09-29): the holder of two options — a
    flat from one maker, a car from another — wants both underlyings as one
    composed want, all or nothing, open until the first window closes; it
    clears as one loop and both offers are filled. Two options on one offer,
    or one I do not hold, are refused."""
    _od_with_prelude(tmp_path / "trip.od",
                     [("graph-dimension", ["dimension"]), ("option", ["graph-dimension"]),
                      ("apartment", []), ("flat", ["apartment"]), ("car", []), ("cleaning", []),
                      ("lesson", []), ("painting", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "trip.od"))
    monkeypatch.delenv("LOOP_MAKER")
    run = Runner()
    run.ok("set", "maker", "lena")
    flat = run.ok("give", "flat", "1000").strip().splitlines()[-1]
    o_flat = run.ok("option", flat[:12], "--until", "3d", "--premium", "20").strip().splitlines()[-1]
    run.ok("want", "cleaning", "30")
    run.ok("set", "maker", "noa")
    car = run.ok("give", "car", "100").strip().splitlines()[-1]
    o_car = run.ok("option", car[:12], "--until", "2d", "--premium", "5").strip().splitlines()[-1]
    run.ok("want", "lesson", "30")
    run.ok("set", "maker", "mia")
    run.ok("want", "option(apartment)", "30")
    run.ok("give", "cleaning", "5")
    run.ok("want", "option(car)", "30")
    run.ok("give", "lesson", "5")
    run.ok("clearing")
    code, out, err = run("exercise", o_flat[:12], o_flat[:12], "1500")
    assert code != 0 and "holds the same offer" in err
    out = run.ok("exercise", o_flat[:12], o_car[:12], "1500")
    assert "one composed want of 2 parts" in out and f"exercising {o_car[:12]}" in out
    run.ok("give", "painting", "10")
    run.ok("give", "cleaning", "5")
    run.ok("set", "maker", "lena")
    run.ok("want", "painting", "1100")
    run.ok("set", "maker", "noa")
    run.ok("want", "cleaning", "200")
    code, out, err = run("exercise", o_flat[:12], o_car[:12], "1500")
    assert code != 0 and "you hold no such option" in err                  # noa holds neither
    run.ok("clearing")
    assert run.session.book.is_filled(flat) and run.session.book.is_filled(car)


def test_options_are_easy_to_write_suggested_and_asked_for(env, tmp_path, monkeypatch):
    """2026-09-29 (Peter: options are useful only if makers write them).
    `option ID` needs no numbers: the window is `option_window` of the lead
    (a quarter of the offer's remaining validity here), the premium
    suggested from the book's demand — a flagged guess while there is none,
    the chance a buyer comes during the hold and none after it once there
    is; a percentage and a duration are settings too. `options on` writes a
    give's option with it, one approval block. And the demand signal: a want
    of an option on a thing like mine shows in `show` and `watch`, and
    `option ID --for WANT` answers it."""
    from fractions import Fraction
    _od_with_prelude(tmp_path / "flats.od",
                     [("graph-dimension", ["dimension"]), ("option", ["graph-dimension"]),
                      ("apartment", []), ("flat", ["apartment"]), ("cleaning", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "flats.od"))
    monkeypatch.delenv("LOOP_MAKER")
    run = Runner()
    run.ok("set", "maker", "lena")
    p = run.ok("give", "flat", "1000").strip().splitlines()[-1]
    out = run.ok("option", p[:12])
    assert "window 1/4 of the offer's remaining validity (7.5d)" in out and "a guess" in out
    o = run.session.book.get(out.strip().splitlines()[-1])
    assert o.exercise.end - NOW == 30 * 86_400 // 4 and o.tokens.amount == 125      # 1000 × 1/4 × ½
    # demand seen in the book: the suggestion reads it
    run.ok("set", "maker", "mia")
    run.ok("want", "flat", "1100")
    run.ok("set", "maker", "lena")
    p2 = run.ok("give", "flat", "1000").strip().splitlines()[-1]
    out = run.ok("option", p2[:12])
    assert "1 want(s) for this in 30 days" in out
    assert run.session.book.get(out.strip().splitlines()[-1]).tokens.amount == Fraction(5224, 100)                # 1000 × ½ × (e^-0.75 − e^-1)
    # a duration and a percentage; bad values refused
    run.ok("set", "option_window", "3d")
    run.ok("set", "option_premium", "5%")
    p3 = run.ok("give", "flat", "800").strip().splitlines()[-1]
    o3 = run.session.book.get(run.ok("option", p3[:12]).strip().splitlines()[-1])
    assert o3.exercise.end - NOW == 3 * 86_400 and o3.tokens.amount == 40
    for key, bad in (("option_window", "3/2"), ("option_premium", "0"), ("options", "maybe")):
        assert run("set", key, bad)[0] != 0
    # options on: the give and its option in one approval block
    run.ok("set", "options", "on")
    out = run.ok("give", "flat", "900")
    give_id, option_id = out.strip().splitlines()[-2:]
    assert "\nand\n" in out and run.session.book.get(option_id).underlying == give_id
    run.ok("set", "options", "off")
    # the demand signal: mia would pay to hold an apartment
    run.ok("set", "maker", "mia")
    w = run.ok("want", "option(apartment)", "30").strip().splitlines()[-1]
    run.ok("set", "maker", "lena")
    out = run.ok("show", p[:12])
    assert f"option   {o.offer_id[:12]}" in out and f"--for {w[:12]}" in out and "demand   mia" in out
    code, out, err = run("watch", "--once")
    assert code == 0 and f"hold?    mia wants to hold a thing like your {p[:12]}" in out
    assert "hold?" not in run("watch", "--once")[1]                          # reported once
    out = run.ok("option", p[:12], "--for", w[:12])
    assert "for mia's want" in out
    code, out, err = run("option", p[:12], "--for", p[:12])
    assert code != 0 and "not an open want of an option" in err


def test_a_deductible_rides_on_the_deposit(env):
    """C5 (2026-09-29): `set deductible` is typed on my scale, like `bond`,
    and held in the deposit's asset at the price the deposit states — at 2
    per xDAI, a bond of 5 is 2.5 xDAI and a deductible of 1 is 0.5 xDAI; a
    v7 record, shown with the bond in both; without a deposit it has
    nothing to ride on and the give stays as it was."""
    from fractions import Fraction
    run = Runner()
    run.ok("set", "default_asset", "xdai xDAI 2")
    run.ok("set", "deductible", "1")
    out = run.ok("give", "apple", "10")
    assert run.session.book.get(out.strip().splitlines()[-1]).v == 4             # no deposit: nothing to deduct
    run.ok("set", "bond", "5")
    out = run.ok("give", "apple", "10")
    offer = run.session.book.get(out.strip().splitlines()[-1])
    assert offer.v == 7 and offer.bond.asset.qty == Fraction(5, 2) and offer.bond.deductible == Fraction(1, 2)
    assert "deductible 0.5xDAI worth 1" in out
    assert run("set", "deductible", "-1")[0] != 0
    run.ok("set", "deductible", "5")
    code, out, err = run("give", "apple", "10")
    assert code != 0 and "below the deposit" in err


def test_the_door_witness_defaults_to_possession_and_the_photo_says_what_it_costs(env):
    """THREATS T19 (2026-09-29, Peter): a photo at the door hands the
    counterparty a provable link from a face to a key. `require_door
    possession` — the default meaning of a door requirement — asks for
    control of the key and nothing else; `photo` must be asked for, and the
    approval block of either side says what it reveals. A want requiring a
    door level matches only a give that declares a witness meeting it."""
    from loopmarket.matching import check_match
    run = Runner()
    run.ok("set", "require_door", "possession")
    out = run.ok("want", "apple", "9")
    w = run.session.book.get(out.strip().splitlines()[-1])
    # the record lists the types the level stands for: the chain checks exact names (2026-10-01)
    assert w.requires.oracles == ("photo-match", "possession") and "T19" not in out
    assert "oracle door at least possession" in out
    ont = run.session.catalogue
    counter = lambda oracle: give("0x" + "99" * 20, w.thing, 5, valid=w.valid, nonce=1, oracle=oracle,
                                  ontology_root=w.ontology_root, registry_version=w.registry_version,
                                  contract_version=w.contract_version)
    assert check_match(counter("possession"), w, ont, now=NOW) is not None
    assert check_match(counter("photo-match"), w, ont, now=NOW) is not None      # a higher level meets a lower
    assert check_match(counter("countersign"), w, ont, now=NOW) is None           # no door witness declared
    run.ok("set", "require_door", "photo")
    out = run.ok("want", "apple", "8")
    assert "requires the counterparty's photo at the door" in out
    photo_want = run.session.book.get(out.strip().splitlines()[-1])
    assert photo_want.requires.oracles == ("photo-match",)
    assert check_match(counter("possession"), photo_want, ont, now=NOW) is None
    run.ok("set", "require_door", "")
    run.ok("set", "oracle", "photo-match")
    out = run.ok("give", "apple", "7")
    assert "photo-match: at the door the counterparty's device receives my attested photo" in out
    run.ok("set", "oracle", "possession")
    out = run.ok("give", "apple", "6")
    assert "T19" not in out and run.session.book.get(out.strip().splitlines()[-1]).oracle == "possession"
    assert run("set", "require_door", "face")[0] != 0 and run("set", "oracle", "retina")[0] != 0


def test_an_unknown_prelude_term_says_how_to_get_it():
    """ontodag 0.30's prelude v4 says `mass`, never `weight`, and brings
    `mass`, `in`, `about`, `shared-with`: a store on an older prelude is
    told to merge the current one, and `weight(...)` is told its name."""
    from ontodag import OntoDAG
    from ontodag.prelude import apply as apply_prelude
    from loopmarket.cli import _unknown_hint
    dag = OntoDAG()
    apply_prelude(dag)
    assert "spell it mass(3kg)" in _unknown_hint("weight(3kg)", dag)
    plain = _unknown_hint("durian", dag)          # no catalogue set: odag's own store
    assert "`odag put durian PARENT`" in plain and "no offer of yours matches theirs" in plain
    old = OntoDAG()
    for name, parents in [("dimension", []), ("linear-dimension", ["dimension"]),
                          ("weight", ["linear-dimension"])]:
        old.put(name, parents)
    assert "predates `mass`" in _unknown_hint("mass(3kg)", old)


def test_every_give_of_a_composed_leg_finds_its_leg():
    # A composed or aggregated leg names several gives; `give` is only the
    # first. Until 2026-10-09 `_leg_of` matched `give` alone, so `watch`
    # never told the second giver its offer was filled.
    from recordstore import MemoryBytesStore, RecordStore
    from loopmarket.registry import OfferRegistry
    store = RecordStore(MemoryBytesStore())
    loop_id, a, b, w = "l" * 64, "a" * 64, "b" * 64, "c" * 64
    store.put(f"loop/{loop_id}", {"legs": [{"give": a, "gives": [a, b], "want": w}]})
    for oid in (a, b, w):
        store.put(f"fill/{oid}", {"loop": loop_id})
    fold = OfferRegistry(store)
    assert cli._leg_of(fold, a)[2] == "give"
    assert cli._leg_of(fold, b)[2] == "give"
    assert cli._leg_of(fold, w)[2] == "want"
    assert cli._gives_of({"give": a, "want": w}) == [a]   # the 2026-08 shape


def test_the_approval_block_spells_a_claim_period_exactly(loop):
    """The approval block shows what the offer states, so a duration is
    spelled exactly. Until 2026-10-09 a second, rounding `_duration_text`
    later in cli.py replaced the exact one, and a 36-hour claim showed as
    `1.5d` (a 100-second one as `1.67m`)."""
    run = loop
    run.ok("set", "claim_max", "36h")
    out = run.ok("give", "apple", "home", "5")
    assert "claim_max 36h" in out
    g = next(o for o in run.session.book.offers(include_filled=True) if o.kind == "give")
    assert g.claim_max == 36 * 3600


def test_a_client_replaced_on_its_module_reaches_every_command(loop, monkeypatch):
    """The command line is a package by area, and every command looks a
    client up on the module that defines it, `cli.clients`: replaced there
    once, the replacement reaches `beats` (beats.py), `collect`
    (deposits.py) and the hunt's chain fills (clients.py itself, for
    `loops` in solving.py). Replaced on the package, it would reach none."""
    run = loop
    filled = []

    class Beats:
        def filled(self, oid):
            filled.append(oid)
            return 0

        def beats(self):
            return [{"beat": 1, "submitter": "0xabc", "book_root": "f" * 64, "fills": 2,
                     "cancelled": False, "finalized": False, "open": True, "window_end": 99}]

    class Escrow:
        def account(self):
            return type("Account", (), {"address": "0xme"})()

        def owed(self, who):
            return 5 * 10 ** 17

    monkeypatch.setattr(cli.clients, "_beat_client", lambda session: Beats())
    monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: Escrow())
    assert "beat 1 by 0xabc root ffffffffffffffff… 2 fills, open until block 99" in run.ok("beats")
    assert run.ok("collect", "--check").strip() == "0.5 owed to 0xme"
    run.ok("give", "apple", "home", "5")
    monkeypatch.setenv("LOOP_BEAT", "chain:http://x@0x1")
    assert run("loops")[0] == 1 and filled                    # nothing to clear, but the chain was asked
    assert not hasattr(cli, "_beat_client") and not hasattr(cli, "_escrow_client")


def test_a_missing_extra_is_one_line_naming_the_command(env, monkeypatch):
    """Without the `chain` extra a reader of a chain registry got a Python
    traceback (found reading through the public gateway, 2026-10-11); a
    missing extra is an instruction, printed as one line, exit 1."""
    import sys
    monkeypatch.setitem(sys.modules, "web3", None)          # `import web3` fails
    monkeypatch.setenv("LOOP_REGISTRY", "chain:http://127.0.0.1:9@0x" + "00" * 20)
    code, out, err = Runner()("announced")
    assert code == 1 and out == ""
    assert err == "loop: the chain announcement channel needs web3: pip install 'loopmarket[chain]'\n"


def test_a_fresh_install_reads_the_registry_on_gnosis(env, monkeypatch):
    """Peter, 2026-10-11: `loop` works right after installation with nothing
    to set, so the registry defaults to the one deployed on Gnosis; `none`
    (or `off`) is no channel."""
    from loopmarket.cli import settings
    monkeypatch.delenv("LOOP_REGISTRY")
    assert settings._registry() == settings.DEFAULT_REGISTRY \
        == "chain:https://rpc.gnosischain.com@0xD4379E494a488411D964BebDb210C0bf628d97af"
    for off in ("none", "off", "None"):
        monkeypatch.setenv("LOOP_REGISTRY", off)
        assert settings._registry() == ""
    code, _, err = Runner()("announced")
    assert code == 1 and "registry` is none" in err


def test_the_default_registry_unread_is_a_note_and_my_book_still_answers(env, monkeypatch):
    """Offline, or without the `chain` extra, a fresh install still works:
    the built-in registry not being readable is one note, and the answer is
    my book; a registry that was set and cannot be read stays an error
    (test_a_missing_extra_is_one_line_naming_the_command)."""
    import sys
    monkeypatch.delenv("LOOP_REGISTRY")
    monkeypatch.setitem(sys.modules, "web3", None)
    run = Runner()
    run.ok("give", "apple", "5")
    code, out, err = run("offers", "--raw")
    assert code == 0 and len(out.splitlines()) == 1
    assert err.count("the registry on Gnosis is not read") == 1
    assert "pip install 'loopmarket[chain]'" in err



# --------------------------------------------------- the review's low findings

def test_what_a_command_raises_is_one_line(env, monkeypatch):
    """An extra that is not installed, input that ends at a question, a
    price of zero to divide by: each reached the person as a traceback, and
    recordstore's own message named another package's extra (R5b-19). A
    defect still raises: its traceback is the report."""
    def raising(exc):
        def opened(spec):
            raise exc
        return opened
    run = Runner()
    for exc, said in ((ImportError("No module named 'swarmfs'", name="swarmfs"),
                       "a book on Swarm needs swarmfs, which is not installed: pip install 'loopmarket[swarm]'"),
                      (ImportError("No module named 'web3'", name="web3"), "pip install 'loopmarket[chain]'"),
                      (EOFError(), "the input ended where an answer was expected"),
                      (ZeroDivisionError("Fraction(6, 0)"), "a division by zero"),
                      (OverflowError("timestamp out of range"), "OverflowError: timestamp out of range")):
        monkeypatch.setattr(cli.stores, "_open_book", raising(exc))
        run.session._book = None
        code, out, err = run("offers")
        assert code == 1 and out == "" and err.startswith("loop: ") and said in err, err
        assert len(err.splitlines()) == 1
    monkeypatch.setattr(cli.stores, "_open_book", raising(TypeError("a defect")))
    run.session._book = None
    with pytest.raises(TypeError):
        run("offers")


def test_an_output_file_is_written_only_when_the_command_succeeds(env, tmp_path):
    # `loop show BAD -o notes.txt` opened the file first, and left it empty.
    notes = tmp_path / "notes.txt"
    notes.write_text("what was there\n")
    run = Runner()
    code, _out, err = run("show", "ffffffffffff", "-o", str(notes))
    assert code == 1 and notes.read_text() == "what was there\n"
    oid = run.ok("give", "apple", "5").strip().splitlines()[-1]
    assert run.ok("show", oid[:12], "-o", str(notes)) == ""
    assert "apple" in notes.read_text() and "what was there" not in notes.read_text()


def test_a_strangers_far_date_and_a_strangers_option_do_not_reach_my_offer(env, tmp_path, monkeypatch):
    """Anyone may publish a give whose window ends past every calendar, and
    one that names my give as its underlying. `show` of the first raised,
    and with the second so did `show` of my own offer, which also listed a
    stranger's "option" the gate never lets clear (the review's R5a F12)."""
    from loopmarket.announce import open_announcements
    _od_with_prelude(tmp_path / "opts.od",
                     [("graph-dimension", ["dimension"]), ("option", ["graph-dimension"]), ("apple", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "opts.od"))
    registry = f"file:{tmp_path / 'registry'}"
    monkeypatch.setenv("LOOP_REGISTRY", registry)
    run = Runner()
    mine = run.ok("give", "1kg", "apple", "10").strip().splitlines()[-1]
    run.ok("announce")
    theirs = OfferRegistry(cli.stores._open_book(f"rs:{tmp_path / 'mallory'}").store)
    pins = run.session.catalogue.pins
    far = give("mallory", Thing(("apple",)), 1, valid=TimeWindow(0, 2**62), nonce=1, **pins)
    option = give("mallory", Thing(("option(apple)",), 1, "kg"), 1, valid=TimeWindow(0, 2**62), nonce=2,
                  underlying=mine, exercise=TimeWindow(0, 2**62), **pins)
    theirs.publish(far)
    theirs.publish(option)
    theirs.commit()
    open_announcements(registry).announce(f"rs:{tmp_path / 'mallory'}", owner="mallory")
    run = Runner()
    shown = run.ok("show", far.offer_id[:12])
    assert f"@{2**62}" in shown
    shown = run.ok("show", mine[:12])
    assert "state    open" in shown and "option" not in shown and "mallory" not in shown


def test_an_import_reads_every_line_before_it_publishes_one(env, tmp_path, monkeypatch):
    """A file with a line that is no offer record imports nothing, and says
    which line; without FILE in a batch, the lines after `import` are the
    batch's commands, not records (the review's R5a F13)."""
    run = Runner()
    run.ok("give", "apple", "5")
    good = run.ok("export").strip()
    feed = tmp_path / "feed.jsonl"
    things = lambda: [r.split("\t")[4] for r in Runner().ok("offers", "--raw").splitlines()]   # noqa: E731
    for n, bad in enumerate(("{ this line is broken", "[1, 2]", good.replace('"v":', '"extra":1,"v":'))):
        feed.write_text(good + "\n" + bad + "\n")
        monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / f'other{n}'}")
        other = Runner()
        code, _out, err = other("import", str(feed))
        assert code == 1 and "line 2 is not an offer record" in err and "nothing was imported" in err, err
        other.ok("give", "piano-lesson", "30")                       # the next command publishes its own only
        assert things() == ["piano-lesson"]
    feed.write_text(good + "\n")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'third'}")
    third = Runner()
    code, _out, err = third("import", str(feed))
    assert code == 0 and err.strip() == "1" and things() == ["apple"]
    code, out, err = third.batch("import\ngive piano-lesson 30\n")
    assert code == 1 and "import needs FILE here" in err and "is not an offer record" not in err
    assert things() == ["apple"]                    # the line after it was no data, and the batch stopped there


def test_what_a_failed_command_staged_is_not_published_by_the_next(env, monkeypatch):
    """One session keeps one book open for every line of a batch or of the
    prompt. A command that staged a record and then failed left it there,
    and the next command's commit published it (the review's R5b-20). Here
    the store is down when `give apple` commits: the `give` after it
    publishes itself only."""
    from loopmarket.registry import OfferRegistry
    run = Runner()
    real, failed = OfferRegistry.commit, []

    def down_once(self, *args, **kwargs):
        if not failed:
            failed.append(self)
            raise OSError("the node is down")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(OfferRegistry, "commit", down_once)
    code, _out, err = run("give", "apple", "5")
    assert code == 1 and "the node is down" in err, err
    run.ok("give", "piano-lesson", "30")
    assert [r.split("\t")[4] for r in Runner().ok("offers", "--raw").splitlines()] == ["piano-lesson"]


def test_set_takes_nothing_that_every_later_offer_refuses(loop, monkeypatch):
    """`set` had rules of its own, and let through what the next give or
    want refused, or published (the review's R5a F15): a claim period of
    0, a price of zero, an amount in words, a ladder that falls, a validity
    that has ended. It reads each value with the reader publishing uses."""
    run = loop
    for key, value, said in (
            ("default_asset", "xdai xDAI 0", "default_asset's price is a positive amount"),
            ("default_asset", "xdai xDAI", "default_asset is `CATEGORY... UNIT PRICE`"),
            ("require_accepts", "btc sat abc", "require_accepts's price is an amount"),
            ("require_resolvers", "min:lots", "require_resolvers' min is an amount"),
            ("require_credentials", "dentist", "require_credentials entry 'dentist' is"),
            ("bond", "sixty euros", "bond is an amount of the default asset, or"),
            ("bond", "sixty", "bond is an amount"),
            ("valid", "2020-01-01..2020-02-01", "ended 2020-02-02T00:00:00Z"),
            ("oracle", "telepathy", "oracle is countersign"),
            ("require_door", "retina", "require_door is possession or photo")):
        code, out, err = run("set", key, value)
        assert code == 1 and said in err, (key, value, err)
        assert run.ok("set", key).strip() in (f"{key} =", f"{key} = 30d", f"{key} = countersign"), key
    run.ok("set", "require_point", "5")
    code, out, err = run("set", "require_cancel", "9")
    assert code == 1 and "require_cancel (9) is more than require_point (5)" in err
    run.ok("set", "require_cancel", "2")
    code, out, err = run("set", "require_point", "1")                    # in either order
    assert code == 1 and "require_cancel (2) is more than require_point (1)" in err
    for key in ("require_point", "require_cancel"):
        run.ok("set", key, "")
    run.ok("set", "require_credentials", "dentist-licensed attested")     # well spelt; the catalogue lacks the word
    code, out, err = run("want", "apple", "home", "6")
    assert code == 1 and "credential category 'dentist-licensed' is not in the catalogue" in err
    run.ok("set", "require_credentials", "")
    run.ok("set", "claim_max", "0")                                       # 0 is no bound, at `set` and at the offer
    run.ok("set", "require_claim", "0")
    assert "v4" in run.ok("give", "apple", "home", "5")
    assert "v4" in run.ok("want", "apple", "home", "6")


def test_an_asset_the_catalogue_lacks_is_said_at_set_and_the_advice_names_the_catalogue(loop):
    """The guide's `set default_asset 'xdai xDAI 1'` went through without
    a word where the catalogue has no `xdai` (the default one has none),
    and from then on every give and want was refused with advice that
    failed or forked: `odag put xdai money` writes to odag's own store,
    and nothing said that the word put into loop's catalogue makes it
    another catalogue (the 2026-11 review's D1 F02)."""
    run = loop
    code, out, err = run("set", "default_asset", "doge DOGE 1")
    assert code == 0 and err.startswith("note: doge is not in the catalogue: an offer that takes this default_asset")
    code, out, err = run("set", "default_asset", "xdai xDAI 1")
    assert code == 0 and err == ""
    for key, value in (("require_accepts", "btc sat 1/2000; doge DOGE 1"), ("bond", "5DOGE doge 5"),
                       ("require_credentials", "dentist-licensed attested")):
        code, out, err = run("set", key, value)
        assert code == 0 and err.count("is not in the catalogue") == 1, (key, err)
        run.ok("set", key, "")
    run.ok("set", "bond", "5")
    run.ok("set", "default_asset", "doge DOGE 1")
    code, out, err = run("give", "apple", "home", "5")
    assert code == 1 and "asset category 'doge' is not in the catalogue" in err
    assert "odag put doge money" not in err
    assert f"`odag -f {os.environ['LOOP_CATALOGUE']} put doge PARENT` adds it to your catalogue alone" in err


def test_a_setting_from_the_environment_is_read_by_the_same_rule(loop, monkeypatch):
    """What `set` refuses arrived unchecked by a flag or the environment
    (the review's R5b-22): an oracle no clearing accepts went into an
    immutable give, a door level nobody knows was a bare `loop: retina`,
    and a clearing contract typed without its RPC read as no contract, so
    the book's fills were the authority again. And `set` under a variable
    that wins changed nothing in force without a word."""
    run = loop
    listed = len(run.ok("mine").splitlines())
    for var, value, line, said in (
            ("LOOP_ORACLE", "telepathy", ("give", "apple", "home", "5"), "oracle is countersign"),
            ("LOOP_REQUIRE_DOOR", "retina", ("want", "apple", "home", "5"), "require_door is possession or photo"),
            ("LOOP_VALID", "2020-01-01..2020-02-01", ("give", "apple", "home", "5"), "ended 2020-02-02T00:00:00Z"),
            ("LOOP_BEAT", "0x4A35ee6e86C266de94134BaD5523A8D7C8fA5cF4", ("offers",), "beat is chain:RPC_URL@CONTRACT, not 0x4A35"),
            ("LOOP_ESCROW", "chian:https://user:hunter2hunter2@rpc.example/@0xE", ("give", "apple", "home", "5"),
             "escrow is chain:RPC_URL@CONTRACT, or the contract's address alone")):
        monkeypatch.setenv(var, value)
        if var == "LOOP_ESCROW":
            monkeypatch.setenv("LOOP_BOND", "60EUR stablecoin-eur 45")
        code, out, err = run(*line)
        assert code == 1 and said in err and "hunter2" not in err and "rpc.example" not in err, (var, err)
        monkeypatch.delenv(var)
    monkeypatch.delenv("LOOP_BOND")
    assert len(run.ok("mine").splitlines()) == listed                    # none of them published anything
    for key, value in (("beat", "0x4A35ee6e86C266de94134BaD5523A8D7C8fA5cF4"), ("auction", "soon"),
                       ("escrow", "https://rpc.example/v2/hunter2hunter2@0xE")):
        code, out, err = run("set", key, value)
        assert code == 1 and f"{key} is chain:RPC_URL@CONTRACT" in err and "hunter2" not in err, err
    run.ok("set", "auction", "memory:")
    run.ok("set", "escrow", "0xE")                                        # an address alone: a declaration
    run.ok("set", "beat", "chain:http://x@0x1")
    for key in ("auction", "escrow", "beat"):
        run.ok("set", key, "")
    # a variable that wins: the config is written, and `set` says what stays in force
    monkeypatch.setenv("LOOP_MAKER", "amara")
    code, out, err = run("set", "maker", "bruno")
    assert code == 0 and "note: maker = amara is still in force: LOOP_MAKER in the environment" in err
    code, out, err = run("set", "maker", "amara")
    assert code == 0 and err == ""
    monkeypatch.delenv("LOOP_MAKER")
    assert run.ok("set", "maker").strip() == "maker = amara"


def test_a_book_that_is_only_read_is_never_created(loop, tmp_path, monkeypatch):
    """A peer's book named by a mistyped `rs:` path was created empty and
    read without a word (the review's R5b-23): `offers` showed my book
    alone, exit 0, and left a directory behind. Only the session's own
    book is made where there is none."""
    run = loop
    run.ok("give", "apple", "home", "5")
    typo = tmp_path / "brunos-bok"
    monkeypatch.setenv("LOOP_PEERS", f"rs:{typo}")
    code, out, err = run("offers")
    assert code == 1 and f"rs:{typo}: no book there" in err and not typo.exists()
    monkeypatch.delenv("LOOP_PEERS")
    monkeypatch.setenv("LOOP_REGISTERS", f"board=rs:{typo}")
    with pytest.raises(ValueError, match="no book there"):
        cli.clients._registers(run.session)
    assert not typo.exists()
    monkeypatch.delenv("LOOP_REGISTERS")
    monkeypatch.setenv("LOOP_BOOK", f"rs:{tmp_path / 'a-new-book'}")     # my own: made by the first offer
    Runner().ok("give", "apple", "home", "5")
    assert (tmp_path / "a-new-book" / "root").exists()


def test_a_line_with_two_places_that_share_nothing_is_refused(loop):
    """`give apple HERE THERE 5` was published, and described nothing: a
    thing is in the intersection of its terms, so the index files no such
    give and no want at either place meets it (the review's R5a F16). The
    person probably meant either, and nothing said the offer was dead."""
    run = loop
    listed = run.ok("mine")
    for line in (("give", "1kg", "apple", "41.90,12.50±5km", "47.06,15.51±5km", "5"),
                 ("give", "1kg", "apple", "today", "tomorrow", "5"),
                 ("want", "1kg", "apple", "41.90,12.50±1km", "47.06,15.51±1km", "6"),
                 ("want", "1kg", "apple", "home", "+", "1", "bicycle", "today", "tomorrow", "9")):
        code, out, err = run(*line)
        assert code == 1 and "share nothing" in err and "make two offers, one for each" in err, (line, err)
    assert "geo(41.855033..41.944967,12.439544..12.560456) and geo(47.015033" in run(
        "give", "1kg", "apple", "41.90,12.50±5km", "47.06,15.51±5km", "5")[2]
    assert run.ok("mine") == listed                                       # nothing was published
    # two places that overlap are one place, where they overlap; a place and a day are two heads
    run.ok("give", "1kg", "apple", "41.90,12.50±5km", "41.91,12.51±5km", "5")
    run.ok("give", "1kg", "apple", "home", "today", "5")


def test_a_guarantee_that_is_set_and_not_applied_is_a_note(loop, monkeypatch):
    """A deductible with no bond, a `require_cancel` with no point, and a
    ladder on an offer with no time ahead of it were left out of the offer
    without a word (the review's R5a F14): the block showed an offer
    without them and did not say why."""
    run = loop
    run.ok("set", "deductible", "9")
    out = run.ok("give", "apple", "home", "5")
    assert "note     deductible 9 not applied: it is what a claim leaves of a bond, and no bond is set" in out
    run.ok("set", "deductible", "")
    run.ok("set", "require_cancel", "5")
    out = run.ok("want", "apple", "home", "6")
    assert "note     require_cancel 5 not applied: a ladder rises to require_point, which is not set" in out
    run.ok("set", "require_point", "50")
    run.ok("set", "default_asset", "xdai xDAI 2")
    for terms, why in ((("home",), "names no time with a start"),
                       (("home", "today"), "is for a time that has begun"),
                       (("home", "..+7d"), "names no time with a start")):
        out = run.ok("want", "apple", *terms, "6")
        assert f"note     require_cancel 5 not applied: the offer {why}" in out and "ladder " not in out, out
    out = run.ok("want", "apple", "home", "+2d..+3d", "6")               # a time ahead: the ladder, and no note
    assert "ladder " in out and "not applied" not in out
    out = run.ok("want", "apple", "home", "+", "1", "bicycle", "home", "9")
    assert "note     require_cancel 5 not applied" in out
    for key in ("require_cancel", "require_point", "default_asset"):
        run.ok("set", key, "")
    assert "not applied" not in run.ok("give", "apple", "home", "5")


def test_a_deposit_is_a_gives_and_what_asks_one_a_wants(loop, monkeypatch):
    """Question 59 (Peter, 2026-12-03, option 1). `bond` is "my deposit on
    every give", and it landed on wants too: a want said `bond 5xDAI`,
    which no command funds and no clearing reserves, and it met a give's
    `require_point`, so a giver read as backed a taker who was not. A
    deposit and its deductible are a give's. What asks a deposit,
    `require_point` with its ladder and `require_escrows`, is a want's; on
    a give it is left out, and the block says so."""
    run = loop
    run.ok("set", "default_asset", "xdai xDAI 1")
    run.ok("set", "bond", "5")
    run.ok("set", "deductible", "1")
    out = run.ok("want", "apple", "home", "6")
    assert "bond 5xDAI" not in out and "not applied" not in out and "  v4" in out
    assert "bond 5xDAI xdai worth 5" in run.ok("give", "bicycle", "home", "7")
    for key in ("bond", "deductible"):
        run.ok("set", key, "")
    # amara asks a deposit of whoever gives to her; her own give carries no such demand
    run.ok("set", "require_point", "5")
    run.ok("set", "require_cancel", "2")
    out = run.ok("give", "bicycle", "home", "+2d..+3d", "8")
    assert "requires" not in out and "  v4" in out
    assert ("  note     require_point 5, require_cancel 2 not applied to a give: they ask a deposit of "
            "whoever gives to me, and no deposit stands behind a want\n") in out
    out = run.ok("want", "apple", "home", "+2d..+3d", "9")
    assert "requires point 5" in out and "ladder " in out and "not applied" not in out
    # so a taker with no deposit takes her give, as every taker is
    for key in ("require_point", "require_cancel"):
        run.ok("set", key, "")
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    run.ok("want", "bicycle", "home", "+2d..+3d", "9")
    assert "amara gives bicycle" in run.ok("matches")


def test_a_draft_is_offered_as_its_line_would_be(env, tmp_path, monkeypatch):
    """The 2026-11 review's R5a F17. A composed draft took `valid(3d)` and
    was offered for the setting's 30 days; `offer` wrote back the list of
    drafts it had read before it asked, so a draft made meanwhile in
    another terminal was gone; and a draft made under one catalogue was
    offered under another that does not know its words."""
    run = Runner()
    code, out, err = run("draft", "pair", "want", "piano-lesson", "+", "music-lesson", "valid(3d)", "50")
    assert code == 1 and "a draft has no validity of its own" in err
    run.ok("draft", "a", "want", "piano-lesson", "12")
    asked = cli.entry._confirm

    def meanwhile(reused, out):                       # the second terminal, while the question waits
        Runner().ok("draft", "b", "want", "music-lesson", "7")
        return asked(reused, out)

    monkeypatch.setattr(cli.entry, "_confirm", meanwhile)
    run.ok("offer", "a")
    monkeypatch.setattr(cli.entry, "_confirm", asked)
    assert [line for line in run.ok("drafts").splitlines() if not line.startswith(" ")] == ["b  want music-lesson 7"]
    _od_with_prelude(tmp_path / "other.od", [("ride", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "other.od"))
    code, out, err = Runner()("offer", "b")
    assert code == 1 and "unknown category: music-lesson" in err and "draft it again" in err
    assert Runner()("mine")[1].count("music-lesson") == 0


def test_a_spelling_that_made_another_offer_is_refused(loop):
    """The 2026-11 review's R5a F19: lines that were published as
    something other than what they say (a thousand as one of the unit
    `e3`, another script's digits, a decimal comma as a square of the
    Earth, an option's premium as the price of a thing with no category),
    and refusals that named the wrong thing."""
    run = loop
    listed = run.ok("mine")
    for line, said in (
            (("give", "1e3", "apple", "home", "100"), "1e3: write the quantity out in digits"),
            (("give", "٣kg", "apple", "home", "100"), "a number is written with the digits 0 to 9"),
            (("give", "3kg", "apple", "home", "١٠٠"), "a number is written with the digits 0 to 9"),
            (("give", "5kg", "apple", "12,50"), "12,50: with a comma this is a place (12° north, 50° east)"),
            (("give", "5kg", "apple", "1,000"), "A price has no comma (1.000, or 1000)"),
            (("give", "3..5", "apple", "home", "100"), "3..5: a floor needs a step it is a multiple of (`3..5:1`"),
            (("give", "3kg..5kg:2kg", "apple", "home", "100"), "the step is a bare number, in the quantity's unit (`3kg..5kg:2`)"),
            (("give", "3g..5kg", "apple", "home", "100"), "the floor and the quantity are in one unit (`3kg..5kg`)"),
            (("give", "10kg", "2026-10"), "a thing with no bare category has none to reuse")):
        code, out, err = run(*line)
        assert code == 1 and said in err, (line, err)
    assert run.ok("mine") == listed                                       # none was published
    # what each was close to reads
    run.ok("give", "3..5:1", "apple", "home", "100")
    run.ok("give", "4kg..6kg:2", "apple", "home", "100")
    assert "geo(11.5..12.5,49.5..50.5)" in run.ok("give", "5kg", "apple", "12,50", "7")   # a place, then a price
    out = run.ok("give", "3kg", "apple", "home", "100/3")                 # as the block prints such a price
    assert "price    100/3 (" in out
    plain = run.ok("give", "apple", "home", "+2d..+9d", "20").strip().splitlines()[-1]
    for premium in ("5_000", "1.5e3", ".5", "5."):
        code, out, err = run("option", plain[:12], "--until", "1d", "--premium", premium)
        assert code == 1 and f"--premium {premium}: an amount is digits" in err, (premium, err)
    code, out, err = run("exercise", plain[:12], "1_500")
    assert code == 1 and "1_500 is no price" in err
    # a name of mine for a quantity term is refused as the term is
    from ontodag.prelude import apply as apply_prelude
    personal = run.session.personal_session
    apply_prelude(personal.dag)
    personal.dag.put("heavy", ["mass(10kg..)"])
    personal.save()
    again = Runner()
    for line in (("give", "apple", "mass(10kg..)", "5"), ("give", "apple", "heavy", "5")):
        code, out, err = again(*line)
        assert code == 1 and "a quantity term is accepted by the grammar but not encodable" in err, (line, err)


def test_a_setup_that_stops_at_the_first_start_does_not_end_loop(env, monkeypatch, capsys):
    """The first `loop` at a terminal runs the setup. Ctrl-D at a question,
    or a node whose balance could not be read, ended `loop` in a traceback
    with the configuration half written (R5b-19); the command that was
    asked for now still runs, and a line says how to run the setup again."""
    import sys
    import urllib.error
    from loopmarket.cli import shell

    class Terminal(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.setattr(shell, "first_start", lambda: True)
    for exc, said in ((EOFError(), "setup skipped"),
                      (urllib.error.URLError("connection refused"), "the setup stopped: ")):
        def stopped(out, exc=exc):
            raise exc
        monkeypatch.setattr(shell, "run_setup", stopped)
        monkeypatch.setattr(sys, "stdin", Terminal(""))
        monkeypatch.setattr(sys, "stdout", Terminal())
        with pytest.raises(SystemExit):
            shell.main(["set", "maker"])
        err = capsys.readouterr().err
        assert said in err and "Traceback" not in err
        if "stopped" in said:
            assert "`loop setup` runs it again" in err


def test_require_escrows_names_the_escrows_i_accept(loop, monkeypatch):
    """Question 68 at the prompt. `require_escrows` took any words, and
    the record carried them as "kinds" nothing compared. It takes the
    escrows by address, `mine` for the one `escrow` names; a give whose
    deposit is in another escrow is not matched with the want; and `show`
    says why a want written with a kind's word meets nothing."""
    from loopmarket.schema import Acceptance, Requires
    house, own = "0x" + "E5" * 20, "0x" + "b0" * 20
    run = loop
    run.ok("set", "default_asset", "xdai xDAI 1")
    run.ok("set", "require_point", "5")
    code, _out, err = run("set", "require_escrows", "contract")
    assert code == 1 and "by its address" in err and "`mine`" in err and "a kind is not compared" in err
    code, _out, err = run("set", "require_escrows", "mine")
    assert code == 1 and "no escrow is set" in err
    code, _out, err = run("set", "require_escrows", "0x1234")
    assert code == 1 and "by its address" in err
    monkeypatch.setenv("LOOP_ESCROW", "0xE")
    code, _out, err = run("set", "require_escrows", "mine")
    assert code == 1 and "0xE, which is no address" in err
    monkeypatch.setenv("LOOP_ESCROW", house)                    # a declaration: nothing reads it
    run.ok("set", "require_escrows", "mine")
    out = run.ok("want", "apple", "home", "11")
    assert f"  escrow {house}  " in out
    asked = next(o for o in run.session.book.offers() if o.kind == "want")
    assert asked.requires.escrows == (house,)
    run.ok("set", "require_escrows", f"{own} mine")
    out = run.ok("want", "bicycle", "home", "11")
    assert f"  escrow {house} {own}  " in out or f"  escrow {own} {house}  " in out
    for key in ("require_point", "require_escrows"):
        run.ok("set", key, "")
    # bruno's deposit is in the escrow amara accepts, chen's in one of chen's own choosing
    for maker, escrow in (("bruno", house), ("chen", own)):
        monkeypatch.setenv("LOOP_MAKER", maker)
        monkeypatch.setenv("LOOP_ESCROW", escrow)
        giver = Runner()
        giver.ok("set", "bond", "5")
        assert f"in {escrow}" in giver.ok("give", "apple", "home", "10")
        giver.ok("set", "bond", "")
    monkeypatch.delenv("LOOP_ESCROW")
    monkeypatch.setenv("LOOP_MAKER", "dana")
    matches = Runner().ok("matches")
    assert "bruno gives apple" in matches and "to amara" in matches and "chen gives" not in matches
    # a want of before: its list says `contract`
    old = want("erin", Thing(("apple",)), 12, valid=TimeWindow(0, NOW + 10 * 86_400), nonce=7,
               ontology_root="", registry_version=REGISTRY_VERSION, contract_version=CONTRACT_VERSION,
               requires=Requires(point=5, accepts=(Acceptance(("xdai",), "xDAI", 1),), escrows=("contract",)))
    reader = Runner()
    reader.session.book.publish(old)
    reader.session.book.commit()
    reader = Runner()
    shown = reader.ok("show", old.offer_id[:12])
    assert "escrow contract" in shown and "is no address" in shown and "re-posted" in shown
    assert "to erin" not in reader.ok("matches")
    assert "is no address" not in reader.ok("show", asked.offer_id[:12])


def test_a_reader_counts_what_its_escrow_holds_only_for_a_bond_that_names_it(loop, monkeypatch):
    """Question 68's second piece at the prompt. Amara asks a deposit of 5
    in any escrow. Bruno's bond names the escrow the reader has set,
    Chen's one of Chen's own; the reader's escrow holds 5 behind each
    offer id (it takes a deposit behind any). `matches` and `loops` listed
    Chen's give too, though that escrow reserves nothing for a bond that
    names another. Read with no escrow, both declarations stand."""
    house, own = "0x" + "e5" * 20, "0x" + "b0" * 20
    run = loop
    run.ok("set", "default_asset", "xdai xDAI 1")
    run.ok("set", "require_point", "5")
    run.ok("want", "apple", "home", "11")
    run.ok("set", "require_point", "")
    for maker, escrow in (("bruno", house), ("chen", own)):
        monkeypatch.setenv("LOOP_MAKER", maker)
        monkeypatch.setenv("LOOP_ESCROW", escrow)                   # a declaration: nothing is read
        giver = Runner()
        giver.ok("set", "bond", "5")
        giver.ok("give", "apple", "home", "10")
        giver.ok("set", "bond", "")
    monkeypatch.setenv("LOOP_MAKER", "dana")
    monkeypatch.delenv("LOOP_ESCROW")
    both = Runner().ok("matches")
    assert "bruno gives apple" in both and "chen gives apple" in both

    class Escrow:
        address = "0x" + "E5" * 20                                  # as a client spells it: case apart

        def held(self, offer_id):
            return 5 * 10 ** 18

        free = held
    monkeypatch.setenv("LOOP_ESCROW", f"chain:test@{house}")
    monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: Escrow())
    listed = Runner().ok("matches")
    assert "bruno gives apple" in listed and "chen gives" not in listed


def test_a_line_whose_thing_is_over_the_bound_is_refused_with_the_number(env, tmp_path, monkeypatch):
    """Question 63 at the prompt: the concepts of one thing total at most
    512 characters, and `give` and `want` say so instead of publishing a
    record no reader would take."""
    od = tmp_path / "town.od"
    _od_with_prelude(od, [("apple", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(od))
    long = "about(" + " ".join(f"count({i})" for i in range(1, 80)) + ")"
    assert len(long) > 512
    run = Runner()
    for verb in ("give", "want"):
        code, out, err = run(verb, "apple", long, "5")
        assert code == 1 and "a thing's concepts: " in err and "at most 512" in err, err
    assert list(run.session.book.offers()) == []
    run.ok("give", "apple", "about(" + " ".join(f"count({i})" for i in range(1, 9)) + ")", "5")


def test_watch_and_show_say_when_a_fill_of_my_want_has_no_reservation(loop, monkeypatch):
    """Question 64 (Peter, 2026-12-03: option 2, with this addition).
    Amara's want asks a deposit of 5; Bruno declares one in the escrow and
    pays nothing in. A clearing that reads no escrow clears the loop on
    the declaration, and every reader's fold holds the fill: the fold does
    not weigh an escrow, so that there is one fold for every reader. Amara
    is the one exposed and has the escrow's RPC, so she is told: `watch`
    says once that no reservation stands behind the fill, and `show`
    notes it for as long as that is so. Under a chain only a loop a
    finalized beat recorded is a fill to speak of."""
    from fractions import Fraction

    from loopmarket.registry import LegRecord
    house = "0x" + "e5" * 20
    run = loop
    run.ok("set", "default_asset", "xdai xDAI 1")
    run.ok("set", "require_point", "5")
    want_id = run.ok("want", "apple", "home", "11").strip().splitlines()[-1]
    run.ok("set", "require_point", "")
    run.ok("give", "bicycle", "home", "9")
    monkeypatch.setenv("LOOP_MAKER", "bruno")
    monkeypatch.setenv("LOOP_ESCROW", house)                         # declared: nothing reads it
    bruno = Runner()
    bruno.ok("set", "bond", "5")
    give_id = bruno.ok("give", "apple", "home", "10").strip().splitlines()[-1]
    bruno.ok("set", "bond", "")
    bruno.ok("want", "bicycle", "home", "10")
    assert "cleared" in bruno.ok("clearing")                         # on the declaration
    (loop_id,) = bruno.session.book.loops_of(want_id)
    record = bruno.session.book.store.get(f"loop/{loop_id}")
    monkeypatch.setenv("LOOP_MAKER", "amara")
    out = Runner().ok("watch", "--once")                             # an address alone: no escrow to ask
    assert f"filled   {want_id[:12]}" in out and "unbacked" not in out
    assert "no reservation" not in Runner().ok("show", want_id[:12])

    class Escrow:
        address, reserved, asked = house, 0, []

        def reservation(self, offer_id, loop):
            self.asked.append((offer_id, loop))
            return {"amount": self.reserved, "wanter": "0x" + "a1" * 20, "settled": False}

    escrow = Escrow()
    monkeypatch.setattr(cli.clients, "_escrow_client", lambda session: escrow)
    monkeypatch.setenv("LOOP_ESCROW", f"chain:test@{house}")
    out = Runner().ok("watch", "--once")
    assert (f"unbacked {want_id[:12]} in loop {loop_id[:16]}…: my want asks a deposit of its giver, and the "
            f"escrow holds no reservation behind {give_id[:12]} for this loop") in out
    assert escrow.asked == [(give_id, loop_id)]
    assert "unbacked" not in Runner()("watch", "--once")[1]          # told once
    shown = Runner().ok("show", want_id[:12])
    assert f"  note     filled in loop {loop_id[:16]}…, and the escrow holds no reservation behind {give_id[:12]}" \
        in shown
    assert "no reservation" not in Runner().ok("show", give_id[:12])  # bruno's give is not my want
    escrow.reserved = 5 * 10 ** 18                                   # the clearing reserved it
    assert "no reservation" not in Runner().ok("show", want_id[:12])

    # under a chain the loop is a fill only once a finalized beat recorded it
    class Chain:
        finalized = False

        def filled(self, offer_id):
            return Fraction(1) if self.finalized else Fraction(0)

        def beats(self):
            return [{"beat": 1, "finalized": self.finalized, "book_root": record["book_root"], "time": NOW,
                     "submitter": "0x" + "c1" * 20}]

        def pending_fills(self, beat):
            return [(oid, Fraction(1), Fraction(0)) for leg in LegRecord.of_loop(record) for oid in leg.offer_ids]

    chain, escrow.reserved = Chain(), 0
    monkeypatch.setattr(cli.clients, "_beat_client", lambda session: chain)
    monkeypatch.setenv("LOOP_BEAT", "chain:test@0x" + "be" * 20)
    assert "no reservation" not in Runner().ok("show", want_id[:12])  # pending: no fill yet
    chain.finalized = True
    assert "the escrow holds no reservation behind" in Runner().ok("show", want_id[:12])
