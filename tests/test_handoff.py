"""Sealed handoffs (docs/plans/P1-spacetime-terms.md §4, Peter 2026-09-12):
the address is settlement text on the place node; after clearing it reaches
the leg counterparty through the book, sealed to the public key their own
signature reveals. No side channel; the fill record is the notification."""

import json

import pytest
from recordstore import MemoryBytesStore, RecordStore

pytest.importorskip("coincurve", reason="sealed handoffs need the sig extra")

from loopmarket import OfferRegistry, Thing, TimeWindow, give, want
from loopmarket.federation import CLEARING, MAKER, Aggregator
from loopmarket.handoff import open_, public_key_of, seal
from loopmarket.sigs import maker_address, recover_public_key, sign_offer

KEY_A, KEY_B = "11" * 32, "22" * 32
A, B = maker_address(KEY_A), maker_address(KEY_B)
V = dict(valid=TimeWindow(0))


def test_seal_and_open_round_trip():
    record = seal("Via Cavour 12, 4th floor", public_key_of(KEY_B))
    assert set(record) >= {"v", "epk", "nonce", "ct"}
    assert "Via Cavour" not in json.dumps(record)
    assert open_(record, KEY_B) == "Via Cavour 12, 4th floor"
    with pytest.raises(Exception):
        open_(record, KEY_A)                       # not the recipient
    flipped = format(int(record["ct"][-2:], 16) ^ 1, "02x")    # not a fixed byte: one ciphertext in 256 ends in it
    with pytest.raises(Exception):
        open_(dict(record, ct=record["ct"][:-2] + flipped), KEY_B)   # tampered
    assert seal("x", public_key_of(KEY_B)) != seal("x", public_key_of(KEY_B))


def test_public_key_recovers_from_an_offer_signature():
    """No key registry: any signature a maker left is their public key."""
    o = give(B, Thing(("ride",)), 4, **V)
    assert recover_public_key(o.offer_id, sign_offer(o, KEY_B)) == public_key_of(KEY_B)


def _cleared_pair(blobs):
    w = want(A, Thing(("ride", "geo(41.4..42.4,12..13)")), 5, **V)
    g = give(B, Thing(("ride", "geo(41.4..42.4,12..13)")), 4, **V)
    book_a, book_b = OfferRegistry(RecordStore(blobs)), OfferRegistry(RecordStore(blobs))
    book_a.publish(w); book_a.attach_signature(w.offer_id, sign_offer(w, KEY_A)); book_a.commit()
    book_b.publish(g); book_b.attach_signature(g.offer_id, sign_offer(g, KEY_B)); book_b.commit()
    clearing = OfferRegistry(RecordStore(blobs))
    clearing.absorb(book_a); clearing.absorb(book_b)
    clearing.mark_filled([g.offer_id, w.offer_id], "loop-1",
                         {"legs": [{"give": g.offer_id, "want": w.offer_id, "rate": 1.25}],
                          "surplus": 0.25})
    clearing.commit()
    return w, g, book_a, book_b, clearing


def test_registry_handoff_needs_the_fill_and_folds_only_for_its_owner():
    blobs = MemoryBytesStore()
    w, g, book_a, book_b, clearing = _cleared_pair(blobs)
    record = dict(seal("Via Cavour 12", recover_public_key(g.offer_id, book_b.signature(g.offer_id))),
                  **{"from": A, "to": B})
    with pytest.raises(ValueError):                # my book holds no fill
        book_a.attach_handoff("loop-1", w.offer_id, record)
    with pytest.raises(ValueError):                # not this loop
        book_a.attach_handoff("loop-2", w.offer_id, record, fold=clearing)
    book_a.attach_handoff("loop-1", w.offer_id, record, fold=clearing)
    book_a.commit()
    assert book_a.handoff("loop-1", w.offer_id) == record
    assert [(l, o) for l, o, _ in book_a.handoffs()] == [("loop-1", w.offer_id)]
    assert open_(record, KEY_B) == "Via Cavour 12"
    # a forged handoff in B's book about A's offer
    book_b.store.put(f"handoff/loop-1/{w.offer_id}", dict(record, **{"from": B}))
    book_b.commit()
    agg = Aggregator(lambda: RecordStore(blobs), aggregator_id="agg")
    agg.announce(A, book_a.store, role=MAKER)
    agg.announce(B, book_b.store, role=MAKER)
    agg.announce("clr", clearing.store, role=CLEARING)
    manifest = agg.fold()
    folded = OfferRegistry(RecordStore(blobs, root=manifest.book_root))
    assert folded.handoff("loop-1", w.offer_id) == record        # A's, admitted
    prov = RecordStore(blobs, root=manifest.provenance_root)
    assert prov.get(f"reject/{B}/handoff/loop-1/{w.offer_id}")["reason"] \
        == "handoff for an offer this book does not own"


def test_a_contact_card_proves_a_public_key_with_no_offer_and_folds_only_in_its_owners_book():
    """Contact cards (2026-10-01): a signature over a fixed message naming the
    address, so anyone may seal to a key that never signed an offer — an
    arbitrator's, a register's. The book refuses a card for another key;
    the fold admits a card only in its owner's own book."""
    from loopmarket.sigs import contact_card_public_key, sign_contact_card
    address, card = sign_contact_card(KEY_A)
    assert address == A and contact_card_public_key(A, card) == public_key_of(KEY_A)
    with pytest.raises(ValueError):
        contact_card_public_key(B, card)                        # a card names its own key
    blobs = MemoryBytesStore()
    book_a, book_b = OfferRegistry(RecordStore(blobs)), OfferRegistry(RecordStore(blobs))
    book_a.publish_contact_card(A, card)
    with pytest.raises(ValueError):
        book_b.publish_contact_card(B, card)                    # A's card offered as B's
    book_b.store.put(f"key/{A.lower()}", card)              # a copy of A's card in B's book
    for b in (book_a, book_b):
        b.commit()
    agg = Aggregator(lambda: RecordStore(blobs), aggregator_id="agg")
    agg.announce(A, book_a.store, role=MAKER)
    agg.announce(B, book_b.store, role=MAKER)
    manifest = agg.fold()
    folded = OfferRegistry(RecordStore(blobs, root=manifest.book_root))
    assert folded.contact_card(A) == card and folded.contact_card(B) is None
    prov = RecordStore(blobs, root=manifest.provenance_root)
    assert prov.get(f"reject/{B}/key/{A.lower()}")["reason"] == "a contact card for another key than the book's owner"
    # sealing to a key known only by its card
    from loopmarket import cli
    assert cli._public_key_for(folded, A) == public_key_of(KEY_A)
    with pytest.raises(ValueError, match="no public key here"):
        cli._public_key_for(folded, B)
    assert open_(seal("to the arbitrator", cli._public_key_for(folded, A)), KEY_A) == "to the arbitrator"


# ------------------------------------------------------------------ the CLI

from test_cli import Runner, _od_with_prelude


def test_watch_reports_fills_seals_and_opens_handoffs(env, tmp_path, monkeypatch):
    """Amara names her home with an address; Bruno is the courier. Clearing
    fills both; Amara's `watch` seals the address to Bruno's key (from the
    signature on his offer); Bruno's `watch` opens it. Nobody sent anything."""
    _od_with_prelude(tmp_path / "town.od", [("ride", []), ("piano-lesson", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "town.od"))
    monkeypatch.delenv("LOOP_MAKER")               # identity = the signer's address

    def as_(key):
        monkeypatch.setenv("BEE_SIGNER", key)

    run = Runner()
    as_(KEY_A)
    run.ok("place", "home", "41.90,12.50±5km", "Via Cavour", "12,", "4th", "floor")
    out = run.ok("want", "ride", "home", "5")
    assert "note     handoff home: Via Cavour 12, 4th floor — sealed" in out
    out = run.ok("give", "piano-lesson", "home", "4")
    give_id = out.strip().splitlines()[-1]
    run.ok("handoff", give_id[:12], "Ring", "twice")   # overrides the place text
    as_(KEY_B)
    run.ok("place", "depot", "41.90,12.50±5km")         # no address
    run.ok("give", "ride", "geo(depot)", "4")
    run.ok("want", "piano-lesson", "geo(depot)", "5")
    assert run("watch", "--once")[0] == 1               # nothing cleared yet
    run.ok("clearing")
    # Amara: two fills reported, two handoffs sealed to Bruno
    as_(KEY_A)
    out = run.ok("watch", "--once")
    assert out.count("filled   ") == 2 and f"{A} receives ride from {B}" in out
    assert out.count(f"sealed to {B}") == 2
    assert run("watch", "--once")[0] == 1               # nothing new
    assert run("handoffs")[0] == 1                      # none sealed *to* Amara
    # Bruno: two fills, two handoffs opened with his key
    as_(KEY_B)
    out = run.ok("watch", "--once")
    assert out.count("filled   ") == 2
    assert f"handoff  from {A} for loop" in out
    assert "home: Via Cavour 12, 4th floor" in out and "Ring twice" in out
    assert run("watch", "--once")[0] == 1
    listing = run.ok("handoffs")
    assert listing.count(f"from {A}:") == 2 and "Ring twice" in listing
    # the sealed records are in Amara's book, opaque, addressed
    records = [r for _, _, r in run.session.book.handoffs()]
    assert len(records) == 2 and all(r["from"] == A and r["to"] == B for r in records)
    assert not any("Via Cavour" in json.dumps(r) for r in records)
    # without the key nothing opens
    monkeypatch.delenv("BEE_SIGNER")
    monkeypatch.setenv("LOOP_MAKER", B)
    assert "set bee_signer to open" in run.ok("handoffs")


def test_a_handoff_text_after_the_sealing_says_that_it_is_sealed(env, tmp_path, monkeypatch):
    """`handoff ID TEXT` for an offer whose handoff was sealed changed
    nothing and said nothing: the counterparty keeps the text sealed when
    the loop cleared (the 2026-11 review's R5b-21). It says so, and exits 1
    where the offer is filled and no loop is left to seal the new text to."""
    _od_with_prelude(tmp_path / "town.od", [("ride", []), ("piano-lesson", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "town.od"))
    monkeypatch.delenv("LOOP_MAKER")               # identity = the signer's address
    run = Runner()
    monkeypatch.setenv("BEE_SIGNER", KEY_A)
    run.ok("place", "home", "41.90,12.50±5km")
    run.ok("want", "ride", "home", "5")
    give_id = run.ok("give", "piano-lesson", "home", "4").strip().splitlines()[-1]
    monkeypatch.setenv("BEE_SIGNER", KEY_B)
    run.ok("place", "depot", "41.90,12.50±5km")
    run.ok("give", "ride", "geo(depot)", "4")
    run.ok("want", "piano-lesson", "geo(depot)", "5")
    run.ok("clearing")
    monkeypatch.setenv("BEE_SIGNER", KEY_A)
    assert f"sealed to {B}" in run.ok("handoff", give_id[:12], "Ring", "twice")     # filled: sealed at once
    code, out, err = run("handoff", give_id[:12], "Ring", "three", "times")
    assert code == 1 and out == "", (code, out, err)
    assert f"handoff  {give_id[:12]} is already sealed to {B} for loop" in err and "they keep the text" in err
    assert len(list(run.session.book.handoffs())) == 1
    monkeypatch.setenv("BEE_SIGNER", KEY_B)
    listing = run.ok("handoffs")
    assert "Ring twice" in listing and "three times" not in listing


class _Chain:
    """The clearing contract as `watch` and the fold read it: what its
    finalized beats recorded, each beat's book root and fills."""

    def __init__(self):
        self.finalized = []                       # (book root, {offer id: taken})

    def filled(self, offer_id):
        from fractions import Fraction
        return sum((fills.get(offer_id, Fraction(0)) for _root, fills in self.finalized), Fraction(0))

    def beats(self):
        return [{"beat": n, "finalized": True, "book_root": root} for n, (root, _f) in enumerate(self.finalized, 1)]

    def pending_fills(self, beat):
        from fractions import Fraction
        return [(oid, taken, Fraction(0)) for oid, taken in self.finalized[beat - 1][1].items()]


def test_under_a_chain_watch_seals_a_handoff_only_after_a_finalized_beat(env, tmp_path, monkeypatch):
    """Question 25 (decided by Peter 2026-10-10: A): where a chain decides
    what is filled, a fill in the book is pending until a finalized beat
    records it, and the address goes to the counterparty only then — a loop
    a rival may yet take is no reason to hand over a door code. Before:
    `watch` sealed on the book's fill."""
    from fractions import Fraction
    from loopmarket import cli
    _od_with_prelude(tmp_path / "town.od", [("ride", []), ("piano-lesson", [])])
    monkeypatch.setenv("LOOP_CATALOGUE", str(tmp_path / "town.od"))
    monkeypatch.delenv("LOOP_MAKER")

    def as_(key):
        monkeypatch.setenv("BEE_SIGNER", key)

    run = Runner()
    as_(KEY_A)
    run.ok("place", "home", "41.90,12.50±5km", "Via Cavour", "12")
    run.ok("want", "ride", "home", "5")
    run.ok("give", "piano-lesson", "home", "4")
    as_(KEY_B)
    run.ok("place", "depot", "41.90,12.50±5km")
    run.ok("give", "ride", "geo(depot)", "4")
    run.ok("want", "piano-lesson", "geo(depot)", "5")
    run.ok("clearing")
    book = run.session.book
    (lid,) = [k[len("loop/"):] for k in book.store.keys("loop/")]
    record = book.store.get(f"loop/{lid}")
    chain = _Chain()
    monkeypatch.setattr(cli.clients, "_beat_client", lambda session: chain)
    monkeypatch.setenv("LOOP_BEAT", "chain:test@0x" + "be" * 20)
    as_(KEY_A)
    code, out, err = run("watch", "--once")
    assert "sealed to" not in out and "waits for a finalized beat" in err
    assert not list(book.handoffs())
    # and the fill itself is told as pending, once, never as filled: `mine`
    # shows the offers open, and the chain may yet record a rival's loop in
    # this one's place (the 2026-11 review's R5b-7: it said "filled" from the
    # book's fill, and marked the offer seen)
    assert out.count("pending  ") == 2 and "filled   " not in out and "no finalized beat has recorded it" in out
    assert {row.split("\t")[6] for row in run.ok("mine", "--raw").splitlines()} == {"open"}
    code, out, err = run("watch", "--once")
    assert "pending  " not in out and "filled   " not in out
    offers = {o for leg in record["legs"] for o in (leg["want"], *leg.get("gives", [leg.get("give")]))}
    chain.finalized.append((record["book_root"], {oid: Fraction(1) for oid in offers}))
    out = run.ok("watch", "--once")
    assert out.count(f"sealed to {B}") == 2               # her want and her give, both at home
    assert out.count("filled   ") == 2 and "pending  " not in out
    assert "filled   " not in run("watch", "--once")[1]   # told once
