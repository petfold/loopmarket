"""The v5 record as accepted 2026-09-19 (`docs/plans/P3-release-and-reclearing.md`
§5d): admissibility by declaration — a maker's `requires` (its neutral point
on its own scale, the cancellation ladder over lead time, the durable assets
it accepts as compensation with its own prices, witness types, escrow kinds)
and a giver's `bond` (a deposit — asset, quantity, unit — worth a value on
the giver's scale, held by an escrow). Matching refuses a leg unless each
side's requirement is met by the other's declaration, the deposit reserved
per fill (U7, fail closed); no asset is named by the protocol; nothing
converts after clearing (U14). v4 re-encodes byte for byte."""

from fractions import Fraction

import pytest
from ontodag import OntoDAG

from recordstore import MemoryBytesStore, RecordStore

from loopmarket import (
    Acceptance, Bond, BookClearing, Offer, OfferRegistry, Ontology, Requires, SolverAgent, Thing,
    TimeWindow, give, want,
)
from loopmarket.clearing import LoopProposal
from loopmarket.graph import Loop
from loopmarket.matching import Match, candidate_matches, check_aggregate, check_match, check_parts, meets

NOW = 5_000
V = dict(valid=TimeWindow(0, 1_000_000))
EUR = Acceptance(("stablecoin-eur",), "EUR", 1)
SAT = Acceptance(("btc",), "sat", "1/2000")


def _cat():
    return Ontology(OntoDAG()).load({"apple": [], "lesson": [], "repair": [], "ticket": [], "transport": [],
                                     "money": [], "stablecoin-eur": ["money"], "btc": ["money"]})


def _deposit(concepts, qty, unit, value, escrow="0xE"):
    return Bond(Thing(concepts, qty, unit), value, escrow)


def test_the_v5_record_round_trips_and_v4_is_untouched():
    amara = want("amara", Thing(("transport",), 1, "run"), 40, **V,
                 requires=Requires(point=50, ladder=((604800, 5), (86400, 20), (0, 50)),
                                   accepts=(SAT, EUR), escrows=("contract",)))
    assert amara.v == 5 and amara.bond is None
    rec = amara.to_record()
    assert rec["bond"] is None
    assert rec["requires"] == {"point": "50", "ladder": [["604800", "5"], ["86400", "20"], ["0", "50"]],
                               "accepts": [[["btc"], "sat", "1/2000"], [["stablecoin-eur"], "EUR", "1"]],
                               "oracles": [], "escrows": ["contract"]}
    back = Offer.from_record(rec)
    assert back == amara and back.offer_id == amara.offer_id
    driver = give("driver", Thing(("transport",), 1, "run"), 45, **V,
                  bond=_deposit(("stablecoin-eur",), 60, "EUR", 45))
    assert driver.v == 5 and driver.requires.empty
    rec2 = driver.to_record()
    assert rec2["bond"] == {"asset": {"concepts": ["stablecoin-eur"], "min": "0", "qty": "60", "step": "60",
                                      "unit": "EUR"}, "value": "45", "escrow": "0xE"}
    assert rec2["requires"] == {"point": "0", "oracles": [], "accepts": []}
    assert Offer.from_record(rec2) == driver
    # the ladder reads linearly, the far amount beyond its far end
    assert amara.requires.at(3 * 86400) == 15 and amara.requires.at(10 * 86400) == 5 and amara.requires.at(0) == 50
    # v4 is untouched: a float bond, no requires key, the same bytes
    o4 = give("a", Thing(("apple",), 3), 9, **V, nonce=7)
    assert o4.v == 4 and "requires" not in o4.to_record() and o4.to_record()["bond"] == 0.0
    assert Offer.from_record(o4.to_record()).offer_id == o4.offer_id
    with pytest.raises(ValueError, match="v5 form"):
        give("a", Thing(("apple",), 3), 9, **V, bond=_deposit(("btc",), 1, "sat", 1), v=4)
    with pytest.raises(ValueError, match="v5 form"):
        Offer.from_record(dict(o4.to_record(), requires={"point": "0", "oracles": [], "accepts": []}))
    with pytest.raises(ValueError, match="carries requires"):
        Offer.from_record({k: v for k, v in rec.items() if k != "requires"})
    with pytest.raises(ValueError, match="ordered by lead"):
        Requires(point=5, ladder=((0, 5), (100, 1)))
    with pytest.raises(ValueError, match="between 0 and the neutral point"):
        Requires(point=5, ladder=((100, 9), (0, 5)))
    with pytest.raises(ValueError, match="positive price"):
        Acceptance(("btc",), "sat", 0)


def test_matching_reserves_the_deposit_per_fill_and_converts_once_on_private_scales():
    cat = _cat()
    house = "0x" + "e5" * 20
    amara = want("amara", Thing(("transport",), 1, "run"), 40, **V,
                 requires=Requires(point=50, accepts=(SAT, EUR), escrows=(house,)))
    rich = give("d1", Thing(("transport",), 1, "run"), 45, **V, bond=_deposit(("stablecoin-eur",), 60, "EUR", 45, house))
    poor = give("d2", Thing(("transport",), 1, "run"), 45, **V, bond=_deposit(("btc",), 30_000, "sat", 45, house))
    unheld = give("d3", Thing(("transport",), 1, "run"), 45, **V, bond=_deposit(("stablecoin-eur",), 60, "EUR", 45, ""))
    bare = give("d4", Thing(("transport",), 1, "run"), 45, **V, v=5)
    legacy = give("d5", Thing(("transport",), 1, "run"), 45, **V)
    assert check_match(rich, amara, cat, now=NOW) is not None        # 60 EUR at 1/EUR covers 50
    assert check_match(poor, amara, cat, now=NOW) is None            # 30 000 sat at 1/2000 is 15
    assert check_match(unheld, amara, cat, now=NOW) is None          # she requires an escrow
    assert check_match(bare, amara, cat, now=NOW) is None and check_match(legacy, amara, cat, now=NOW) is None
    # a point with no acceptance can be met by nothing (fail closed); a point of zero needs no deposit
    assert check_match(rich, want("b", Thing(("transport",), 1, "run"), 40, **V, requires=Requires(point=1)), cat, now=NOW) is None
    assert check_match(bare, want("b", Thing(("transport",), 1, "run"), 40, **V, requires=Requires(point=0, oracles=("countersign",))), cat, now=NOW) is not None
    # the category is the catalogue's: `money` accepts a stablecoin deposit, not the other way
    money = want("b", Thing(("transport",), 1, "run"), 40, **V, requires=Requires(point=50, accepts=(Acceptance(("money",), "EUR", 1),)))
    assert check_match(rich, money, cat, now=NOW) is not None
    generic = give("d6", Thing(("transport",), 1, "run"), 45, **V, bond=_deposit(("money",), 60, "EUR", 45, house))
    assert check_match(generic, amara, cat, now=NOW) is None
    # reserved per fill: 100 kg with a 10 EUR deposit reserves 4 EUR for 40 kg
    farm = give("farm", Thing(("apple",), 100, "kg", step=5), 200, **V, bond=_deposit(("stablecoin-eur",), 10, "EUR", 8))
    assert check_match(farm, want("b", Thing(("apple",), 40, "kg"), 90, **V, requires=Requires(point=4, accepts=(EUR,))), cat, now=NOW)
    assert check_match(farm, want("b", Thing(("apple",), 40, "kg"), 90, **V, requires=Requires(point=5, accepts=(EUR,))), cat, now=NOW) is None
    assert meets(amara, rich, cat, taken=1, whole=1) and not meets(amara, poor, cat, taken=1, whole=1)
    # aggregated shares reserve by share; a composed want gates give by give
    evening = want("b", Thing(("ticket",), 2), 60, **V, requires=Requires(point=1, accepts=(EUR,)))
    t = give("t", Thing(("ticket",), 4, step=1), 80, **V, bond=_deposit(("stablecoin-eur",), 2, "EUR", 2))
    u = give("u", Thing(("ticket",), 4, step=1), 80, **V, bond=_deposit(("stablecoin-eur",), 2, "EUR", 2))
    assert check_aggregate(evening, [t, u], [1, 1], cat, now=NOW) is None                  # 1 of 4 reserves 1/2
    assert check_aggregate(want("b", Thing(("ticket",), 4), 120, **V, requires=Requires(point=1, accepts=(EUR,))),
                           [t, u], [2, 2], cat, now=NOW) is not None
    from loopmarket import Parts
    night = want("b", Parts((Thing(("ticket",), 2), Thing(("transport",), 1, "run"))), 60, **V,
                 requires=Requires(point=1, accepts=(EUR,)))
    theatre = give("th", Thing(("ticket",), 10, step=1), 200, **V, bond=_deposit(("stablecoin-eur",), 5, "EUR", 5))
    assert check_parts(night, (theatre, rich), cat, now=NOW) is not None
    assert check_parts(night, (theatre, poor), cat, now=NOW) is None


def test_the_solver_never_proposes_an_inadmissible_loop():
    """b requires 1 EUR of cover from whoever serves it. The richer loop runs
    through a seller with no deposit: not a candidate; the covered seller's
    loop clears; a hand-built proposal through the other is refused."""
    cat = _cat()
    book = OfferRegistry(RecordStore(MemoryBytesStore()))
    offers = [want("b", Thing(("apple",), 3), 15, **V, requires=Requires(point=1, accepts=(EUR,))),
              give("cheap", Thing(("apple",), 3), 9, **V, v=5),
              give("covered", Thing(("apple",), 3), 12, **V, bond=_deposit(("stablecoin-eur",), 1, "EUR", 1)),
              give("b", Thing(("lesson",)), 10, **V, v=5),
              want("cheap", Thing(("lesson",)), 11, **V, v=5),
              want("covered", Thing(("lesson",)), 13, **V, v=5)]
    book.publish_many(offers); book.commit()
    assert not any(m.give.maker == "cheap" and m.want.maker == "b" for m in candidate_matches(offers, cat, now=NOW))
    agent = SolverAgent(book, cat, clearing=BookClearing(book, cat, clock=lambda: NOW), solver_id="t", min_surplus=0.0)
    assert [r.accepted for r in agent.step(now=NOW)] == [True]
    assert book.is_filled(offers[2].offer_id) and not book.is_filled(offers[1].offer_id)
    forged = Loop((Match(give=offers[1], want=offers[0]), Match(give=offers[3], want=offers[4])))
    verdict = BookClearing(book, cat, clock=lambda: NOW).rehearse(LoopProposal(forged, book.store.root, cat.root, "t", NOW))
    assert not verdict.accepted


def test_a_deposit_counts_only_behind_a_give():
    """Question 59 (Peter, 2026-12-03). A deposit behind a want met a
    giver's requirement, and nothing funds or reserves one there: the
    clearing reserves a give's deposit for its wanter, and no claim runs
    the other way. So a requirement of a deposit is met by a give alone,
    and a give that asks one of its taker matches no want (U7), declared,
    escrowed or held."""
    cat = _cat()
    eur = _deposit(("stablecoin-eur",), 60, "EUR", 45)
    asks = Requires(point=50, accepts=(EUR,))
    teacher = give("amara", Thing(("lesson",)), 10, **V, requires=asks)
    backed = want("chen", Thing(("lesson",)), 12, **V, bond=eur)
    assert not meets(teacher, backed, cat)
    assert not meets(teacher, backed, cat, held={backed.offer_id: 60})
    assert not check_match(teacher, backed, cat, now=NOW)
    assert list(candidate_matches([teacher, backed], cat, now=NOW)) == []
    # the other way round it is what it was: a want asks, a give's deposit answers
    student = want("chen", Thing(("lesson",)), 12, **V, requires=asks)
    assert meets(student, give("amara", Thing(("lesson",)), 10, **V, bond=eur), cat)
    assert not meets(student, give("amara", Thing(("lesson",)), 10, **V), cat)


def test_the_chain_is_the_authority_on_a_deposit_when_an_escrow_is_consulted():
    """With `held` (what the escrow contract holds behind each offer), a
    deposit that names an escrow counts only up to what is held: declared
    and unfunded meets nothing; funded in full meets as before; a deposit
    naming no escrow stays the declaration the gate compares (2026-09-19).
    The clearing consults its `escrow_held` the same way."""
    cat = _cat()
    amara = want("amara", Thing(("transport",), 1, "run"), 50, **V,
                 requires=Requires(point=50, accepts=(EUR,)))
    rich = give("d1", Thing(("transport",), 1, "run"), 45, **V, bond=_deposit(("stablecoin-eur",), 60, "EUR", 45))
    unescrowed = give("d3", Thing(("transport",), 1, "run"), 45, **V, bond=_deposit(("stablecoin-eur",), 60, "EUR", 45, ""))
    assert check_match(rich, amara, cat, now=NOW, held={}) is None                       # declared, never funded
    assert check_match(rich, amara, cat, now=NOW, held={rich.offer_id: 40}) is None      # short of her point
    assert check_match(rich, amara, cat, now=NOW, held={rich.offer_id: 60}) is not None
    assert check_match(rich, amara, cat, now=NOW, held={rich.offer_id: 100}) is not None  # never above the declaration
    assert check_match(unescrowed, amara, cat, now=NOW, held={}) is not None             # no escrow named: the declaration
    assert not meets(amara, rich, cat, taken=1, whole=1, held={}) and meets(amara, rich, cat, taken=1, whole=1, held={rich.offer_id: 60})
    # the clearing: the same leg clears with the deposit held and is refused without
    for held_qty, accepted in ((60, True), (0, False)):
        book = OfferRegistry(RecordStore(MemoryBytesStore()))
        driver_wants = want("d1", Thing(("apple",), 1), 46, **V)   # covers what d1 gives (per node)
        amara_gives = give("amara", Thing(("apple",), 1), 28, **V)
        book.publish_many([amara, rich, driver_wants, amara_gives]); book.commit()
        clearing = BookClearing(book, cat, clock=lambda: NOW, escrow_held=lambda oid: held_qty if oid == rich.offer_id else 0)
        agent = SolverAgent(registry=book, ontology=cat, clearing=clearing, solver_id="t",
                            escrow_held=clearing.escrow_held)
        receipts = agent.step(now=NOW)
        assert bool(receipts and receipts[0].accepted) is accepted


def test_the_escrow_is_the_authority_on_an_aggregated_or_composed_leg_too():
    """2026-09-29: the held rule (2026-09-19) had reached check_match and
    check_parts but not the aggregation path — `check_aggregate` and the
    pool of `aggregate_legs` gated each share without `held`, so a declared,
    never-funded deposit still met a point there. Now every share counts
    only up to what the escrow holds."""
    from loopmarket.matching import aggregate_legs
    cat = _cat()
    amara = want("amara", Thing(("apple",), 4), 50, **V, requires=Requires(point=2, accepts=(EUR,)))
    halves = [give(f"f{i}", Thing(("apple",), 2, step=1), 20, **V, bond=_deposit(("stablecoin-eur",), 4, "EUR", 4))
              for i in (1, 2)]
    funded = {g.offer_id: 4 for g in halves}
    assert check_aggregate(amara, halves, (2, 2), cat, now=NOW, held=funded) is not None
    assert check_aggregate(amara, halves, (2, 2), cat, now=NOW, held={}) is None          # declared, never funded
    assert check_aggregate(amara, halves, (2, 2), cat, now=NOW) is not None               # no escrow consulted
    assert list(aggregate_legs([amara, *halves], cat, now=NOW, held=funded))
    assert not list(aggregate_legs([amara, *halves], cat, now=NOW, held={}))


def test_reservations_for_a_cleared_loop_name_the_share_the_wanter_and_the_ladder_in_the_asset():
    """`escrow.reservations_for` turns a cleared loop into what the clearing
    reserves: bond × taken / quantity in the asset's smallest units, the
    wanter's key as the destination, the give's declared arbitrator or the
    stand-in as resolver, the want's window, and the wanter's ladder
    converted at her acceptance price into the asset, rounded down and
    capped at the reservation (2026-09-19). Pure: a leg is enough."""
    from types import SimpleNamespace
    from loopmarket.escrow import reservations_for, to_wei
    from loopmarket.matching import Leg
    W, D = "0x" + "aa" * 20, "0x" + "bb" * 20
    span_text = "2026-09-20T10:00:00Z..2026-09-20T12:00:00Z"
    amara = want(W, Thing(("apple", f"time({span_text})"), 40, "kg"), 90, **V,
                 requires=Requires(point=4, ladder=((86_400, 1), (0, 4)), accepts=(EUR,)))
    farm = give(D, Thing(("apple",), 100, "kg", step=5), 200, **V,
                bond=_deposit(("stablecoin-eur",), 10, "EUR", 8, "0xEsCrOw"), arbitrator="0x" + "cc" * 20)
    proposal = SimpleNamespace(circulation=SimpleNamespace(legs=(Leg(amara, (farm,)),), loop_id="ab" * 32))
    spans = {span_text: (1_789_898_400, 1_789_905_600)}
    rs = reservations_for(proposal, escrow="0xescrow", resolver="0x" + "dd" * 20, claim_seconds=600, now=NOW,
                          span=lambda text: spans[text])
    assert len(rs) == 1
    r = rs[0]
    assert r["offer_id"] == farm.offer_id and r["loop_id"] == "ab" * 32
    assert r["wanter"] == W and r["resolver"] == "0x" + "cc" * 20
    assert r["amount"] == to_wei(Fraction(4))                         # 10 EUR × 40 / 100
    assert r["window"] == (1_789_898_400, 1_789_905_600) and r["claim_seconds"] == 600
    assert r["ladder"] == [(86_400, to_wei(1)), (0, to_wei(4))]        # at 1 per EUR
    assert (r["claim_only"], r["min_challenge"], r["min_ruling"]) == (False, 0, 0)   # no cover, the resolver's bounds
    cover = reservations_for(proposal, escrow="0xescrow", resolver="0x" + "dd" * 20, claim_seconds=1, now=NOW,
                             claim_only=lambda g: g.offer_id == farm.offer_id, min_challenge=3600, min_ruling=86_400)[0]
    assert (cover["claim_only"], cover["min_challenge"], cover["min_ruling"]) == (True, 3600, 86_400)
    # no span reader: the window is now; another escrow: nothing; no arbitrator: the stand-in
    assert reservations_for(proposal, escrow="0xescrow", resolver="0x" + "dd" * 20, claim_seconds=1, now=NOW)[0]["window"] == (NOW, NOW)
    assert reservations_for(proposal, escrow="0xother", resolver="0x" + "dd" * 20, claim_seconds=1, now=NOW) == []
    plain = give(D, Thing(("apple",), 100, "kg", step=5), 200, **V, bond=_deposit(("stablecoin-eur",), 10, "EUR", 8, "0xEsCrOw"))
    leg = SimpleNamespace(circulation=SimpleNamespace(legs=(Leg(amara, (plain,)),), loop_id="ab" * 32))
    assert reservations_for(leg, escrow="0xescrow", resolver="0x" + "dd" * 20, claim_seconds=1, now=NOW)[0]["resolver"] == "0x" + "dd" * 20
    # the ladder is capped at the reservation, and the wanter must be a key
    steep = want(W, Thing(("apple",), 40, "kg"), 90, **V, requires=Requires(point=4, ladder=((10, 4), (0, 4)), accepts=(Acceptance(("stablecoin-eur",), "EUR", "1/2"),)))
    leg = SimpleNamespace(circulation=SimpleNamespace(legs=(Leg(steep, (plain,)),), loop_id="ab" * 32))
    assert reservations_for(leg, escrow="0xescrow", resolver="0x" + "dd" * 20, claim_seconds=1, now=NOW)[0]["ladder"] == [(10, to_wei(4)), (0, to_wei(4))]
    named = want("amara", Thing(("apple",), 40, "kg"), 90, **V, requires=Requires(point=4, accepts=(EUR,)))
    leg = SimpleNamespace(circulation=SimpleNamespace(legs=(Leg(named, (plain,)),), loop_id="ab" * 32))
    with pytest.raises(ValueError, match="not a key address"):
        reservations_for(leg, escrow="0xescrow", resolver="0x" + "dd" * 20, claim_seconds=1, now=NOW)


def test_an_escrow_requirement_names_the_escrows_it_accepts():
    """Question 68 (the 2026-11 review's R1-10, decided by Peter
    2026-12-04). `requires.escrows` was documented as the escrow kinds
    accepted and never compared: any list, `contract`, `banana` or an
    address, was met by a deposit naming any escrow at all, the giver's
    own address too. It is the list of escrow addresses the maker
    accepts, and a deposit meets it only if it names one of them. A
    kind's word, which records of before carry, names no escrow, so it is
    met by nothing (U7)."""
    cat = _cat()
    house, own = "0x" + "E5" * 20, "0x" + "b0" * 20

    def asks(*escrows):
        return want("amara", Thing(("transport",), 1, "run"), 40, **V,
                    requires=Requires(point=50, accepts=(EUR,), escrows=escrows))

    def backed(escrow):
        return give("d1", Thing(("transport",), 1, "run"), 45, **V,
                    bond=_deposit(("stablecoin-eur",), 60, "EUR", 45, escrow))

    assert check_match(backed(house), asks(house), cat, now=NOW) is not None
    assert check_match(backed(house.lower()), asks(house), cat, now=NOW) is not None    # an address, in any case
    assert check_match(backed(own), asks(house), cat, now=NOW) is None                  # an escrow of its own choosing
    assert check_match(backed("x"), asks(house), cat, now=NOW) is None
    assert check_match(backed(""), asks(house), cat, now=NOW) is None
    assert check_match(backed(own), asks(house, own), cat, now=NOW) is not None         # either of two
    for word in ("contract", "banana"):
        for escrow in (house, own, word, ""):
            assert check_match(backed(escrow), asks(word), cat, now=NOW) is None, (word, escrow)
    # no list: any deposit, held or declared, as before
    assert check_match(backed(own), asks(), cat, now=NOW) is not None
    assert check_match(backed(""), asks(), cat, now=NOW) is not None
    assert meets(asks(house), backed(house), cat, taken=1, whole=1)
    assert not meets(asks(house), backed(own), cat, taken=1, whole=1)


def test_a_holding_counts_only_for_a_bond_that_names_the_escrow_that_was_read():
    """Question 68's second piece (Peter, 2026-12-04). A reader with an
    escrow asks it by offer id, whatever address the bond names, and the
    escrow keeps a balance behind any id. So a give whose bond named an
    escrow of the giver's own, with the amount paid into the escrow in use
    behind its id, was admitted; the clearing reserves only for a bond
    that names its escrow, so nothing was reserved for the wanter, and the
    giver took back what was free. What the escrow that was read holds
    counts only for a bond that names it."""
    from loopmarket import LoopProposal, Reads
    from loopmarket.escrow import free_units, held_units, reservations_for
    cat = _cat()
    house, own = "0x" + "E5" * 20, "0x" + "b0" * 20
    a, d1, d2 = ("0x" + c * 20 for c in ("a1", "d1", "d2"))               # keys: a reservation pays to one
    amara = want(a, Thing(("transport",), 1, "run"), 50, **V, requires=Requires(point=50, accepts=(EUR,)))

    def backed(maker, escrow):
        return give(maker, Thing(("transport",), 1, "run"), 45, **V,
                    bond=_deposit(("stablecoin-eur",), 60, "EUR", 45, escrow))
    here, elsewhere = backed(d1, house.lower()), backed(d2, own)

    class Client:                       # an escrow client's two reads, in the asset's smallest unit:
        address = house                 # each give's 60 is paid in, behind its id

        def held(self, offer_id):
            return 60 * 10 ** 18

        free = held
    for giver, accepted in ((elsewhere, False), (here, True)):
        book = OfferRegistry(RecordStore(MemoryBytesStore()))
        book.publish_many([amara, giver, want(giver.maker, Thing(("apple",), 1), 46, **V),
                           give(a, Thing(("apple",), 1), 28, **V)])
        book.commit()
        reads = Reads(escrow_held=held_units(Client()), escrow_free=free_units(Client()))
        clearing = BookClearing(book, cat, clock=lambda: NOW, reads=reads)
        aware = SolverAgent(registry=book, ontology=cat, clearing=clearing, solver_id="t", reads=reads)
        assert bool(aware.find_loops(now=NOW)[1]) is accepted
        assert clearing.reads.escrow == aware.reads.escrow == house       # taken from the readings
        # a solver that asked no escrow proposes the loop either way; the clearing decides
        root, loops = SolverAgent(registry=book, ontology=cat, clearing=None, solver_id="t").find_loops(now=NOW)
        proposal = LoopProposal(loops[0], root, "", "t", NOW)
        reserved = reservations_for(proposal, escrow=house.lower(), resolver="0x" + "77" * 20,
                                    claim_seconds=86_400, now=NOW)
        assert len(reserved) == (1 if accepted else 0)                    # nothing is reserved for d2's bond
        receipt = clearing.submit(proposal)
        assert receipt.accepted is accepted, receipt.reason
    # the readings carry the address; given as plain mappings they need it said
    asked = held_units(Client())
    assert asked.escrow == house and asked("ab" * 32) == 60 and free_units(Client()).escrow == house
    held = {here.offer_id: 60, elsewhere.offer_id: 60}
    assert check_match(elsewhere, amara, cat, now=NOW, held=held) is not None      # no address known: as before
    reads = Reads(held=held, escrow=house)
    assert check_match(here, amara, cat, now=NOW, reads=reads) is not None         # case apart
    assert check_match(elsewhere, amara, cat, now=NOW, reads=reads) is None
    assert meets(amara, here, cat, taken=1, whole=1, reads=reads)
    assert not meets(amara, elsewhere, cat, taken=1, whole=1, reads=reads)
