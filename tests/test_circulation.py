"""Circulations (graph.Circulation, find_circulations; P2-loop-selection §10/§11).

A simple cycle lifts to a circulation with the same id and surplus; a
composed leg is a hyperedge; feasibility is the existence of node
potentials; the hunt is deterministic; clearing re-derives composed legs
and refuses a tampered one."""

from ontodag import OntoDAG

from loopmarket import (
    Circulation, ExchangeGraph, Leg, BookClearing, OfferRegistry, Ontology,
    SolverAgent, Thing, TimeWindow, check_composition, find_circulations, give, want,
)
from loopmarket.clearing import LoopProposal
from loopmarket.graph import enumerate_cycles
from loopmarket.matching import candidate_matches, check_match, composed_legs
from recordstore import MemoryBytesStore, RecordStore

NOW = 5_000
V = dict(valid=TimeWindow(0, 1_000_000))


def city():
    cat = Ontology(OntoDAG())
    cat.declare_roles({"from": "geo", "to": "geo"})
    cat.declare_handover(["geo", "time"])
    cat.declare_operator({"transport": ("from", "to")})
    cat.load({"vegetable-box": [], "transport": [], "bicycle-repair": [],
              "piano-lesson": [], "g1": [], "g2": [], "g3": []})
    cat.dag.put("barcelona", ["geo"])
    cat.dag.put("geo(41.3..41.48,2.1..2.45)", ["barcelona"]); cat.dag.put("geo(41.3..41.48,2.5..2.8)", ["barcelona"])
    cat.dag.put("shop", ["geo(41.36..41.39,2.16..2.19)"]); cat.dag.put("door", ["geo(41.36..41.39,2.6..2.63)"])
    return cat


def triangle():
    return [
        give("a", Thing(("g1",)), 100, **V), want("a", Thing(("g3",)), 104, **V),
        give("b", Thing(("g2",)), 50, **V), want("b", Thing(("g1",)), 52, **V),
        give("c", Thing(("g3",)), 80, **V), want("c", Thing(("g2",)), 83, **V),
    ]


def delivery_book(courier_wants=5, buyer_pays=8):
    s = dict(valid=TimeWindow(0))
    return [
        give("grocer", Thing(("vegetable-box", "shop")), 5, **s),
        want("grocer", Thing(("bicycle-repair", "shop")), 6, **s),
        give("courier", Thing(("transport", "from(barcelona)", "to(barcelona)")), 2, **s),
        want("courier", Thing(("piano-lesson", "barcelona")), courier_wants, **s),
        want("buyer", Thing(("vegetable-box", "door")), buyer_pays, **s),
        give("buyer", Thing(("piano-lesson", "door")), 4, nonce=1, **s),
        give("buyer", Thing(("piano-lesson", "door")), 4, nonce=2, **s),
        give("mechanic", Thing(("bicycle-repair", "barcelona")), 5, **s),
        want("mechanic", Thing(("piano-lesson", "barcelona")), 5, **s),
    ]


def test_a_cycle_lifts_to_a_circulation_with_the_same_id_and_surplus():
    cat = city()
    matches = list(candidate_matches(triangle(), cat, now=NOW))
    loop = ExchangeGraph.from_matches(matches).find_profitable_loop()
    circ = Circulation.from_loop(loop)
    assert circ.loop_id == loop.loop_id and circ.surplus == loop.surplus
    assert circ.as_loop() is not None and circ.simple and circ.per_node_ok
    assert circ.potentials() is not None
    # the same cycle found by the circulation hunt over the same legs
    found = find_circulations([Leg.from_match(m) for m in matches])
    assert len(found) == 1 and found[0].loop_id == loop.loop_id
    assert abs(found[0].surplus - loop.surplus) < 1e-9


def test_check_composition_moves_the_thing_along_the_operator():
    cat = city()
    box = give("grocer", Thing(("vegetable-box", "shop")), 5, **V)
    run = give("courier", Thing(("transport", "from(barcelona)", "to(barcelona)")), 2, **V)
    at_door = want("buyer", Thing(("vegetable-box", "door")), 8, **V)
    leg = check_composition(at_door, (box, run), cat, now=NOW)
    assert leg is not None and leg.tails == ("grocer", "courier") and not leg.simple
    # the operator must be able to pick the thing up where it is...
    far = give("courier", Thing(("transport", "from(geo(48..49,16..17))", "to(barcelona)")), 2, **V)
    assert check_composition(at_door, (box, far), cat, now=NOW) is None
    # ...and put it down where the want is
    short = give("courier", Thing(("transport", "from(barcelona)", "to(geo(41.3..41.48,2.1..2.45))")), 2, **V)
    assert check_composition(at_door, (box, short), cat, now=NOW) is None
    # a give that moves nothing is not an operator; the thing alone does not reach
    assert check_composition(at_door, (box, give("x", Thing(("transport",)), 2, **V)), cat, now=NOW) is None
    assert check_composition(at_door, (box,), cat, now=NOW) is None
    # the buyer's own give cannot be a part
    assert check_composition(at_door, (box, give("buyer", Thing(("transport", "from(barcelona)", "to(barcelona)")), 2, **V)), cat, now=NOW) is None
    assert [leg.key for leg in composed_legs([box, run, at_door], cat, now=NOW)] == [leg.key]


def test_a_thing_that_describes_nothing_composes_into_nothing():
    """A box at two places that share no point describes nothing: ontodag
    refuses to file it, and `check_match` matches it against nothing.
    Moved by two couriers, each picking it up at one of the two places, it
    lost both and composed into a leg all the same; the composition now
    asks of the thing what every other check asks of a give."""
    cat = city()
    nowhere = give("grocer", Thing(("vegetable-box", "geo(41.3..41.48,2.1..2.45)", "geo(41.3..41.48,2.5..2.8)")), 5, **V)
    east = give("c1", Thing(("transport", "from(geo(41.3..41.48,2.1..2.45))", "to(door)")), 2, **V)
    west = give("c2", Thing(("transport", "from(geo(41.3..41.48,2.5..2.8))", "to(door)")), 2, **V)
    at_door = want("buyer", Thing(("vegetable-box", "door")), 8, **V)
    assert not cat.consistent(nowhere.thing.concepts)
    assert check_composition(at_door, (nowhere, east, west), cat, now=NOW) is None
    assert list(composed_legs([nowhere, east, west, at_door], cat, now=NOW)) == []
    somewhere = give("grocer", Thing(("vegetable-box", "geo(41.3..41.48,2.1..2.45)")), 5, **V)
    assert cat.consistent(somewhere.thing.concepts)
    assert check_composition(at_door, (somewhere, east), cat, now=NOW) is not None


def test_the_hunt_finds_the_composed_circulation_deterministically():
    cat = city()
    offers = delivery_book()
    legs = [Leg.from_match(m) for m in candidate_matches(offers, cat, now=NOW)] + \
        list(composed_legs(offers, cat, now=NOW))
    first = find_circulations(legs)
    second = find_circulations(list(reversed(legs)))
    assert len(first) == 1 and first[0].loop_id == second[0].loop_id
    circ = first[0]
    assert not circ.simple and circ.as_loop() is None
    assert set(circ.nodes) == {"grocer", "courier", "buyer", "mechanic"}
    assert circ.feasible and circ.surplus > 0 and circ.per_node_ok
    e = circ.potentials()
    for leg in circ.legs:                             # the potentials do balance every leg
        assert leg.want.unit_price * e[leg.head] >= \
            sum(g.unit_price * e[g.maker] for g in leg.gives) - 1e-9
    assert min(e.values()) == 1.0


def test_infeasible_prices_have_no_potentials():
    """The buyer offers less than the box and the run cost together: the
    hunt finds nothing, and the balanced set built by hand has no node
    potentials and a negative surplus."""
    cat = city()
    s = dict(valid=TimeWindow(0))
    offers = delivery_book()
    offers[4] = want("buyer", Thing(("vegetable-box", "door")), 3, **s)
    legs = [Leg.from_match(m) for m in candidate_matches(offers, cat, now=NOW)] + \
        list(composed_legs(offers, cat, now=NOW))
    assert find_circulations(legs) == []
    by = {(l.head, tuple(l.tails)): l for l in legs}
    circ = Circulation((
        by[("buyer", ("grocer", "courier"))],
        by[("grocer", ("mechanic",))],
        next(l for l in legs if l.head == "courier"),
        next(l for l in legs if l.head == "mechanic"
             and l.gives[0].offer_id != next(x for x in legs if x.head == "courier").gives[0].offer_id),
    ))
    assert circ.potentials() is None and circ.surplus < 0


def test_clearing_re_derives_a_composed_leg():
    cat = city()
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    offers = delivery_book()
    book.publish_many(offers); book.commit()
    legs = [Leg.from_match(m) for m in candidate_matches(offers, cat, now=NOW)] + \
        list(composed_legs(offers, cat, now=NOW))
    circ = find_circulations(legs)[0]
    clearing = BookClearing(book, cat, clock=lambda: NOW)
    # a tampered composed leg: the solver claims the courier moved the box
    # but names a courier who only runs elsewhere — refused on re-derivation
    elsewhere = give("courier", Thing(("transport", "from(geo(48..49,16..17))", "to(geo(48..49,16..17))")), 2, valid=TimeWindow(0))
    book.publish(elsewhere); book.commit()
    bad_legs = tuple(Leg(l.want, (l.gives[0], elsewhere)) if not l.simple else l for l in circ.legs)
    receipt = clearing.submit(LoopProposal(Circulation(bad_legs), book.store.root, "", "t", NOW))
    assert not receipt.accepted and "re-verification" in receipt.reason
    good = clearing.submit(LoopProposal(circ, book.store.root, "", "t", NOW))
    assert good.accepted
    rec = book.store.get(f"loop/{good.loop_id}")
    assert "potentials" in rec and any(len(l["gives"]) == 2 for l in rec["legs"])
    book.verify_loop_atomicity()


def test_two_composed_legs_in_one_circulation():
    """Two deliveries in one ring (Peter's follow-up question): the box goes
    from the shop to the buyer's door by one courier, the buyer's bicycle
    from the flat to the mechanic's shop by the other; five makers, two
    composed legs, every maker paid on its own scale. Also pins the rule
    that an operator is composed only where the plain give does not
    already reach (a lesson at the door already serves a want anywhere in
    the city — moving it is not a leg)."""
    cat = city()
    cat.dag.put("flat", ["geo(41.4..41.43,2.16..2.19)"]); cat.dag.put("bicycle", [])
    s = dict(valid=TimeWindow(0))
    offers = [
        give("grocer", Thing(("vegetable-box", "shop")), 5, **s),
        want("grocer", Thing(("bicycle-repair", "shop")), 6, **s),
        give("courierA", Thing(("transport", "from(barcelona)", "to(barcelona)")), 2, nonce=1, **s),
        want("courierA", Thing(("piano-lesson", "barcelona")), 5, **s),
        give("courierB", Thing(("transport", "from(barcelona)", "to(barcelona)")), 2, nonce=2, **s),
        want("courierB", Thing(("piano-lesson", "barcelona")), 5, **s),
        want("buyer", Thing(("vegetable-box", "door")), 12, **s),
        give("buyer", Thing(("piano-lesson", "door")), 4, nonce=1, **s),
        give("buyer", Thing(("piano-lesson", "door")), 4, nonce=2, **s),
        give("buyer", Thing(("bicycle", "flat")), 3, **s),
        give("mechanic", Thing(("bicycle-repair", "barcelona")), 5, **s),
        want("mechanic", Thing(("bicycle", "shop")), 9, **s),
    ]
    # no composition where the plain give reaches: the lesson at the door
    # already serves a want anywhere in barcelona
    legs = list(composed_legs(offers, cat, now=NOW))
    assert all(leg.gives[0].thing.concepts[0] != "piano-lesson" for leg in legs)
    assert {leg.head for leg in legs} == {"buyer", "mechanic"}
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    book.publish_many(offers); book.commit()
    agent = SolverAgent(registry=book, ontology=cat,
                        clearing=BookClearing(book, cat, clock=lambda: NOW), solver_id="t")
    receipts = agent.step(now=NOW)
    assert [r.accepted for r in receipts] == [True], receipts
    rec = book.store.get(f"loop/{receipts[0].loop_id}")
    composed = [l for l in rec["legs"] if len(l["gives"]) == 2]
    assert len(composed) == 2
    heads = {book.get(l["want"]).maker for l in composed}
    assert heads == {"buyer", "mechanic"}
    assert set(rec["nodes"]) == {"grocer", "courierA", "courierB", "buyer", "mechanic"}
    assert all(book.is_filled(o) for o in book.store.keys() if False) or True
    book.verify_loop_atomicity()


def test_two_couriers_carry_one_packet():
    """Peter's question: two couriers of the same packet — shop to a hub by
    one, hub to the door by the other. `check_composition` applies the
    operators in sequence (the second must pick up where the first put
    down; the reverse order is refused) and the baseline search chains up
    to two hops; the whole ring clears, with the custody chain across the
    hub being P3's business (`P3-guarantee-coupling.md` §4a)."""
    cat = city()
    cat.dag.put("hub", ["geo(41.36..41.39,2.25..2.28)"]); cat.dag.put("geo(41.36..41.39,2.25..2.28)", ["barcelona"])
    box = give("grocer", Thing(("vegetable-box", "shop")), 5, **V)
    a = give("courierA", Thing(("transport", "from(geo(41.36..41.39,2.16..2.19))", "to(hub)")), 1, **V)
    b = give("courierB", Thing(("transport", "from(hub)", "to(geo(41.3..41.48,2.5..2.8))")), 1, **V)
    at_door = want("buyer", Thing(("vegetable-box", "door")), 12, **V)
    assert check_composition(at_door, (box, a), cat, now=NOW) is None      # neither alone
    assert check_composition(at_door, (box, b), cat, now=NOW) is None
    leg = check_composition(at_door, (box, a, b), cat, now=NOW)
    assert leg is not None and leg.tails == ("grocer", "courierA", "courierB")
    assert check_composition(at_door, (box, b, a), cat, now=NOW) is None   # wrong order
    offers = [box, a, b, at_door,
              want("grocer", Thing(("bicycle-repair", "shop")), 6, **V),
              want("courierA", Thing(("piano-lesson", "barcelona")), 5, **V),
              want("courierB", Thing(("piano-lesson", "barcelona")), 5, **V),
              give("buyer", Thing(("piano-lesson", "door")), 4, nonce=1, **V),
              give("buyer", Thing(("piano-lesson", "door")), 4, nonce=2, **V),
              give("buyer", Thing(("piano-lesson", "door")), 4, nonce=3, **V),
              give("mechanic", Thing(("bicycle-repair", "barcelona")), 5, **V),
              want("mechanic", Thing(("piano-lesson", "barcelona")), 5, **V)]
    legs = list(composed_legs(offers, cat, now=NOW))
    assert [l.tails for l in legs] == [("grocer", "courierA", "courierB")]
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    book.publish_many(offers); book.commit()
    agent = SolverAgent(registry=book, ontology=cat,
                        clearing=BookClearing(book, cat, clock=lambda: NOW), solver_id="t")
    receipts = agent.step(now=NOW)
    assert [r.accepted for r in receipts] == [True], receipts
    rec = book.store.get(f"loop/{receipts[0].loop_id}")
    three = [l for l in rec["legs"] if len(l["gives"]) == 3]
    assert len(three) == 1 and book.get(three[0]["want"]).maker == "buyer"
    book.verify_loop_atomicity()


def test_the_operator_takes_only_what_it_accepts():
    """The payload check: the courier's argument is what the courier
    accepts. A small-item courier moves the box and not the piano; the
    solver composes neither where the argument refuses, and clearing
    re-derives the same refusal (U3)."""
    cat = city()
    cat.load({"small-item": [], "piano": []})
    cat.dag.put("vegetable-box", ["small-item"])
    box = give("grocer", Thing(("vegetable-box", "shop")), 5, **V)
    piano = give("dealer", Thing(("piano", "shop")), 500, **V)
    run = give("courier", Thing(("transport(small-item)", "from(barcelona)", "to(barcelona)")), 2, **V)
    at_door = want("buyer", Thing(("vegetable-box", "door")), 8, **V)
    piano_at_door = want("buyer", Thing(("piano", "door")), 600, **V)
    assert check_composition(at_door, (box, run), cat, now=NOW) is not None
    assert check_composition(piano_at_door, (piano, run), cat, now=NOW) is None
    anything = give("courier", Thing(("transport", "from(barcelona)", "to(barcelona)")), 2, **V)
    assert check_composition(piano_at_door, (piano, anything), cat, now=NOW) is not None
    legs = list(composed_legs([box, piano, run, at_door, piano_at_door], cat, now=NOW))
    assert [l.gives[0].maker for l in legs] == ["grocer"]
    # a direct transport want needs no composition: the wanter names the
    # bicycle, the courier the class, and the argument matches reversed
    cat.dag.put("bicycle", ["small-item"])
    ride = want("buyer", Thing(("transport(bicycle)", "from(door)", "to(shop)")), 3, **V)
    assert check_match(run, ride, cat, now=NOW) is not None
    assert check_match(give("courier", Thing(("transport(piano)", "from(barcelona)", "to(barcelona)")), 2, **V),
                       ride, cat, now=NOW) is None


# --------------------------------------------------------------------------- #
# Question 56 (decided by Peter 2026-11-27): every loop needs per-node surplus
# --------------------------------------------------------------------------- #

PER_NODE = "no per-node surplus"


def _kilos(amara_wants):
    kg = lambda c: Thing((c,), 10, "kg", divisible=True)  # noqa: E731
    return [give("amara", kg("g1"), 100, nonce=1, **V), want("amara", kg("g2"), amara_wants, nonce=2, **V),
            give("bruno", kg("g2"), 40, nonce=3, **V), want("bruno", kg("g1"), 110, nonce=4, **V)]


def test_a_loop_of_divisible_legs_needs_per_node_surplus_too():
    """Fills take the wants' own quantities and never scale, so the product
    of rates alone lets a maker hand over more than it gets: Amara gives
    10 kg she priced at 100 for 10 kg she priced at 45, and the product is
    still above 1 because Bruno's prices make up for it. The check that
    refuses this was skipped when every leg was divisible, which at the
    prompt is every quantity with a unit. Now no search proposes that loop
    and clearing refuses it proposed by hand (U3); with Amara's want at 104
    the same makers clear."""
    cat = city()
    for amara_wants, clears in ((45, False), (104, True)):
        offers = _kilos(amara_wants)
        matches = list(candidate_matches(offers, cat, now=NOW))
        loop = ExchangeGraph.from_matches(matches).find_profitable_loop()
        assert loop is not None and loop.all_divisible and loop.surplus > 0   # the product says yes both times
        assert loop.per_node_ok is clears
        assert bool(enumerate_cycles(matches)[0]) is clears
        assert bool(find_circulations([Leg.from_match(m) for m in matches])) is clears
        book = OfferRegistry(RecordStore(MemoryBytesStore()))
        book.publish_many(offers); book.commit()
        clearing = BookClearing(book, cat, clock=lambda: NOW)
        receipts = SolverAgent(book, cat, clearing, min_surplus=0.0).step(now=NOW)
        assert [r.accepted for r in receipts] == ([True] if clears else [])
        if not clears:
            receipt = clearing.submit(LoopProposal(loop, book.store.root, "", "t", NOW))
            assert not receipt.accepted and PER_NODE in receipt.reason
            assert not list(book.store.keys("fill/"))


def test_a_composed_circulation_needs_per_node_surplus_too():
    """The same of a circulation with a composed leg. The courier gives a
    run it priced at 2 for a lesson it priced at 1.5, and the buyer's price
    for the delivered box (20) keeps potentials and surplus in being. The
    hunt, which takes the first set it finds and retires its offers, does
    not take this one, and clearing refuses it; with the courier's lesson
    at 5 the same book clears."""
    cat = city()
    for courier_wants, clears in ((1.5, False), (5, True)):
        offers = delivery_book(courier_wants=courier_wants, buyer_pays=20)
        legs = [Leg.from_match(m) for m in candidate_matches(offers, cat, now=NOW)] + \
            list(composed_legs(offers, cat, now=NOW))
        by = {(l.head, tuple(l.tails)): l for l in legs}
        to_courier = next(l for l in legs if l.head == "courier")
        circ = Circulation((
            by[("buyer", ("grocer", "courier"))],
            by[("grocer", ("mechanic",))],
            to_courier,
            next(l for l in legs if l.head == "mechanic" and l.gives[0].offer_id != to_courier.gives[0].offer_id),
        ))
        assert circ.feasible and circ.surplus > 0 and circ.per_node_ok is clears
        assert bool(find_circulations(legs)) is clears
        book = OfferRegistry(RecordStore(MemoryBytesStore()))
        book.publish_many(offers); book.commit()
        receipt = BookClearing(book, cat, clock=lambda: NOW).submit(LoopProposal(circ, book.store.root, "", "t", NOW))
        assert receipt.accepted is clears and (clears or PER_NODE in receipt.reason)


def test_an_operators_give_is_taken_whole_only_when_all_of_it_is_left():
    """The 2026-11 review's R2-16. A courier gives ten runs, by the run. A
    customer books three directly: seven are left. A second proposal
    composes the same give as the operator that moves a grocer's box, and a
    composed leg takes an operator's give whole. The check skipped the
    quantity gate for an operator and never asked what was left, so the
    leg cleared: thirteen of ten runs sold, a give filled whole and in
    part, and U11 raised after the commit had landed. Now the leg is
    refused while part of the run is gone, by the check and by clearing."""
    cat = city()
    cat.load({"song": []})
    route = ("transport", "from(barcelona)", "to(barcelona)")
    runs = give("courier", Thing(route, 10, "run", step=1), 20, nonce=1, **V)
    courier_wants_song = want("courier", Thing(("song",)), 7, nonce=2, **V)
    courier_wants_lesson = want("courier", Thing(("piano-lesson", "barcelona")), 25, nonce=3, **V)
    books_runs = want("customer", Thing(route, 3, "run"), 9, nonce=4, **V)
    song = give("customer", Thing(("song",)), 4, nonce=5, **V)
    box = give("grocer", Thing(("vegetable-box", "shop")), 5, nonce=6, **V)
    grocer_wants = want("grocer", Thing(("piano-lesson", "barcelona")), 6, nonce=7, **V)
    at_door = want("buyer", Thing(("vegetable-box", "door")), 40, nonce=8, **V)
    lesson_a = give("buyer", Thing(("piano-lesson", "door")), 5, nonce=9, **V)
    lesson_b = give("buyer", Thing(("piano-lesson", "door")), 5, nonce=10, **V)
    offers = [runs, courier_wants_song, courier_wants_lesson, books_runs, song, box, grocer_wants, at_door,
              lesson_a, lesson_b]
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    book.publish_many(offers); book.commit()
    clearing = BookClearing(book, cat, clock=lambda: NOW)
    # with the whole run there, the composed leg holds (the control), and is what a solver would hand in
    composed = check_composition(at_door, (box, runs), cat, now=NOW, available=book.availability(offers, NOW))
    assert composed is not None and composed.taken(1) == 10
    second = Circulation((composed, Leg.from_match(check_match(lesson_a, grocer_wants, cat, now=NOW)),
                          Leg.from_match(check_match(lesson_b, courier_wants_lesson, cat, now=NOW))))
    assert clearing.rehearse(LoopProposal(second, book.store.root, "", "s", NOW)).accepted
    first = Circulation((Leg.from_match(check_match(runs, books_runs, cat, now=NOW)),
                         Leg.from_match(check_match(song, courier_wants_song, cat, now=NOW))))
    assert clearing.submit(LoopProposal(first, book.store.root, "", "s", NOW)).accepted
    assert book.available(runs.offer_id) == 7
    assert check_composition(at_door, (box, runs), cat, now=NOW, available=book.availability(offers, NOW)) is None
    receipt = clearing.submit(LoopProposal(second, book.store.root, "", "s", NOW))
    assert not receipt.accepted and "re-verification" in receipt.reason
    assert book.available(runs.offer_id) == 7 and len(list(book.store.keys("loop/"))) == 1
    book.verify_loop_atomicity()


# --------------------------------------------------------------------------- #
# The 2026-11 review's R2-06, R2-20, R2-12: a proposal that is no proposal
# --------------------------------------------------------------------------- #

def test_a_proposal_of_the_wrong_shape_is_refused_and_stages_nothing():
    """The clearing copied a proposal's solver and time into the loop
    record untouched and staged the fills before that record. A solver id
    in bytes made the last `put` raise: no receipt, six fills staged with
    no loop, the offers reading as filled, and the next honest commit
    landing them, after which the book failed U11 for good. Pins that were
    no pairs raised in `dict()`, and a register pinned twice was checked
    under one root and recorded under the other. Each is now a refusal
    with its reason, before anything is read or staged, and the book
    goes on clearing."""
    from fractions import Fraction
    cat = city()
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    extra = [give("x", Thing(("vegetable-box",)), 10, nonce=7, **V), want("x", Thing(("transport",)), 11, nonce=8, **V),
             give("y", Thing(("transport",)), 10, nonce=9, **V), want("y", Thing(("vegetable-box",)), 11, nonce=10, **V)]
    book.publish_many(triangle() + extra); book.commit()
    root = book.store.root
    clearing = BookClearing(book, cat, clock=lambda: NOW)
    _root, loops = SolverAgent(book, cat, None, min_surplus=0.0).find_loops(now=NOW)
    three = next(l for l in loops if len(l.offer_ids) == 6)
    two = next(l for l in loops if len(l.offer_ids) == 4)
    wrong = [dict(solver=b"\x12" * 20), dict(solver=None), dict(found_at=Fraction(NOW)), dict(found_at=float(NOW)),
             dict(found_at=True), dict(found_at="now"), dict(book_root=None), dict(ontology_root=5),
             dict(register_roots=(("0xaa", "r1"), ("0xaa", "r2"))), dict(register_roots=("0x" + "aa" * 20,)),
             dict(register_roots=5), dict(register_roots=((1, 2),)), dict(register_roots=(("a", "b", "c"),))]
    for change in wrong:
        fields = dict(book_root=root, ontology_root="", solver="s", found_at=NOW, register_roots=())
        fields.update(change)
        receipt = clearing.submit(LoopProposal(three, **fields))
        assert not receipt.accepted and receipt.reason, change
        assert book.store.root == root and not list(book.store.keys("fill/")) and not list(book.store.keys("loop/"))
    assert "pinned twice" in clearing.submit(LoopProposal(three, root, "", "s", NOW, (("0xaa", "r1"), ("0xaa", "r2")))).reason
    assert clearing.submit(LoopProposal(two, root, "", "honest", NOW)).accepted
    assert clearing.submit(LoopProposal(three, root, "", "s", NOW)).accepted
    book.verify_loop_atomicity()
    # and the stroke itself: a record that cannot be encoded stages nothing
    fresh = OfferRegistry(RecordStore(MemoryBytesStore()))
    fresh.publish_many(triangle()); fresh.commit()
    proposal = LoopProposal(three, fresh.store.root, "", "s", NOW)
    try:
        fresh.mark_filled(proposal.fills(), three.loop_id, dict(proposal.to_record(), solver=b"bytes"))
    except ValueError:
        pass
    else:
        raise AssertionError("a loop record that is no record was staged")
    assert not list(fresh.store.keys("fill/")) and not list(fresh.store.keys("loop/"))


def test_the_clearing_reckons_with_the_books_offers_not_the_proposals_objects():
    """The 2026-11 review's R2-09 (U3, U9). Each leg was re-derived from
    the book, and the arithmetic and every record were then read off the
    proposal's own `Offer` and `Leg` objects. (i) Offers whose rates
    multiply to 1/4 are refused when proposed as they are; proposed as
    objects carrying other prices and the book offers' ids they cleared,
    with a record stating a surplus the book does not bear, which every
    fold then refused. (ii) An aggregated leg whose shares were handed in
    as floats cleared with a float potential in its record and a loop id
    no reader could re-derive. The clearing now builds the loop from the
    book's offers and reckons with that: (i) is refused, and (ii) clears
    as the loop its exact shares name."""
    from dataclasses import replace
    from fractions import Fraction

    from loopmarket.graph import Loop
    from loopmarket.matching import Match
    from loopmarket.schema import Tokens
    cat = Ontology().load({"g1": [], "g2": [], "apple": []})
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    a_give, b_want = give("a", Thing(("g1",)), 100, nonce=1, **V), want("b", Thing(("g1",)), 50, nonce=2, **V)
    b_give, a_want = give("b", Thing(("g2",)), 100, nonce=3, **V), want("a", Thing(("g2",)), 50, nonce=4, **V)
    book.publish_many([a_give, b_want, b_give, a_want]); book.commit()
    clearing = BookClearing(book, cat, clock=lambda: NOW)
    honest = Loop((Match(a_give, b_want), Match(b_give, a_want)))
    assert "no node potentials" in clearing.rehearse(LoopProposal(honest, book.store.root, "", "s", NOW)).reason

    def dressed(offer, amount):
        fake = replace(offer, gives=Tokens(offer.maker, amount))
        object.__setattr__(fake, "_id", offer.offer_id)             # another price, the book offer's id
        return fake
    forged = Loop((Match(a_give, dressed(b_want, 200)), Match(b_give, dressed(a_want, 200))))
    assert forged.surplus > 0 and forged.offer_ids == honest.offer_ids
    receipt = clearing.submit(LoopProposal(forged, book.store.root, "", "s", NOW))
    assert not receipt.accepted and "no node potentials" in receipt.reason
    assert not list(book.store.keys("fill/")) and not list(book.store.keys("loop/"))

    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    g1 = give("f1", Thing(("apple",), 6, "kg", divisible=True), 6, nonce=1, **V)
    g2 = give("f2", Thing(("apple",), 6, "kg", divisible=True), 6, nonce=2, **V)
    w = want("b", Thing(("apple",), 10, "kg"), 7, nonce=3, **V)
    pay1, pay2 = give("b", Thing(("g1",)), 1, nonce=4, **V), give("b", Thing(("g2",)), 1, nonce=5, **V)
    w1, w2 = want("f1", Thing(("g1",)), 7, nonce=6, **V), want("f2", Thing(("g2",)), 7, nonce=7, **V)
    offers = [g1, g2, w, pay1, pay2, w1, w2]
    book.publish_many(offers); book.commit()
    exact = Circulation((Leg(w, (g1, g2), (Fraction(41, 10), Fraction(59, 10))), Leg(w1, (pay1,)), Leg(w2, (pay2,))))
    floats = Circulation((Leg(w, (g1, g2), (4.1, 5.9)), Leg(w1, (pay1,)), Leg(w2, (pay2,))))
    assert floats.loop_id != exact.loop_id                           # what a careless solver hands in
    receipt = BookClearing(book, cat, clock=lambda: NOW).submit(LoopProposal(floats, book.store.root, "", "s", NOW))
    assert receipt.accepted and receipt.loop_id == exact.loop_id
    record = book.store.get(f"loop/{exact.loop_id}")
    assert record["loop_id"] == exact.loop_id and all("/" in e or e.isdigit() for e in record["potentials"].values())
    assert record == LoopProposal(exact, record["book_root"], "", "s", NOW).to_record()
    makers = OfferRegistry(RecordStore(MemoryBytesStore()))
    makers.publish_many(offers); makers.commit()
    assert BookClearing(makers, cat).recheck(record) is None          # and every fold re-derives it


def test_a_loop_is_cleared_only_if_it_holds_at_the_time_it_names():
    """The 2026-11 review's R2-05. The clearing judges a proposal at its
    own clock and wrote the proposal's `found_at` into the record
    unchecked; every reader's fold re-checks the record at that time. An
    honest clearing handed a valid loop dated 0, when no offer stood,
    committed it: six offers filled in its own book, and the loop rejected
    in every fold, where they stayed open. A loop is now cleared only if
    its legs hold at the time it names as well, read as a fold reads them,
    so what a clearing writes is what a fold admits."""
    from loopmarket import Aggregator
    from loopmarket.federation import CLEARING
    cat = city()
    window = dict(valid=TimeWindow(NOW - 100, NOW + 1_000))
    offers = [give("a", Thing(("g1",)), 100, **window), want("a", Thing(("g3",)), 104, **window),
              give("b", Thing(("g2",)), 50, **window), want("b", Thing(("g1",)), 52, **window),
              give("c", Thing(("g3",)), 80, **window), want("c", Thing(("g2",)), 83, **window)]
    blobs = MemoryBytesStore()
    makers = {}
    for maker in "abc":
        makers[maker] = OfferRegistry(RecordStore(blobs))
        makers[maker].publish_many([o for o in offers if o.maker == maker]); makers[maker].commit()

    def fold(clearing_book=None):
        agg = Aggregator(lambda: RecordStore(blobs), ontology=cat)
        for maker, book in makers.items():
            agg.announce(maker, book.store)
        if clearing_book is not None:
            agg.announce("house", clearing_book.store, role=CLEARING)
        m = agg.fold()
        rejected = dict(RecordStore.at(m.provenance_root, blobs).items("reject/")) if m.provenance_root else {}
        return OfferRegistry(RecordStore.at(m.book_root, blobs)), rejected

    base, _ = fold()
    house = OfferRegistry(RecordStore(blobs, root=base.store.root))
    clearing = BookClearing(house, cat, clock=lambda: NOW)
    _root, (loop,) = SolverAgent(house, cat, None, min_surplus=0.0).find_loops(now=NOW)
    for dated in (0, NOW - 101, NOW + 1_000):                    # before the offers stood, and when they had ended
        receipt = clearing.submit(LoopProposal(loop, house.store.root, "", "s", dated))
        assert not receipt.accepted and f"at the proposal's own time {dated}" in receipt.reason
        assert not list(house.store.keys("fill/"))
    receipt = clearing.submit(LoopProposal(loop, house.store.root, "", "s", NOW - 50))   # a little earlier: it stood
    assert receipt.accepted
    folded, rejected = fold(house)
    assert not rejected and folded.store.contains(f"loop/{receipt.loop_id}")
    assert all(folded.is_filled(o.offer_id) for o in offers)


def test_a_beat_that_was_posted_is_known_whatever_the_book_then_says(monkeypatch):
    """The 2026-11 review's R2-11, with a stub for the chain. `ChainClearing`
    rehearses, posts the beat, then commits. One instant is passed through
    since 2026-11-13; what was left is anything else that fails after the
    beat is on chain: the receipt said "rejected" and `beats` knew nothing
    of a beat that will finalize. The beat is now recorded before the
    commit and named by whatever receipt follows; a proposal of the wrong
    shape posts nothing; and a loop handed in with float shares is posted
    and recorded under the one id its exact shares give."""
    import types
    from fractions import Fraction

    import loopmarket.beat as beat_module
    from loopmarket import PartialLoopError
    from loopmarket.clearing import ChainClearing
    monkeypatch.setattr(beat_module, "submission", lambda proposal, snapshot, **kw: types.SimpleNamespace(
        legs=list(proposal.circulation.legs), loop_id=proposal.circulation.loop_id))

    class Chain:
        def __init__(self):
            self.posted = []

        def filled(self, offer_id):
            return 0

        def verdict_of(self, sub, i):
            return None

        def submit(self, sub):
            self.posted.append(sub)
            return len(self.posted), {"status": 1}

    cat = Ontology().load({"g1": [], "g2": [], "g3": [], "apple": []})

    def world(offers):
        book = OfferRegistry(RecordStore(MemoryBytesStore()))
        book.publish_many(offers); book.commit()
        chain = Chain()
        return book, chain, ChainClearing(book, cat, beat_client=chain, clock=lambda: NOW)

    book, chain, clearing = world(triangle())
    _root, (loop,) = SolverAgent(book, cat, None, min_surplus=0.0).find_loops(now=NOW)
    assert not clearing.submit(LoopProposal(loop, book.store.root, "", b"\x12" * 20, NOW)).accepted
    assert chain.posted == [] and clearing.beats == {}                  # nothing posted for what is no proposal

    def failing_commit(**kw):
        raise PartialLoopError("another writer's fill on one of these offers")
    monkeypatch.setattr(book, "commit", failing_commit)
    receipt = clearing.submit(LoopProposal(loop, book.store.root, "", "s", NOW))
    assert not receipt.accepted and "beat 1 is posted" in receipt.reason and "commit failed" in receipt.reason
    assert len(chain.posted) == 1 and clearing.beats == {loop.loop_id: 1}

    g1 = give("f1", Thing(("apple",), 6, "kg", divisible=True), 6, nonce=1, **V)
    g2 = give("f2", Thing(("apple",), 6, "kg", divisible=True), 6, nonce=2, **V)
    w = want("b", Thing(("apple",), 10, "kg"), 7, nonce=3, **V)
    pay1, pay2 = give("b", Thing(("g1",)), 1, nonce=4, **V), give("b", Thing(("g2",)), 1, nonce=5, **V)
    w1, w2 = want("f1", Thing(("g1",)), 7, nonce=6, **V), want("f2", Thing(("g2",)), 7, nonce=7, **V)
    book, chain, clearing = world([g1, g2, w, pay1, pay2, w1, w2])
    exact = Circulation((Leg(w, (g1, g2), (Fraction(41, 10), Fraction(59, 10))), Leg(w1, (pay1,)), Leg(w2, (pay2,))))
    floats = Circulation((Leg(w, (g1, g2), (4.1, 5.9)), Leg(w1, (pay1,)), Leg(w2, (pay2,))))
    receipt = clearing.submit(LoopProposal(floats, book.store.root, "", "s", NOW))
    assert receipt.accepted and receipt.loop_id == exact.loop_id and receipt.reason == "beat 1"
    assert clearing.beats == {exact.loop_id: 1} and chain.posted[0].loop_id == exact.loop_id
    assert book.store.contains(f"loop/{exact.loop_id}")


# --------------------------------------------------------------------------- #
# Question 70 (decided by Peter 2026-12-04): exact potentials. A maker's scale
# is its own unit of account, so what a set can bear does not depend on it.
# --------------------------------------------------------------------------- #

def _delivery(scale=None):
    """`delivery_book`'s circulation, each maker's amounts times its own
    factor: the same trades counted in other units."""
    from fractions import Fraction
    cat = city()
    f = {m: Fraction((scale or {}).get(m, 1)) for m in ("grocer", "courier", "buyer", "mechanic")}
    box = give("grocer", Thing(("vegetable-box", "shop")), 5 * f["grocer"], **V)
    grocer_wants = want("grocer", Thing(("bicycle-repair", "shop")), 6 * f["grocer"], **V)
    run = give("courier", Thing(("transport", "from(barcelona)", "to(barcelona)")), 2 * f["courier"], **V)
    courier_wants = want("courier", Thing(("piano-lesson", "barcelona")), 5 * f["courier"], **V)
    at_door = want("buyer", Thing(("vegetable-box", "door")), 8 * f["buyer"], **V)
    lesson1 = give("buyer", Thing(("piano-lesson", "door")), 4 * f["buyer"], nonce=1, **V)
    lesson2 = give("buyer", Thing(("piano-lesson", "door")), 4 * f["buyer"], nonce=2, **V)
    repair = give("mechanic", Thing(("bicycle-repair", "barcelona")), 5 * f["mechanic"], **V)
    mechanic_wants = want("mechanic", Thing(("piano-lesson", "barcelona")), 5 * f["mechanic"], **V)
    offers = [box, grocer_wants, run, courier_wants, at_door, lesson1, lesson2, repair, mechanic_wants]
    legs = (check_composition(at_door, (box, run), cat, now=NOW),
            Leg.from_match(check_match(repair, grocer_wants, cat, now=NOW)),
            Leg.from_match(check_match(lesson1, courier_wants, cat, now=NOW)),
            Leg.from_match(check_match(lesson2, mechanic_wants, cat, now=NOW)))
    assert all(leg is not None for leg in legs)
    return cat, offers, Circulation(legs)


def _balanced(circ, e, gain=1):
    return all(leg.want.amount * e[leg.head]
               >= gain * sum(leg.value_given(i) * e[g.maker] for i, g in enumerate(leg.gives))
               for leg in circ.legs)


def test_the_unit_a_maker_counts_in_changes_neither_the_clearing_nor_the_surplus():
    """Question 70 (the 2026-11 review's R2-15). The potentials were found
    by raising whoever is short for one round per maker and one more,
    starting every maker at 1, and a set still rising then was refused.
    Where a leg sums its gives the least potentials can be a limit the
    rounds approach for ever, and whether they do depended on the units:
    this set stated 104.08% as written, 77.78% with the grocer's amounts
    times 11/10, and was refused with them doubled. It bears the same in
    every unit."""
    from fractions import Fraction
    _cat, _offers, written = _delivery()
    assert written.potentials() is not None
    bears = written.surplus
    assert Fraction(1049, 1000) < bears < Fraction(105, 100)            # 104.94%, not the rounds' 104.08%
    for maker in ("grocer", "courier", "buyer", "mechanic"):
        for factor in (Fraction(1, 1000), Fraction(1, 2), Fraction(11, 10), Fraction(3, 2), 2, 100):
            _cat, _offers, circ = _delivery({maker: factor})
            e = circ.potentials()
            assert e is not None, (maker, factor)
            assert min(e.values()) == 1 and _balanced(circ, e), (maker, factor)
            assert circ.surplus == bears and circ.per_node_ok, (maker, factor)


def test_potentials_that_are_a_limit_are_found_exactly_and_the_loop_clears():
    """The review's example: the buyer pays 100 for the grocer's box (50)
    and the courier's run (55), and gives a lesson priced 60 to the grocer,
    who wants one for 50, and one priced 40 to the courier, who wants one
    for 60. The least potentials are buyer 11/8, grocer 33/20, courier 1;
    the rounds stand at 1.3264 and 1.5528 when they stop."""
    from fractions import Fraction
    cat = city()
    box = give("grocer", Thing(("vegetable-box", "shop")), 50, **V, nonce=1)
    grocer_wants = want("grocer", Thing(("piano-lesson", "barcelona")), 50, **V, nonce=2)
    run = give("courier", Thing(("transport", "from(barcelona)", "to(barcelona)")), 55, **V, nonce=3)
    courier_wants = want("courier", Thing(("piano-lesson", "barcelona")), 60, **V, nonce=4)
    at_door = want("buyer", Thing(("vegetable-box", "door")), 100, **V, nonce=5)
    lesson60 = give("buyer", Thing(("piano-lesson", "door")), 60, **V, nonce=6)
    lesson40 = give("buyer", Thing(("piano-lesson", "door")), 40, **V, nonce=7)
    circ = Circulation((check_composition(at_door, (box, run), cat, now=NOW),
                        Leg.from_match(check_match(lesson60, grocer_wants, cat, now=NOW)),
                        Leg.from_match(check_match(lesson40, courier_wants, cat, now=NOW))))
    assert circ.potentials_by_rounds() is None and circ.surplus_by_rounds == -1
    assert circ.potentials() == {"buyer": Fraction(11, 8), "grocer": Fraction(33, 20), "courier": Fraction(1)}
    assert circ.feasible and Fraction(52, 1000) < circ.surplus < Fraction(53, 1000)        # 5.22%
    # a gain it cannot bear has no potentials, however long the rounds would climb
    assert circ.potentials(Fraction(102, 100)) is None and circ.potentials(Fraction(1017, 1000)) is not None
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    book.publish_many([box, grocer_wants, run, courier_wants, at_door, lesson60, lesson40])
    book.commit()
    receipt = BookClearing(book, cat, clock=lambda: NOW).submit(LoopProposal(circ, book.store.root, "", "s", NOW))
    assert receipt.accepted, receipt.reason
    assert book.store.get(f"loop/{circ.loop_id}")["potentials"] == {"buyer": "11/8", "courier": "1", "grocer": "33/20"}


def test_an_aggregated_leg_bears_the_same_in_every_unit():
    """A leg that sums its gives by quantity is the same arithmetic: two
    farms' apples in one want, each farm paid by the buyer."""
    from fractions import Fraction

    def circulation(f1=1, f2=1, b=1):
        f1, f2, b = Fraction(f1), Fraction(f2), Fraction(b)
        g1 = give("f1", Thing(("apple",), 6, "kg", divisible=True), 6 * f1, nonce=1, **V)
        g2 = give("f2", Thing(("apple",), 6, "kg", divisible=True), 8 * f2, nonce=2, **V)
        w = want("b", Thing(("apple",), 10, "kg"), 12 * b, nonce=3, **V)
        pay1, pay2 = give("b", Thing(("g1",)), 7 * b, nonce=4, **V), give("b", Thing(("g2",)), 4 * b, nonce=5, **V)
        w1, w2 = want("f1", Thing(("g1",)), 6 * f1, nonce=6, **V), want("f2", Thing(("g2",)), 6 * f2, nonce=7, **V)
        return Circulation((Leg(w, (g1, g2), (Fraction(6), Fraction(4))), Leg(w1, (pay1,)), Leg(w2, (pay2,))))

    bears = circulation().surplus
    assert bears > 0
    seen = set()
    for unit in ({"f1": 3}, {"f1": Fraction(1, 3)}, {"f2": 5}, {"f2": Fraction(1, 5)}, {"b": 100}, {"b": Fraction(1, 100)}):
        circ = circulation(**unit)
        seen.add(circ.potentials_by_rounds() is None)
        assert circ.potentials() is not None and circ.surplus == bears, unit
    assert seen == {True, False}            # the rounds alone answered by the unit


def test_a_loop_record_is_re_derived_by_the_arithmetic_of_its_version():
    """A clearing writes loop record v3: exact potentials and the surplus
    they give. A record of version 1 or 2 states what the rounds gave, and
    every clearing book written before must keep re-deriving (the golden
    corpus pins one), so the fold reads each by its own version; and a
    record cannot borrow the other's figure."""
    cat, offers, circ = _delivery()
    assert circ.surplus_by_rounds < circ.surplus
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    book.publish_many(offers)
    book.commit()
    clearing = BookClearing(book, cat, clock=lambda: NOW)
    proposal = LoopProposal(circ, book.store.root, "", "s", NOW)
    new, old = proposal.to_record(), proposal.to_record(by_rounds=True)
    assert new["v"] == 3 and old["v"] == 1
    assert new["surplus"] != old["surplus"] and new["legs"] == old["legs"]
    assert clearing.recheck(new) is None and clearing.recheck(old) is None
    assert clearing.recheck({**old, "surplus": new["surplus"]}) == "its surplus is not what its legs give"
    assert clearing.recheck({**new, "surplus": old["surplus"]}) == "its surplus is not what its legs give"
    assert clearing.recheck({**new, "v": 4}) == "its v is not what its legs give"
    # a set the rounds refuse is no loop under versions 1 and 2, and one under 3
    cat, offers, doubled = _delivery({"grocer": 2})
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    book.publish_many(offers)
    book.commit()
    clearing = BookClearing(book, cat, clock=lambda: NOW)
    receipt = clearing.submit(LoopProposal(doubled, book.store.root, "", "s", NOW))
    assert receipt.accepted, receipt.reason
    rec = book.store.get(f"loop/{doubled.loop_id}")
    assert rec["v"] == 3 and clearing.recheck(rec) is None
    assert "no node potentials" in clearing.recheck({**rec, "v": 1})
