"""Loop hunting: negative cycles, determinism, per-node surplus."""

from loopmarket import ExchangeGraph, Ontology, Thing, TimeWindow, give, want
from loopmarket.matching import candidate_matches

NOW = 5_000
W = dict(valid=TimeWindow(0, 1_000_000))
ONT = Ontology().load({"g1": [], "g2": [], "g3": []})


def _triangle(pa=100, ba=104, pb=50, bb=52, pc=80, bc=83):
    return [
        give("a", Thing(("g1",)), pa, **W), want("a", Thing(("g3",)), ba, **W),
        give("b", Thing(("g2",)), pb, **W), want("b", Thing(("g1",)), bb, **W),
        give("c", Thing(("g3",)), pc, **W), want("c", Thing(("g2",)), bc, **W),
    ]


def test_profitable_triangle_found():
    g = ExchangeGraph.from_matches(
        candidate_matches(_triangle(), ONT, now=NOW)
    )
    loop = g.find_profitable_loop()
    assert loop is not None
    assert set(loop.nodes) == {"a", "b", "c"}
    expected = (52 / 100) * (83 / 50) * (104 / 80)
    assert abs(loop.product - expected) < 1e-9
    assert loop.per_node_ok  # every node's want >= its give


def test_unprofitable_book_yields_nothing():
    offers = _triangle(ba=90, bb=45, bc=70)  # every want below every give
    g = ExchangeGraph.from_matches(candidate_matches(offers, ONT, now=NOW))
    assert g.find_profitable_loop() is None


def test_min_surplus_threshold():
    g = ExchangeGraph.from_matches(
        candidate_matches(_triangle(), ONT, now=NOW)
    )
    assert g.find_profitable_loop(min_surplus=0.5) is None
    assert g.find_profitable_loop(min_surplus=0.05) is not None


def test_determinism():
    g = ExchangeGraph.from_matches(candidate_matches(_triangle(), ONT, now=NOW))
    l1, l2 = g.find_profitable_loop(), g.find_profitable_loop()
    assert l1.loop_id == l2.loop_id


def test_loop_id_is_rotation_invariant_but_pairing_sensitive():
    from loopmarket import Loop
    from loopmarket.matching import Match

    # one fungible good: either way of chaining the same six offers is real
    a_give, a_want = give("a", Thing(("g1",)), 10, **W), want("a", Thing(("g1",)), 11, **W)
    b_give, b_want = give("b", Thing(("g1",)), 10, **W), want("b", Thing(("g1",)), 11, **W)
    c_give, c_want = give("c", Thing(("g1",)), 10, **W), want("c", Thing(("g1",)), 11, **W)
    # pairing 1: a -> c -> b -> a
    p1 = (Match(a_give, c_want), Match(c_give, b_want), Match(b_give, a_want))
    # same cycle, entered at a different node: the same clearing decision
    assert Loop(p1).loop_id == Loop((p1[1], p1[2], p1[0])).loop_id
    # pairing 2: the same six offers chained the other way round
    p2 = (Match(a_give, b_want), Match(b_give, c_want), Match(c_give, a_want))
    assert Loop(p1).loop_id != Loop(p2).loop_id
    assert sorted(Loop(p1).offer_ids) == sorted(Loop(p2).offer_ids)


def test_two_cycle():
    offers = [
        give("a", Thing(("g1",)), 10, **W), want("a", Thing(("g2",)), 11, **W),
        give("b", Thing(("g2",)), 10, **W), want("b", Thing(("g1",)), 11, **W),
    ]
    g = ExchangeGraph.from_matches(candidate_matches(offers, ONT, now=NOW))
    loop = g.find_profitable_loop()
    assert loop is not None and len(loop.matches) == 2
    assert abs(loop.surplus - (1.1 * 1.1 - 1)) < 1e-9


def test_the_cycle_enumeration_is_cut_by_its_work_not_only_by_what_it_finds():
    """The 2026-11 review's R2-07. `limit` counts the cycles admitted, so a
    book in which many makers trade one category and no cycle qualifies
    (each gives an apple at 100 and wants one at 99: posting it costs
    nothing) made the walk follow every simple path of up to five legs:
    6 s for twenty makers, a minute for thirty, hours for a hundred, in
    every `loop loops`. The walk now has a budget of edges; out of it, the
    enumeration says it was cut, the same on every replica, and the solver
    falls back to what Bellman-Ford certifies."""
    import time

    from loopmarket import OfferRegistry, SolverAgent
    from loopmarket.graph import enumerate_cycles
    from recordstore import MemoryBytesStore, RecordStore
    ont = Ontology().load({"apple": [], "pear": []})

    def crowd(n):
        return [o for i in range(n) for o in (give(f"m{i:03d}", Thing(("apple",)), 100, nonce=1, **W),
                                              want(f"m{i:03d}", Thing(("apple",)), 99, nonce=2, **W))]
    matches = list(candidate_matches(crowd(20), ont, now=NOW))
    started = time.perf_counter()
    found, complete = enumerate_cycles(matches)
    assert time.perf_counter() - started < 2
    assert found == [] and complete is False
    assert enumerate_cycles(list(reversed(matches))) == ([], False)          # the same cut, whatever the order given
    assert enumerate_cycles(list(candidate_matches(crowd(8), ont, now=NOW))) == ([], True)   # a small book: walked whole
    assert enumerate_cycles(matches, budget=10)[1] is False
    # the solver's pass over the crowd ends, and still finds the one loop beside it
    pair = [give("zoe", Thing(("pear",)), 50, nonce=1, **W), want("zoe", Thing(("apple",)), 110, nonce=2, **W),
            give("yan", Thing(("apple",)), 90, nonce=3, **W), want("yan", Thing(("pear",)), 60, nonce=4, **W)]
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    book.publish_many(crowd(20) + pair)
    book.commit()
    started = time.perf_counter()
    _root, loops = SolverAgent(book, ont, clearing=None, min_surplus=0.0).find_loops(now=NOW)
    assert time.perf_counter() - started < 5
    assert loops and any({"yan", "zoe"} <= set(loop.nodes) for loop in loops)
