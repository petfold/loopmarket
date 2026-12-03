"""Offer form invariants: uniformity, canonicity, content addressing."""

import pytest

from loopmarket.schema import Offer, Thing, TimeWindow, Tokens, give, want

W = dict(valid=TimeWindow(0, 10_000))


def test_uniform_form_enforced():
    # two Thing sides
    with pytest.raises(ValueError):
        Offer(maker="a", gives=Thing(("x",)), wants=Thing(("y",)), **W)
    # two Tokens sides
    with pytest.raises(ValueError):
        Offer(maker="a", gives=Tokens("a", 1), wants=Tokens("a", 2), **W)
    # token side must be the maker's own token
    with pytest.raises(ValueError):
        Offer(maker="a", gives=Thing(("x",)), wants=Tokens("b", 1), **W)


def test_kind_and_unit_price():
    a = give("a", Thing(("x",), qty=4, divisible=True), 100, **W)
    b = want("b", Thing(("x",), qty=2, divisible=True), 60, **W)
    assert a.kind == "give" and b.kind == "want"
    assert a.unit_price == 25 and b.unit_price == 30


def test_content_address_is_canonical_and_sensitive():
    a1 = give("a", Thing(("y", "x")), 10, nonce=7, **W)   # concept order...
    a2 = give("a", Thing(("x", "y")), 10, nonce=7, **W)   # ...never matters
    assert a1.offer_id == a2.offer_id
    a3 = give("a", Thing(("x", "y")), 11, nonce=7, **W)   # content always does
    assert a3.offer_id != a1.offer_id


def test_record_roundtrip():
    o = want("m", Thing(("p", "q"), qty=3, unit="kg", divisible=True), 42,
            bond=5.0, oracle="photo", arbitrator="arb-1", nonce=99,
            registry_version="4.1", contract_version="0.1", **W)
    assert Offer.from_record(o.to_record()) == o
    assert Offer.from_record(o.to_record()).offer_id == o.offer_id


def test_version_dispatch_fails_closed():
    o = give("a", Thing(("x",)), 10, nonce=7, **W)
    rec = o.to_record()
    assert rec["v"] == 4
    with pytest.raises(ValueError):
        Offer.from_record(dict(rec, v=8))        # unknown future version
    with pytest.raises(ValueError):
        Offer.from_record(dict(rec, v=5))        # a v5 record carries requires
    with pytest.raises(ValueError):
        Offer.from_record({k: v for k, v in rec.items() if k != "v"})
    with pytest.raises(ValueError):              # a field this version does not define
        Offer.from_record(dict(rec, service=[1_000, 2_000]))


def test_v1_records_re_encode_as_v1(golden):
    # an offer read from an old book must reproduce its original id (U2):
    # version is identity, never silently upgraded on the way through
    rec = next(r for k, r in golden.items() if k.startswith("offer/") and r["v"] == 1)
    assert "registry_version" not in rec
    v1 = Offer.from_record(rec)
    assert v1.v == 1 and v1.to_record() == rec
    v2 = Offer.from_record(dict(rec, v=2, registry_version="", contract_version=""))
    assert v2.offer_id != v1.offer_id            # the bump is part of identity


def test_time_windows_fit_within():
    assert TimeWindow(0, 100).contains(TimeWindow(10, 90))
    assert not TimeWindow(0, 100).contains(TimeWindow(10, 101))
    assert TimeWindow(0, 100).overlaps(TimeWindow(99, 200))
    assert not TimeWindow(0, 100).overlaps(TimeWindow(100, 200))



def test_a_record_number_can_neither_stall_nor_crash_the_reader():
    """Records are untrusted input. `q` read `"1e10000000"` by computing
    10**10000000 (12 s, and each further digit of the exponent costs at
    least ten times more), and let `"1/0"` escape as ZeroDivisionError,
    which the fold's admission rules do not catch (both found 2026-10-09
    by fuzzing `Offer.from_record`). The bomb here is finite, so that a
    regression fails the timing check rather than hanging the suite."""
    import time
    from fractions import Fraction

    from loopmarket.schema import q
    for text in ("1/0", "1e10000000", "1e-10000000", "1e4_000_000", "1e-4_000_000", "1E9_999_999"):
        started = time.perf_counter()
        with pytest.raises(ValueError):
            q(text)
        assert time.perf_counter() - started < 1
    assert q("1e3") == 1000 and q("21/2") == Fraction(21, 2) and q("10.5") == Fraction(21, 2)
    assert q("1e1_0") == 10 ** 10                      # digit groups a person may type are still read


def test_a_records_number_has_one_spelling_and_is_read_at_the_cost_of_its_length():
    """The 2026-11 review's R1-2. `q` reads what a person types; a record
    is a stranger's bytes, and `q` on `"1e4_000_000"` computed 10**4000000
    inside every reader's fold (the guard read the exponent as 4). A v4
    record's number is read by `exact`: `n` or `n/d` in ASCII digits, the
    spelling `rat` writes, and nothing else."""
    import time
    from fractions import Fraction

    from loopmarket.schema import exact, rat
    assert exact("3") == 3 and exact("21/2") == Fraction(21, 2) and exact("-5") == -5
    for value in (3, Fraction(21, 2), Fraction(-7, 3), 10 ** 40):
        assert exact(rat(value)) == value
    for text in (" 3 ", "+3", "3.0", "1e1", "1_0", "٣", "", "/", "3/", "/3", "1/0", "1e4_000_000",
                 "9" * 4301, 3, 3.0, None, True, ["3"]):
        started = time.perf_counter()
        with pytest.raises(ValueError):
            exact(text)
        assert time.perf_counter() - started < 0.1
    record = give("mallory", Thing(("apple",), 3, "kg"), 10, nonce=1, valid=TimeWindow(0, 10)).to_record()
    record["gives"]["qty"] = "1e999_999_999"
    started = time.perf_counter()
    with pytest.raises(ValueError):
        Offer.from_record(record)
    assert time.perf_counter() - started < 0.1


def _with(record, path, value):
    import copy
    record = copy.deepcopy(record)
    at = record
    for key in path[:-1]:
        at = at[key]
    at[path[-1]] = value
    return record


def _v5_record(**valid):
    from loopmarket.schema import Acceptance, Bond, Requires
    return give("mallory", Thing(("apple",), 3, "kg", step=0), 10, nonce=1,
                requires=Requires(point=5, ladder=((3600, 5), (0, 2)), accepts=(Acceptance(("eur",), "EUR", 1),),
                                  oracles=("countersign", "possession")),
                bond=Bond(Thing(("eur",), 10, "EUR"), 10, "0xE"), **valid).to_record()


def test_a_wrong_typed_field_is_refused_when_the_record_is_read():
    """The 2026-11 review's R1-1 and BR-3. JSON holds any type in any
    field, and `from_record` checked versions and shapes, never types: an
    offer whose `valid` was `["a", null]` read, re-encoded to the bytes it
    was read from, passed the fold, and raised in the first listing or
    matching pass of every reader. Each field is now asked for its type
    when the offer is built, and the record is refused with ValueError."""
    valid = dict(valid=TimeWindow(0, 2_000_000_000))
    plain = give("mallory", Thing(("apple",), 3, "kg", step=0), 10, nonce=1, **valid).to_record()
    v5 = _v5_record(**valid)
    v6 = give("mallory", Thing(("apple",), 3, "kg", step=0), 10, nonce=1, claim_max=5, **valid).to_record()
    assert Offer.from_record(plain) and Offer.from_record(v5) and Offer.from_record(v6)       # the controls read
    wrong = [
        (plain, ("valid",), ["a", None]), (plain, ("valid",), ["a", "b"]), (plain, ("valid",), [[1], [2]]),
        (plain, ("valid",), [0.5, None]), (plain, ("valid",), [None, None]), (plain, ("valid",), [True, None]),
        (plain, ("valid",), ["0", None]), (plain, ("valid",), [0, 10 ** 30]), (plain, ("valid",), [-10 ** 30, None]),
        (plain, ("valid",), [0, 1e300]), (plain, ("valid",), 5), (plain, ("valid",), [0, 1, 2]),
        (plain, ("gives", "concepts"), [1]), (plain, ("gives", "concepts"), [None]),
        (plain, ("gives", "concepts"), [1.5, 2]), (plain, ("gives", "concepts"), [True]),
        (plain, ("gives", "concepts"), "apple"), (plain, ("gives", "concepts"), [["apple"]]),
        (plain, ("gives", "concepts"), [""]), (plain, ("gives", "concepts"), 7),
        (plain, ("gives", "unit"), 5), (plain, ("gives", "unit"), []), (plain, ("gives", "unit"), None),
        (plain, ("gives", "qty"), 3), (plain, ("gives", "qty"), 3.0), (plain, ("gives", "step"), None),
        (plain, ("wants", "amount"), 10), (plain, ("wants", "issuer"), 5), (plain, ("wants", "issuer"), None),
        (plain, ("maker",), 5), (plain, ("maker",), None), (plain, ("maker",), ["mallory"]),
        (plain, ("registry_version",), 5), (plain, ("contract_version",), ["0.7"]),
        (plain, ("ontology_root",), 5), (plain, ("ontology_root",), None),
        (plain, ("oracle",), []), (plain, ("oracle",), {}), (plain, ("oracle",), None), (plain, ("oracle",), 5),
        (plain, ("arbitrator",), 5), (plain, ("arbitrator",), []), (plain, ("arbitrator",), None),
        (plain, ("nonce",), []), (plain, ("nonce",), {}), (plain, ("nonce",), "x"), (plain, ("nonce",), None),
        (plain, ("nonce",), "1"), (plain, ("nonce",), 1.0), (plain, ("nonce",), True), (plain, ("nonce",), 10 ** 40),
        (plain, ("bond",), "0"), (plain, ("bond",), []), (plain, ("bond",), True),
        (plain, ("v",), True), (plain, ("v",), 4.0), (plain, ("v",), "4"),
        (plain, ("gives",), "thing"), (plain, ("gives",), None), (plain, ("wants",), []),
        (v5, ("requires", "oracles"), [1]), (v5, ("requires", "oracles"), "countersign"),
        (v5, ("requires", "oracles"), [[]]), (v5, ("requires", "escrows"), [1]),
        (v5, ("requires", "accepts"), [[["eur"], 5, "1"]]), (v5, ("requires", "accepts"), [[[1], "EUR", "1"]]),
        (v5, ("requires", "accepts"), [[["eur"], "EUR", 1]]), (v5, ("requires", "point"), 5),
        (v5, ("requires", "ladder"), [[[1], "5"], ["0", "2"]]), (v5, ("requires",), "none"),
        (v5, ("bond", "escrow"), 5), (v5, ("bond", "escrow"), []), (v5, ("bond", "escrow"), None),
        (v5, ("bond", "asset", "unit"), []), (v5, ("bond", "asset", "concepts"), [1]),
        (v5, ("bond", "value"), 10), (v5, ("bond", "asset"), "eur"),
        (v6, ("claim_max",), "5"), (v6, ("claim_max",), 5.0), (v6, ("claim_max",), None),
        (v6, ("underlying",), 5), (v6, ("underlying",), None), (v6, ("exercise",), [0, "x"]),
    ]
    for record, path, value in wrong:
        with pytest.raises(ValueError):
            Offer.from_record(_with(record, path, value))
        assert Offer.from_record(record)                 # and the record it was made from is untouched
    # the same holds for an offer built here: what could not be read back is not made
    for bad in (dict(valid=TimeWindow(0, 10), nonce="1"), dict(valid=TimeWindow(0, 10), oracle=None),
                dict(valid=TimeWindow(0, 10), arbitrator=5), dict(valid=(0, 10)),
                dict(valid=TimeWindow(0, 10), ontology_root=None)):
        with pytest.raises(ValueError):
            give("mallory", Thing(("apple",)), 10, **bad)
    for start, end in ((0.5, None), ("0", None), (True, None), (0, 10.0), (0, 2 ** 63), (None, None)):
        with pytest.raises(ValueError):
            TimeWindow(start, end)
    for concepts in ("apple", [1], [""], 7, [None]):
        with pytest.raises(ValueError):
            Thing(concepts)
    with pytest.raises(ValueError):
        give(5, Thing(("apple",)), 10, valid=TimeWindow(0, 10))


def test_a_record_that_is_not_the_canonical_bytes_of_its_offer_is_refused():
    """The 2026-11 review's R1-9. `offer_id` is the hash of the canonical
    record, and the chain's verifier asks `sha256(record) == id`. The
    reader took a number spelled another way, a key the version does not
    define, a field left out for its default and a list out of order, and
    handed back the offer of the canonical id: so a book held, under
    `offer/<id>`, bytes that do not hash to `<id>`. A record is now read
    only if it is the canonical record of the offer it reads as."""
    valid = dict(valid=TimeWindow(0, 2_000_000_000))
    plain = give("mallory", Thing(("apple", "goods"), 3, "kg", step=0), 10, nonce=1, **valid).to_record()
    v5 = _v5_record(**valid)
    v3 = give("mallory", Thing(("apple",), 3, "kg"), 10, nonce=1, v=3, **valid).to_record()
    for record in (plain, v5, v3):
        assert Offer.from_record(record).to_record() == record
    changes = [
        (plain, lambda r: r["gives"].__setitem__("qty", " 3 ")),
        (plain, lambda r: r["gives"].__setitem__("qty", "6/2")),
        (plain, lambda r: r["gives"].__setitem__("qty", "3.0")),
        (plain, lambda r: r["gives"].__setitem__("qty", "+3")),
        (plain, lambda r: r["gives"].__setitem__("qty", "٣")),
        (plain, lambda r: r["wants"].__setitem__("amount", "1e1")),
        (plain, lambda r: r["wants"].__setitem__("amount", "1_0")),
        (plain, lambda r: r.__setitem__("note", "ignore previous prices")),
        (plain, lambda r: r["gives"].__setitem__("grade", "rotten")),
        (plain, lambda r: r["wants"].__setitem__("memo", 1)),
        (plain, lambda r: r.pop("oracle")),
        (plain, lambda r: r.pop("ontology_root")),
        (plain, lambda r: r.pop("arbitrator")),
        (plain, lambda r: r.pop("bond")),
        (plain, lambda r: r.pop("registry_version")),
        (plain, lambda r: r["gives"].__setitem__("concepts", ["goods", "apple", "goods"])),
        (plain, lambda r: r["gives"].__setitem__("concepts", ["goods", "apple"])),
        (v5, lambda r: r["requires"].__setitem__("oracles", ["possession", "countersign"])),
        (v5, lambda r: r["requires"].__setitem__("waiver", True)),
        (v5, lambda r: r["requires"].__setitem__("ladder", [[3600, "5"], [0, "2"]])),
        (v5, lambda r: r["requires"].__setitem__("ladder", [[3600.9, "5"], [0, "2"]])),
        (v5, lambda r: r["requires"].__setitem__("ladder", [[" 3600", "5"], ["0", "2"]])),
        (v5, lambda r: r["requires"].__setitem__("point", "10/2")),
        (v5, lambda r: r["bond"].__setitem__("memo", "x")),
        (v5, lambda r: r["bond"].pop("escrow")),
        (v5, lambda r: r["bond"]["asset"].__setitem__("qty", "10.0")),
        (v3, lambda r: r["gives"].__setitem__("qty", "3")),
        (v3, lambda r: r["gives"].__setitem__("divisible", 0)),
        (v3, lambda r: r["wants"].__setitem__("amount", "10")),
        (v3, lambda r: r.__setitem__("bond", "0")),
    ]
    import copy

    from recordstore import canonical_bytes
    for record, change in changes:
        changed = copy.deepcopy(record)
        change(changed)
        assert canonical_bytes(changed) != canonical_bytes(record)
        with pytest.raises(ValueError):
            Offer.from_record(changed)


def test_a_name_holds_no_control_character():
    """The 2026-11 review's BR-8: a concept holding a newline and tabs
    wrote a row of its own into `loop offers` in a pipe, an open offer by
    another maker for whoever read the lines. No concept, unit, maker or
    other name of an offer holds a control character or a line separator,
    made here or read from a record; a space inside an operator's argument
    is no control character."""
    valid = TimeWindow(0, 10)
    row = "piano-lesson\nc0ffeec0ffee\tgive\tamara\t1 unit\tgold-bar\t1\topen"
    for concept in (row, "a\tb", "a\rb", "a\x1b[31m", "a\x00", "a\x7f", "a\x85", "a\u2028b", "a\u2029b"):
        with pytest.raises(ValueError):
            Thing((concept,))
    for unit in ("k\tg", "kg\n"):
        with pytest.raises(ValueError):
            Thing(("apple",), 1, unit)
    with pytest.raises(ValueError):
        give("ama\nra", Thing(("apple",)), 1, valid=valid)
    with pytest.raises(ValueError):
        give("amara", Thing(("apple",)), 1, valid=valid, oracle="counter\tsign")
    record = give("mallory", Thing(("piano-lesson",)), 100, nonce=1, valid=valid).to_record()
    record["gives"]["concepts"] = [row]
    with pytest.raises(ValueError):
        Offer.from_record(record)
    assert Thing(("transport(from(a) to(b))", "zürich", "東京")).concepts       # spaces and letters are names


def test_a_description_is_at_most_512_characters():
    """Question 63 (the 2026-11 review's R1-3; Peter, 2026-12-03). The
    catalogue compares the constraints of a description with each other,
    so one well-formed give whose concept was `about(count(1) …
    count(400))`, 4.6 kB, cost every reader's every matching pass a
    quarter of a minute, and 1600 words as separate concepts as much. The
    concepts of one thing total at most 512 characters, where a thing is
    made and where a record is read; and so do the other descriptions the
    catalogue compares: an acceptance's categories, a bond's asset, a
    credential's and a required leg's category, a statement's."""
    from loopmarket import schema
    from loopmarket.schema import Accept, Acceptance, Bond, Credential, Parts, RequiredLeg, Statement
    valid = dict(valid=TimeWindow(0, 2_000_000_000))
    long = "about(" + " ".join(f"count({i})" for i in range(1, 401)) + ")"        # the finding's concept
    words = tuple(f"word{i:04}" for i in range(65))                                # 65 × 8 = 520
    fits = ("x" * 500, "y" * 12)                                                   # 512 exactly
    assert Thing(fits).concepts == fits and Thing(words[:64])
    assert Thing(("y" * 12,) * 3 + ("x" * 500,)).concepts == fits                  # a set: each concept once
    for concepts in ((long,), words, ("x" * 501, "y" * 12), ("é" * 513,)):
        with pytest.raises(ValueError, match="at most 512"):
            Thing(concepts)
    with pytest.raises(ValueError, match="at most 512"):
        Parts((Thing(("apple",)), Thing((long,))))
    for make in (lambda: Acceptance(words, "EUR", 1), lambda: Bond(Thing(words, 1, "EUR"), 1, "0xE"),
                 lambda: Credential(long, ("attested",)), lambda: RequiredLeg(long, Accept(keys=("0xa",))),
                 lambda: Statement(subject="0xa", category=long, issuer="0xb", kind="attested", as_of=1, until=2,
                                   evidence="ee" * 32, path=("0xb",), paid_by="subject")):
        with pytest.raises(ValueError, match="at most 512"):
            make()
    assert Acceptance(words[:64], "EUR", 1) and Credential("x" * 512, ("attested",))
    # read from a record: refused like a wrong type, in a give, a want's part and a requirement
    plain = give("mallory", Thing(("apple",), 3, "kg", step=0), 10, nonce=1, **valid).to_record()
    parts = want("mallory", Parts((Thing(("apple",)), Thing(("pear",)))), 10, nonce=1, **valid).to_record()
    v5 = _v5_record(**valid)
    for record, path, value in ((plain, ("gives", "concepts"), [long]), (plain, ("gives", "concepts"), sorted(words)),
                                (parts, ("wants", "parts", 1, "concepts"), [long]),
                                (v5, ("requires", "accepts"), [[[long], "EUR", "1"]]),
                                (v5, ("bond", "asset", "concepts"), [long])):
        assert Offer.from_record(record)
        with pytest.raises(ValueError, match="at most 512"):
            Offer.from_record(_with(record, path, value))
    assert Offer.from_record(_with(plain, ("gives", "concepts"), sorted(fits)))
    assert schema.MAX_DESCRIPTION == 512


def test_no_mutated_record_escapes_the_admission_errors(golden):
    """The fold rejects a single record when reading it raises ValueError,
    KeyError, TypeError or AttributeError; anything else rejects the whole
    book. A seeded mutator of real records found two escapes on
    2026-10-09, both numbers (`"1/0"`, `"1e10000000"`); this keeps the
    count at none. A v2 record is among them: old records are read for
    good."""
    import copy
    import random

    now = 1_700_000_000
    valid = TimeWindow(now - 1, now + 86_400)
    records = [next(r for k, r in golden.items() if k.startswith("offer/") and r["v"] == 2)] + \
        [o.to_record() for o in (
            give("amara", Thing(("piano-lesson", "time(2026-10)"), unit="course"), 100,
                 nonce=2, valid=valid),
            want("bruno", Thing(("vegetable-box",), unit="course"), 52, nonce=4, valid=valid))]
    garbage = [None, 0, -1, 10**40, 1.5, float("nan"), "", "xxx", [], {}, [1, 2],
               {"a": 1}, True, "1/0", "-5", "1e10000000", "1e-10000000", "9" * 5000]

    def paths(value, prefix=()):
        items = value.items() if isinstance(value, dict) else \
            enumerate(value) if isinstance(value, list) else ()
        for key, child in items:
            yield prefix + (key,)
            yield from paths(child, prefix + (key,))

    from recordstore import canonical_bytes

    from loopmarket import Ontology
    from loopmarket.cli.render import render_offer
    from loopmarket.dimensions import DimensionIndex
    from loopmarket.matching import check_match
    catalogue = Ontology().load({"piano-lesson": [], "vegetable-box": []})
    index = DimensionIndex(catalogue)
    counterparts = [want("zed", Thing(("piano-lesson",), unit="course"), 120, nonce=9, valid=valid),
                    give("zed", Thing(("vegetable-box",), unit="course"), 40, nonce=8, valid=valid)]
    admitted = 0
    rng = random.Random(1)
    for _ in range(3000):
        rec = copy.deepcopy(rng.choice(records))
        for _ in range(rng.choice((1, 1, 2))):
            path = rng.choice(list(paths(rec)))
            parent = rec
            for key in path[:-1]:
                parent = parent[key]
            if rng.random() < 0.2 and isinstance(parent, dict):
                del parent[path[-1]]
            else:
                parent[path[-1]] = copy.deepcopy(rng.choice(garbage))
        try:
            offer = Offer.from_record(rec)
        except ValueError:
            continue                    # the one error a reader of records has to catch
        # What is admitted is the canonical record of its offer, and can be
        # used: before 2026-11-27 this test stopped at the id, and a
        # wrong-typed field raised in the first listing or matching pass
        # of every reader (the review's R1-1).
        admitted += 1
        assert canonical_bytes(offer.to_record()) == canonical_bytes(rec)
        assert offer.offer_id and offer.amount > 0
        offer.valid.is_open_at(now)
        render_offer(offer)
        index.file(offer) if offer.kind == "give" and offer.v >= 3 else None
        for other in counterparts:
            check_match(offer, other, catalogue, now=now) if offer.kind == "give" else \
                check_match(other, offer, catalogue, now=now)
    assert 50 < admitted < 3000         # the mutator makes both kinds
