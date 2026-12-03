"""The federated book: fold rules (U8), convergence, the follower template.

Memory-backed variants of the P1 gates (docs/plans/P1-federated-book.md):
byte-identical manifests across aggregators folding in different orders,
one loop solved and cleared over the fold, a scorched-earth follower
reading it all back from roots alone, and forged makers dying at the fold.
"""

import pytest
from recordstore import MemoryBytesStore, RecordStore

from loopmarket import (
    Aggregator, BookClearing, OfferRegistry, Ontology,
    SolverAgent, Thing, TimeWindow, give, want,
)
from loopmarket.federation import CLEARING

NOW = 1_700_000_000
W = dict(valid=TimeWindow(NOW - 1, NOW + 30 * 86_400))
ONT = Ontology().load({
    "service": [], "lesson": ["service"], "music-lesson": ["lesson"],
    "piano-lesson": ["music-lesson"], "repair": ["service"],
    "bicycle-repair": ["repair"], "food": [], "produce": ["food"],
    "local": [], "weekly": [], "vegetable-box": ["produce", "local", "weekly"],
})


def _maker_books(blobs, pins=None):
    """Three per-maker books: each maker writes only their own offers,
    pinned to a catalogue when `pins` are given."""
    W = {**globals()["W"], **(pins or {})}
    books = {}
    offers = {
        "amara": [
            give("amara", Thing(("piano-lesson",), unit="course"), 100,
                nonce=1, **W),
            want("amara", Thing(("produce", "local", "weekly"),
                               unit="course"), 104, nonce=2, **W),
        ],
        "bruno": [
            give("bruno", Thing(("vegetable-box",), unit="course"), 50,
                nonce=3, **W),
            want("bruno", Thing(("bicycle-repair",), unit="course"), 52,
                nonce=4, **W),
        ],
        "chen": [
            give("chen", Thing(("bicycle-repair",), unit="course"), 80,
                nonce=5, **W),
            want("chen", Thing(("music-lesson",), unit="course"), 83,
                nonce=6, **W),
        ],
    }
    for owner, own in offers.items():
        reg = OfferRegistry(RecordStore(blobs))
        reg.publish_many(own)
        reg.commit()
        books[owner] = reg
    return books


def _aggregator(blobs, aggregator_id, books, order, ontology=ONT, chain=False):
    """Every reader's fold re-checks a clearing book's loops under its
    catalogue (review item 9), so the aggregator is given the one the
    offers are matched under."""
    agg = Aggregator(lambda: RecordStore(blobs), aggregator_id=aggregator_id, ontology=ontology, chain=chain)
    for owner in order:
        agg.announce(owner, books[owner].store)
    return agg


def test_convergence_gate():
    # the P1 convergence gate, memory-backed: 3 makers, 2 aggregators
    # folding in different orders, 1 solver — byte-identical manifests on
    # both aggregators, one loop cleared, second pass empty
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    agg_a = _aggregator(blobs, "agg-a", books, ["amara", "bruno", "chen"])
    agg_b = _aggregator(blobs, "agg-b", books, ["chen", "amara", "bruno"])
    m_a, m_b = agg_a.fold(), agg_b.fold()
    assert m_a.book_root and m_a.book_root == m_b.book_root
    # the whole manifest reproduces, not just the book: same inputs, same
    # rules, same derived state
    assert (m_a.provenance_root, m_a.announcement_root) == \
           (m_b.provenance_root, m_b.announcement_root)

    # no index anywhere: the idx/{c,t,g} prefixes retired 2026-09-12, and
    # the manifest has no root for one
    assert not hasattr(m_a, "index_root")
    assert not any(k.startswith("idx/") for k in books["amara"].store.keys())

    # clearing is its own writer: it bases its own book on the fold by
    # re-asserting it — and canonical addressing proves the base is
    # exactly the fold (the re-commit reproduces book_root byte-for-byte)
    clearing_reg = OfferRegistry(RecordStore(blobs))
    clearing_reg.absorb(OfferRegistry(RecordStore(blobs, root=m_a.book_root)))
    assert clearing_reg.commit() == m_a.book_root
    agent = SolverAgent(
        clearing_reg, ONT,
        BookClearing(clearing_reg, ONT, clock=lambda: NOW),
        solver_id="fed-solver",
    )
    receipts = agent.step(now=NOW)
    assert len(receipts) == 1 and receipts[0].accepted

    # both aggregators fold the clearing book in, again in different
    # orders, and stay byte-identical; the loop arrived whole (U11 runs
    # inside every fold)
    for agg in (agg_a, agg_b):
        agg.announce("clearing-0", clearing_reg.store, role=CLEARING)
    m_a2, m_b2 = agg_a.fold(), agg_b.fold()
    assert m_a2.book_root == m_b2.book_root != m_a.book_root

    folded = OfferRegistry(RecordStore(blobs, root=m_a2.book_root))
    assert folded.store.contains(f"loop/{receipts[0].loop_id}")
    assert list(folded.offers(now=NOW)) == []   # everything filled

    # a second solver pass over the new fold clears nothing
    reg2 = OfferRegistry(RecordStore(blobs, root=m_a2.book_root))
    agent2 = SolverAgent(reg2, ONT, BookClearing(reg2, ONT, clock=lambda: NOW))
    assert agent2.step(now=NOW) == []


def test_follower_reconstructs_from_roots_alone():
    # the P1 follower gate, memory-backed template: nothing but the blob
    # space and a manifest — no shared Python state — reads the cleared
    # loop and every fill back
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    agg = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"])
    m1 = agg.fold()
    clearing_reg = OfferRegistry(RecordStore(blobs, root=m1.book_root))
    agent = SolverAgent(clearing_reg, ONT,
                        BookClearing(clearing_reg, ONT, clock=lambda: NOW))
    receipts = agent.step(now=NOW)
    agg.announce("clearing-0", clearing_reg.store, role=CLEARING)
    manifest = agg.fold()

    follower = OfferRegistry(RecordStore(blobs, root=manifest.book_root))
    loop_rec = follower.store.get(f"loop/{receipts[0].loop_id}")
    assert len(loop_rec["legs"]) == 3
    for leg in loop_rec["legs"]:
        for oid in (leg["give"], leg["want"]):
            assert follower.is_filled(oid)
    assert len(list(follower.offers(include_filled=True))) == 6
    follower.verify_loop_atomicity()


def test_forged_maker_dies_at_the_fold():
    # U8's primary layer: an offer naming a maker other than the book's
    # owner, with no valid detached signature, never enters the fold —
    # and the rejection is an attributed provenance record
    blobs = MemoryBytesStore()
    mallory = OfferRegistry(RecordStore(blobs))
    forged = give("amara", Thing(("piano-lesson",), unit="course"), 1,
                 nonce=666, **W)   # "amara" sells cheap, says mallory
    honest = give("mallory", Thing(("vegetable-box",), unit="course"), 50,
                 nonce=7, **W)
    mallory.publish_many([forged, honest])
    mallory.commit()

    agg = Aggregator(lambda: RecordStore(blobs))
    agg.announce("mallory", mallory.store)
    manifest = agg.fold()

    folded = OfferRegistry(RecordStore(blobs, root=manifest.book_root))
    ids = {o.offer_id for o in folded.offers(now=NOW)}
    assert honest.offer_id in ids and forged.offer_id not in ids
    prov = RecordStore(blobs, root=manifest.provenance_root)
    rejection = prov.get(f"reject/mallory/offer/{forged.offer_id}")
    assert "signature" in rejection["reason"]
    assert prov.get(f"origin/{honest.offer_id}")["owner"] == "mallory"


def test_foreign_offer_with_valid_signature_enters():
    pytest.importorskip("coincurve")
    from loopmarket import maker_address, sign_offer

    blobs = MemoryBytesStore()
    key = "01" * 32
    maker = maker_address(key)
    offer = give(maker, Thing(("vegetable-box",), unit="course"), 50,
                nonce=8, **W)
    relay = OfferRegistry(RecordStore(blobs))    # someone else's book
    relay.publish(offer)
    relay.attach_signature(offer.offer_id, sign_offer(offer, key))
    relay.commit()

    agg = Aggregator(lambda: RecordStore(blobs))
    agg.announce("relay-0", relay.store)
    manifest = agg.fold()
    folded = OfferRegistry(RecordStore(blobs, root=manifest.book_root))
    assert any(o.offer_id == offer.offer_id for o in folded.offers(now=NOW))
    assert folded.signature(offer.offer_id)     # the sidecar rode along


def test_maker_book_speaking_clearing_is_refused():
    blobs = MemoryBytesStore()
    sneaky = OfferRegistry(RecordStore(blobs))
    offer = give("sneaky", Thing(("vegetable-box",)), 50, nonce=9, **W)
    sneaky.publish(offer)
    sneaky.mark_filled((offer.offer_id,), "L-fake",
                       {"legs": [{"give": offer.offer_id,
                                  "want": offer.offer_id}]})
    sneaky.commit()

    agg = Aggregator(lambda: RecordStore(blobs))
    agg.announce("sneaky", sneaky.store)
    manifest = agg.fold()
    folded = OfferRegistry(RecordStore(blobs, root=manifest.book_root))
    assert not folded.is_filled(offer.offer_id)  # the fake fill died
    assert not folded.store.contains("loop/L-fake")
    prov = RecordStore(blobs, root=manifest.provenance_root)
    assert "clearing keys" in prov.get(
        f"reject/sneaky/fill/{offer.offer_id}")["reason"]


class _CensoringAggregator(Aggregator):
    """An aggregator that announces a maker and silently folds nothing of
    theirs — the T14 attack shape. Lives in the tests: the library has no
    honest use for it."""

    def __init__(self, *args, drop: str, **kw):
        super().__init__(*args, **kw)
        self._drop = drop

    def _sanitize(self, owner, role, root, source, provenance):
        if owner == self._drop:
            return self._new_store()   # announced, never folded, never rejected
        return super()._sanitize(owner, role, root, source, provenance)


def test_omission_is_a_proof_not_a_suspicion():
    # T14: an aggregator's announcement_root is its own claim about the
    # inputs it folded; whatever an announced maker book holds that neither
    # entered book_root nor earned a reject/ record was dropped silently.
    # The audit finds it from the manifest alone and hands back absence
    # proofs a stranger verifies with no store access.
    from recordstore import ABSENT, verify_proof

    from loopmarket import audit_manifest

    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    honest = _aggregator(blobs, "honest", books, ["amara", "bruno", "chen"])
    censor = _CensoringAggregator(lambda: RecordStore(blobs),
                                  aggregator_id="censor", drop="chen")
    for owner in ("amara", "bruno", "chen"):
        censor.announce(owner, books[owner].store)
    m_honest, m_censor = honest.fold(), censor.fold()

    # same input set, different fold: divergence with identical
    # announcement_roots is evidence by construction (the fold is pure)
    assert m_honest.announcement_root == m_censor.announcement_root
    assert m_honest.book_root != m_censor.book_root

    assert audit_manifest(m_honest, blobs) == []
    found = audit_manifest(m_censor, blobs)
    assert {o.owner for o in found} == {"chen"}
    assert sorted(o.key for o in found) == sorted(
        f"offer/{oid}" for oid in books["chen"].store.keys("offer/")
        for oid in [oid[len("offer/"):]])
    for o in found:
        assert o.announced_root == books["chen"].store.root
        assert verify_proof(o.proof, m_censor.book_root) is ABSENT

    # the censored offers are simply missing from the censor's book, so a
    # solver reading it finds no loop; one folding the announced maker
    # books itself — the censor's own announcement names them — recovers
    # the honest fold byte for byte
    censored = OfferRegistry(RecordStore(blobs, root=m_censor.book_root))
    assert len(list(censored.offers(now=NOW))) == 4
    announced = RecordStore.at(m_censor.announcement_root, blobs)
    own = Aggregator(lambda: RecordStore(blobs), aggregator_id="solver-self")
    for key in announced.keys("announce/"):
        rec = announced.get(key)
        own.announce(key[len("announce/"):],
                     RecordStore(blobs, root=rec["root"]))
    assert own.fold().book_root == m_honest.book_root


def test_dropped_tombstone_is_an_omission_too():
    # the nastier censorship: folding the offer but not its withdrawal
    # resurrects it. The audit covers withdraw/ for exactly this reason.
    from loopmarket import audit_manifest

    class _TombstoneEater(Aggregator):
        def _sanitize(self, owner, role, root, source, provenance):
            staged = super()._sanitize(owner, role, root, source, provenance)
            if owner == "bruno":
                clean = self._new_store()
                for key, rec in staged.items():
                    if not key.startswith("withdraw/"):
                        clean.put(key, rec)
                return clean
            return staged

    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    regret = books["bruno"].publish(
        give("bruno", Thing(("vegetable-box",), unit="course"), 90,
            nonce=7, **W))
    books["bruno"].withdraw(regret)
    books["bruno"].commit()
    eater = _TombstoneEater(lambda: RecordStore(blobs), aggregator_id="eater")
    for owner in ("amara", "bruno", "chen"):
        eater.announce(owner, books[owner].store)
    m = eater.fold()
    found = audit_manifest(m, blobs)
    assert [(o.owner, o.key) for o in found] == [("bruno", f"withdraw/{regret}")]
    assert not OfferRegistry(RecordStore(blobs, root=m.book_root)).is_withdrawn(regret)


def test_a_hostile_book_cannot_stop_the_fold():
    """Anyone may announce a book, so the fold is an admission boundary for
    untrusted input: what it cannot read is rejected with its reason, never
    allowed to abort the fold for every reader (2026-10-09: a record that is
    not an object raised AttributeError, and a "clearing" book with a loop
    and no fills raised PartialLoopError, so one announced book stopped
    every reader's fold)."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    garbled = RecordStore(blobs)
    garbled.put("offer/" + "ab" * 32, "not an object")
    garbled.commit()
    fake = RecordStore(blobs)
    fake.put("loop/" + "cd" * 32,
             {"legs": [{"give": "ef" * 32, "want": "01" * 32, "qty": "1"}]})
    fake.commit()
    agg = _aggregator(blobs, "agg-0", books, ["amara", "bruno", "chen"])
    agg.announce("mallory", garbled)
    agg.announce("fake-clearing", fake, role=CLEARING)
    manifest = agg.fold()
    rejected = {k for k, _ in RecordStore.at(manifest.provenance_root, blobs).items()
                if k.startswith("reject/")}
    assert f"reject/fake-clearing/loop/{'cd' * 32}" in rejected
    assert any(k.startswith("reject/mallory/offer/") for k in rejected)
    folded = OfferRegistry(RecordStore.at(manifest.book_root, blobs))
    makers = {o.maker for o in folded.offers(now=NOW)}
    assert makers == {"amara", "bruno", "chen"}       # the honest books stand
    honest = _aggregator(blobs, "agg-1", books, ["amara", "bruno", "chen"]).fold()
    assert manifest.book_root == honest.book_root


def test_a_record_of_a_wrong_type_or_spelling_is_one_rejection_and_stops_no_reader():
    """The 2026-11 review's R1-1, BR-3, R1-9 and R1-11, at the fold. Mallory's
    own book holds one good offer and, beside it, records that read before:
    a window that starts at a string, a number where a category belongs, a
    list for the witness type, a number for a version pin, a quantity `rat`
    cannot write, a spelled number in a v3 record, a concept with a newline
    in it, and the good offer's own id over bytes that do not hash to it.
    Each was admitted with no rejection, or rejected the whole book, and the
    admitted ones raised in every reader's listing and matching. Now each is
    one rejected record, Mallory's good offer and the honest books fold, and
    the fold can be listed and matched."""
    import copy

    from loopmarket.matching import candidate_matches
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    good = give("mallory", Thing(("bicycle-repair",), unit="course"), 70, nonce=50, **W)
    base = good.to_record()
    v3 = give("mallory", Thing(("bicycle-repair",), unit="course"), 70, nonce=51, v=3, **W).to_record()

    def changed(record, path, value):
        record = copy.deepcopy(record)
        at = record
        for key in path[:-1]:
            at = at[key]
        at[path[-1]] = value
        return record

    hostile = [changed(base, ("valid",), ["a", None]), changed(base, ("valid",), ["0", None]),
               changed(base, ("gives", "concepts"), [1]), changed(base, ("oracle",), []),
               changed(base, ("registry_version",), 6), changed(base, ("nonce",), "x"),
               changed(base, ("gives", "qty"), "1e4300"), changed(v3, ("gives", "qty"), "3"),
               changed(base, ("gives", "concepts"), ["bicycle-repair\nc0ffee\tgive\tamara"]),
               changed(base, ("gives", "qty"), "2/2")]
    mallory = OfferRegistry(RecordStore(blobs))
    mallory.publish(good)
    keys = [f"offer/{i:064x}" for i in range(1, len(hostile))] + [f"offer/{good.offer_id}"]
    for key, record in zip(keys[:-1], hostile[:-1]):
        mallory.store.put(key, record)
    mallory.commit()
    books["mallory"] = mallory
    m = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen", "mallory"]).fold()
    assert _rejections(m, blobs) == {f"mallory/{key}": "unreadable offer record" for key in keys[:-1]}
    folded = _open(m, blobs)
    offers = list(folded.offers(now=NOW))
    assert len(offers) == 7 and good.offer_id in {o.offer_id for o in offers}
    assert len(list(candidate_matches(offers, ONT, now=NOW))) >= 3
    # the good offer's id over other bytes: one rejection, and the canonical record is not what was announced
    forged = OfferRegistry(RecordStore(blobs))
    forged.store.put(keys[-1], hostile[-1])
    forged.commit()
    books["mallory"] = forged
    m = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen", "mallory"]).fold()
    assert _rejections(m, blobs) == {f"mallory/{keys[-1]}": "unreadable offer record"}
    assert len(list(_open(m, blobs).offers(now=NOW))) == 6


@pytest.mark.parametrize("role", ["maker", CLEARING])
def test_a_book_that_holds_one_node_at_many_places_is_rejected_whole(one_node_book, role):
    """Question 55 (decided by Peter 2026-11-27). A recordstore node does
    not say where it sits, so five small blobs can read as 65,536 records
    and nine as four billion, and every reader's fold read them all. A book
    whose trie reaches one node on two paths is rejected whole, with its
    reason, before a record of it is read; the honest books fold as if it
    had not been announced, the audit counts it as accounted for, and no
    honest book repeats a node: not a maker's, and not a clearing book
    carrying the fold it cleared on."""
    from loopmarket.federation import NODE_TWICE, audit_manifest, node_met_twice
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    honest = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"]).fold()
    agg = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"])
    agg.announce("mallory", RecordStore.at(one_node_book(blobs), blobs), role=role)
    manifest = agg.fold()
    rejected = dict(RecordStore.at(manifest.provenance_root, blobs).items("reject/"))
    assert rejected == {"reject/mallory/*": {"owner": "mallory", "reason": NODE_TWICE}}
    assert manifest.book_root == honest.book_root
    assert audit_manifest(manifest, blobs) == []
    assert all(node_met_twice(book.store) is None for book in books.values())
    assert node_met_twice(_cleared(blobs, honest.book_root, "fed-solver").store) is None


def _cleared(blobs, base_root, solver_id):
    """A clearing book: one solver clears the fold at `base_root`."""
    reg = OfferRegistry(RecordStore(blobs, root=base_root))
    agent = SolverAgent(reg, ONT, BookClearing(reg, ONT, clock=lambda: NOW),
                        solver_id=solver_id)
    receipts = agent.step(now=NOW)
    assert len(receipts) == 1 and receipts[0].accepted
    return reg


@pytest.mark.parametrize("hostile", ["0-clearing", "zz-clearing"])
def test_owner_names_cannot_decide_admission(hostile):
    """A clearing book is tested against the makers alone, so a broken book
    is rejected and an honest one admitted whichever owner sorts first."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    m1 = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"]).fold()
    honest = _cleared(blobs, m1.book_root, "fed-solver")
    fake = RecordStore(blobs)
    fake.put("loop/" + "cd" * 32,
             {"legs": [{"give": "ef" * 32, "want": "01" * 32, "qty": "1"}]})
    fake.commit()
    agg = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"])
    agg.announce("clearing-0", honest.store, role=CLEARING)
    agg.announce(hostile, fake, role=CLEARING)
    manifest = agg.fold()
    rejected = {k for k, _ in RecordStore.at(manifest.provenance_root, blobs).items()
                if k.startswith("reject/")}
    assert rejected == {f"reject/{hostile}/loop/{'cd' * 32}"}
    folded = OfferRegistry(RecordStore.at(manifest.book_root, blobs))
    assert list(folded.offers(now=NOW)) == []   # the honest loop filled all


def _dana(blobs):
    """A fourth maker who trades with bruno alone: her repair for his box."""
    dana = OfferRegistry(RecordStore(blobs))
    dana.publish_many([give("dana", Thing(("bicycle-repair",), unit="course"), 40, nonce=7, **W),
                       want("dana", Thing(("vegetable-box",), unit="course"), 60, nonce=8, **W)])
    dana.commit()
    return dana


@pytest.mark.parametrize("rival", ["0-rival", "zz-rival"])
def test_two_valid_books_claiming_one_offer_fail_loudly(rival):
    """Two clearing books each hold a valid loop over bruno's offers: the
    triangle, and a loop of two between bruno and dana. Each passes the
    re-check and is whole on its own, and the merged book fails U11: the
    open problem of P1-federated-book.md §3, which review item 9 leaves open
    for a fold without a chain. Admitting whichever owner sorts first would
    settle races by name, and an owner id can be chosen to win them."""
    from loopmarket import PartialLoopError
    blobs = MemoryBytesStore()
    books = {**_maker_books(blobs), "dana": _dana(blobs)}
    triangle = _cleared(blobs, _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"]).fold().book_root,
                        "fed-solver")
    pair = _cleared(blobs, _aggregator(blobs, "agg", books, ["bruno", "dana"]).fold().book_root, "other-solver")
    agg = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen", "dana"])
    agg.announce("clearing-0", triangle.store, role=CLEARING)
    agg.announce(rival, pair.store, role=CLEARING)
    with pytest.raises(PartialLoopError):
        agg.fold()


@pytest.mark.parametrize("rival", ["0-rival", "zz-rival"])
def test_under_a_chain_two_valid_books_claiming_one_offer_are_rivals(rival):
    """Question 25 (decided by Peter 2026-10-10: A): where a chain decides
    what is filled, the same two books are rivals, not a failure. Both
    loops stay in the fold with their records, one `rival/` record per
    rival names the other and both owners and the offers they share, and
    U11 holds for everything but the rivals' claims on those offers; the
    chain's finalized fills say which loop took them. Whichever owner sorts
    first, the same rivals are recorded."""
    from loopmarket import PartialLoopError
    from loopmarket.federation import rival_claims
    blobs = MemoryBytesStore()
    books = {**_maker_books(blobs), "dana": _dana(blobs)}
    triangle = _cleared(blobs, _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"]).fold().book_root,
                        "fed-solver")
    pair = _cleared(blobs, _aggregator(blobs, "agg", books, ["bruno", "dana"]).fold().book_root, "other-solver")
    (t,) = [k[len("loop/"):] for k in triangle.store.keys("loop/")]
    (p,) = [k[len("loop/"):] for k in pair.store.keys("loop/")]
    shared = sorted(o.offer_id for o in books["bruno"].offers(now=NOW))
    agg = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen", "dana"], chain=True)
    agg.announce("clearing-0", triangle.store, role=CLEARING)
    agg.announce(rival, pair.store, role=CLEARING)
    m = agg.fold()
    prov = RecordStore.at(m.provenance_root, blobs)
    assert not list(prov.items("reject/"))
    recorded = dict(prov.items("rival/"))
    assert recorded == {
        f"rival/{t}/{p}": {"loop": t, "owner": "clearing-0", "rival": p, "rival_owner": rival, "offers": shared},
        f"rival/{p}/{t}": {"loop": p, "owner": rival, "rival": t, "rival_owner": "clearing-0", "offers": shared}}
    folded = OfferRegistry(RecordStore.at(m.book_root, blobs))
    assert folded.store.contains(f"loop/{t}") and folded.store.contains(f"loop/{p}")
    folded.verify_loop_atomicity(rivals=rival_claims(prov))
    with pytest.raises(PartialLoopError):
        folded.verify_loop_atomicity()
    # the same fold with the books announced under swapped names records the same rivals
    other = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen", "dana"], chain=True)
    other.announce(rival, triangle.store, role=CLEARING)
    other.announce("clearing-0", pair.store, role=CLEARING)
    swapped = dict(RecordStore.at(other.fold().provenance_root, blobs).items("rival/"))
    assert {k: (v["loop"], v["rival"]) for k, v in swapped.items()} == \
        {k: (v["loop"], v["rival"]) for k, v in recorded.items()}


def test_under_a_chain_a_rival_never_hides_a_broken_book():
    """A rival is a valid loop: a clearing book whose loop fails the
    re-check is rejected under a chain as without one, and records no
    rivalry."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    honest = _cleared(blobs, _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"]).fold().book_root,
                      "fed-solver")
    fake = RecordStore(blobs)
    fake.put("loop/" + "cd" * 32, {"legs": [{"give": "ef" * 32, "want": "01" * 32, "qty": "1"}]})
    fake.commit()
    agg = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"], chain=True)
    agg.announce("clearing-0", honest.store, role=CLEARING)
    agg.announce("mallory", fake, role=CLEARING)
    prov = RecordStore.at(agg.fold().provenance_root, blobs)
    assert {k for k, _ in prov.items("reject/")} == {f"reject/mallory/loop/{'cd' * 32}"}
    assert not list(prov.items("rival/"))


@pytest.mark.parametrize("chain", [False, True])
def test_a_clearing_books_date_is_its_own_word_without_a_chain(chain):
    """Question 54 (decided by Peter 2026-11-27: left as it is, THREATS
    T21). Three makers withdraw a triangle nobody cleared; a clearing book
    that clears it on the books' old roots, dated to when the offers stood,
    is admitted by every fold, since a loop is judged at its own date.
    Without a chain the six withdrawn offers then read as filled. Where a
    chain decides what is filled the same book fills nothing: only a chain
    orders a clearing against a withdrawal."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    stood = {owner: RecordStore.at(book.store.root, blobs) for owner, book in books.items()}
    for book in books.values():
        for offer in list(book.offers(include_filled=True)):
            book.withdraw(offer.offer_id)
        book.commit()
    then = Aggregator(lambda: RecordStore(blobs), ontology=ONT)
    for owner, store in stood.items():
        then.announce(owner, store)
    backdated = _cleared(blobs, then.fold().book_root, "mallory")
    agg = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"], chain=chain)
    agg.announce("mallory", backdated.store, role=CLEARING)
    m = agg.fold()
    assert not m.provenance_root or not list(RecordStore.at(m.provenance_root, blobs).items("reject/"))
    folded = OfferRegistry(RecordStore.at(m.book_root, blobs), chain_fills=(lambda offer_id: 0) if chain else None)
    offers = list(folded.offers(include_filled=True))
    assert len(offers) == 6 and all(folded.is_withdrawn(o.offer_id) for o in offers)
    assert len(list(folded.store.keys("loop/"))) == 1
    assert sum(folded.is_filled(o.offer_id) for o in offers) == (0 if chain else 6)


def test_a_loop_over_offers_pinned_to_another_catalogue_is_refused_and_rejected():
    """Question 57 (decided by Peter 2026-11-27: refuse everywhere). The
    triangle's makers write under catalogue root X and a clearing on X
    clears it. A reader still on X admits that loop. A reader on Y, the
    same catalogue with one category more, rejects it with the reason and
    reads the six offers as open: an offer is judged only under the root it
    pins, in the fold's re-check as in matching, and the record's own word
    for its root counts no more than its word for its date. A clearing on Y
    refuses the same loop proposed by hand (U3), and the baseline proposes
    nothing over those offers there."""
    from loopmarket.clearing import LoopProposal

    def catalogue(more):
        cat = Ontology.persistent(RecordStore(MemoryBytesStore()))
        cat.load({"service": [], "lesson": ["service"], "music-lesson": ["lesson"],
                  "piano-lesson": ["music-lesson"], "repair": ["service"],
                  "bicycle-repair": ["repair"], "food": [], "produce": ["food"],
                  "local": [], "weekly": [], "vegetable-box": ["produce", "local", "weekly"], **more})
        assert cat.commit()
        return cat

    old, new = catalogue({}), catalogue({"tutoring": ["lesson"]})
    assert old.root != new.root
    blobs = MemoryBytesStore()
    books = _maker_books(blobs, pins=old.pins)
    makers = ["amara", "bruno", "chen"]
    base = _aggregator(blobs, "agg", books, makers, ontology=old).fold().book_root
    cleared = OfferRegistry(RecordStore(blobs, root=base))
    receipts = SolverAgent(cleared, old, BookClearing(cleared, old, clock=lambda: NOW), solver_id="fed-solver").step(now=NOW)
    assert len(receipts) == 1 and receipts[0].accepted
    lid = receipts[0].loop_id
    for cat, admitted in ((old, True), (new, False)):
        agg = _aggregator(blobs, "agg", books, makers, ontology=cat)
        agg.announce("clearing-0", cleared.store, role=CLEARING)
        m = agg.fold()
        folded = _open(m, blobs)
        assert folded.store.contains(f"loop/{lid}") is admitted
        assert sum(folded.is_filled(o.offer_id) for o in folded.offers(include_filled=True)) == (6 if admitted else 0)
        rejected = _rejections(m, blobs)
        if admitted:
            assert not rejected
        else:
            reason = rejected[f"clearing-0/loop/{lid}"]
            assert "pins catalogue root" in reason and old.root[:12] in reason and new.root[:12] in reason
    fresh = OfferRegistry(RecordStore(blobs, root=base))
    _root, (loop,) = SolverAgent(fresh, old, BookClearing(fresh, old, clock=lambda: NOW)).find_loops(now=NOW)
    on_new = BookClearing(fresh, new, clock=lambda: NOW)
    receipt = on_new.submit(LoopProposal(loop, fresh.store.root, new.root, "t", NOW))
    assert not receipt.accepted and "pins catalogue root" in receipt.reason and "re-post" in receipt.reason
    assert SolverAgent(fresh, new, on_new).step(now=NOW) == []
    assert not list(fresh.store.keys("fill/"))


@pytest.mark.parametrize("copier", ["0-mallory", "zz-mallory"])
def test_a_copy_of_a_cleared_loop_cannot_restate_what_its_legs_give(copier):
    """The 2026-11 review's R2-13. A loop's id hashes its legs alone, so
    `loop/<id>` is anyone's to write: a second clearing book copying a
    cleared loop's legs and fills passed the re-check whatever else its
    record said, and where its owner sorted first, every fold kept its
    record: a surplus of 999, rates and potentials from nowhere, which the
    prompt prints. The re-check now holds the record's surplus, nodes,
    legs and potentials to what its legs give, and the copy is rejected
    wherever its owner sorts. (A copy that changes only the solver's name
    or the time is still a valid record of the same loop: question 69.)"""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    makers = ["amara", "bruno", "chen"]
    honest = _cleared(blobs, _aggregator(blobs, "agg", books, makers).fold().book_root, "honest-solver")
    (key,) = honest.store.keys("loop/")
    record = honest.store.get(key)
    forged = {**record, "solver": "mallory", "surplus": "999",
              "potentials": {maker: "7" for maker in record["potentials"]},
              "legs": [{**leg, "rate": "123456789"} for leg in record["legs"]]}
    for change, field in (({"surplus": "999"}, "surplus"), ({"nodes": list(reversed(record["nodes"]))}, "nodes"),
                          ({"potentials": forged["potentials"]}, "potentials"), ({"legs": forged["legs"]}, "legs"),
                          ({"v": 2}, "v"), (forged, "surplus")):
        copy = OfferRegistry(RecordStore(blobs))
        for fill, value in honest.store.items("fill/"):
            copy.store.put(fill, value)
        copy.store.put(key, {**record, **change})
        copy.store.commit()
        agg = _aggregator(blobs, "agg", books, makers)
        agg.announce("clearing-0", honest.store, role=CLEARING)
        agg.announce(copier, copy.store, role=CLEARING)
        m = agg.fold()
        assert _rejections(m, blobs) == {f"{copier}/{key}": f"its {field} is not what its legs give"}
        assert _open(m, blobs).store.get(key) == record


# --------------------------------------------------------------------------- #
# Review item 9 (decided by Peter 2026-10-10): every reader's fold re-checks
# each loop of a clearing book against the maker books, as clearing checks it
# --------------------------------------------------------------------------- #

def _open(manifest, blobs):
    return OfferRegistry(RecordStore.at(manifest.book_root, blobs))


def _rejections(manifest, blobs):
    return {k[len("reject/"):]: v["reason"]
            for k, v in RecordStore.at(manifest.provenance_root, blobs).items("reject/")}


def _hand_written(blobs, legs, loop_id="ab" * 32):
    """A clearing book as anyone may announce one: a loop record and the
    fills it claims, written by hand, no clearing asked."""
    book = OfferRegistry(RecordStore(blobs))
    record = {"v": 1, "loop_id": loop_id, "solver": "mallory", "found_at": NOW, "book_root": "",
              "ontology_root": "", "surplus": "1/10", "nodes": sorted({w.maker for _, w in legs}),
              "legs": [{"give": g.offer_id, "gives": [g.offer_id], "taken": ["1"], "want": w.offer_id}
                       for g, w in legs],
              "potentials": {}}
    fills = {}
    for g, w in legs:
        fills[w.offer_id] = {"loop": loop_id, "gives": [{"offer": g.offer_id, "qty": "1"}]}
        fills[g.offer_id] = {"loop": loop_id, "qty": "1"}
    book.mark_filled(fills, loop_id, record)
    book.store.commit()
    return book


def test_an_invented_loop_is_rejected_with_its_reason_and_hides_nothing():
    """The case measured before deciding: on the three maker books, a
    clearing book anyone announced with one invented loop, amara's piano
    lesson filling bruno's bicycle-repair want (which `check_match`
    refuses), took every reader's open offers from six to four. The fold
    re-derives the leg as clearing would, rejects the loop with its reason,
    and the six stay open."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    makers = ["amara", "bruno", "chen"]
    offers = {(o.maker, o.kind): o for o in _open(_aggregator(blobs, "agg", books, makers).fold(), blobs).offers(now=NOW)}
    fake = _hand_written(blobs, [(offers[("amara", "give")], offers[("bruno", "want")])])
    agg = _aggregator(blobs, "agg", books, makers)
    agg.announce("mallory", fake.store, role=CLEARING)
    manifest = agg.fold()
    assert len(list(_open(manifest, blobs).offers(now=NOW))) == 6
    reasons = _rejections(manifest, blobs)
    assert list(reasons) == [f"mallory/loop/{'ab' * 32}"]
    assert reasons[f"mallory/loop/{'ab' * 32}"].startswith("leg fails re-verification")


def test_a_valid_loop_is_admitted_and_its_fills_must_be_the_loops():
    """The honest clearing passes the re-check and fills its six offers. A
    clearing book that writes more than its loop takes, here a fill on an
    offer the loop never touched, holds a loop whose fills are not the ones
    clearing it writes: rejected with its reason, so it hides nothing."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    extra = give("dana", Thing(("vegetable-box",), unit="course"), 40, nonce=7, **W)
    books["dana"] = OfferRegistry(RecordStore(blobs))
    books["dana"].publish(extra)
    books["dana"].commit()
    order = ["amara", "bruno", "chen", "dana"]
    honest = _cleared(blobs, _aggregator(blobs, "agg", books, order).fold().book_root, "fed-solver")
    agg = _aggregator(blobs, "agg", books, order)
    agg.announce("clearing-0", honest.store, role=CLEARING)
    manifest = agg.fold()
    assert _rejections(manifest, blobs) == {}
    assert [o.offer_id for o in _open(manifest, blobs).offers(now=NOW)] == [extra.offer_id]
    lid = next(iter(honest.store.keys("loop/")))[len("loop/"):]
    honest.store.put(f"fill/{extra.offer_id}", {"loop": lid, "qty": "1"})
    honest.commit()
    manifest = agg.fold()
    reasons = _rejections(manifest, blobs)
    assert list(reasons) == [f"clearing-0/loop/{lid}"] and "fill" in reasons[f"clearing-0/loop/{lid}"]
    assert len(list(_open(manifest, blobs).offers(now=NOW))) == 7


def test_a_loop_of_the_2026_08_shape_is_admitted_and_an_orphan_record_is_not():
    """A clearing book written before the v4 fills (2026-08: a leg names
    one give, a fill only its loop) is re-checked like any other, its fills
    the ones that shape wrote. A record naming a loop the book does not
    hold is rejected on its own, and the book's loop still stands."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    makers = ["amara", "bruno", "chen"]
    honest = _cleared(blobs, _aggregator(blobs, "agg", books, makers).fold().book_root, "fed-solver")
    _key, rec = next(iter(honest.store.items("loop/")))
    legs = [{"give": leg["give"], "want": leg["want"], "rate": leg["rate"]} for leg in rec["legs"]]
    old = OfferRegistry(RecordStore(blobs))
    old.mark_filled([oid for leg in legs for oid in (leg["give"], leg["want"])], rec["loop_id"],
                    {**{k: v for k, v in rec.items() if k not in ("legs", "potentials")}, "legs": legs})
    old.store.put(f"item/{'ee' * 32}/amara/{'99' * 32}", {"offer": legs[0]["give"], "until": NOW + 1})
    old.store.commit()                          # as written, unchecked: anyone may announce a book
    agg = _aggregator(blobs, "agg", books, makers)
    agg.announce("clearing-0", old.store, role=CLEARING)
    manifest = agg.fold()
    assert _rejections(manifest, blobs) == {
        f"clearing-0/item/{'ee' * 32}/amara/{'99' * 32}": "names a loop this book does not hold"}
    assert list(_open(manifest, blobs).offers(now=NOW)) == []


def test_a_fold_without_a_catalogue_admits_no_loop():
    """A loop is re-checked under a catalogue, so a fold given none admits
    no clearing book's loop (U7, fail closed): the offers stay open, and
    each rejection says why."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    makers = ["amara", "bruno", "chen"]
    honest = _cleared(blobs, _aggregator(blobs, "agg", books, makers).fold().book_root, "fed-solver")
    agg = _aggregator(blobs, "agg", books, makers, ontology=None)
    agg.announce("clearing-0", honest.store, role=CLEARING)
    manifest = agg.fold()
    assert len(list(_open(manifest, blobs).offers(now=NOW))) == 6
    reasons = _rejections(manifest, blobs)
    assert len(reasons) == 1 and all("catalogue" in r for r in reasons.values())


def test_a_bad_number_rejects_its_record_not_the_book():
    """A record whose numbers cannot be read is rejected on its own; the
    rest of its maker's book is folded (a zero denominator escaped the
    admission rules as ZeroDivisionError until 2026-10-09, and an exponent
    like 1e10000000 took 12 s to read)."""
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    amara = books["amara"].store
    honest = sorted(k for k in amara.keys() if k.startswith("offer/"))
    record = next(amara.get(k) for k in honest if amara.get(k)["gives"]["type"] == "thing")   # her give
    bad = {}
    for n, (side, field, text) in enumerate((("wants", "amount", "1/0"),
                                             ("gives", "qty", "1e10000000"))):
        broken = {**record, side: {**record[side], field: text}}
        key = "offer/" + f"{n:02d}" * 32
        amara.put(key, broken)
        bad[key] = text
    amara.commit()
    manifest = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"]).fold()
    provenance = dict(RecordStore.at(manifest.provenance_root, blobs).items())
    for key in bad:
        assert provenance[f"reject/amara/{key}"]["reason"] == "unreadable offer record"
    assert "reject/amara/*" not in provenance
    folded = OfferRegistry(RecordStore.at(manifest.book_root, blobs))
    assert {f"offer/{o.offer_id}" for o in folded.offers(now=NOW) if o.maker == "amara"} == set(honest)


def test_garbage_under_any_keyspace_is_rejected_record_by_record():
    """A maker book with garbage under every keyspace: the fold finishes,
    rejects the garbage record by record, never the whole book, and keeps
    the maker's honest offers. (Found 2026-10-09 by this mutator: a
    statement that was not an object rejected the whole book.)"""
    import random
    prefixes = ["sig/", "withdraw/", "handoff/", "cred/", "notice/", "cure/",
                "key/", "case/", "loop/", "fill/", "option/", "exercise/",
                "item/", "zzz/"]
    values = [None, 0, -1, 1.5, "", "x", "0x" + "ab" * 20, [], {}, [1, "a"],
              {"from": "amara"}, {"statement": {}}, {"statement": None},
              {"statement": {"subject": "amara"}}, {"presentation": 5},
              {"loop": 7}, {"qty": "1/0"}, {"legs": [{}]}, True,
              {"sealed": "zz", "from": "amara"}, "1e10000000"]
    for trial in range(200):
        rng = random.Random(trial)
        blobs = MemoryBytesStore()
        books = _maker_books(blobs)
        amara = books["amara"].store
        honest = sorted(k for k in amara.keys() if k.startswith("offer/"))
        for _ in range(rng.randint(1, 4)):
            parts = [rng.choice(["", "ab" * 32, "amara", rng.choice(honest)[6:],
                                 "x/y", "0x" + "cd" * 20])
                     for _ in range(rng.choice((1, 2, 3)))]
            amara.put(rng.choice(prefixes) + "/".join(parts), rng.choice(values))
        amara.commit()
        manifest = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen"]).fold()
        provenance = dict(RecordStore.at(manifest.provenance_root, blobs).items())
        assert "reject/amara/*" not in provenance, (trial, provenance.get("reject/amara/*"))
        folded = OfferRegistry(RecordStore.at(manifest.book_root, blobs))
        kept = {f"offer/{o.offer_id}" for o in folded.offers(now=NOW, include_filled=True)
                if o.maker == "amara"}
        assert kept == set(honest), trial
        _use(folded)


def _use(folded):
    """Read a fold as its readers do: list it, weigh what is left and held
    of every offer, walk its loops, statements, cases and handoffs, match
    it and hunt it for loops. What a fold admits must be safe to use: until
    2026-11-27 the mutators stopped at the listing, and a record that was
    admitted unparsed raised in the first pass that read it (the 2026-11
    review's R3-4 and §5)."""
    from loopmarket.matching import candidate_matches
    offers = list(folded.offers(now=NOW, include_filled=True))
    folded.availability([o for o in offers if not o.composed], NOW)
    for o in offers:
        oid = o.offer_id
        folded.is_filled(oid), folded.is_withdrawn(oid), folded.signature(oid), folded.contact_card(o.maker)
        folded.loop_of(oid)
        for lid in folded.loops_of(oid):
            folded.loop_legs(lid), folded.handoff(lid, oid), folded.notice(lid, oid, o.maker), folded.cure(lid, oid, o.maker)
        if o.kind == "give":
            folded.taken(oid), folded.available(oid, NOW), folded.held(oid, NOW), folded.held_by(oid, "amara", NOW)
            folded.exercisable(oid, NOW)
            for lid, _hold in folded.holds(oid):
                folded.hold_left(oid, lid)
    list(folded.statements()), list(folded.cases()), list(folded.handoffs())
    open_now = list(folded.offers(now=NOW))
    list(candidate_matches(open_now, ONT, now=NOW))
    SolverAgent(folded, ONT, None, min_surplus=0.0).find_loops(now=NOW)
    folded.verify_loop_atomicity()


def test_garbage_in_a_clearing_book_stops_no_reader_either():
    """The same mutator on a clearing book, which the fold reads under
    other rules: beside an honest cleared loop, garbage under the keyspaces
    a clearing writes and under the others. The fold finishes, says what it
    rejected, and what it admits can be read, matched and hunted."""
    import random
    prefixes = ["loop/", "fill/", "option/", "exercise/", "item/", "offer/", "sig/", "withdraw/", "handoff/",
                "cred/", "notice/", "cure/", "key/", "case/", "zzz/"]
    values = [None, 0, -1, 1.5, "", "x", [], {}, [1, "a"], True, {"loop": 7}, {"loop": "ab" * 32},
              {"qty": "1/0"}, {"qty": "1"}, {"qty": "-1000"}, {"legs": [{}]}, {"legs": "x"},
              {"legs": [{"give": "ab" * 32, "want": "cd" * 32, "taken": ["x"]}]},
              {"option": "ab" * 32, "holder": 5, "until": "never", "qty": "1"},
              {"offer": "ab" * 32, "until": "never"}, {"offer": 5, "until": 2 ** 62},
              {"gives": [{"offer": "ab" * 32, "qty": "1e10000000"}], "loop": "ab" * 32}, "1e10000000"]
    for trial in range(200):
        rng = random.Random(trial)
        blobs = MemoryBytesStore()
        books = _maker_books(blobs)
        makers = ["amara", "bruno", "chen"]
        cleared = _cleared(blobs, _aggregator(blobs, "agg", books, makers).fold().book_root, "fed-solver")
        (loop_key,) = cleared.store.keys("loop/")
        offers = sorted(k[6:] for k in cleared.store.keys("offer/"))
        for _ in range(rng.randint(1, 4)):
            parts = [rng.choice(["", "ab" * 32, "amara", rng.choice(offers), loop_key[5:], "x/y", "0x" + "cd" * 20])
                     for _ in range(rng.choice((1, 2, 3)))]
            cleared.store.put(rng.choice(prefixes) + "/".join(parts), rng.choice(values))
        cleared.store.commit()
        agg = _aggregator(blobs, "agg", books, makers)
        agg.announce("house", cleared.store, role=CLEARING)
        manifest = agg.fold()
        folded = OfferRegistry(RecordStore.at(manifest.book_root, blobs))
        assert len(list(folded.offers(now=NOW, include_filled=True))) == 6, trial
        _use(folded)


def test_an_offer_whose_description_is_over_the_bound_is_in_no_readers_fold():
    """Question 63 at the fold (the 2026-11 review's R1-3). Mallory's book
    holds a good offer and a well-formed one, under its own id, whose one
    concept is `about(count(1) … count(400))`: it folded, and every
    reader's every matching pass then took a quarter of a minute longer.
    It is one rejected record, and the rest folds."""
    import hashlib

    from loopmarket.schema import _canonical_bytes
    blobs = MemoryBytesStore()
    books = _maker_books(blobs)
    good = give("mallory", Thing(("bicycle-repair",), unit="course"), 70, nonce=50, **W)
    record = good.to_record()
    record["gives"]["concepts"] = ["about(" + " ".join(f"count({i})" for i in range(1, 401)) + ")"]
    assert len(record["gives"]["concepts"][0]) > 512
    oid = hashlib.sha256(_canonical_bytes(record)).hexdigest()
    mallory = OfferRegistry(RecordStore(blobs))
    mallory.publish(good)
    mallory.store.put(f"offer/{oid}", record)
    mallory.commit()
    books["mallory"] = mallory
    m = _aggregator(blobs, "agg", books, ["amara", "bruno", "chen", "mallory"]).fold()
    assert _rejections(m, blobs) == {f"mallory/offer/{oid}": "unreadable offer record"}
    assert len(list(_open(m, blobs).offers(now=NOW))) == 7
