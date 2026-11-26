"""Items (I1–I2, 2026-09-29; `docs/plans/items-and-ownership.md` §1–§2).
I1: `item(h)` with h derived from a natural identifier — the same VIN
yields the same h however it is spelled — or a tagger's record; a want
naming an item takes only that item, and an item term that is not a whole
id matches nothing (the prefix-kind stopgap's guard). I2: the per-item rule,
per maker (plan D5): one open claim per (maker, item) — the second of two
offers by one maker on one item is refused while the first is open and
admissible after; two makers on one item both clear, whoever cannot deliver
being a non-performance."""

import pytest
from ontodag import OntoDAG
from recordstore import MemoryBytesStore, RecordStore

from loopmarket import BookClearing, OfferRegistry, Ontology, SolverAgent, Thing, TimeWindow, give, want
from loopmarket.items import land_register_id, serial_id, tagged_id, term, vin_id, well_formed
from loopmarket.matching import check_match

NOW = 5_000
V = dict(valid=TimeWindow(0, 1_000_000))


def _cat():
    cat = Ontology(OntoDAG())
    cat.declare_item_heads()
    cat.load({"car": [], "vehicle": [], "lesson": [], "painting": []})
    return cat


def test_the_same_identifier_yields_the_same_item_and_only_that_item_matches():
    h = vin_id("1HGCM82633A004352")
    assert vin_id("1hg-cm826 33a004352") == h and len(h) == 64
    with pytest.raises(ValueError):
        vin_id("1HGCM82633A00435O")                  # an O is not a VIN character
    assert land_register_id("si", "1234 5678") == land_register_id("SI", "12345678")
    assert serial_id("Omega", "abc123") == serial_id("omega ", "ABC123")
    assert tagged_id("fp", "tagger-1") != tagged_id("fp", "tagger-2")         # an attested identity
    cat = _cat()
    other = vin_id("1HGCM82633A004353")
    car = give("s", Thing(("car", term(h)), 1, "car"), 50, **V)
    assert check_match(car, want("b", Thing(("car", term(h)), 1, "car"), 100, **V), cat, now=NOW) is not None
    assert check_match(car, want("b", Thing(("car", term(other)), 1, "car"), 100, **V), cat, now=NOW) is None
    assert check_match(car, want("b", Thing(("car",), 1, "car"), 100, **V), cat, now=NOW) is not None
    assert check_match(give("s", Thing(("car",), 1, "car"), 50, **V),
                       want("b", Thing(("car", term(h)), 1, "car"), 100, **V), cat, now=NOW) is None
    # a shortened id would contain every item it prefixes: it matches nothing
    short = f"item({h[:8]})"
    assert not well_formed(("car", short)) and well_formed(("car", term(h)))
    assert check_match(car, want("b", Thing(("car", short), 1, "car"), 100, **V), cat, now=NOW) is None


def _loop(book, seller, buyer, h, nonce, price=50, valid=V):
    """A two-maker cycle selling the car for a lesson."""
    offers = [give(seller, Thing(("car", term(h)), 1, "car"), price, **valid, nonce=nonce),
              want(buyer, Thing(("car", term(h)), 1, "car"), 100, **V, nonce=nonce + 1),
              give(buyer, Thing(("lesson",), 1, "hour"), 5, **V, nonce=nonce + 2),
              want(seller, Thing(("lesson",), 1, "hour"), 80, **V, nonce=nonce + 3)]
    book.publish_many(offers)
    book.commit()
    return offers


def _step(book, now):
    cat = _cat()
    return SolverAgent(book, cat, clearing=BookClearing(book, cat, clock=lambda: now), solver_id="t").step(now=now)


def test_one_open_claim_per_maker_and_item():
    h = vin_id("1HGCM82633A004352")
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    first = _loop(book, "seller", "b1", h, 1, valid=dict(valid=TimeWindow(0, NOW + 100)))
    (r,) = _step(book, NOW)
    assert r.accepted
    [(loop, claim)] = book.item_claims(h, "seller")
    assert loop == r.loop_id and claim == {"offer": first[0].offer_id, "until": NOW + 100}
    # the same seller offers the same car again: refused while the first sale is open
    second = _loop(book, "seller", "b2", h, 10)
    assert _step(book, NOW + 50) == []
    # and admissible once the first claim has run out
    (r2,) = _step(book, NOW + 101)
    assert r2.accepted and book.is_filled(second[0].offer_id)
    book.verify_loop_atomicity()


def test_two_makers_on_one_item_both_clear():
    """The owner and a broker both offer the car; the rule is per maker, so
    both sales clear, and whichever cannot deliver is a non-performance
    covered by its deposit (plan D5: a rule across makers was a free
    denial-of-sale attack)."""
    h = vin_id("1HGCM82633A004352")
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    _loop(book, "owner", "b1", h, 1)
    _loop(book, "broker", "b2", h, 10)
    receipts = _step(book, NOW)
    assert [r.accepted for r in receipts] == [True, True]
    assert book.item_claims(h, "owner") and book.item_claims(h, "broker")


def test_an_option_on_an_item_claims_it_until_the_window_ends():
    """The option is the maker's open claim on the car (plan D5: one active
    option record or open fill per maker and item): its hold writes the
    claim until the exercise window ends, and the seller's second offer of
    the same car is refused meanwhile."""
    h = vin_id("1HGCM82633A004352")
    cat = _cat()
    cat.declare_graph_heads(["option"])
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    p = give("seller", Thing(("car", term(h)), 1, "car"), 50, **V, nonce=1)
    o = give("seller", Thing((f"option(car {term(h)})",), 1, "car"), 5, **V, nonce=2, underlying=p.offer_id,
             exercise=TimeWindow(NOW + 10, NOW + 500))
    book.publish_many([p, o, want("holder", Thing(("option(car)",), 1, "car"), 12, **V, nonce=3),
                       give("holder", Thing(("lesson",), 1, "hour"), 5, **V, nonce=4),
                       want("seller", Thing(("lesson",), 1, "hour"), 80, **V, nonce=5)])
    book.commit()
    (r,) = SolverAgent(book, cat, clearing=BookClearing(book, cat, clock=lambda: NOW), solver_id="t").step(now=NOW)
    assert r.accepted
    assert book.item_claims(h, "seller") == [(r.loop_id, {"offer": p.offer_id, "until": NOW + 500})]
    again = give("seller", Thing(("car", term(h)), 1, "car"), 40, **V, nonce=6)
    book.publish(again)
    book.commit()
    from loopmarket.gate import CounterpartyGate
    gate = CounterpartyGate.over(book, {}, now=NOW + 20)
    assert gate.item_fault(again).startswith("seller already holds an open claim on item")
    assert CounterpartyGate.over(book, {}, now=NOW + 501).item_fault(again) == ""


def test_an_item_id_followed_by_a_newline_is_no_whole_id():
    """`$` also matches before a trailing newline, so `item(<64 hex>\\n)`
    passed for a whole id and lay below the real item on the prefix kind:
    a second offer of one item, past the per-item rule (the 2026-11
    review, R1-8)."""
    h = "ab" * 32
    assert well_formed((f"item({h})",)) and term(h) == f"item({h})"
    assert not well_formed((f"item({h}\n)",))
    with pytest.raises(ValueError):
        term(h + "\n")


def test_one_loop_cannot_sell_one_item_through_two_offers():
    """The per-item rule inside one proposal (the 2026-11 review's R2-04):
    a seller offers the same car twice and two buyers want it. As two
    proposals the second is refused, since the seller's claim on the item
    is open. As one proposal both legs passed the gate, which reads the
    book as it stood, and both wrote the one key `item/<h>/<seller>/<loop>`:
    the car was sold to both. Now the clearing refuses the loop."""
    from recordstore import MemoryBytesStore, RecordStore

    from loopmarket import BookClearing, OfferRegistry
    from loopmarket.clearing import LoopProposal
    from loopmarket.graph import Circulation
    from loopmarket.matching import Leg
    now, valid = 5_000, dict(valid=TimeWindow(0, 1_000_000))
    h = vin_id("1HGCM82633A004352")
    cat = Ontology(OntoDAG())
    cat.declare_item_heads()
    cat.load({"car": [], "lesson": [], "song": []})

    def world():
        o = {"car1": give("seller", Thing(("car", term(h)), 1, "car"), 50, nonce=1, **valid),
             "car2": give("seller", Thing(("car", term(h)), 1, "car"), 50, nonce=2, **valid),
             "s_lesson": want("seller", Thing(("lesson",), 1, "hour"), 80, nonce=3, **valid),
             "s_song": want("seller", Thing(("song",), 1, "piece"), 80, nonce=4, **valid),
             "b1_car": want("b1", Thing(("car", term(h)), 1, "car"), 100, nonce=5, **valid),
             "b1_lesson": give("b1", Thing(("lesson",), 1, "hour"), 5, nonce=6, **valid),
             "b2_car": want("b2", Thing(("car", term(h)), 1, "car"), 100, nonce=7, **valid),
             "b2_song": give("b2", Thing(("song",), 1, "piece"), 5, nonce=8, **valid)}
        book = OfferRegistry(RecordStore(MemoryBytesStore()))
        book.publish_many(o.values())
        book.commit()
        return book, BookClearing(book, cat, clock=lambda: now), (lambda g, w: Leg(o[w], (o[g],)))

    book, clearing, leg = world()
    one = Circulation((leg("car1", "b1_car"), leg("b1_lesson", "s_lesson")))
    other = Circulation((leg("car2", "b2_car"), leg("b2_song", "s_song")))
    assert clearing.submit(LoopProposal(one, "", "", "s", now)).accepted
    assert not clearing.submit(LoopProposal(other, "", "", "s", now)).accepted          # as before: in a row
    book, clearing, leg = world()
    both = Circulation((leg("car1", "b1_car"), leg("b1_lesson", "s_lesson"),
                        leg("car2", "b2_car"), leg("b2_song", "s_song")))
    receipt = clearing.submit(LoopProposal(both, "", "", "s", now))
    assert not receipt.accepted and "through two offers in one loop" in receipt.reason
    assert not list(book.store.keys("fill/")) and not book.item_claims(h, "seller")
