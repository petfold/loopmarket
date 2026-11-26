"""Exact pairwise matching: meaning, time, space, quantity, version pins."""

from ontodag import OntoDAG
from ontodag.dimensions import REGISTRY_VERSION

from loopmarket import Ontology, Thing, TimeWindow, give, want
from loopmarket.matching import check_match

NOW = 5_000
W = dict(valid=TimeWindow(0, 1_000_000))
ONT = Ontology().load({
    "produce": [], "local": [], "weekly": [],
    "vegetable-box": ["produce", "local", "weekly"],
})

#: The installed registry's major: an offer pinned to another one is
#: refused (review item 4), so the pins here follow it.
MAJOR = REGISTRY_VERSION.split(".")[0]


def _pinned(edges=None):
    """A catalogue with a committed root (`ONT`'s knowledge by default), for
    offers that carry pins: an offer is judged only under the root it pins
    (question 57)."""
    from recordstore import MemoryBytesStore, RecordStore
    cat = Ontology.persistent(RecordStore(MemoryBytesStore()))
    cat.load(edges or {"produce": [], "local": [], "weekly": [],
                       "vegetable-box": ["produce", "local", "weekly"]})
    assert cat.commit()
    return cat


def test_subsumption_match():
    a = give("bruno", Thing(("vegetable-box",)), 50, **W)
    b = want("amara", Thing(("produce", "weekly")), 104, **W)
    m = check_match(a, b, ONT, now=NOW)
    assert m is not None and abs(m.rate - 104 / 50) < 1e-12


def test_subsumption_is_directional():
    a = give("bruno", Thing(("produce",)), 50, **W)          # too generic
    b = want("amara", Thing(("vegetable-box",)), 104, **W)   # wants specific
    assert check_match(a, b, ONT, now=NOW) is None


def test_unknown_vocabulary_fails_closed():
    a = give("x", Thing(("mystery-goods",)), 1, **W)
    b = want("y", Thing(("mystery-goods",)), 2, **W)
    assert check_match(a, b, ONT, now=NOW) is None


def test_time_space_and_validity_gates():
    """When and where the thing changes hands are terms: a want at another
    time or another place is refused, and so is a want no longer valid."""
    cat = Ontology(OntoDAG())
    cat.declare_handover(["geo", "time"])
    cat.load({"produce": [], "local": [], "weekly": [],
              "vegetable-box": ["produce", "local", "weekly"]})
    season, here = "time(2026-10-01..2026-12-31)", "geo(48.2..48.25,16.2..16.25)"
    a = give("x", Thing(("vegetable-box", here, season)), 50, **W)
    assert check_match(a, want("y", Thing(("produce", here, season)), 60, **W), cat, now=NOW) is not None
    late = want("y", Thing(("produce", here, "time(2027-01)")), 60, **W)
    assert check_match(a, late, cat, now=NOW) is None
    far = want("y", Thing(("produce", "geo(49.5..50.5,14..15)", season)), 60, **W)
    assert check_match(a, far, cat, now=NOW) is None
    expired = want("y", Thing(("produce", here, season)), 60, valid=TimeWindow(0, 100))
    assert check_match(a, expired, cat, now=NOW) is None


def test_quantity_and_divisibility():
    whole = give("x", Thing(("vegetable-box",), qty=4), 100, **W)
    part = want("y", Thing(("produce",), qty=2), 60, **W)
    assert check_match(whole, part, ONT, now=NOW) is None      # indivisible
    split = give("x", Thing(("vegetable-box",), qty=4, divisible=True), 100, **W)
    partd = want("y", Thing(("produce",), qty=2, divisible=True), 60, **W)
    assert check_match(split, partd, ONT, now=NOW) is not None


def test_ontology_pin_must_agree():
    a = give("x", Thing(("vegetable-box",)), 50, ontology_root="r1", **W)
    b = want("y", Thing(("produce",)), 60, ontology_root="r2", **W)
    assert check_match(a, b, ONT, now=NOW) is None


def test_registry_and_contract_pins_refuse_major_skew():
    # major skew = the registry's canonical reduction changed order: refuse;
    # minor skew = vocabulary-additive: interoperates (ontodag D10)
    cat = _pinned()
    pins = dict(ontology_root=cat.root, contract_version="0.1")
    a = give("x", Thing(("vegetable-box",)), 50, registry_version=f"{MAJOR}.1", **pins, **W)
    skewed = want("y", Thing(("produce",)), 60, registry_version=f"{int(MAJOR) + 1}.0", **pins, **W)
    minor = want("y", Thing(("produce",)), 60, registry_version=f"{MAJOR}.2", **pins, **W)
    assert check_match(a, skewed, cat, now=NOW) is None
    assert check_match(a, minor, cat, now=NOW) is not None


def test_an_offer_pinned_to_another_major_than_the_installed_ontodag_never_matches():
    """Review item 4 (decided by Peter 2026-10-10): matching refuses an
    offer whose registry or contract major differs from the ontodag it runs
    on, even when the two offers agree with each other — on the day of a new
    major an upgraded node must not match old offers under rules neither was
    written under. The refusal names both majors and says to re-post; a
    minor apart still interoperates (ontodag D10)."""
    from ontodag import CONTRACT_VERSION
    from ontodag.dimensions import REGISTRY_VERSION
    from loopmarket.matching import major, version_fault
    registry, contract = int(major(REGISTRY_VERSION)), int(major(CONTRACT_VERSION))
    cat = _pinned()
    here = dict(ontology_root=cat.root, registry_version=REGISTRY_VERSION, contract_version=CONTRACT_VERSION)
    for other, what, pinned in ((dict(here, registry_version=f"{registry - 1}.9"), "registry", registry - 1),
                                (dict(here, contract_version=f"{contract + 1}.0"), "contract", contract + 1)):
        a = give("x", Thing(("vegetable-box",)), 50, **other, **W)
        b = want("y", Thing(("produce",)), 60, **other, **W)
        assert check_match(a, b, cat, now=NOW) is None
        reason = version_fault(a)
        runs = registry if what == "registry" else contract
        assert f"{what} major {pinned}" in reason and f"major {runs}" in reason and "re-post" in reason
    minor = dict(here, registry_version=f"{registry}.0")
    a = give("x", Thing(("vegetable-box",)), 50, **minor, **W)
    b = want("y", Thing(("produce",)), 60, **minor, **W)
    assert check_match(a, b, cat, now=NOW) is not None and version_fault(a) is None
    assert version_fault(give("x", Thing(("vegetable-box",)), 50, **W)) is None   # pins nothing


def test_an_offer_is_judged_only_under_the_catalogue_root_it_pins():
    """Question 57 (decided by Peter 2026-11-27). Under root X a tutoring
    is not a lesson; under Y someone filed it there. A tutoring give and a
    lesson want that both pin X do not match under X, where their makers
    wrote them, and a node on Y paired them, because their pins were
    compared with each other and never with the catalogue judging them.
    Now each offer's pin must be that catalogue's root: the pair is refused
    under Y with a reason that names both roots and says to re-post, the
    same two offers written under Y match there, and an unpinned catalogue
    takes only offers that pin nothing."""
    from loopmarket.matching import catalogue_fault
    old = _pinned({"lesson": [], "tutoring": []})
    new = _pinned({"lesson": [], "tutoring": ["lesson"]})
    assert old.root and new.root and old.root != new.root
    hour = lambda c: Thing((c,), 1, "hour")  # noqa: E731
    g, w = give("amara", hour("tutoring"), 5, **old.pins, **W), want("bruno", hour("lesson"), 8, **old.pins, **W)
    assert check_match(g, w, old, now=NOW) is None and catalogue_fault(g, old) is None   # not a lesson there
    assert check_match(g, w, new, now=NOW) is None
    reason = catalogue_fault(g, new)
    assert old.root[:12] in reason and new.root[:12] in reason and "re-post" in reason
    g2, w2 = give("amara", hour("tutoring"), 5, **new.pins, **W), want("bruno", hour("lesson"), 8, **new.pins, **W)
    assert check_match(g2, w2, new, now=NOW) is not None
    assert check_match(g2, w, new, now=NOW) is None             # one of the two pinned elsewhere
    loose = Ontology().load({"lesson": [], "tutoring": ["lesson"]})
    assert check_match(g2, w2, loose, now=NOW) is None and "is unpinned" in catalogue_fault(g2, loose)
    assert "pins no catalogue" in catalogue_fault(give("amara", hour("tutoring"), 5, **W), new)


def test_mixed_pinning_refuses_even_under_an_unpinned_catalogue():
    # one side declares its semantic ground, the other is silent: agreement
    # cannot be confirmed, so the pair is refused (proof-fabric gate G2) —
    # even when the verifier's own catalogue is a dev-mode in-memory one
    pinned = give("x", Thing(("vegetable-box",)), 50, ontology_root="r",
                 registry_version=f"{MAJOR}.1", contract_version="0.1", **W)
    unpinned = want("y", Thing(("produce",)), 60, **W)
    assert check_match(pinned, unpinned, ONT, now=NOW) is None


def test_pinned_catalogue_refuses_unpinned_offers():
    # the fail-open '' wildcard dies once there is a persistent root to
    # demand (planned U10): absence refuses, full pins match
    from recordstore import MemoryBytesStore, RecordStore
    cat = Ontology.persistent(RecordStore(MemoryBytesStore()))
    cat.load({
        "produce": [], "local": [], "weekly": [],
        "vegetable-box": ["produce", "local", "weekly"],
    })
    assert cat.commit()
    unpinned_a = give("x", Thing(("vegetable-box",)), 50, **W)
    unpinned_b = want("y", Thing(("produce",)), 60, **W)
    assert check_match(unpinned_a, unpinned_b, cat, now=NOW) is None
    pinned_a = give("x", Thing(("vegetable-box",)), 50, **cat.pins, **W)
    pinned_b = want("y", Thing(("produce",)), 60, **cat.pins, **W)
    assert check_match(pinned_a, pinned_b, cat, now=NOW) is not None


def test_handover_terms_match_when_one_contains_the_other():
    """A give in a small rectangle serves a want from anywhere in a wider one
    holding it, and a give from anywhere in the wider one serves a want in
    the small one — whichever side is the flexible one (Peter,
    2026-09-13); disjoint rectangles share nothing. `from`
    is a role of `geo`, so it is a handover coordinate with `geo`; a
    descriptive head under `geo` would opt out."""
    cat = Ontology(OntoDAG())
    cat.declare_roles({"from": "geo", "made_in": "geo"})
    cat.declare_handover(["geo"])
    cat.declare_descriptive(["made_in"])
    cat.load({"ride": [], "amphora": []})
    narrow = give("bruno", Thing(("ride", "from(geo(48.2..48.25,16.2..16.25))")), 5, **W)
    wide = give("bruno", Thing(("ride", "from(geo(48..49,16..17))")), 5, **W)
    assert check_match(narrow, want("amara", Thing(("ride", "from(geo(48..49,16..17))")), 6, **W),
                       cat, now=NOW) is not None
    assert check_match(wide, want("amara", Thing(("ride", "from(geo(48.2..48.25,16.2..16.25))")), 6, **W),
                       cat, now=NOW) is not None
    assert check_match(give("bruno", Thing(("ride", "from(geo(48.1..48.3,16.1..16.3))")), 5, **W),
                       want("amara", Thing(("ride", "from(geo(48.5..48.7,16.1..16.3))")), 6, **W),
                       cat, now=NOW) is None
    # descriptive stays one-way: made somewhere in Greece is not Corinthian
    assert check_match(give("bruno", Thing(("amphora", "made_in(geo(48.2..48.25,16.2..16.25))")), 5, **W),
                       want("amara", Thing(("amphora", "made_in(geo(48..49,16..17))")), 6, **W),
                       cat, now=NOW) is not None
    assert check_match(give("bruno", Thing(("amphora", "made_in(geo(48..49,16..17))")), 5, **W),
                       want("amara", Thing(("amphora", "made_in(geo(48.2..48.25,16.2..16.25))")), 6, **W),
                       cat, now=NOW) is None


def test_places_regions_and_floors_match_through_the_graph():
    """ontodag #15 (2026-09-12): a bare place term may be a *node* of the
    geo dimension — a place under a rectangle, a region above rectangles, a floor
    under a building — and containment is the graph's. Handover
    coordinates match when one contains the other: the region serves the
    place inside it and the place serves a buyer collecting anywhere in the
    region; two floors of one building never serve each other."""
    cat = Ontology(OntoDAG())
    cat.declare_handover(["geo", "time"])
    cat.load({"ride": [], "delivery": []})
    cat.dag.put("my_home", ["geo(48.2..48.25,16.2..16.25)"])
    cat.dag.put("my_home_4th", ["my_home"])
    cat.dag.put("my_home_ground", ["my_home"])
    cat.dag.put("rome", ["geo"])                 # a region: above rectangles
    cat.dag.put("geo(48.1..48.3,16.1..16.3)", ["rome"])
    cat.dag.put("geo(48.5..48.7,16.1..16.3)", ["rome"])
    V = dict(valid=TimeWindow(0, 1_000_000))

    def pair(give_terms, want_terms):
        a = give("bruno", Thing(("delivery", *give_terms)), 5, **V)
        b = want("amara", Thing(("delivery", *want_terms)), 6, **V)
        return check_match(a, b, cat, now=NOW) is not None

    assert pair(["my_home"], ["rome"])       # place ⊑ region: collect anywhere
    assert pair(["rome"], ["my_home"])       # region ⊒ place: delivers anywhere
    assert pair(["my_home_4th"], ["my_home"])     # floor ⊑ building
    assert pair(["my_home"], ["my_home_4th"])     # the building serves its floor
    assert not pair(["my_home_ground"], ["my_home_4th"])  # siblings
    assert pair(["my_home_4th"], ["geo(48..49,16..17)"])         # up through the rectangle
    assert pair(["geo(48..49,16..17)"], ["my_home_4th"])         # and down to it
    assert not pair(["rome"], ["geo(45..51,11..23)"])        # covering: lower bound
    assert not pair(["my_home"], ["geo(49.5..50.5,14..15)"])
    # the stored spelling is the name; ontodag orders it (`known` passes)
    assert cat.known("my_home_4th") and cat.known("rome")
    # a give with two same-head terms sits in their meet; a provably empty
    # meet describes nothing
    assert pair(["my_home", "geo(48..49,16..17)"], ["geo(48.1..48.3,16.1..16.3)"])
    assert not pair(["my_home", "geo(49.5..50.5,14..15)"], ["geo(48.1..48.3,16.1..16.3)"])
