"""Pairwise matching: does this GIVE satisfy that WANT?

A `Match` is one feasible handoff — the atom that loops are made of. The
check is exact and self-contained so that clearing can re-run it
independently of whatever index or heuristic produced the candidate
("verification cheap and neutral; discovery someone else's expensive
problem").

Conditions, in cheap-to-expensive order:

1. kinds:      one GIVE, one WANT, different makers
2. record:     both offers v3 or later — a v1/v2 offer is retired: its
               record is read (U2), and it matches nothing (the 2026-10
               review's item 12, decided 2026-10-10)
3. validity:   both offers open at `now`
4. quantity:   wanted quantity within given quantity (equal, unless
               divisible), identical units
5. meaning:    the given conjunction satisfies the wanted one under the
               pinned ontology, term by term (`Ontology.satisfies`): what
               the thing is, the give within the want; where and when it
               changes hands (a bare `time(...)` or geo term, a route's
               `from(...)`/`to(...)`), one side within the other; an
               operator's argument, the want within the give
6. version:    pinned semantic ground must not move between the two sides:
               ontology roots must agree, registry/contract versions must
               not diverge on their major component (ontodag D10: minor
               skew is vocabulary-additive and interoperates) — and once
               the verifier's own catalogue is pinned, absence refuses too
               (planned U10: the fail-open '' wildcard dies when there is
               a persistent root to demand; docs/plans/proof-fabric.md §3).
               Nor may either side's majors differ from the ontodag this
               node runs (`version_fault`, review item 4): offers that
               agree with each other under an old major are not matched
               under rules neither was written under

The match's `rate` is the exchange this handoff implies between the two
personal scales: the receiver's quoted price over the giver's quoted
price — the number whose product around a cycle decides profitability.

What a check reads beyond the two offers and the catalogue — what fills
have left of a give, what the escrow holds behind a deposit, the
counterparty gate — arrives as one `reads.Reads` (`reads=`). Every public
check also takes the three as keywords (`available=`, `held=`, `gate=`),
the spelling solvers outside this package use; the two are folded into one
`Reads` (`reads.reads_of`), and a read given both ways is refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable, Iterator

from .escrow import is_address
from .ontology import Ontology
from .reads import NO_READS, Reads, reads_of
from .schema import GIVE, WANT, Offer, Thing, q
from .witness import accepted_types
from .items import well_formed


@dataclass(frozen=True, slots=True)
class Match:
    give: Offer   # the offer giving the thing
    want: Offer   # the offer receiving it

    @property
    def rate(self) -> Fraction:
        """(the wanter's quoted price) / (the giver's quoted price), exact (U9)."""
        return self.want.unit_price / self.give.unit_price

    @property
    def giver(self) -> str:
        return self.give.maker

    @property
    def receiver(self) -> str:
        return self.want.maker

    @property
    def qty(self) -> Fraction:
        return q(self.want.thing.qty)

    # order-book synonyms
    @property
    def ask(self) -> Offer:
        return self.give

    @property
    def bid(self) -> Offer:
        return self.want


def major(version: str) -> str:
    """A version's major (`"4.3"` -> `"4"`), the part ontodag's D10 refuses
    across: the one parser of a major, for matching, clearing and the beat's
    pins alike."""
    return version.split(".")[0]


def _major_skew(a: str, b: str) -> bool:
    """Both sides pin a version and the majors differ (refuse, per D10)."""
    return bool(a) and bool(b) and major(a) != major(b)


def installed_versions() -> tuple[str, str]:
    """(registry version, contract version) of the ontodag this process
    runs, read when asked."""
    import ontodag
    from ontodag import dimensions
    return dimensions.REGISTRY_VERSION, ontodag.CONTRACT_VERSION


def version_fault(offer: Offer) -> str | None:
    """Why this node refuses `offer`'s version pins, or None (review item
    4, decided by Peter 2026-10-10): its registry or contract major differs
    from the ontodag this node runs, whose arithmetic and guarantees are not
    the ones the offer was written under. Matching, clearing's step 0 and a
    challenger's re-derivation all ask it. The offer is not touched: it
    stays in its book and matches here once its maker re-posts it under this
    major, so at a major the market splits by major until makers re-post
    and nodes upgrade. An offer that pins nothing is left to the pin rules
    of `_gates` (absent pins pass only under an unpinned catalogue)."""
    registry, contract = installed_versions()
    for what, pinned, here in (("registry", offer.registry_version, registry),
                               ("contract", offer.contract_version, contract)):
        if _major_skew(pinned, here):
            return (f"offer {offer.offer_id[:12]} pins ontodag's {what} major {major(pinned)} "
                    f"({pinned}) and this node runs {what} {here}, major {major(here)}: refused "
                    f"here; it stays in its book, and matches here once re-posted under "
                    f"{what} major {major(here)}")
    return None


def catalogue_fault(offer: Offer, ontology: Ontology) -> str | None:
    """Why this node refuses `offer`'s catalogue pin, or None (question 57,
    decided by Peter 2026-11-27): the root it pins is not the root of the
    catalogue judging it. A catalogue that moved may file a category where
    the offer's maker never saw it, so two offers written under one root
    are not paired under another, which the clearing contract already asks
    of every offer in a beat. Matching, clearing's step 0, the fold's
    re-check and a challenger's re-derivation all ask it. The offer is not
    touched: it stays in its book and matches here once its maker re-posts
    it under this catalogue, so at a catalogue move the market splits by
    root until makers re-post. An unpinned catalogue (development) takes
    only offers that pin nothing, as it takes only proposals that pin
    nothing.

    Not judged under the root it pins instead: a node that built the new
    default catalogue does not hold the old one, and every search would
    need an index per root."""
    here = ontology.root
    if offer.ontology_root == here:
        return None
    pinned = f"pins catalogue root {offer.ontology_root[:12]}…" if offer.ontology_root else "pins no catalogue"
    mine = f"is {here[:12]}…" if here else "is unpinned"
    return (f"offer {offer.offer_id[:12]} {pinned} and this node's catalogue {mine}: refused here; "
            f"it stays in its book, and matches here once re-posted under this catalogue")


def admits(accept, key: str, **reads) -> bool:
    """Does `accept` admit `key` as a third party on a leg — the resolver
    of its reservation (C4), the giver of a required leg? Never a party to
    the leg: the cheap formality that no puppet cost defeats (THREATS T16).
    A key named in `keys` is admitted; since 2026-09-29 (§7a) a key is
    admitted by property too — accredited under `roots`, a deposit at stake
    on its rulings, a clean record — through the reads a gate carries
    (`arbitrators.accept_faults`); a read that is missing admits nothing
    (U7)."""
    from .arbitrators import admits as by_property
    return by_property(accept, key, **reads)


def meets(mine: Offer, other: Offer, ontology: Ontology, *, taken=None, whole=None,
          reads: Reads | None = None, held=None, gate=None, legs_checked: bool = False) -> bool:
    """Does `other`'s declaration meet `mine`'s requirement (v5; admissibility
    by declaration, `P3-release-and-reclearing.md` §5d)? The witness type
    must be accepted, and the deposit's escrow be one of those my maker
    names, by address (question 68); and when the neutral point is above
    zero, `other` must carry a deposit whose category falls under one my
    maker accepts (the catalogue decides, one-way: the deposit fits within
    the acceptance), in that entry's unit, whose quantity *reserved for this
    fill* — the deposit × taken / whole for a give, the whole deposit for a
    want — covers my point at my price for that asset. Two conversions each
    inside one maker's scale, one comparison in the asset's unit (U14). A
    point with no acceptance can be met by nothing: fail closed (U7).
    `held` (offer id -> quantity the escrow contract holds, in the asset's
    unit; 2026-09-19) makes the chain the authority on a deposit that
    names an escrow: the declaration counts only up to what is held, so a
    bond declared and never funded meets nothing. And what is held counts
    only for a bond that names the escrow that was read (`reads.escrow`):
    one naming another escrow counts as nothing for this reader.

    v6 (2026-09-29): a `claim_period` is met by a give whose `claim_max`
    reaches it (plan A1's matched term; an undeclared maximum reaches
    nothing until the catalogue's default exists). A `resolvers`
    acceptance, on either side, is met when a resolver both sides admit
    exists (`arbitrators.resolver_of`: the give's `arbitrator`, then the
    keys either side names; by key or by property, §7a). A credential is
    checked by the gate (R4, below); a want's required legs by the composed
    leg that carries them (`check_composition` → `legs_faults`, D4), and
    anywhere else they refuse the leg (U7).

    R4 (2026-09-29): `counterparty` credentials are checked by `gate` (a
    `gate.CounterpartyGate`: the statements presented, the registers at their
    pinned roots, the clock) — every entry met by a statement passing the
    seven steps; no gate, no pass.

    `held` and `gate` are read from `reads` (`reads.Reads`)."""
    reads = reads_of(reads, held=held, gate=gate)
    held, gate = reads.held, reads.gate
    req = mine.requires
    if req is None or req.empty:
        return True
    if req.legs and not (legs_checked and mine.kind == WANT):
        return False                    # a want's legs are the composed leg's to check (D4)
    if req.counterparty:
        if gate is None:
            return False
        want = mine if mine.kind == WANT else other
        if gate.faults(mine, other, ontology, window=gate.window(want), taken=taken, whole=whole):
            return False
    if req.resolvers is not None:
        # the resolver both sides admit (§7a): the give's arbitrator, then
        # the keys either acceptance names — the same choice on every side
        from .arbitrators import resolver_of
        want_, give_ = (mine, other) if mine.kind == WANT else (other, mine)
        if give_.kind != GIVE or want_.kind != WANT:
            return False
        window = gate.window(want_) if gate is not None else None
        if resolver_of(want_, give_, gate=gate, ontology=ontology, window=window) is None:
            return False
    if req.claim_period and (other.kind != GIVE or other.v < 6 or other.claim_max < req.claim_period):
        return False
    if req.oracles and other.oracle not in accepted_types(req.oracles):
        return False                    # a door level stands for every type meeting it (R7)
    if req.point == 0:
        return True
    if other.kind != GIVE:
        return False                    # not a want's deposit: nothing funds or reserves one (question 59)
    bond = other.bond if other.v >= 5 else None
    if bond is None:
        return False
    if req.escrows and bond.escrow.lower() not in {e.lower() for e in req.escrows if is_address(e)}:
        # the deposit is in none of the escrows my maker accepts: in none
        # at all, or in one of the giver's own choosing. An entry that is
        # no address (the kind `contract`, in records of before question
        # 68) names no escrow, so a list of such is met by nothing (U7),
        # not even by a deposit that spells the same word
        return False
    qty = q(bond.asset.qty)
    if held is not None and bond.escrow:
        # what the escrow that was read holds behind this id is the
        # deposit's only if the bond names that escrow: it reserves for no
        # other bond, so anything paid in there stays the giver's to take
        # back (question 68)
        qty = min(qty, q(held.get(other.offer_id, 0))) if reads.holds_for(bond.escrow) else Fraction(0)
    share = qty if taken is None or q(whole) <= 0 else qty * q(taken) / q(whole)
    # v7 (C5): a claim on the fill pays at most the share less the deductible's
    share -= bond.deductible if taken is None or q(whole) <= 0 else bond.deductible_share(taken, whole)
    for acc in req.accepts:
        if acc.unit != bond.asset.unit:
            continue
        if not ontology.satisfies(bond.asset.concepts, acc.concepts):
            continue
        if share >= req.needed(acc):
            return True
    return False


def _gates(give: Offer, want: Offer, ontology: Ontology, *, now: int,
           quantity: bool = True, thing: Thing | None = None,
           reads: Reads = NO_READS, taken=None, legs_checked: bool = False) -> bool:
    """Everything `check_match` decides before meaning: kinds and makers,
    the record version, validity, quantity and unit (skipped for an
    operator give, which moves a lot rather than being one), pins.
    `thing` is the wanted thing when the want has parts (one gate per
    part); the want's one thing otherwise."""
    available, gate = reads.available, reads.gate
    if give.kind != GIVE or want.kind != WANT or give.maker == want.maker:
        return False
    if give.v < 3 or want.v < 3:
        return False                    # a retired v1/v2 offer: read, never matched
    if give.v >= 6 and give.underlying:
        # an option (C2): its underlying must hold what it promises — read
        # through the gate, which sees the book; no gate, no option (U7)
        if gate is None or gate.option_fault(give):
            return False
    # items (I1, I2): a whole id or nothing (the prefix stopgap's guard), and
    # one open claim per maker and item
    if not (well_formed(give.thing.concepts) and all(well_formed(p.concepts) for p in want.parts)):
        return False
    if gate is not None and gate.item_fault(give):
        return False
    # admissibility by declaration (v5, 2026-09-18): each side's requirement
    # of a counterparty — a bond floor, accepted witness types — must be met
    # by the other side's declaration; unmet is refused, fail closed (U7)
    # the give's deposit is reserved per fill: the share for what this leg
    # takes (the wanted quantity, an aggregated share, or — an operator's run,
    # a whole give — everything); the want is taken whole
    wanted = thing if thing is not None else (None if want.composed else want.thing)
    give_taken = taken if taken is not None else \
        (q(wanted.qty) if (quantity and wanted is not None) else q(give.thing.qty))
    if not meets(want, give, ontology, taken=give_taken, whole=q(give.thing.qty), reads=reads,
                 legs_checked=legs_checked):
        return False
    if not meets(give, want, ontology, reads=reads):
        return False
    if not (give.valid.is_open_at(now) and want.valid.is_open_at(now)):
        return False
    g = give.thing
    w = thing if thing is not None else (None if want.composed else want.thing)
    if w is None:
        return False                    # a composed want is met part by part
    if quantity:
        left = None if available is None else available.get(give.offer_id)
        if left is not None and gate is not None:
            left += gate.held_by(give.offer_id, want.maker)   # the holder's own hold (C2)
        if not g.takes(w.qty, left):    # within what is left, above the floor, on the step
            return False
        if g.unit != w.unit:
            return False
    # each offer is judged only under the catalogue root it pins (question
    # 57): that refuses the unpinned offer under a pinned catalogue (U10),
    # the pinned one under an unpinned catalogue, and two offers pinned
    # apart; agreeing with each other is not enough
    if give.ontology_root != ontology.root or want.ontology_root != ontology.root:
        return False
    if ontology.root:  # a pinned catalogue refuses offers without version pins (U10)
        for o in (give, want):
            if not (o.registry_version and o.contract_version):
                return False
    for g_pin, w_pin in ((give.registry_version, want.registry_version),
                         (give.contract_version, want.contract_version)):
        if bool(g_pin) != bool(w_pin):
            # mixed pinning: one side declares its ground, the other is
            # silent — agreement cannot be confirmed, so it is refused
            # (proof-fabric gate G2). Both-silent survives only under an
            # unpinned (development) catalogue, per the check above.
            return False
    if _major_skew(give.registry_version, want.registry_version) or \
            _major_skew(give.contract_version, want.contract_version):
        return False
    if version_fault(give) or version_fault(want):   # agreeing with each other is not enough
        return False
    return True


def check_match(give: Offer, want: Offer, ontology: Ontology, *, now: int,
                reads: Reads | None = None, available=None, held=None, gate=None) -> Match | None:
    """The exact pairwise check; returns a Match or None. A composed
    want is never met by one give: `check_parts`. `reads.available` maps
    offer ids to what fills have left of them (`OfferRegistry.availability`);
    None means the whole quantity."""
    reads = reads_of(reads, available=available, held=held, gate=gate)
    if want.composed or not _gates(give, want, ontology, now=now, reads=reads):
        return None
    if not ontology.satisfies(give.thing.concepts, want.thing.concepts):
        return None
    return Match(give=give, want=want)


@dataclass(frozen=True, slots=True)
class Leg:
    """One want satisfied by one or more gives — the hyperedge of
    `docs/plans/P2-loop-selection.md` §10/§11. A simple leg has one give
    (a `Match`); a composed leg has the give of the thing plus the
    operator gives that move it to the want's coordinates (the box at
    the shop plus the courier's run). One fill decision: all or none."""

    want: Offer
    gives: tuple[Offer, ...]
    #: An aggregated leg's shares (P2-loop-selection.md §10, the six lifters,
    #: 2026-09-14): what each give contributes to one want of one thing, the
    #: shares summing to the want's quantity. None for every other leg, whose
    #: quantities `taken` derives.
    quantities: tuple[Fraction, ...] | None = None

    @classmethod
    def from_match(cls, m: Match) -> "Leg":
        return cls(m.want, (m.give,))

    @property
    def parts(self) -> bool:
        """A leg of a composed want: give i serves part i."""
        return self.want.composed

    def taken(self, i: int) -> Fraction:
        """The quantity this leg takes from give `i`: a part's quantity
        for a composed want, the want's quantity for the thing of a simple
        or operator-composed leg, the whole run for an operator (it moves a
        lot rather than being one). What the fill records."""
        if self.quantities is not None:
            return self.quantities[i]
        if self.parts:
            return q(self.want.parts[i].qty)
        if i == 0:
            return q(self.want.thing.qty)
        return q(self.gives[i].thing.qty)

    def value_given(self, i: int) -> Fraction:
        """What give `i` is owed on its maker's scale: its unit price
        times the quantity taken."""
        return self.gives[i].unit_price * self.taken(i)

    @property
    def head(self) -> str:
        return self.want.maker

    @property
    def tails(self) -> tuple[str, ...]:
        return tuple(g.maker for g in self.gives)

    @property
    def offer_ids(self) -> tuple[str, ...]:
        return (*(g.offer_id for g in self.gives), self.want.offer_id)

    @property
    def simple(self) -> bool:
        return len(self.gives) == 1

    @property
    def key(self) -> str:
        """The sort key and the leg's identity under `loop_id`: the gives,
        the want, and for an aggregated leg the shares (the same gives split
        differently are a different clearing decision)."""
        base = f"{'+'.join(g.offer_id for g in self.gives)}>{self.want.offer_id}"
        if self.quantities is None:
            return base
        return base + "@" + ",".join(str(x) for x in self.quantities)


def check_composition(want: Offer, gives: Iterable[Offer], ontology: Ontology, *, now: int,
                      reads: Reads | None = None, available=None, held=None, gate=None) -> Leg | None:
    """The exact check of a composed leg (`P2-loop-selection.md` §10, the
    discovered form): the first give is the thing, every further give an
    operator — a give naming a category under `operator` (`transport`) and
    the two ends of a dimension it moves the thing along (`from`/`to` over
    geo). The thing must fit what the operator accepts — its argument, the
    operator's own want (`transport(small-item)`: the box goes, the piano
    does not; `Ontology.accepts`). Each operator's input must be comparable
    with the thing's coordinate as it stands (one contains the other, the
    handover rule), and its output replaces that coordinate; the thing so
    moved must then satisfy the want like any give. A thing that describes
    nothing (two places that share no point) composes into nothing, though
    moving it may leave neither place in what is checked last. Every give
    passes `check_match`'s gates against the want (an operator without the
    quantity gate: it moves a lot rather than being one, and is taken
    whole, so all of it must be left). Clearing re-runs this; nothing is
    trusted (U3)."""
    reads = reads_of(reads, available=available, held=held, gate=gate)
    gives = tuple(gives)
    if not gives:
        return None
    thing, operators = gives[0], gives[1:]
    if not _gates(thing, want, ontology, now=now, reads=reads, legs_checked=True):
        return None
    if not ontology.consistent(thing.thing.concepts):
        return None
    derived = list(thing.thing.concepts)
    for op in operators:
        if not _gates(op, want, ontology, now=now, quantity=False, reads=reads, legs_checked=True):
            return None
        # An operator's give is taken whole (`Leg.taken`), so the whole of
        # it must still be there: weighed against nothing, a run of ten
        # with three already booked was sold again as ten (the 2026-11
        # review's R2-16).
        left = None if reads.available is None else reads.available.get(op.offer_id)
        if left is not None and reads.gate is not None:
            left += reads.gate.held_by(op.offer_id, want.maker)    # the holder's own hold (C2)
        if not op.thing.takes(q(op.thing.qty), left):
            return None
        terms = [c for c in op.thing.concepts if ontology.operator_of(c)]
        if not terms:
            return None                # not an operator give
        if not ontology.accepts(thing.thing.concepts, terms):
            return None                # the operator does not take this thing
        if all(ontology.argument_only(ontology.operator_of(t)) for t in terms):
            continue                   # cover, an inspection: it attaches to the thing, moves nothing (D4)
        moves = ontology.ends(op.thing.concepts)
        if not moves:
            return None                # an operator that moves nothing and was not declared by its argument
        for base, in_term, out_term in moves:
            here = ontology.coordinate(derived, base)
            if here is None:
                return None            # the thing states no such coordinate
            start = ontology.bare(in_term)
            if not (ontology.covers(start, here) or ontology.covers(here, start)):
                return None            # the operator cannot pick it up there
            derived.remove(here)
            derived.append(ontology.bare(out_term))
    if not ontology.satisfies(derived, want.thing.concepts):
        return None
    if want.requires is not None and want.requires.legs and legs_faults(want, gives, ontology, reads=reads):
        return None
    return Leg(want, gives)


def legs_faults(want: Offer, gives, ontology: Ontology, *, reads: Reads | None = None,
                gate=None) -> list[str]:
    """Every `requires.legs` entry of `want` the leg's gives do not answer
    (D4): an operator give under the entry's category, whose argument
    accepts the thing (the composition already checked it), from a giver
    the entry's `accept` admits — never a party to the leg (E2's formality:
    an inspector is not the seller or the buyer) — by key, or by property
    through `gate` (§7a: accredited for the entry's category under a named
    root; the gate is `reads.gate`). Fail closed."""
    gate = reads_of(reads, gate=gate).gate
    gives = tuple(gives)
    thing, ops = gives[0], gives[1:]
    parties = (want.maker, thing.maker)
    window = gate.window(want) if gate is not None else None
    context = dict(parties=parties, requirer=want, ontology=ontology, gate=gate, window=window)
    out = []
    for entry in want.requires.legs:
        found = False
        for op in ops:
            heads = [h for h in (ontology.operator_of(c) for c in op.thing.concepts) if h]
            if any(h == entry.category or ontology.covers(entry.category, h) for h in heads) \
                    and admits(entry.accept, op.maker, category=entry.category, **context):
                found = True
                break
        if not found:
            out.append(f"no {entry.category} leg from a giver {want.maker} accepts")
    return out


INSPECT = "inspect"                     # the catalogue's inspection category (D4, E2)


def independence_faults(legs, ontology: Ontology, *, head: str = INSPECT) -> list[str]:
    """Inspector independence (E2, `commercial-practice-review.md`; plan D4):
    an inspection give — a composed give under the catalogue's `inspect` —
    is admissible only if its giver is neither the maker nor the wanter on
    any leg of the loop naming an item (`item(h)`) the inspected thing
    names, its own leg's want and thing included. The free formality: a
    seller inspecting its own car, or the buyer of it, is refused at
    clearing; since keys are free, the real mechanism is the wanter's
    `requires.legs` acceptance of inspectors by accreditation, deposit or
    a clean record (§7a), and what a false certificate forfeits. A thing
    that names no item has only its own leg to be independent of. A
    catalogue without `inspect` has no inspections."""
    if not ontology.known(head):
        return []
    from .items import ids
    legs = tuple(legs)
    names = [set(ids([c for g in leg.gives[:1] for c in g.thing.concepts]
                     + [c for p in leg.want.parts for c in p.concepts])) for leg in legs]
    out = []
    for i, leg in enumerate(legs):
        for op in leg.gives[1:]:
            heads = [h for h in (ontology.operator_of(c) for c in op.thing.concepts) if h]
            if not any(h == head or ontology.covers(head, h) for h in heads):
                continue
            key = op.maker.lower()
            for j, other in enumerate(legs):
                if j != i and not (names[i] & names[j]):
                    continue
                parties = {other.want.maker.lower(), other.gives[0].maker.lower()}
                if j != i:
                    parties |= {g.maker.lower() for g in other.gives}
                if key in parties:
                    what = "its own leg" if j == i else f"a leg on item {sorted(names[i] & names[j])[0][:12]}"
                    out.append(f"the inspector {op.maker} is a party to {what}")
                    break
    return out


def check_parts(want: Offer, gives: Iterable[Offer], ontology: Ontology, *, now: int,
                reads: Reads | None = None, available=None, held=None, gate=None) -> Leg | None:
    """The exact check of a composed want's leg (v4, `P2-loop-selection.md`
    §10's declared form): give `i` serves part `i` — the gates against
    that part (quantity on the give's step and floor, units, pins) and
    the containment `satisfies` — every give distinct, all or nothing.
    Clearing re-runs this (U3)."""
    reads = reads_of(reads, available=available, held=held, gate=gate)
    gives = tuple(gives)
    if not want.composed or len(gives) != len(want.parts):
        return None
    if len({g.offer_id for g in gives}) != len(gives):
        return None
    for g, part in zip(gives, want.parts):
        if not _gates(g, want, ontology, now=now, thing=part, reads=reads):
            return None
        if not ontology.satisfies(g.thing.concepts, part.concepts):
            return None
    return Leg(want, gives)


def check_aggregate(want: Offer, gives: Iterable[Offer], quantities: Iterable,
                    ontology: Ontology, *, now: int, reads: Reads | None = None,
                    available=None, held=None, gate=None) -> Leg | None:
    """The exact check of an aggregated leg (`P2-loop-selection.md` §10, the
    six lifters, 2026-09-14): one want of one thing met by several gives of
    it, each contributing a share — every give passes the gates against the
    want but for quantity, satisfies its concepts, has its unit, and may
    give its share (`Thing.takes`, within what is left of it); the shares
    sum to the want's quantity. Clearing re-runs this (U3)."""
    reads = reads_of(reads, available=available, held=held, gate=gate)
    available, gate = reads.available, reads.gate
    gives, quantities = tuple(gives), tuple(q(x) for x in quantities)
    if want.composed or len(gives) < 2 or len(gives) != len(quantities):
        return None
    if len({g.offer_id for g in gives}) != len(gives):
        return None
    if sum(quantities, Fraction(0)) != q(want.thing.qty):
        return None
    for g, share in zip(gives, quantities):
        if not _gates(g, want, ontology, now=now, quantity=False, taken=share, reads=reads):
            return None
        left = None if available is None else available.get(g.offer_id)
        if left is not None and gate is not None:
            left += gate.held_by(g.offer_id, want.maker)       # the holder's own hold (C2)
        if g.thing.unit != want.thing.unit or not g.thing.takes(share, left):
            return None
        if not ontology.satisfies(g.thing.concepts, want.thing.concepts):
            return None
    return Leg(want, gives, quantities)


def _index(ontology: Ontology, index):
    """The `DimensionIndex` a search asks: the caller's, built over the same
    catalogue — a solver builds one per step and hands it to all four
    searches — or a fresh one."""
    from .dimensions import DimensionIndex      # dimensions imports this module
    return index if index is not None else DimensionIndex(ontology)


def _filed(offers: list[Offer], index) -> dict[str, list[Offer]]:
    """Files every give of `offers` in `index`. Returns give id -> the gives
    filed under it, in `offers` order: one, unless `offers` repeats an offer.
    Only these are candidates — an index handed in may hold gives of other
    books — and a give ontodag refuses to file describes nothing, so no
    check passes it either."""
    filed: dict[str, list[Offer]] = {}
    for o in offers:
        if o.kind == GIVE and index.file(o):
            filed.setdefault(o.offer_id, []).append(o)
    return filed


def _in_id_order(filed: dict[str, list[Offer]], ids) -> list[Offer]:
    """The filed gives among `ids`, in id order: the order every search
    visits gives in (U6)."""
    return [g for oid in sorted(ids) for g in filed.get(oid, ())]


def aggregate_legs(offers: Iterable[Offer], ontology: Ontology, *, now: int,
                   reads: Reads | None = None, available=None, held=None, gate=None,
                   max_gives: int = 6, max_alternatives: int = 8, index=None,
                   budget: int = 10_000) -> Iterator[Leg]:
    """Baseline aggregation search: for every simple want no single give
    serves, the gives of its thing in id order — those the ontodag index
    holds inside its wanted cones (`DimensionIndex.candidates`), the only
    ones whose concepts can satisfy it — each contributing a share it may
    give — the most first (its whole remainder, or the largest multiple of
    its step within what the want still needs), then smaller multiples,
    never below its floor — depth-first until the shares sum to the want's
    quantity: the first such set, at most `max_gives` gives, checked
    exactly. Deterministic (U6) — the recall benchmark a smarter
    aggregating species must beat. `index`: a `DimensionIndex` to ask (a
    fresh one when None).

    The pool of gives is not bounded, so the search is: a branch is left
    when the gives still to come, taking as many as `max_gives` allows and
    all that is left of each, cannot reach the remainder (that cuts only
    branches with no set in them, so the first set found is the same), and
    each want's search ends after `budget` nodes with no leg. Without
    either, one want for 1000 kg beside thirty gives of 1 kg cost every
    solver pass ten seconds, and a hundred such gives hours (the 2026-11
    review's R1-4); the budget is for the want no pruning settles, steps of
    2 against a want of 7."""
    reads = reads_of(reads, available=available, held=held, gate=gate)
    available = reads.available
    offers = list(offers)
    index = _index(ontology, index)
    filed = _filed(offers, index)
    for w in sorted((o for o in offers if o.kind == WANT and not o.composed),
                    key=lambda o: o.offer_id):
        gives = _in_id_order(filed, index.candidates(w))
        if any(check_match(g, w, ontology, now=now, reads=reads) for g in gives):
            continue                   # one give reaches: nothing to add up
        pool = [g for g in gives
                if _gates(g, w, ontology, now=now, quantity=False, reads=reads)
                and g.thing.unit == w.thing.unit
                and ontology.satisfies(g.thing.concepts, w.thing.concepts)]
        need = q(w.thing.qty)
        # most[i][k]: the most that k of the gives from pool[i] on could add
        whole = [q(g.thing.qty) if available is None else
                 min(q(g.thing.qty), available.get(g.offer_id, q(g.thing.qty))) for g in pool]
        most: list[list[Fraction]] = [[Fraction(0)] * (max_gives + 1) for _ in range(len(pool) + 1)]
        top: list[Fraction] = []
        for i in range(len(pool) - 1, -1, -1):
            top = sorted(top + [whole[i]], reverse=True)[:max_gives]
            for k in range(1, max_gives + 1):
                most[i][k] = sum(top[:k], Fraction(0))
        nodes = [budget]

        def shares(g: Offer, r: Fraction) -> list[Fraction]:
            """What `g` may contribute towards `r`, largest first: its whole
            remainder or the multiples of its step within `r` (at most
            `max_alternatives`), each above its floor."""
            left = q(g.thing.qty) if available is None else \
                min(q(g.thing.qty), available.get(g.offer_id, q(g.thing.qty)))
            cap = min(left, r)
            s = q(g.thing.step)
            if s == 0:
                return [cap] if cap > 0 and g.thing.takes(cap, left) else []
            out, t, n = [], (cap // s) * s, 0
            while t > 0 and n < max_alternatives:
                if g.thing.takes(t, left):
                    out.append(t)
                    n += 1
                t -= s
            return out

        def dfs(start: int, r: Fraction, chosen: list, taken: list):
            if r == 0:
                return chosen, taken
            if len(chosen) >= max_gives or most[start][max_gives - len(chosen)] < r:
                return None
            nodes[0] -= 1
            if nodes[0] < 0:
                return None
            for i in range(start, len(pool)):
                for t in shares(pool[i], r):
                    found = dfs(i + 1, r - t, chosen + [pool[i]], taken + [t])
                    if found is not None:
                        return found
                    if nodes[0] < 0:
                        return None
            return None

        found = dfs(0, need, [], [])
        if found is not None and len(found[0]) >= 2:
            leg = check_aggregate(w, found[0], found[1], ontology, now=now, reads=reads)
            if leg is not None:
                yield leg


def parts_legs(offers: Iterable[Offer], ontology: Ontology, *, now: int, limit: int = 64,
               reads: Reads | None = None, available=None, held=None, gate=None,
               index=None) -> Iterator[Leg]:
    """Baseline search for composed wants: per part the gives that serve it
    — asked of the ontodag index part by part, then checked — then every
    combination of distinct gives (at most `limit` per want, deterministic
    order) checked exactly. `index`: as for `aggregate_legs`."""
    from itertools import product as _product
    reads = reads_of(reads, available=available, held=held, gate=gate)
    offers = list(offers)
    index = _index(ontology, index)
    filed = _filed(offers, index)
    for w in sorted((o for o in offers if o.kind == WANT and o.composed),
                    key=lambda o: o.offer_id):
        per_part = [[g for g in _in_id_order(filed, index.candidates(w, part))
                     if _gates(g, w, ontology, now=now, thing=part, reads=reads)
                     and ontology.satisfies(g.thing.concepts, part.concepts)]
                    for part in w.parts]
        found = 0
        for combo in _product(*per_part):
            if len({g.offer_id for g in combo}) != len(combo):
                continue
            leg = check_parts(w, combo, ontology, now=now, reads=reads)
            if leg is not None:
                yield leg
                found += 1
                if found >= limit:
                    break


def composed_legs(offers: Iterable[Offer], ontology: Ontology, *, now: int, max_hops: int = 2,
                  reads: Reads | None = None, available=None, held=None, gate=None,
                  index=None) -> Iterator[Leg]:
    """Baseline composition search: every want × every thing-give that does
    not already satisfy it × every chain of up to `max_hops` distinct
    operator gives, checked exactly — an operator is composed only where it
    is needed (a lesson at the door already serves a want anywhere in the
    city; moving it is not a leg), and a chain only where a shorter one
    does not reach (one courier who goes the whole way is not also
    proposed as two). Two couriers of one packet — shop to hub, hub to
    door — are a two-hop leg; the intermediate coordinate is where the
    first operator puts the thing down and the second picks it up
    (`P2-loop-selection.md` §10's open problem, closed for fixed hops).

    The thing-gives a want is tried with are those the ontodag index holds
    inside its wanted cones: moving a thing changes where it is, never what
    it is. One exception keeps the search exact: a wanted term an
    operator's output coordinate lies under (a place filed under a category
    as well as under its rectangle) may be answered by the move rather than by
    the thing, so it is left out of that want's query. Polynomial in the
    book with the exponent `max_hops`, which the baseline accepts as the
    recall benchmark composing species must beat. Deterministic order.
    `index`: as for `aggregate_legs`."""
    from itertools import permutations
    reads = reads_of(reads, available=available, held=held, gate=gate)
    offers = list(offers)
    gives = sorted((o for o in offers if o.kind == GIVE), key=lambda o: o.offer_id)
    wants = sorted((o for o in offers if o.kind == WANT and not o.composed),
                   key=lambda o: o.offer_id)
    ops = [g for g in gives
           if any(ontology.operator_of(c) for c in g.thing.concepts)
           and (ontology.ends(g.thing.concepts)
                or all(ontology.argument_only(ontology.operator_of(c))
                       for c in g.thing.concepts if ontology.operator_of(c)))]
    if not ops:
        return
    index = _index(ontology, index)
    filed = _filed(offers, index)
    op_ids = {g.offer_id for g in ops}
    outputs = sorted({ontology.bare(out) for g in ops for _, _, out in ontology.ends(g.thing.concepts)})
    moved: dict[str, bool] = {}

    def answered_by_a_move(term: str) -> bool:
        if term not in moved:
            moved[term] = any(ontology.covers(term, c) for c in outputs)
        return moved[term]

    for w in wants:
        terms = index.query(w.thing)
        if terms is None:
            continue                   # unknown wanted vocabulary: nothing serves it, moved or not
        cone = index.cone(w, [t for t in terms if not answered_by_a_move(t)])
        for thing in _in_id_order(filed, cone):
            if thing.offer_id in op_ids:
                continue
            if check_match(thing, w, ontology, now=now, reads=reads) is not None:
                continue           # the thing already reaches: no operator needed
            reached = False
            for hops in range(1, max_hops + 1):
                if reached:
                    break          # a shorter chain reaches: no longer one
                for chain in permutations(ops, hops):
                    leg = check_composition(w, (thing, *chain), ontology, now=now, reads=reads)
                    if leg is not None:
                        reached = True
                        yield leg


def candidate_matches(offers: Iterable[Offer], ontology: Ontology, *, now: int,
                      reads: Reads | None = None, available=None, held=None,
                      gate=None, index=None) -> Iterator[Match]:
    """All feasible handoffs among `offers`: for each want, the gives the
    ontodag index holds inside every wanted cone (`DimensionIndex`, one
    `get` per want, the want's conjunction as the query), each checked
    exactly (`check_match`, with the reads). The one candidate engine (the
    2026-10 review's item 2, decided by Peter 2026-10-10): recall-exact,
    since a give outside a wanted cone cannot satisfy the want, and yielded
    in the order the give × want product yields them (gives in `offers`
    order, then wants), so a caller keeping the first of equal edges keeps
    the same one. The product itself stays only as the tests' oracle
    (`tests/oracle.py`). `index`: as for `aggregate_legs`."""
    reads = reads_of(reads, available=available, held=held, gate=gate)
    offers = list(offers)
    index = _index(ontology, index)
    at: dict[str, list[tuple[int, Offer]]] = {}
    for i, o in enumerate(offers):
        if o.kind == GIVE and index.file(o):
            at.setdefault(o.offer_id, []).append((i, o))
    found = []
    for j, w in enumerate(offers):
        if w.kind != WANT or w.composed:
            continue
        for oid in index.candidates(w):
            for i, g in at.get(oid, ()):
                m = check_match(g, w, ontology, now=now, reads=reads)
                if m is not None:
                    found.append((i, j, m))
    found.sort(key=lambda f: (f[0], f[1]))
    for _, _, m in found:
        yield m
