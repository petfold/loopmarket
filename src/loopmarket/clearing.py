"""Clearing: where a proposed loop becomes a bundle of commitments.

Trust model (the one non-negotiable): clearing *never trusts the solver*.
A `LoopProposal` names the book root and ontology root it was solved
against; the clearing layer re-derives every leg with `check_match`, the
chaining, the product, and the not-already-filled status — cheap, linear in
the loop — before atomically marking every offer filled. Discovery is
expensive and competitive; verification is cheap and neutral.

`BookClearing` is the in-process clearing over the book (called
`MockClearing` until 2026-10, a name it keeps for one release): its
"atomic stroke" is one
recordstore commit (all fills + the loop record land under a single new
root, or none do). The on-chain path it stands in for (roadmap P2) keeps
the same interface: a contract receives the loop plus *inclusion proofs*
that each offer is present under the pinned book root — recordstore's
canonical-trie `prove`/`verify_proof` (>= 0.16.0) is the primary route;
POT ForkPathProof is the conditional fallback only if the on-chain
verifier demands BMT-native proofs (docs/plans/proof-fabric.md). Batch
auctions across competing sealed proposals are P2 as well
(docs/plans/P2-batch-auction.md); the mock is first-valid-wins.
"""

from __future__ import annotations

import time as _time
from dataclasses import dataclass
from typing import Protocol

from .graph import Circulation, Loop
from fractions import Fraction

from .schema import fixed, q, rat
from .matching import (Leg, catalogue_fault, check_aggregate, check_composition, check_match, check_parts,
                       independence_faults, version_fault)
from .ontology import Ontology
from .reads import Reads, authorities, reads_of
from .registry import EXERCISE, FILL, ITEM, OFFER, OPTION, LegRecord, OfferRegistry, taken_on_chain
from .register import named_registers
from .gate import CounterpartyGate
from . import items
from .schema import GIVE, Offer


@dataclass(frozen=True, slots=True)
class LoopProposal:
    loop: Loop | Circulation
    book_root: str        # the registry version the loop was solved against
    ontology_root: str    # the catalogue version subsumption was checked under
    solver: str           # who found it (fee/reputation address)
    found_at: int
    # R3a (2026-09-29): the registers the proposal read statements' status
    # under, as sorted (register id, root) pairs — U4's pin for everything
    # the counterparty gate reads outside the book (counterparty-gate.md §3.3)
    register_roots: tuple = ()

    @property
    def circulation(self) -> Circulation:
        return self.loop if isinstance(self.loop, Circulation) \
            else Circulation.from_loop(self.loop)

    def to_record(self, *, by_rounds: bool = False) -> dict:
        """The `loop/` record: every leg names its want, its gives and the
        quantity `taken` from each, in sorted leg order; a simple leg
        carries its exact rate; the record carries the node potentials —
        the clearing prices as the dual of §11, public while offers are
        plaintext (P4 §5 item 4, ruled 2026-09-14) and outside `loop_id`,
        which hashes the legs alone. All numbers are `n/d` strings (U9).
        `give` is the first give, kept for readers of the 2026-08 shape.

        Version 3 states the least potentials and the surplus they give,
        exactly (question 70), and carries `register_roots` when the
        proposal pins a register. `by_rounds` is the record as versions 1
        and 2 stated it, the potentials and the surplus by the rounds
        (`Circulation.potentials_by_rounds`), version 2 with register pins
        and 1 with none: what the fold holds such a record to, since every
        clearing book written before must keep re-deriving. A clearing
        writes version 3."""
        circ = self.circulation
        potentials = circ.potentials_by_rounds() if by_rounds else circ.potentials()
        legs = []
        for leg in sorted(circ.legs, key=lambda leg: leg.key):
            rec = {"give": leg.gives[0].offer_id,
                   "gives": [g.offer_id for g in leg.gives],
                   "taken": [rat(leg.taken(i)) for i in range(len(leg.gives))],
                   "want": leg.want.offer_id}
            if leg.simple and not leg.parts:
                rec["rate"] = rat(leg.want.unit_price / leg.gives[0].unit_price)
            legs.append(rec)
        rec = {
            "v": 3 if not by_rounds else 2 if self.register_roots else 1,
            "loop_id": circ.loop_id,
            "solver": self.solver,
            "found_at": self.found_at,
            "book_root": self.book_root,
            "ontology_root": self.ontology_root,
            "surplus": rat(circ.surplus_by_rounds if by_rounds else circ.surplus),
            "nodes": list(circ.nodes),
            "legs": legs,
            "potentials": {m: rat(e) for m, e in sorted(potentials.items())},
        }
        if self.register_roots:
            # the register pins (R3a); a proposal with none carries no such
            # key, so a record without pins is byte for byte what it was
            rec["register_roots"] = {r: root for r, root in sorted(self.register_roots)}
        return rec

    def fills(self) -> dict[str, dict]:
        """The `fill/` records, keyed under `fill/`: a want's, `<offer>`,
        names the loop and every give that served it with its quantity; a
        give taken whole, `<offer>`, the loop and the quantity; a give taken
        in part — a divisible give with a remainder — `<offer>/<loop>`, so
        several loops may each take their share and the sum is checked at
        the fold (U11). Nothing else, ever (P4 §5 item 4: no prices in fills)."""
        circ = self.circulation
        out: dict[str, dict] = {}
        for leg in circ.legs:
            out[leg.want.offer_id] = {
                "loop": circ.loop_id,
                "gives": [{"offer": g.offer_id, "qty": rat(leg.taken(i))}
                          for i, g in enumerate(leg.gives)]}
            for i, g in enumerate(leg.gives):
                taken = leg.taken(i)
                key = g.offer_id if taken == q(g.thing.qty) else f"{g.offer_id}/{circ.loop_id}"
                out[key] = {"loop": circ.loop_id, "qty": rat(taken)}
        return out


def proposal_fault(proposal: LoopProposal) -> str | None:
    """Why `proposal` is no proposal, or None: what a clearing asks before
    it reads anything else of it. The solver and the roots are text, the
    time a whole number of seconds, and the register pins are (register,
    root) pairs of text naming each register once. A solver id in bytes
    raised when the loop record was staged, after the fills; pins that were
    no pairs raised in `dict()`; and a register pinned twice was checked
    under one root and recorded under the other (the 2026-11 review's
    R2-06, R2-20 and R2-12)."""
    for name in ("solver", "book_root", "ontology_root"):
        if not isinstance(getattr(proposal, name), str):
            return f"a proposal's {name} is text"
    if isinstance(proposal.found_at, bool) or not isinstance(proposal.found_at, int):
        return "a proposal's found_at is a whole number of seconds"
    try:
        pins = [tuple(pin) for pin in proposal.register_roots]
    except TypeError:
        return "a proposal's register_roots are (register, root) pairs"
    if any(len(pin) != 2 or not all(isinstance(x, str) for x in pin) for pin in pins):
        return "a proposal's register_roots are (register, root) pairs of text"
    names = [name for name, _root in pins]
    for name in names:
        if names.count(name) > 1:
            return f"register {name} is pinned twice"
    return None


@dataclass(frozen=True, slots=True)
class Receipt:
    accepted: bool
    loop_id: str
    reason: str = ""
    book_root: str = ""   # the new root, if accepted


class Clearing(Protocol):
    def submit(self, proposal: LoopProposal) -> Receipt: ...


class BookClearing:
    """In-process clearing over the shared registry."""

    #: Oracle types this clearing knows how to verify — the P3 refusal
    #: gate (docs/plans/P3-guarantee-coupling.md, enforcement rule 1): a leg
    #: naming a witness type outside this set never clears here, in U7's
    #: shape — unknown fails closed rather than silently clearing with a
    #: guarantee nobody can check. The mock declares the P0 countersign
    #: semantics and, since R7 (2026-09-29), the door's two witness types,
    #: whose settlement check is `witness.countersign_ready`; a title
    #: register's `registry-transfer(ID)` (I4) is verifiable on a give that
    #: names an item, its check `witness.transfer_faults`.
    VERIFIABLE_ORACLES = frozenset({"countersign", "possession", "photo-match"})

    def __init__(self, registry: OfferRegistry, ontology: Ontology, *,
                 min_surplus: float = 0.0, require_per_node: bool = True,
                 clock=_time.time, verifiable_oracles=VERIFIABLE_ORACLES,
                 chain_fills=None, escrow_held=None, register_at=None, span=None, register_latest=None,
                 resolver_profile=None, reads: Reads | None = None, escrow_free=None):
        self.registry = registry
        self.ontology = ontology
        #: exact, and the decimal a person typed: compared as a float, a loop
        #: whose surplus was exactly the minimum was refused as below it (U9)
        self.min_surplus = q(min_surplus)
        self.require_per_node = require_per_node
        self.clock = clock  # injectable for tests / deterministic replay
        self.verifiable_oracles = frozenset(verifiable_oracles)
        #: What the checklist reads beyond the book (`reads.Reads`), by
        #: either spelling (`chain_fills=`, `escrow_held=` are the older):
        #: `chain_fills`, offer id -> quantity the chain has recorded as
        #: taken (`BeatClearing.filled`). The chain is the fill authority
        #: once a beat is finalized, and a book that never folded that
        #: clearing's fills does not know (live 2026-09-18: a fold of twelve
        #: offers, six spent on chain, proposed a loop through a spent one) —
        #: so what the chain has taken is subtracted from what the book says
        #: is left, everywhere the checklist asks. `escrow_held`, offer id ->
        #: quantity the escrow contract holds behind it, in the asset's unit
        #: (`EscrowClient.held` scaled): with it, a deposit that names an
        #: escrow counts only up to what is held (`matching.meets`,
        #: 2026-09-19) — the chain is the authority on the deposit as on the
        #: fills. `escrow_free`, what of it no reservation holds, is what a
        #: statement's floor counts (question 27). Each `submit` derives
        #: `available`, `held`, `free` and the gate from these and the book.
        self.reads = authorities(reads, chain_fills=chain_fills, escrow_held=escrow_held,
                                 escrow_free=escrow_free, taker="a clearing")
        #: (register id, root) -> the `Register` read at that root, or None
        #: (R4, 2026-09-29): the counterparty gate re-reads every register
        #: the proposal pinned, here, never the solver's copy (U3); without
        #: it only a self-bonded statement can meet a credential.
        self.register_at = register_at
        #: a `time(...)` term's text -> (start, end), for the leg's handover
        #: window the gate checks validity through; None: the clock's instant
        self.span = span
        #: register id -> the `Register` at its newest published root, read
        #: from its feed: what shows a pinned root to be the register's own
        #: (question 67) and what a newer root has said since the pin (R5).
        #: None: no feed reader, and every leg resting on a register is
        #: refused (U7)
        self.register_latest = register_latest
        #: a resolver address -> its chain record (`arbitrators.Profile`), or
        #: None: an acceptance of resolvers by a deposit floor or a clean
        #: record reads it (§7a); without it only named keys and
        #: accreditation admit
        self.resolver_profile = resolver_profile

    @property
    def chain_fills(self):
        """`reads.chain_fills`, by its older name."""
        return self.reads.chain_fills

    @property
    def escrow_held(self):
        """`reads.escrow_held`, by its older name."""
        return self.reads.escrow_held

    def gate(self, register_roots=(), *, now: int) -> CounterpartyGate:
        """The counterparty gate over this clearing's own book, the
        registers read at the pinned roots, what the escrow holds."""
        registers = {}
        if self.register_at is not None:
            for rid, root in register_roots:
                if root:
                    # a register this node does not read is left out: held
                    # as None it counted as pinned, and every check of it
                    # was skipped (the 2026-11 review's R2-01)
                    register = self.register_at(rid, root)
                    if register is not None:
                        registers[rid] = register
        escrow_held, escrow_free = self.reads.escrow_held, self.reads.escrow_free
        held = None if escrow_held is None else _Held(escrow_held)
        free = None if escrow_free is None else _Held(escrow_free)

        def capacity(oid: str):
            try:
                return self.available([oid], now)[oid]
            except KeyError:
                return None
        return CounterpartyGate.over(self.registry, registers, now=now, span=self.span, held=held,
                                     capacity=capacity, latest=self.register_latest,
                                     profile=self.resolver_profile, free=free, escrow=self.reads.escrow)

    def deposits(self, offer_ids) -> dict | None:
        """What the escrow holds behind each offer, or None when no escrow
        is consulted (the declaration then stands, as before)."""
        escrow_held = self.reads.escrow_held
        if escrow_held is None:
            return None
        return {oid: q(escrow_held(oid)) for oid in offer_ids}

    def available(self, offer_ids, now: int | None = None) -> dict:
        """What may still be taken from each offer: the book's remainder,
        less what the chain has recorded (a composed want is whole or gone),
        and, given `now`, less what active holds keep (C2) — a holder's own
        exercise adds its hold back at the gate."""
        out = {}
        chain_fills = self.reads.chain_fills
        for oid in offer_ids:
            left = self.registry.available(oid)
            if chain_fills is not None:
                offer = self.registry.get(oid)
                on_chain = taken_on_chain(offer, chain_fills)   # a want filled whole
                if offer.composed:
                    left = Fraction(0) if on_chain > 0 else left
                else:
                    left = min(left, q(offer.thing.qty) - on_chain)
            if now is not None:
                left -= self.registry.held(oid, now)
            out[oid] = left
        return out

    def filled_on_chain(self, offer) -> bool:
        """Has the chain recorded this offer as taken whole, or down to dust?"""
        chain_fills = self.reads.chain_fills
        if chain_fills is None:
            return False
        on_chain = taken_on_chain(offer, chain_fills)
        if offer.composed:
            return on_chain > 0
        return offer.thing.exhausted(q(offer.thing.qty) - on_chain)

    def submit(self, proposal: LoopProposal, *, now: int | None = None) -> Receipt:
        """The checklist, then the commit. `now` is the instant it is judged
        at, this clearing's clock read once when not given: a caller that
        acts between a rehearsal and the commit passes the same instant to
        both (`ChainClearing`)."""
        loop = proposal.circulation
        lid = loop.loop_id
        now = int(self.clock()) if now is None else int(now)

        def reject(reason: str) -> Receipt:
            return Receipt(False, lid, reason)

        # 0. the proposal itself, before any of it is used: a field of
        #    another type made this raise where it is to refuse, or write a
        #    record no reader could re-derive
        fault = proposal_fault(proposal)
        if fault:
            return reject(fault)
        #    pins — the rehearsal of U10's clearing half (full enforcement,
        #    with proofs, lands with P2): the proposal's catalogue pin must
        #    *equal* this clearing's own, refused before any leg work.
        #    Plain equality covers mismatch and absence in both directions:
        #    a pinned clearing refuses unpinned proposals, an unpinned
        #    (development) one refuses proposals claiming ground it cannot
        #    confirm; '' == '' keeps the in-memory flow working.
        if proposal.ontology_root != self.ontology.root:
            return reject("ontology pin mismatch")
        #    every offer's registry and contract majors are the ontodag this
        #    clearing runs (review item 4): offers written under another
        #    major agree with each other, and the beat, pinning their own
        #    major, would accept them, but this node's rules are not theirs
        #    and its catalogue pin is this clearing's own root (question
        #    57): the proposal's pin above says what the solver judged
        #    under, this says what each maker wrote under
        for leg in loop.legs:
            for offer in (*leg.gives, leg.want):
                fault = version_fault(offer) or catalogue_fault(offer, self.ontology)
                if fault:
                    return reject(fault)
        #    and every register a leg's requirement names as a trust root is
        #    pinned (R3a): a statement's status is read under a root the
        #    proposal fixed, never a live lookup, or not at all (U4, U7)
        pinned = dict(proposal.register_roots)
        for name in sorted(named_registers(leg.want for leg in loop.legs)
                           | named_registers(g for leg in loop.legs for g in leg.gives)):
            if not pinned.get(name):
                return reject(f"unpinned register: {name}")

        # 1. every offer must exist in the *current* book, be unfilled, and
        #    name a witness type this clearing can actually verify
        seen: set[str] = set()
        for oid in loop.offer_ids:
            if oid in seen:
                return reject(f"offer used twice: {oid[:12]}")
            seen.add(oid)
            try:
                offer = self.registry.get(oid)
            except KeyError:
                return reject(f"unknown offer: {oid[:12]}")
            if self.registry.is_filled(oid):
                return reject(f"already filled: {oid[:12]}")
            if self.filled_on_chain(offer):
                return reject(f"filled on chain: {oid[:12]}")
            if self.registry.is_withdrawn(oid):
                return reject(f"withdrawn: {oid[:12]}")
            if offer.oracle not in self.verifiable_oracles:
                # a title register's transfer (I4): verifiable when it names
                # a register and the give names an item to transfer
                from .items import ids
                from .witness import transfer_register
                if not (transfer_register(offer.oracle) and offer.kind == GIVE and ids(offer.thing.concepts)):
                    return reject(f"unverifiable oracle type: {offer.oracle}")

        # 2. re-derive every leg — never trust the solver's matches; a
        #    composed leg is re-composed (`check_composition`) from the
        #    current book, operators included, against what fills have
        #    left of every give (a partial fill's remainder)
        reads = self.reads.replace(available=self.available(loop.offer_ids, now),
                                   gate=self.gate(proposal.register_roots, now=now))
        for leg in loop.legs:
            reason = self.verify_leg(leg, now=now, reads=reads)
            if reason:
                return reject(reason)

        #    From here on the loop is the book's own offers, as the fold's
        #    re-check builds it: the arithmetic and everything written were
        #    read off the proposal's objects, which agree with the book only
        #    as far as an `Offer` object's id is the hash of its fields. A
        #    proposal dressed in other prices cleared a loop the book's
        #    prices refuse, and shares handed in as floats wrote a float
        #    potential and a loop id no reader could re-derive (the 2026-11
        #    review's R2-09). The loop's id is the id of what is committed.
        try:
            proposal = self.of_the_book(proposal)
        except (KeyError, ValueError, TypeError) as exc:
            return reject(f"not a loop of the book's offers: {exc}")
        loop = proposal.circulation
        lid = loop.loop_id

        #    and across legs: an inspector is no party to the item it
        #    inspects anywhere in the loop (E2), and the legs together take
        #    no capacity twice
        faults = independence_faults(loop.legs, self.ontology)
        if faults:
            return reject(faults[0])
        reason = self.shared_fault(loop, now=now)
        if reason:
            return reject(reason)

        # 3. the arithmetic: potentials exist (a simple cycle: product > 1)
        #    with the required uniform gain, and the indivisible gate
        reason = self.balance_fault(loop)
        if reason:
            return reject(reason)

        #    and the legs hold at the proposal's own time too, read as a
        #    fold reads them: the record carries `found_at`, every reader's
        #    fold judges the loop at it, and a time the solver chose was
        #    written down unchecked. A loop dated when no offer stood
        #    cleared here and was rejected by every fold, its offers filled
        #    in this book and open in everyone else's (the 2026-11 review's
        #    R2-05).
        if proposal.found_at != now:
            then = Reads(gate=self.gate(proposal.register_roots, now=proposal.found_at))
            for leg in loop.legs:
                reason = self.verify_leg(leg, now=proposal.found_at, reads=then)
                if reason:
                    return reject(f"at the proposal's own time {proposal.found_at}, where every fold "
                                  f"judges the loop: {reason}")

        # 4. atomic commitment: all fills land under one new root, or none —
        #    with the holds an option leg writes and the exercises that
        #    consume them (C2), in the same commit
        self.registry.mark_filled(proposal.fills(), lid, proposal.to_record(),
                                  extra=self.hold_records(loop, lid, now))
        root = self.registry.commit()
        return Receipt(True, lid, book_root=root)

    def of_the_book(self, proposal: LoopProposal) -> LoopProposal:
        """`proposal` over this book's own offers, its shares exact: the
        loop a fold would rebuild from the record. Raises when an offer is
        not in the book or the legs are no circulation."""
        loop = Circulation(tuple(
            Leg(self.registry.get(leg.want.offer_id), tuple(self.registry.get(g.offer_id) for g in leg.gives),
                None if leg.quantities is None else tuple(q(x) for x in leg.quantities))
            for leg in proposal.circulation.legs))
        return LoopProposal(loop, proposal.book_root, proposal.ontology_root, proposal.solver,
                            proposal.found_at, tuple(tuple(pin) for pin in proposal.register_roots))

    def shared_fault(self, loop, *, now: int) -> str | None:
        """Why the legs of one loop cannot all hold together though each
        holds alone, or None. Every leg is weighed against the book as it
        stood before the proposal, and "an offer used twice" is asked of
        offer ids; capacity that two different offers draw on was asked of
        nobody (the 2026-11 review's R2-04). An option's hold draws on its
        underlying: one loop sold a flat and an option on it, or two
        options on it whose holds share the one key `option/<underlying>/
        <loop>`, so one holder's hold replaced the other's. And two offers
        of one maker can name one item: one loop sold the same car twice.
        Each was refused as two proposals in a row. Asked by `submit` and
        by the fold's re-check."""
        takes: dict[str, Fraction] = {}         # per plain give: what fills and new holds take of it
        option_on: dict[str, str] = {}          # underlying -> the option in this loop that holds it
        filler: dict[str, str] = {}             # plain give -> the wanter its fill serves
        claimed: dict[tuple[str, str], str] = {}  # (item, maker) -> the offer it is claimed through
        for leg in loop.legs:
            for i, g in enumerate(leg.gives):
                if g.v >= 6 and g.underlying:
                    if option_on.setdefault(g.underlying, g.offer_id) != g.offer_id:
                        return (f"two options on {g.underlying[:12]} in one loop: their holds would be one "
                                f"record, and one holder's would replace the other's")
                    try:
                        subject = self.registry.get(g.underlying)
                    except KeyError:
                        return f"unknown offer: {g.underlying[:12]} (an option's underlying)"
                else:
                    subject = g
                    filler[g.offer_id] = leg.want.maker
                takes[subject.offer_id] = takes.get(subject.offer_id, Fraction(0)) + leg.taken(i)
                for h in items.ids(subject.thing.concepts):
                    if claimed.setdefault((h, g.maker), subject.offer_id) != subject.offer_id:
                        return f"{g.maker} gives item {h[:12]} through two offers in one loop (one claim per item)"
        for oid in sorted(option_on):           # only an underlying is drawn on by two offers
            left = self.available([oid], now)[oid]
            if oid in filler:                   # a holder's own hold is its to take (C2)
                left += self.registry.held_by(oid, filler[oid], now)
            if takes[oid] > left:
                return (f"the loop's fills and holds take {rat(takes[oid])} of {oid[:12]}, "
                        f"and {rat(left)} is left")
        return None

    def balance_fault(self, loop, *, by_rounds: bool = False) -> str | None:
        """Step 3: node potentials exist with the required gain (a simple
        cycle: product > 1), and every maker's want covers its give on its
        own scale (`per_node_ok`, while `require_per_node`): fills take the
        wants' own quantities, so divisible legs are held to it as
        indivisible ones are (question 56). None when the loop balances.
        The fold's re-check asks the same of a loop whenever it was
        cleared: a rule that began at a date would be one a clearing book
        dates itself before (THREATS T21). `by_rounds` is the arithmetic of
        a loop record of version 1 or 2 (question 70): the rounds find
        potentials only where there are some, so a record cannot clear by
        its version what the exact arithmetic refuses."""
        potentials = loop.potentials_by_rounds() if by_rounds else loop.potentials()
        if potentials is None:
            return "no node potentials: the legs do not balance"
        surplus = loop.surplus_by_rounds if by_rounds else loop.surplus
        if surplus < self.min_surplus:
            return f"surplus {fixed(surplus, 4)} below the minimum {fixed(self.min_surplus, 4)}"
        if self.require_per_node and not loop.per_node_ok:
            return "no per-node surplus: a maker would give more than it gets on its own scale"
        return None

    def recheck(self, record: dict, written: dict | None = None, *, loop_id: str | None = None,
                claims: dict | None = None, holds: dict | None = None, exercised: dict | None = None) -> str | None:
        """Re-derive a cleared loop from its `loop/` record against this
        clearing's book: what every reader's fold asks of each loop in a
        clearing book before admitting it (review item 9, decided by Peter
        2026-10-10; this clearing's book is then the maker books' fold).
        The checklist's own steps, not a copy: every offer the record names
        is in the book; every leg holds (`verify_leg`, so it fits, within
        the give's quantity, and meets each side's requirements, the gate
        reading the registers at the roots the record pins); the legs form
        a circulation whose id is the record's (and `loop_id`, its key's);
        no inspector is party to what it inspects; and the legs balance
        (`balance_fault`). Given `written`, the `fill/` and `option/`
        records the book holds naming the loop, they must be exactly the
        ones clearing it writes: a fill that takes more than the leg, or
        an offer the loop never touched, hides it. Given `claims`, the
        `item/` and `exercise/` records the book holds under the loop, each
        must be one clearing it could have written (`claims_fault`; `holds`
        are the book's `option/` records, `exercised` what all the book's
        exercises take of each). None when it holds, else the reason.

        Judged at the record's own time (`found_at`), so every reader's fold
        reaches the same answer whenever it runs. Every offer must pin this
        catalogue's root (`catalogue_fault`, through `verify_leg`), so a
        loop cleared under another root is rejected here, as its offers
        match nothing here: a record's own word for the root it was cleared
        under is no more than its word for its date (question 57). Not
        asked, because none is a fact about the loop: the record's own
        catalogue pin, the fills of other loops (the fold checks the book
        whole, U11), a withdrawal after clearing, the chain, and the oracle
        types one clearing can verify. The date is the
        record's own word, so a book can date a loop to before a withdrawal:
        only a chain orders the two (`chain_fills`), and without one that
        stands (question 54, THREATS T21)."""
        from .beat import legs_from_record
        try:
            leg_records = LegRecord.of_loop(record)
            for leg in leg_records:
                leg.quantities                  # readable numbers, or the record is not
            now = int(record.get("found_at", 0))
            pinned = tuple(sorted((record.get("register_roots") or {}).items()))
        except (AttributeError, KeyError, TypeError, ValueError, ZeroDivisionError):
            return "unreadable loop record"
        for leg in leg_records:
            for oid in leg.offer_ids:
                if not self.registry.store.contains(OFFER + oid):
                    return f"unknown offer: {oid[:12]} is in no maker book"
        legs = legs_from_record(record, self.registry)
        reads = Reads(gate=self.gate(pinned, now=now))
        for leg in legs:
            reason = self.verify_leg(leg, now=now, reads=reads)
            if reason:
                return reason
        try:
            loop = Circulation(legs)
        except ValueError as exc:
            return str(exc)
        if loop.loop_id != record.get("loop_id") or (loop_id is not None and loop.loop_id != loop_id):
            return "its legs do not hash to its loop id"
        faults = independence_faults(loop.legs, self.ontology)
        if faults:
            return faults[0]
        # a record of version 3 states the exact potentials and surplus,
        # any other what the rounds gave (question 70)
        by_rounds = record.get("v") != 3
        reason = self.shared_fault(loop, now=now) or self.balance_fault(loop, by_rounds=by_rounds)
        if reason:
            return reason
        if any(leg.taken for leg in leg_records):
            # What the record says beyond its legs is what the legs give:
            # the id hashes the legs alone, so the key `loop/<id>` is
            # anyone's to write, and a copy of a cleared loop passed with
            # any surplus, rates and potentials and displaced the record in
            # every fold where its book sorted first (the 2026-11 review's
            # R2-13). A record of the 2026-08 shape names no quantities and
            # carries none of these.
            derived = LoopProposal(loop, "", "", "", 0, pinned).to_record(by_rounds=by_rounds)
            for key in ("v", "surplus", "nodes", "legs", "potentials"):
                if record.get(key) != derived[key]:
                    return f"its {key} is not what its legs give"
        if written is not None:
            if all(not leg.taken for leg in leg_records):
                # a loop of the 2026-08 shape: its offers filled whole, by name
                expected = {FILL + oid: {"loop": loop.loop_id} for oid in loop.offer_ids}
            else:
                expected = {FILL + key: rec for key, rec in LoopProposal(loop, "", "", "", 0).fills().items()}
            expected.update(option_holds(loop, loop.loop_id))
            wrong = sorted(set(written) ^ set(expected)
                           | {key for key in set(written) & set(expected) if written[key] != expected[key]})
            if wrong:
                return (f"its fills and holds are not the ones clearing it writes "
                        f"({len(wrong)} differ, first {wrong[0][:40]}…)")
        if claims:
            return self.claims_fault(loop, claims, holds or {}, now=now, exercised=exercised)
        return None

    def claims_fault(self, loop, claims: dict, holds: dict, *, now: int, exercised: dict | None = None) -> str | None:
        """Why the `item/` and `exercise/` records a book holds under a loop
        are not ones clearing it writes (`hold_records`), or None. The fold
        asks it of every loop in a clearing book: taken on the loop's id
        alone, a claim for a maker the loop never touched kept that maker's
        item out of every other loop, an exercise emptied a hold its holder
        had paid for, and a record that was no record stopped the solver
        that read it.

        An item claim is for a give of the loop: under its maker, on an item
        its thing names (an option's: its underlying's), naming that offer,
        with an end clearing could have set. That is the option's exercise
        window's end; else the leg's handover window's or the give's
        validity's, either one, since which it was depended on the
        clearing's clock; and any end where this reader cannot read the
        want's time term. An exercise is of a give the loop took, from a hold
        the book holds for the leg's wanter, of no more than the leg took or
        the hold keeps; and all the book's exercises of one hold together
        (`exercised`, by the hold's key) take no more than it keeps, or a
        hold spent in one loop could be spent again in the next. `holds` are
        the book's `option/` records."""
        lid = loop.loop_id
        gate = CounterpartyGate.over(self.registry, {}, now=now, span=self.span)
        claimable: dict[str, tuple] = {}      # item/ key -> (the offer it names, the ends clearing could set)
        exercisable: dict[str, tuple] = {}    # a give's id -> (the leg's wanter, what the leg took of it)
        for leg in loop.legs:
            for i, g in enumerate(leg.gives):
                if g.v >= 6 and g.underlying:
                    subject, ends = self.registry.get(g.underlying), {int(g.exercise.end)}
                else:
                    subject = g
                    ends = {int(g.valid.end) if g.valid.end is not None else 2 ** 62}
                    _start, end = gate.window(leg.want)
                    if end > now:
                        ends.add(end)
                    elif self.span is None and any(isinstance(c, str) and c.startswith("time(")
                                                   for p in leg.want.parts for c in p.concepts):
                        ends = None
                    exercisable[g.offer_id] = (leg.want.maker, leg.taken(i))
                for h in items.ids(subject.thing.concepts):
                    claimable[f"{ITEM}{h}/{g.maker}/{lid}"] = (subject.offer_id, ends)
        used: dict[str, Fraction] = {}
        for key in sorted(claims):
            rec = claims[key]
            if key.startswith(ITEM):
                known = claimable.get(key)
                until = rec.get("until") if isinstance(rec, dict) else None
                if (known is None or set(rec) != {"offer", "until"} or rec["offer"] != known[0]
                        or type(until) is not int or not 0 <= until <= 2 ** 62
                        or (known[1] is not None and until not in known[1])):
                    return f"its item claims are not the ones clearing it writes (first {key[:40]}…)"
                continue
            oid, _, rest = key[len(EXERCISE):].partition("/")
            hold_key = f"{OPTION}{oid}/{rest.partition('/')[0]}"
            hold = holds.get(hold_key)
            took = exercisable.get(oid)
            qty = kept = None
            if (took is not None and isinstance(rec, dict) and set(rec) == {"qty"} and isinstance(rec["qty"], str)
                    and isinstance(hold, dict) and isinstance(hold.get("qty"), str) and hold.get("holder") == took[0]):
                try:
                    qty, kept = q(rec["qty"]), q(hold["qty"])
                except (ValueError, ZeroDivisionError):
                    qty = kept = None
            if qty is None or not 0 < qty <= min(took[1], kept) or (exercised or {}).get(hold_key, qty) > kept:
                return f"its exercises are not the ones clearing it writes (first {key[:40]}…)"
            used[oid] = used.get(oid, Fraction(0)) + qty
            if used[oid] > took[1]:
                return f"its exercises take more of {oid[:12]} than the loop took"
        return None

    def verify_leg(self, leg, *, now: int, reads: Reads | None = None, available: dict | None = None,
                   held: dict | None = None, gate: CounterpartyGate | None = None) -> str | None:
        """Re-derive one leg from this clearing's book and ontology — the
        exact check for its shape: `check_aggregate` for explicit shares,
        `check_parts` for a composed want, `check_match` for one give,
        `check_composition` for a thing moved by operators — against what
        `reads.available` says fills have left of each give, and
        `reads.held` (the escrow's holdings, this clearing's own when not
        given) says of each deposit, under `reads.gate` (this clearing's own
        when not given). None when the leg holds, else the reason. The unit
        of U3, and of a challenger's re-derivation (beat.py): the same code
        that cleared a leg is what convicts it."""
        reads = reads_of(reads, available=available, held=held, gate=gate)
        if reads.held is None:
            # this clearing's own reading, and so of its own escrow
            reads = reads.replace(held=self.deposits(leg.offer_ids), escrow=self.reads.escrow)
        if reads.gate is None:
            reads = reads.replace(gate=self.gate(now=now))
        fresh_want = self.registry.get(leg.want.offer_id)
        fresh_gives = [self.registry.get(g.offer_id) for g in leg.gives]
        for offer in (*fresh_gives, fresh_want):
            # the checks refuse it too; this says why
            fault = version_fault(offer) or catalogue_fault(offer, self.ontology)
            if fault:
                return fault
        if leg.quantities is not None:
            ok = check_aggregate(fresh_want, fresh_gives, leg.quantities, self.ontology,
                                 now=now, reads=reads)
        elif fresh_want.composed:
            ok = check_parts(fresh_want, fresh_gives, self.ontology, now=now, reads=reads)
        elif leg.simple:
            ok = check_match(fresh_gives[0], fresh_want, self.ontology, now=now, reads=reads)
        else:
            ok = check_composition(fresh_want, fresh_gives, self.ontology, now=now, reads=reads)
        if ok is None:
            reason = (f"leg fails re-verification: "
                      f"{'+'.join(g.offer_id[:8] for g in leg.gives)}"
                      f" -> {leg.want.offer_id[:8]}")
            faults = self.gate_faults(fresh_want, fresh_gives, reads.gate)
            return reason + (" — the counterparty gate: " + " | ".join(faults) if faults else "")
        return None

    def hold_records(self, loop, lid: str, now: int) -> dict:
        """The `option/` records an option leg writes — a hold on its
        underlying for the leg's wanter until the exercise window ends, of
        what the leg took — and the `exercise/` records a holder's leg on a
        held offer writes (options-and-cover.md §3.2, §3.5)."""
        out: dict = option_holds(loop, lid)
        for leg in loop.legs:
            for i, g in enumerate(leg.gives):
                taken = leg.taken(i)
                if g.v >= 6 and g.underlying:
                    until = int(g.exercise.end)
                    subject = self.registry.get(g.underlying)
                else:
                    if self.registry.held_by(g.offer_id, leg.want.maker, now) > 0:
                        out.update(self.registry.exercise_records(g.offer_id, leg.want.maker, taken, now, lid))
                    subject = g
                    until = self._claim_until(leg.want, g, now)
                # the per-item rule (I2): the maker's claim on each item the
                # fill or the hold is about, until the handover or the window
                for h in items.ids(subject.thing.concepts):
                    out[f"item/{h}/{g.maker}/{lid}"] = {"offer": subject.offer_id, "until": until}
        return out

    def _claim_until(self, want: Offer, give: Offer, now: int) -> int:
        """When a fill's item claim ends: the leg's handover window (the
        want's `time(...)` term), else the give's own validity — an item
        sold is spoken for until it changes hands. Performance recorded
        earlier (a countersign) would end it sooner; the book has no such
        record yet."""
        _start, end = CounterpartyGate.over(self.registry, {}, now=now, span=self.span).window(want)
        if end > now:
            return end
        return int(give.valid.end) if give.valid.end is not None else 2 ** 62

    def gate_faults(self, want: Offer, gives, gate: CounterpartyGate) -> list[str]:
        """Every failing step of either side's credential requirement on a
        leg (plan E4: one refusal listing every discrepancy, so a
        re-presentation cures in one round)."""
        window = gate.window(want)
        out = []
        for give in gives:
            for mine, other in ((want, give), (give, want)):
                if mine.requires is not None and mine.requires.counterparty:
                    taken = q(want.thing.qty) if other is give and not want.composed else None
                    whole = q(give.thing.qty) if other is give else None
                    out += [f"{mine.maker} of {other.maker}: {f}"
                            for f in gate.faults(mine, other, self.ontology, window=window,
                                                 taken=taken, whole=whole)]
        return out

    def rehearse(self, proposal: LoopProposal, *, now: int | None = None) -> Receipt:
        """The whole checklist, nothing committed: the verdict a proposal
        would get here, at `now` (this clearing's clock when not given).
        `ChainClearing` runs it before posting a beat; a challenger runs it
        against the beat's snapshot."""
        dry = BookClearing(_Dry(self.registry), self.ontology, min_surplus=self.min_surplus,
                           require_per_node=self.require_per_node, clock=self.clock,
                           verifiable_oracles=self.verifiable_oracles, reads=self.reads,
                           register_at=self.register_at, span=self.span,
                           register_latest=self.register_latest, resolver_profile=self.resolver_profile)
        return dry.submit(proposal, now=now)


#: The name this class had until 2026-10, kept for one release (review item
#: 12, decided by Peter 2026-10-10): it clears a book, and mocks nothing.
MockClearing = BookClearing


def option_holds(loop, lid: str) -> dict:
    """The `option/` records a loop's option legs write: a hold on each
    option give's underlying for the leg's wanter, of what the leg took,
    until the option's exercise window ends (options-and-cover.md §3.2). A
    pure function of the loop, so a fold can ask a clearing book's holds to
    be exactly these."""
    out: dict = {}
    for leg in loop.legs:
        for i, g in enumerate(leg.gives):
            if g.v >= 6 and g.underlying:
                out[f"option/{g.underlying}/{lid}"] = {
                    "option": g.offer_id, "holder": leg.want.maker, "until": int(g.exercise.end),
                    "qty": rat(leg.taken(i))}
    return out


class ChainClearing(BookClearing):
    """`BookClearing` whose accepted proposals are also posted as beats on
    `BeatClearing` (P2, 2026-09-15). The book is the data — the loop record
    and the fills land in this clearing's own book exactly as before, after
    the full U3 re-derivation — and the chain holds the commitments and,
    once the window closes and someone finalizes, the fills. A proposal the
    local re-derivation rejects never reaches the chain; one the chain
    refuses (a bond short, a node down) is rejected here too, so the book
    and the chain never disagree about what was cleared. The receipt's
    `reason` carries the beat id on acceptance."""

    def __init__(self, registry, ontology, *, beat_client, snapshot_of=None, **kw):
        reads = kw.get("reads")
        if "chain_fills" not in kw and (reads is None or reads.chain_fills is None):
            kw["chain_fills"] = beat_client.filled           # the chain is the fill authority
        super().__init__(registry, ontology, **kw)
        self.beat_client = beat_client
        self.snapshot_of = snapshot_of or (lambda root: OfferRegistry(
            type(registry.store).at(root, registry.store.blobs)))
        self.beats: dict[str, int] = {}

    def submit(self, proposal: LoopProposal, *, now: int | None = None) -> Receipt:
        from .beat import submission
        lid = proposal.circulation.loop_id
        # One instant for the evidence, the rehearsal and the commit. Read
        # again after the beat was posted, the clock can have passed the end
        # of an offer's validity or of a hold, and the book then refused a
        # loop whose beat, and bond, were already on chain.
        now = int(self.clock()) if now is None else int(now)
        fault = proposal_fault(proposal)
        if fault:
            return Receipt(False, lid, fault)
        try:
            # the loop as the book will record it, so that the beat's
            # evidence, the rehearsal and the commit are of one loop id
            proposal = self.of_the_book(proposal)
            lid = proposal.circulation.loop_id
            snapshot = self.snapshot_of(proposal.book_root)
            # the holds and item claims this clearing would write, and the
            # statements the gate accepts over the pinned snapshot (C4, I3, R3b)
            records = self.hold_records(proposal.circulation, lid, now)
            gate = self.gate(proposal.register_roots, now=now)
            gate = CounterpartyGate.over(snapshot, gate.registers, now=now, span=self.span,
                                         held=gate.held, capacity=gate.capacity, latest=gate.latest,
                                         profile=gate.profile, free=gate.free, escrow=gate.escrow)
            sub = submission(proposal, snapshot, records=records, gate=gate, ontology=self.ontology)
        except Exception as exc:  # noqa: BLE001 — the proposal's evidence cannot be built
            return Receipt(False, lid, f"beat: {exc}")
        # the local checklist first, without committing
        verdict = self.rehearse(proposal, now=now)
        if not verdict.accepted:
            return verdict
        # then the contract's own verifier on every leg, for free (eth_call):
        # a beat it would convict is never posted — the bond would be anyone's.
        # This is what kept a Swarm-addressed book's honest beat off chain
        # while the verifier read only sha256 roots; it reads both now.
        from .beat import OUT_OF_GAS
        for i in range(len(sub.legs)):
            reason = self.beat_client.verdict_of(sub, i)
            if reason == OUT_OF_GAS:
                # a leg nobody could see verify would be as hard to challenge:
                # never posted (a composed leg costs ~1.5 M gas a part)
                return Receipt(False, lid, f"leg {i} is too large to verify in one call: {reason}")
            if reason not in (None, "leg verifies"):
                hint = " (a Swarm-addressed book: the contract verifies sha256 roots)" \
                    if reason == "node hash mismatch" else ""
                return Receipt(False, lid, f"the contract would convict leg {i}: {reason}{hint}")
        try:
            beat, _receipt = self.beat_client.submit(sub)
        except Exception as exc:  # noqa: BLE001
            return Receipt(False, lid, f"beat refused: {exc}")
        # The beat is on chain from here, with its bond. It is recorded
        # before the commit, and whatever the commit then says names it: a
        # book that refused or failed after the rehearsal accepted left a
        # beat nobody here knew of (the 2026-11 review's R2-11).
        self.beats[lid] = beat
        try:
            receipt = super().submit(proposal, now=now)
        except Exception as exc:  # noqa: BLE001 — the book's commit, after the beat
            return Receipt(False, lid, f"beat {beat} is posted, and the book's commit failed: "
                                       f"{type(exc).__name__}: {exc}")
        if receipt.accepted:
            return Receipt(True, lid, f"beat {beat}", receipt.book_root)
        return Receipt(False, lid, f"beat {beat} is posted, and the book refused the loop: {receipt.reason}")


class _Dry:
    """A registry that reads through and swallows writes: `BookClearing`'s
    checklist run to the end without committing anything."""

    def __init__(self, registry):
        self._r = registry

    def __getattr__(self, name):
        return getattr(self._r, name)

    def mark_filled(self, *a, **k):
        self._r.fill_records(*a, **k)       # what would be written can be: encoded, never staged

    def commit(self, *a, **k):
        return self._r.store.root


class _Held:
    """The escrow's holdings, or what of them is free, as the mapping the
    gate reads, asked lazily (a statement's deposit may be any offer in the
    book)."""

    def __init__(self, escrow_held) -> None:
        self._held = escrow_held

    def get(self, offer_id: str, default=0):
        return q(self._held(offer_id))
