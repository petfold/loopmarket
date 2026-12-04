# loopmarket — Reference Manual

*The public API, record formats, keyspace, and invariants, precisely.
Tutorial: [USER-GUIDE.md](USER-GUIDE.md). Rationale:
[ARCHITECTURE.md](../ARCHITECTURE.md). Working rules and roadmap:
[CLAUDE.md](../CLAUDE.md).*

Floors: Python ≥ 3.11, `ontodag` 0.35 (≥ 0.35.0, < 0.36.0), `recordstore` ≥ 0.26.0.
Extras: `[swarm]` = `recordstore[bee,feeds]` (Bee blobs + signed feeds),
`[sig]` = `swarmfs[feeds]`, `eth-hash`, `coincurve`, `cryptography` (detached
signatures; sealed handoffs, notices and case records), `[chain]` = `web3`
(the contracts on Gnosis: announcements, beats, the escrow), `[evm]` =
`web3`, `py-solc-x`, `eth-tester` (compiling the contracts, a local EVM),
`[test]` = pytest.

## 0. Conventions

- **Names are identity at public boundaries.** Wherever the API takes a
  concept or maker, a plain string is accepted; catalogue queries take
  category names, not objects.
- **Stores are duck-typed.** `OfferRegistry` and `Aggregator` accept
  anything with the `RecordStore` surface (`put/get/contains/items/keys/
  commit/root/blobs`, classmethods `at`/`merge`); `recordstore.RecordStore`
  over any `BytesStore` is the reference implementation, `swarm_store`
  the network-backed one.
- **Determinism guarantees**: equal offer content ⇒ equal `offer_id`;
  equal book content ⇒ equal root; the same book yields the same loop on
  every replica (U6); aggregators that saw the same inputs produce
  byte-identical manifests in any fold order.
- **Fail closed**: unknown vocabulary never matches (U7); unknown record
  versions raise; unverifiable signatures, oracles, and pins refuse.
- **Vocabulary**: prose says *personal scale* (a personal numeraire); the
  record encoding calls it the maker's personal token (`Tokens`). Nothing
  is ever held or transferred; scale amounts exist to cancel in-loop.

---

## 1. `loopmarket.schema` — the offer form

### `TimeWindow(start: int, end: int | None = None)`
Frozen. A half-open interval `[start, end)` in unix seconds (UTC).
Raises `ValueError` unless `end > start`.

| member | meaning |
|---|---|
| `.contains(other)` | fits-within: `other` entirely inside `self` |
| `.overlaps(other)` | non-empty intersection |
| `.intersection(other)` | `TimeWindow` or `None` |
| `.is_open_at(t)` | `start <= t < end`; `end=None` is open-ended — stands until withdrawn (v3 records only) |
| `.to_record()` | `[start, end]` (`end` may be `null`) |

### `GeoDisc(lat: float, lon: float, radius_m: float)`
Frozen. A disc on the sphere: the `where` of a v1/v2 record, kept so that
old records read back to their bytes. No offer is made with one and
nothing matches on one (v1/v2 offers are retired, the 2026-10 review's
item 12): since the v3 record a place is a rectangle or region term in
the conjunction, and `geo(LAT,LON±RADIUS)` is the square that holds a
disc. Raises `ValueError` for out-of-range centre or
negative radius. `.to_record()` → `[lat, lon, radius_m]`.

### `q(x) -> Fraction` / `rat(x) -> str` / `exact(text) -> Fraction`
Exact numbers (invariant U9, the v4 record, 2026-09-14). `q` reads an int
or `Fraction` as is, a string as the decimal or `n/d` it spells, a float as
the shortest decimal that prints it (`99.99` is 9999/100); `rat` writes the
one v4 spelling, `n/d` reduced or `n` alone. Everything clearing
re-verifies goes through `q`; the solver's `-log` search may still float.
`q` is for what a person types (a decimal, an exponent, digit groups) and
refuses an exponent beyond 4300 however it is grouped. `exact` reads a
record's number: `n` or `n/d` in ASCII digits, the spelling `rat` writes,
at most 4300 digits a side, and `ValueError` for anything else. A v4+
record is read with `exact`, so a stranger's number costs its length to
read. `sig(x, digits=4)` and `fixed(x, places=2)` print an exact number
for a person as `%.4g` and `%.2f` would, reckoned in integers: a rate or
a surplus may be far beyond what a float holds, and `float()` of one
raises.

### `Thing(concepts, qty=1, unit="unit", divisible=None, step=None, min=0)`
Frozen. A conjunction of catalogue category names plus quantity.
`concepts` is normalized to a sorted, deduplicated tuple (order never
matters to identity); the spelling of each term is the caller's — the CLI
stores the catalogue's canonical spelling (`surface.elaborate`). Numbers
may be ints, `Fraction`s, floats or spelled strings; a string is read by
`q` at construction. `step` is the granularity a fill must be a multiple
of: `0` continuous, the whole `qty` indivisible (the default), `1` whole
apples out of a thousand, `25` for 25 kg sacks; `divisible` is the v1–v3
field and a shorthand (`True` is `step=0`, `False` `step=qty`) and is
derived from `step`. `min` is the give-side floor, the least one fill may
take (0: none), a multiple of `step`. `.takes(qty, available=None)` is the
matching rule: within `available` (the whole quantity when not given), not below `min`, a positive multiple of `step`;
`.exhausted(available)` says what is left is too little for any fill
(nothing, below the floor, or under one step). Raises
`ValueError` on empty concepts, a concept or unit that is not text or
holds a control character (a tab, a newline, an escape, a line
separator), concepts that total more than `MAX_DESCRIPTION` characters
(512, below), non-positive qty, a step or floor outside
`[0, qty]`, a floor off the step, or `divisible` disagreeing with `step`.
`.to_record(v)`: v1–v3 `{"concepts","qty","unit","divisible"}` with the
numbers as stored; v4 `{"concepts","qty","unit","step","min"}` with `rat`
strings.

`schema.MAX_DESCRIPTION = 512` is the most characters one description
may hold: the concepts of one thing in total (each part of a `Parts` is
a thing, and so is a bond's asset), and likewise an `Acceptance`'s
categories, a `Credential`'s or a `RequiredLeg`'s category and a
`Statement`'s. The catalogue compares a description's constraints with
each other, so the cost of a matching pass grows much faster than the
description, and one well-formed record of a few kilobytes cost every
reader's every pass a quarter of a minute (the 2026-11 review's question
63). The constructors refuse a longer one with `ValueError`, and so a
record that holds one is not read. A protocol number: every reader
shares it, and a release raises it.

### `Parts(parts: tuple[Thing, ...])`
Frozen. A composed want: at least two things wanted together, all or
nothing, one price for the lot (`P2-loop-selection.md` §10, `cli.md` §13;
v4). Want side only. Each part is served by its own give and the fill
names which.

### `Tokens(issuer: str, amount)`
Frozen. An amount on the maker's personal scale (int, `Fraction`, float or
spelled string). Raises `ValueError` unless `amount > 0`. `.to_record(v)`:
the stored number for v1–v3, a `rat` string for v4.

### `Offer(...)` — frozen; the one uniform intention

```
Offer(maker, gives, wants, valid, service=None, where=None,
      ontology_root="", bond=0.0, oracle="countersign", arbitrator="",
      requires=None, nonce=<auto: unix ms>, registry_version="", contract_version="",
      claim_max=0, underlying="", exercise=None, v=4)
```

`v` is 3 to 7. v1 and v2 offers are retired: `Offer.from_record` makes
them from old records (their ids stand, U2), and constructing one, or a
later offer with `service` or `where`, raises `ValueError` naming the
`geo(...)` and `time(...)` terms that say the same thing.

v5 (2026-09-18/19, admissibility by declaration): `bond` is a `Bond(asset:
Thing, value, escrow)` — a deposit worth `value` on the giver's scale, held
by the escrow contract at `escrow`, reserved per fill as bond × taken /
quantity (`Bond.reserved`) — and `requires` a `Requires(point, ladder,
accepts, oracles, escrows)`: the neutral point on a no-show on the maker's
scale, the cancellation ladder `((lead_seconds, amount), ...)` descending
to 0 (`.at(lead)` linear), the `Acceptance(concepts, unit, price)` entries
naming the asset categories accepted as compensation each at the maker's
price per unit, the witness types accepted, and the escrows accepted,
each by its address (empty: any escrow; an entry that is no address, as
the word `contract` in a record of before 2026-12-04, names no escrow
and is met by no deposit). A requirement or a deposit makes the offer
v5; v4 re-encodes byte for byte.

v6 (2026-09-29, R1): `Requires` gains `counterparty` (a tuple of
`Credential(category, kinds, min_bond=0, roots=(), max_root_age=0)` — what
the other side must present, checked by the counterparty gate), `legs`
(`RequiredLeg(category, accept)`: an operator give under `category` from a
giver `accept` admits, composed with the thing — cover, an inspection),
`resolvers` (an `Accept(keys=(), roots=(), min_deposit=0, clean_for=0,
issuance=())`: the resolvers this offer accepts — by key, or since
2026-09-29 by property (`arbitrators.py`: every rung that can rule
accredited under a named root as an `arbitrator`, at least `min_deposit` on
the requirer's scale at stake on a reversed ruling, no reversal within
`clean_for` on a record at least that long; `issuance` not read yet), on
either side, the leg's resolver the first candidate both admit) and `claim_period` (seconds: the claim period a want asks of a
give's deposit); the offer gains `claim_max` (a give's longest claim
period), `underlying` and `exercise` (an option: the id of the plain offer
it holds and its `TimeWindow`, given together). Any of them makes the
offer v6; every requirement the build cannot check fails closed (U7), and
`tests/test_v6_record.py` pins a v4/v5 corpus's ids.

v7 (2026-09-29, C5): `Bond(asset, value, escrow, deductible=0)` — the
deductible an amount of the deposit's own asset for the give's whole
quantity (`deductible_share(taken, whole)`, its share for a fill),
`0 <= deductible < asset.qty`; a ruled claim pays at most the reserved
share less the deductible's, and a deposit counts against a wanter's point
only up to that. A deductible is the only v7 form.

### `Statement(subject, category, issuer, kind, as_of, until, evidence, path, paid_by, deposit=None, scheme="", issuance="", v=1)` — frozen

The one shape the counterparty gate reads (R1/R2): a claim about the key
`subject` in `category`, by `issuer`, of a `kind` in `STATEMENT_KINDS`
(`"self-bonded"`, `"attested"`, …), valid `as_of`..`until`, with its
`evidence` reference, the accreditation `path` from the issuer up to a
trust root, who paid (`PAID_BY`), and optionally the `(offer id, escrow)`
of a deposit that backs it. Content addressed: `.statement_id` is the
SHA-256 of `canonical_bytes()`. Presented in the subject's own book as
`cred/<subject>/<statement id>` (`OfferRegistry.present`).

Validation (`ValueError`): exactly one of `gives`/`wants` is a `Thing`
(or, on the want side of a v4 record, `Parts`) and one a `Tokens` whose
`issuer == maker` (invariant U1); `bond >= 0` (v<5) or a `Bond` (v5+); `v` from 3
to 7, or 1 and 2 when read by `from_record`; an option names both its
`underlying` (a 64-hex id) and its `exercise`; v1 records carry no
registry/contract pins; parts, a `step` other than 0 or the whole
quantity, and a floor are v4 forms.

| member | meaning |
|---|---|
| `.kind` | `"give"` (gives a Thing) or `"want"` (wants one); constants `GIVE`, `WANT` |
| `.thing` / `.tokens` | the respective side (`.thing` raises for a composed want) |
| `.composed` / `.parts` | a want of several parts; the things this offer is about — one for a give or a simple want, several for a composed want |
| `.amount` / `.unit_price` | the price of the lot, exact; scale units per thing-unit, exact (`Fraction`; not for a composed want) |
| `.to_record()` | dict, **in the offer's native version** (a v1 offer re-encodes as v1 — version is identity, U2) |
| `Offer.from_record(rec)` | classmethod; dispatches on `rec["v"]`; the one way a v1 or v2 offer is made. **Raises `ValueError`, and nothing else, for every record it does not read**: an unknown version, a missing field, a field of another type than the code reads it as (text for the names, whole numbers within 64 bits for the nonce and the times, `exact` numbers from v4, JSON numbers before), a name with a control character, a description over `MAX_DESCRIPTION` characters (a thing's concepts in total, an acceptance's categories, a credential's or a required leg's category), and a record that is not the canonical bytes of the offer it reads as (a field left out for its default, a key the version does not define, a number or a list spelled another way). What it returns re-encodes to `rec` byte for byte, so a book never holds under `offer/<id>` bytes that do not hash to `<id>` |
| `.canonical_bytes()` | recordstore canonical JSON of `to_record()` |
| `.offer_id` | SHA-256 hex of `canonical_bytes()` — the content address |

`bond`, `oracle`, `arbitrator` are carried in identity from day one; since
v5 a maker's *requirement* of them is enforced (`matching.meets`, the
contract's verifier), and since 2026-09-19 a deposit naming an escrow
counts only up to what the contract holds (`meets(held=)`), and only in
the escrow that was read (`Reads.escrow`, question 68).

### `give(maker, thing, amount, *, valid, **kw) -> Offer`
### `want(maker, thing, amount, *, valid, **kw) -> Offer`
`thing` is a `Thing`, or on a want `Parts`.
The current record by default — v4, or the version its fields need: a
`requires` or a `Bond` deposit v5, a v6 requirement field, `claim_max`
or an option v6, a deductible v7 — unless `v=` says otherwise (3 to 7).
`service=`, `where=`, `v=1` and `v=2` raise `ValueError` naming the terms
that say the same thing: the square holding the disc, in ontodag's
canonical bounds, and the window's seconds as a `time` term.
Convenience constructors; `**kw` passes through (`nonce=`, pins, etc.).
Splat `**Ontology.pins` to pin the catalogue.

Order-book synonyms, kept indefinitely: `ask = give`, `bid = want`
(functions), `ASK = GIVE`, `BID = WANT` (constants), and `Match.ask` /
`Match.bid` (properties aliasing `Match.give` / `Match.want`).

---

## 2. Places: ontodag's rectangles

A `geo` value is ontodag's (its questions 29 and 30, registry 5.0): a
rectangle in degrees with exact bounds, latitude first, written as bounds
(`geo(41.85..41.95,12.4..12.6)`), as a position (`geo(41.90,12.50)`, the
rectangle its written precision covers) or as a square around one
(`geo(41.90,12.50+-5km)`, the size either way, or `±`), turned
into bounds when the term is read. loopmarket has no geometry of its own:
a coordinate literal at the prompt is that parameter typed bare
(`41.90,12.50+-5km`), and `cli.coords(text)` checks one — it names the fix
for the spelling taken before, `LAT,LON,RADIUS`, and leaves the rest to
ontodag. Handover places match when one rectangle contains the other, so
two squares that only partly overlap do not match.

---

## 3. `loopmarket.ontology` — the catalogue facade

### `Ontology(dag: OntoDAG | None = None)`

| member | meaning |
|---|---|
| `.load({sub: [supers, ...]})` | bulk, order-independent declaration; returns self |
| `.known(concept)` | vocabulary membership: a node, or a parametric term of a declared head the DAG can order — incl. a role term naming a place, region or floor node (ontodag #15); a name outside the head's dimension fails closed |
| `.covers(wanted, offered)` | `offered` fits within `wanted` (equal or descendant); **False for unknown names** (U7) |
| `.satisfies(offered, wanted)` | every wanted term answered: a category or descriptive term by an offered concept that fits within it (the want is the wider cone); a **handover coordinate** — a bare geo/time term or a term of a role under a marked dimension — by an offered coordinate of the same head that fits within it *or contains it*; an **operator term** (`transport(bicycle)`, a category under `operator`) by an offered operator term whose category fits within it and whose argument — the operator's own want — contains the wanted argument constraint by constraint (`bicycle ⊑ small-item`; an offered constraint the want does not answer refuses); an operator term whose argument the catalogue cannot read (`transport(unicorn)`) is met by nothing and meets nothing (U7); a head the want does not name constrains nothing; a conjunction with provably disjoint same-head terms describes nothing, on either side |
| `.consistent(concepts)` | can the conjunction be held at all: `False` when two coordinates of one head, or two same-head descriptive terms, provably share no point (ontodag's `overlaps`; a pair it cannot compare fails closed) — such a conjunction describes nothing, ontodag refuses to file it, and `satisfies` and `check_composition` (of the thing it moves) match it against nothing |
| `.declare_roles({head: base})` | seed convenience: put each head under its base dimension head — a role of that dimension, whose parameters may name its nodes (ontodag #15); a catalogue write. |
| `.declare_handover(heads)` | mark base dimension heads (`geo`, `time`) as handover coordinates under the `handover` marker; roles under them inherit it; prelude adopted on demand |
| `.declare_descriptive(heads)` | opt a geo/time head out (`made_in`, `made`) under the `descriptive` marker: its terms describe the thing and match one-way |
| `.handover_class(concept)` / `.handover_heads()` | the head whose coordinate a term states (`None` for categories and descriptive terms; a bare place node states `geo`'s); the marked base heads |
| `.declare_operator({category: (input_head, output_head)})` | `{"transport": ("from", "to"), "storage": ("depart", "arrive")}`: the category under the `operator` marker (created if absent), the two ends — roles of one dimension — under `operator-input`/`operator-output`; a give naming the category and both ends moves a thing along that dimension (composition, `P2-loop-selection.md` §10); the category's parenthesised argument is what it accepts. 0.5.0's `{base: (in, out)}` shape raises |
| `.operator_of(term)` / `.argument(term)` | the operator category a term names (`transport(bicycle)` and bare `transport` → `transport`; None otherwise); the constraints of its argument in ontodag's canonical spelling (`transport(small-item mass(..8000g))` → `("mass(..8kg)", "small-item")`; bare → `()`; a term the catalogue refuses → `()`, and `known` is False) — the term is ontodag's graph kind (#19, 0.26.1) |
| `.ends(concepts)` / `.accepts(concepts, operator_terms)` | the moves an operator give states, `[(base, input_term, output_term)]`; whether a thing fits every constraint of the operator terms' arguments (the payload check of `check_composition`; a term whose argument the catalogue cannot read accepts nothing, U7) |
| `.base_head(head)` / `.coordinate(concepts, base)` / `.bare(term)` | a role's base head; the bare coordinate of `base` a conjunction states; a role term respelled as the bare coordinate it denotes (`to(47..48,13..14)` → `geo(47..48,13..14)`; `from(shop)` → `shop`; `depart(2026-10-05)` → `time(2026-10-05)`) |
| `.is_geo_role(head)` / `.geo_term(head, value)` | whether a head is a role of `geo`, in which a word names a filed place; `head`'s term for a geo value (`from(47..48,13..14)` in a role, `geo(47..48,13..14)` under `geo`) |
| `.declare_place(name, where, *, address="", adopted=None)` | the write `loop place` makes: `name` under `geo(where)`, `where` any parameter `geo` takes; ontodag's prelude adopted first where `geo` is not a rectangle head (`adopted()` called to say so; a store from before registry 5.0 is refused there, naming its migration); `address` kept on the node as settlement text |
| `.head_kind(head)` | the registry kind a declared head orders values by, else `None` |
| `.root` | canonical root of the last committed state, `''` if in-memory/uncommitted |
| `.pins` | `{"ontology_root", "registry_version", "contract_version"}` — splat into `give`/`want` (U10) |
| `Ontology.persistent(record_store)` | classmethod; an `EagerOntoDAG`-backed catalogue with committable roots |
| `.commit()` | commit, return the root; `TypeError` on in-memory catalogues |

---

## 4. `loopmarket.registry` — the book

Key prefixes (module constants): `OFFER="offer/"`, `SIG="sig/"`,
`WITHDRAW="withdraw/"`, `FILL="fill/"`, `LOOP="loop/"`, and the sidecars
`HANDOFF`, `CRED`, `NOTICE`, `CURE`, `OPTION`, `EXERCISE`, `ITEM`, `KEY`,
`CASE` (§12).

### `OfferRegistry(store, *, chain_fills=None)`

`chain_fills`, where a chain is configured, is the fill authority (review
item 9, decided by Peter 2026-10-10): offer id → what finalized beats
recorded as taken (`BeatClient.filled`). With it, `taken`, `is_filled`,
`available`, `availability` and `offers()` read the chain, and the
book's `fill/` records hide nothing — anyone may announce a clearing
book, while the contract records a fill only for a beat that survived its
window and cancels a beat that would overfill. Each offer is asked once
per registry, and a snapshot keeps the authority. The records stay the
book's account of which loop took what (`loop_of`, `loops_of`, U11).
Give it to a registry that is read, never to the book a clearing writes:
a clearing must refuse what its own book filled. `taken_on_chain(offer,
chain_fills)` is the one reading of the chain's fills, for this registry,
the solver, the clearing and the challenger: a give's quantity taken, and
a want filled whole (the chain records 1/1 against a want, whatever its
quantity).

Writing:

| member | meaning |
|---|---|
| `.publish(offer) -> offer_id` | store the offer record (nothing else — there is no index in the book) |
| `.publish_many(offers) -> [ids]` | |
| `.withdraw(offer_id)` | monotone tombstone; survives merges; `KeyError` if the offer isn't in this book; re-publishing identical content does not un-withdraw |
| `.absorb(other, *, clearing=True)` | re-assert another book's entire content as this writer's base; canonical addressing makes the re-commit reproduce the source root (clone verification). O(book). `clearing=False` leaves out `CLEARING_KEYSPACES` (`fill/`, `loop/`, `option/`, `exercise/`, `item/`): under a chain a proposer takes the makers' speech alone (question 25) |
| `.attach_signature(offer_id, sig_hex, *, recover=None)` | store a detached signature; `ValueError` unless it recovers to the offer's maker; needs `[sig]`, unless `recover(offer_id, sig_hex)` (the address a signature recovers to) comes from elsewhere, as the page's does |
| `.mark_filled(fills, loop_id, loop_record, extra=None)` | clearing's stroke: fills (whole, or per loop for a divisible give taken in part) + the loop record + `extra` records (holds, exercises, item claims) under one commit; **no wall clock** — a pure function of the decision |
| `.publish_contact_card(address, sig_hex)` | `key/<address>`: a signature over sha256(`b"loopmarket contact card\n"` + address) from which anyone recovers the key's public key (`sigs.sign_contact_card`) — how a key with no signed offer, an arbitrator, is sealed to |
| `.write_case(loop_id, offer_id, kind, side) -> key` | a sealed claim, answer or ruling (`case.sealed`) at `case/<loop>/<offer>/<kind>/<to>/<writer>`; the fold admits it only as its writer's speech under its writer's key |
| `.commit(*, reconcile=True) -> root` | land staged changes; reconciled commits three-way-merge with concurrent writers under `or_set_resolver`, then run `verify_loop_atomicity` |

Reading:

| member | meaning |
|---|---|
| `.snapshot() -> (root, frozen OfferRegistry)` | the unit a solver works against (U4) |
| `.get(offer_id) -> Offer` | `KeyError` if absent |
| `.is_filled(offer_id)` / `.is_withdrawn(offer_id)` | |
| `.signature(offer_id) -> str | None` | |
| `.loop_legs(loop_id) -> tuple[LegRecord, ...]` | the legs of a loop as this book's `loop/` record names them; none when the book holds no such record |
| `.loop_of(offer_id) -> str | None` / `.loops_of(offer_id)` | the loop that filled the offer whole; every loop with a fill on it (a divisible give taken in part) |
| `.taken(offer_id)` / `.availability(offers, now=None)` | what the fills have taken; `{offer id: available}` for many — what the solver passes as `available=` |
| `.contact_card(address)` / `.case_record(loop_id, offer_id, kind, to, writer)` / `.cases()` | read the `key/` and `case/` sidecars (a case record by its writer, the party a reader expects); `cases()` yields `(loop, offer, kind, record)` |
| `.notice(loop_id, offer_id, writer)` / `.cure(loop_id, offer_id, writer)` | read one writer's notice or cure: a reader names the party it expects (the leg's wanter, its giver), so a stranger's record is never read |
| `.exercise_records(offer_id, holder, taken, now, loop_id)` | the records an exercise writes with its fill: what it took of the holder's holds |
| `.attach_handoff(loop_id, offer_id, record, *, fold=None)` | store a sealed handoff (`handoff.seal` + `from`/`to`) beside my *filled* offer, `handoff/<loop_id>/<offer_id>`; the fill is checked against `fold` (the clearing book) when given; `ValueError` otherwise |
| `.handoff(loop_id, offer_id) -> dict | None`, `.handoffs()` | read the sidecars |
| `.present(statement, presentation=None) -> statement_id` | a statement about a key, `cred/<subject>/<id>` (R2); the fold admits it only in its subject's own book |
| `.statements(subject=None)` | `(Statement, presentation)` pairs presented here |
| `.send_notice(loop_id, offer_id, side)` / `.send_cure(...)` | a sealed notice to the giver, `notice/<loop>/<offer>/<writer>`, and the giver's cure, `cure/<loop>/<offer>/<writer>` (R6, `notice.sealed`) |
| `.holds(offer_id)` | `(option loop, hold record)` pairs on an offer, key order (C2): `{option, holder, until, qty}` |
| `.held(offer_id, now)` / `.held_by(offer_id, holder, now)` / `.exercisable(offer_id, now)` / `.hold_left(offer_id, option_loop)` | what active holds keep (a function of time: expiry needs no write); what a holder may take now (its window open); what all holders may; what exercises left of one hold |
| `.available(offer_id, now=None)` | what a fill may still take: the quantity less fills and, given `now`, less active holds |
| `.item_claims(h, maker)` / `.item_claimed(h, maker, now, *, offer_id="")` | the maker's `item/<h>/<maker>/<loop>` claims; whether one is active through another offer (I2) |
| `.offers(*, now=None, include_filled=False)` | active offers: fills and tombstones filtered, expiry filtered when `now` given; `include_filled=True` disables all filtering (full-book scan) |
| `.verify_loop_atomicity(rivals=())` | raises `PartialLoopError` unless every `loop/` record holds all its fills and every fill points at a present loop, and every `option/`, `exercise/` and `item/` record names a present loop (U11); `rivals`, (loop, offer) pairs a fold under a chain left to the chain (`federation.rival_claims`), are excused their claims on those offers |

### `LegRecord(want, gives, taken=())` — frozen
One leg of a `loop/` record, read: the one parser of a record's legs
(`gives`, else the single `give` of a 2026-08 record). `.from_record(leg)`
reads one leg and `.of_loop(record)` every leg in the record's order;
`.quantities` is what the leg took of each give, exact, parsed when asked
(empty for a 2026-08 leg), and `.offer_ids` the gives, then the want.

### `or_set_resolver(key, base, ours, theirs)`
Merge policy for concurrent writers: add-only presence everywhere; a
doubly-claimed `fill/` keeps the lexicographically smaller loop id
(deterministic, commutative). Convergence mechanics, not clearing
policy — `verify_loop_atomicity` is the guard (see its docstring).

### `PartialLoopError(RuntimeError)`
A book holds a loop missing some of its fills. Raised, never repaired —
evicting a cleared loop would be a finality rollback.

### `swarm_offer_book(topic, *, signer=None, owner=None, **kw) -> OfferRegistry`
A book on Swarm: `recordstore.swarm_store` underneath (Bee blobs, signed
feed head). `signer` (32-byte hex key) to publish; `owner` (address) to
follow. Needs `[swarm]`, a Bee node, and a purchased postage batch.

---

## 5. `loopmarket.matching` — the exact pairwise check

### `Match(give: Offer, want: Offer)` — frozen

| member | meaning |
|---|---|
| `.rate` | `want.unit_price / give.unit_price` — always positive (U5) |
| `.giver` / `.receiver` | give.maker / want.maker |
| `.qty` | the want's quantity |

### `check_match(give, want, ontology, *, now, reads=None, available=None, held=None, gate=None) -> Match | None`
Exact, self-contained, re-runnable by clearing. `reads` is a `Reads`
(§5b), what the check reads beyond the two offers; `available`, `held`
and `gate` are the same reads as keywords, the older spelling, and a
read given both ways is refused. `available` is `{offer id:
what is left}` (`OfferRegistry.availability`; absent = the whole
quantity), `held` `{offer id: what the escrow holds}` (a deposit naming an
escrow counts only up to it), `gate` the `CounterpartyGate` (§8f) over the
snapshot — no gate, and every requirement that needs one fails closed. A
composed want returns `None` (its legs are `check_parts`'). Gates, in
order:

1. kinds: give is `GIVE`, want is `WANT`, distinct makers
2. the record: both offers v3 or later (a v1/v2 offer is retired: read,
   never matched)
3. an option give's underlying (`gate.option_fault`, §8f), an item term's
   whole id and the maker's one open claim per item (`gate.item_fault`, §8h)
4. **requirements**: each side's `requires` met by the other side's
   declaration (`meets`, below)
5. validity: both offers open at `now`
6. quantity: `give.thing.takes(want.qty, left)` — within what is left
   (plus the holder's own hold), not below the floor, on the step — and
   equal units
7. **pins**: each offer's `ontology_root` must equal the verifying
   catalogue's `ontology.root` (`catalogue_fault`, below; question 57):
   offers agreeing with each other on another root are not matched here,
   an unpinned offer is refused under a pinned catalogue and a pinned one
   under an unpinned catalogue. Under a pinned catalogue both offers must
   carry the two version pins as well; mixed version pinning (one side
   declares, the other silent) always refuses;
   registry/contract versions refuse on **major** skew (minor is
   additive and interoperates: ontodag's CONTRACT.md G7 promises a newer
   minor never takes an answer away). The on-chain verifier applies the
   same rule: a beat pins the majors (`"6"`, `"0"`) and admits every offer
   pinned within them. Neither offer's majors may differ from the
   installed ontodag's either (`version_fault`, below; review item 4):
   offers agreeing with each other under an old major are not matched
   under this node's rules
8. meaning: `ontology.satisfies(give concepts, want concepts)`

### `version_fault(offer) -> str | None`
Why this node refuses `offer`'s version pins, or `None` (review item 4,
decided by Peter 2026-10-10): its registry or contract major differs from
the installed ontodag's (`installed_versions()` reads
`ontodag.dimensions.REGISTRY_VERSION` and `ontodag.CONTRACT_VERSION` when
asked). The reason names both majors and says to re-post: the offer stays
in its book and matches on this node once re-posted under its major, so at
a major the market splits by major until makers re-post and nodes upgrade.
An offer that pins nothing is left to gate 7's pin rules. Matching (gate
7), `BookClearing.submit` (step 0) and `verify_leg` ask it. `major(version)`
(`"4.3"` → `"4"`) is the one parser of a major, the beat's pins included.

### `catalogue_fault(offer, ontology) -> str | None`
Why this node refuses `offer`'s catalogue pin, or `None` (question 57,
decided by Peter 2026-11-27): the root it pins is not `ontology.root`, the
root of the catalogue judging it. A catalogue that moved may file a
category where the maker never saw it, so two offers written under one
root are not paired under another; the clearing contract asks the same of
every offer in a beat (`LoopVerifier`, "ontology pin"). The reason names
both roots and says to re-post: the offer stays in its book and matches
here once re-posted under this catalogue, so at a catalogue move (an
ontodag minor that moves core, or a write to a catalogue you keep
yourself) the market splits by root until makers re-post. Matching (gate
7), `BookClearing.submit` (step 0), `verify_leg` and so the fold's
re-check and a challenger ask it. `loop offers` and `mine` mark such an
open offer `open, another catalogue`, and `loop show` prints the reason.

### `meets(mine, other, ontology, *, taken=None, whole=None, reads=None, held=None, gate=None, legs_checked=False) -> bool`
Is `mine`'s `requires` met by `other`'s declarations (v5+, admissibility
by declaration)? The witness type accepted; `other`'s deposit in one of
the escrows `mine` names, the addresses compared without regard to case
(a list with no address in it is met by nothing, U7); a neutral
point covered by the share of `other`'s deposit reserved for this fill
(`taken` of `whole`), its category under an accepted one through the
catalogue, at the acceptance's price, counted up to `held` (and not at
all when the bond names another escrow than `reads.escrow`, the one
that was read) and less the fill's share of the deductible (with no
`held` the declaration stands: a deposit declared and never paid in
meets the requirement for a reader that reads no escrow, and for every
fold's re-check, which reads none; THREATS T22); each `counterparty` credential through
`gate.faults`; an `Accept` of resolvers through `arbitrators.admits`; a
deposit counts only behind a give, so a give that asks one of its taker
is met by no want (the clearing reserves a give's deposit for its
wanter, and nothing holds one behind a want); a
want's `legs` left to the composed leg when `legs_checked`
(`legs_faults(want, gives, ontology, *, gate=None)` lists what a composed
leg's operator gives fail of them). No requirement: `True`; a requirement
nothing can check: `False` (U7).

### `candidate_matches(offers, ontology, *, now, reads=None, available=None, held=None, gate=None, index=None) -> Iterator[Match]`
Every feasible handoff among `offers`: for each want, the gives a
`DimensionIndex` (§6) holds inside every wanted cone — one ontodag `get`
per want — each checked exactly (`check_match`, with the reads). The one
candidate engine (review item 2, decided by Peter 2026-10-10: no
threshold, whatever the size of the book): recall-exact, since a give
outside a wanted cone cannot satisfy the want, and yielded in the order
the give × want product yields (gives in `offers` order, then wants), so
a caller keeping the first of equal edges keeps the same one. The product
survives only as the tests' oracle (`tests/oracle.py`,
`tests/test_one_engine.py`). `index`: the `DimensionIndex` to ask, built
over the same catalogue — a solver builds one per step and hands it to
all four searches (this, `aggregate_legs`, `parts_legs`,
`composed_legs`) — else a fresh one; only the gives in `offers` are ever
candidates.

### `check_parts(want, gives, ontology, *, now, reads=None, available=None, held=None, gate=None) -> Leg | None`
The exact check of a composed want's leg (v4): give `i` serves part `i` —
the gates against that part (quantity on the give's step and floor, units,
pins) and `satisfies` — every give distinct, all or nothing. Re-run by
clearing (U3). `parts_legs(offers, ontology, *, now, limit=64,
index=None)` is the baseline search: per part the gives that serve it —
those the index holds in the part's cones (`DimensionIndex.candidates(want,
part)`), then checked — every combination of distinct gives checked
exactly, deterministic order.

### `check_aggregate(want, gives, quantities, ontology, *, now, reads=None, available=None, held=None, gate=None) -> Leg | None`
The exact check of an aggregated leg (the six lifters, 2026-09-14): one
want of one thing met by several gives of it, each contributing a share it
may give (`Thing.takes`, within what is left of it), the shares summing to
the want's quantity. `aggregate_legs(offers, ontology, *, now,
available=None, max_gives=6, max_alternatives=8, index=None)` is the
deterministic depth-first baseline search over the gives the index holds
in the want's cones, largest shares first.

### `Leg(want: Offer, gives: tuple[Offer, ...], quantities=None)` — frozen
One want met by one or more gives — the hyperedge of `P2-loop-selection.md`
§10/§11. `Leg.from_match(m)`; `.head` (the buyer), `.tails` (the givers),
`.offer_ids`, `.simple` (one give), `.key` (`give+give>want`, the sort key),
`.parts` (a composed want's leg), `.quantities` (an aggregated leg's shares;
they enter `.key`, so another split is another decision), `.taken(i)` (the
quantity taken from give `i`: its share, the part's, the want's, or an
operator's whole run), `.value_given(i)` (its unit price times that
quantity — what the giver is owed).

### `check_composition(want, gives, ontology, *, now, reads=None, available=None, held=None, gate=None) -> Leg | None`
The exact check of a composed leg (2026-09-13): the first give is the
thing, every further give an operator — a give naming a category under
`operator` and the two ends of a dimension (`transport(small-item)
from(barcelona) to(barcelona)`). The thing must fit the operator's
argument (`Ontology.accepts`: the payload check — the box goes, the piano
does not); each operator's input coordinate must be comparable with the
thing's coordinate as it stands (one contains the other) and its output
replaces it; the thing so moved must satisfy the want; every give passes
`check_match`'s gates against the want (the operator without the quantity
gate). An argument-only operator (`insure(...)`, `inspect(...)`, declared
by `Ontology.declare_argument_operator`) attaches to the thing when its
argument accepts it and moves nothing; a want's `requires.legs` are
checked here (`legs_faults`). A thing that describes nothing (`Ontology.consistent`) composes into nothing, though the moves may leave neither of its places in the moved thing. Re-run by clearing (U3).

### `composed_legs(offers, ontology, *, now, max_hops=2, reads=None, available=None, held=None, gate=None, index=None) -> Iterator[Leg]`
Baseline composition search: every want × thing give that does not already
match it × every chain of up to `max_hops` operator gives, checked exactly;
a chain only where a shorter one does not reach; deterministic order. The
thing gives a want is tried with are those the index holds in its wanted
cones (moving a thing changes where it is, never what it is), except that
a wanted term some operator's output coordinate lies under (a place filed
under a category as well as under its rectangle) is left out of that want's
query, since the move may answer it.

### `independence_faults(legs, ontology, *, head="inspect") -> list[str]`
Inspector independence (E2): an inspection give — an operator give under
the catalogue's `inspect` — is admissible only if its giver is no party
to a leg of the loop naming an item the inspected thing names, its own
leg included. What clearing refuses a loop for, and what the baseline
solver drops a circulation for before proposing it; `[]` when the
catalogue has no `inspect`.

---

## 5b. `loopmarket.reads` — what a check reads beyond the offers

| name | meaning |
|---|---|
| `Reads(available=None, held=None, gate=None, chain_fills=None, escrow_held=None, free=None, escrow_free=None, escrow=None)` | frozen; what fills have left of an offer (`OfferRegistry.availability`), what the escrow holds behind a deposit, the counterparty gate (§8f), the chain's fills (`BeatClient.filled`), the escrow's holdings asked one offer at a time (`escrow.held_units`), what of a deposit no reservation holds, per pass (`free`) and asked one offer at a time (`escrow_free`, `escrow.free_units`): a statement's floor counts only that (question 27); and `escrow`, the address of the escrow those were read from: a holding counts only for a deposit that names it (question 68), since an escrow keeps a balance behind any offer id and reserves only for a bond that names it. An absent field asks nothing beyond the book; with no `escrow`, what is held counts for any deposit that names one. `.replace(**changes)`; `.holds_for(named) -> bool`, whether the holdings count for a deposit naming the escrow `named` |
| `NO_READS` | `Reads()`: the checks see the offers and the catalogue alone |
| `reads_of(reads=None, *, available=None, held=None, gate=None, chain_fills=None, escrow_held=None, escrow_free=None) -> Reads` | `reads` with the reads passed as keywords folded in, the spelling every public check also takes; a read given both ways is a `TypeError` unless it is the same object |
| `authorities(reads=None, *, chain_fills=None, escrow_held=None, taker, escrow_free=None) -> Reads` | the reads a solver or a clearing is constructed with: the chain's fills and the escrow's holdings and free shares, by either spelling; `available`, `held`, `free` and a gate, which each pass derives from its snapshot, are refused with a `TypeError` naming `taker`. Where `escrow` is not given it is taken from the reader that asks the escrow (`escrow_held.escrow`, as `held_units` sets it) |

## 6. `loopmarket.dimensions` — the candidate engine

The candidates of every search that pairs gives with wants
(`candidate_matches`, `aggregate_legs`, `parts_legs`, `composed_legs`,
§5): recall-exact against the give × want product (enforced by
`tests/test_one_engine.py`); **one `get` per wanted thing**, its own
conjunction as the query, no set arithmetic on the answer.

| member | meaning |
|---|---|
| `DimensionIndex(ontology)` | files gives into a **deepcopy** of the catalogue (derived, per-solver, never merged/persisted) under exactly the terms they carry, plus a marker; build one per solver step and pass it to the searches as `index=` (the copy is its fixed cost) |
| `.file(offer) -> bool` | index a give under its known concepts (an operator term as its category) and the marker; an unknown concept is left out (it only narrows a give); `False` for non-gives, retired v1/v2 offers and a conjunction ontodag refuses (it describes nothing) |
| `unfileable(ontology, thing) -> str \| None` | ontodag's reason for refusing one item under all of `thing`'s terms (two provably disjoint terms of one head), or `None`: what `.file` answers for a give in a book, asked before a thing is offered (`loop give` and `want` refuse such a line) |
| `.candidates(want, thing=None) -> set[str]` | the gives that may serve `thing` — the want's own thing, or one part of a composed want (a composed want with no part named gets none): `.cone(want, .query(thing))` |
| `.query(thing) -> list[str] \| None` | the terms asked: categories and descriptive terms, an operator term as its category; handover coordinates are left to `check_match` (a give that *contains* the want's place sits above it, not in its cone); `None` when a concept is unknown (U7: nothing serves it) |
| `.cone(want, terms) -> set[str]` | one `get([marker, *terms], items_only=True)`: the gives inside every cone of `terms`; none for a v1/v2 want |
| `candidate_matches_indexed` | the older name of `candidate_matches`, from when the index was the alternative to the product |

ontodag's `items_only` (#14), role parameters naming nodes (#15) and the
dimension cache (#18) are all in the 0.26.1 floor.

---

## 7. `loopmarket.graph` — loops and circulations

### `Loop(matches: tuple[Match, ...])` — frozen
Raises `ValueError` unless ≥ 2 legs chaining into a cycle
(`matches[i].receiver == matches[i+1].giver`, wrapping).

| member | meaning |
|---|---|
| `.nodes` | givers, in cycle order |
| `.product` | Π rate — > 1 means surplus |
| `.surplus` | `product - 1` |
| `.per_node_ok` | every node's incoming want price ≥ the price of what it gives, at the quantities taken; asked of every loop, divisible or not (question 56) |
| `.all_divisible` | every leg divisible on both sides |
| `.offer_ids` | all 2k offer ids, leg order |
| `.loop_id` | SHA-256 of the **leg cycle** under its minimal rotation — rotation-invariant, pairing-sensitive (two pairings of the same offers get distinct ids) |

### `ExchangeGraph(edges: dict[(giver, receiver), Match])`

| member | meaning |
|---|---|
| `ExchangeGraph.from_matches(matches)` | best-rate reduction: one edge per ordered pair (a known recall gap for feasibility — see `docs/plans/P2-loop-selection.md` §6) |
| `.nodes` | sorted node list |
| `.find_profitable_loop(*, min_surplus=0.0)` | Bellman–Ford over −log(rate); deterministic (sorted iteration, U6); one `Loop` or `None` |
| `.find_profitable_loops(*, min_surplus=0.0, limit=10)` | greedy disjoint extraction (each offer used once) |

### `enumerate_cycles(matches, *, max_legs=5, limit=2000, min_surplus=0, budget=300_000) -> (list[Loop], complete)`
Every simple cycle over the whole match multigraph (not the best-rate
reduction) up to `max_legs` legs, each judged on its own surplus and
per-node feasibility, in canonical order; `complete` is `False` when
`limit` (cycles found) or `budget` (edges followed) cut the enumeration
(the agent then tops up with Bellman–Ford).
The candidates `selection.pack` chooses among (§8d) — the 2026-09-18 fix
of the recall gap above.

### `Circulation(legs: tuple[Leg, ...])` — frozen
A set of legs, some possibly composed, in which every maker both gives and
receives; each offer once, a maker may take part through several offers.
Raises `ValueError` otherwise. `Circulation.from_loop(loop)` lifts a cycle,
and `loop_id`/`surplus` agree with the `Loop` there.

| member | meaning |
|---|---|
| `.nodes` / `.offer_ids` / `.simple` | sorted makers; every offer id; all legs single-give |
| `.as_loop()` | the `Loop`, when every leg is simple, each maker takes part once each way and the legs chain; else `None` |
| `.potentials(gain=1)` | the least node potentials `e ≥ 1` with `want.price·e[buyer] ≥ gain·Σ give.price·e[giver]` on every leg — the clearing prices as the dual of §11 — or `None` when none exist. Exact: rounds over the legs in sorted order (U6), and where a leg that sums its gives keeps a maker rising, the limit by elimination over whole numbers. The answer does not depend on the unit a maker counts in (question 70) |
| `.feasible` | potentials exist at gain 1 |
| `.surplus` | `(1+t)^k − 1` for the largest uniform per-leg gain `t` with potentials, by bisection on that exact test to 2⁻⁴⁰ of the gain (the largest gain is in general no rational); for a simple cycle exactly `Loop.surplus`; `-1` when infeasible |
| `.potentials_by_rounds(gain=1)` / `.surplus_by_rounds` | the same by one round per maker and one more, a set still rising then having none: what loop records of versions 1 and 2 state, and so what re-derives them. For a set with a summed leg it can refuse what clears, and state less than the set bears, by the unit a maker counts in |
| `.per_node_ok` | each maker's wants cover its gives on its own scale — `Loop.per_node_ok` over any shape |
| `.loop_id` | a simple cycle's `Loop.loop_id`; else SHA-256 of the sorted leg keys |

### `find_circulations(legs, *, min_surplus=0.0, limit=10, max_legs=6, budget=50_000) -> list[Circulation]`
The baseline hunt: depth-first from each leg in sorted order, always
extending at the smallest unbalanced maker, so the set stays connected and
balances; the first set with surplus ≥ `min_surplus` is taken and its
offers retired. Deterministic (U6); bounded by `max_legs` and a node
budget. Simple cycles are found first by `ExchangeGraph` in the agent.

---

## 8. `loopmarket.clearing` — trust nothing, commit atomically

### `LoopProposal(loop, book_root, ontology_root, solver, found_at, register_roots=())` — frozen
`loop` is a `Loop` or a `Circulation` (`.circulation` lifts either).
`register_roots` pins every register a leg's requirement names as a trust
root, `((register id, root), ...)` (R3a; `register.named_registers`).
`.to_record(*, by_rounds=False)` → the `loop/` record, version 3: every
leg names `want`, `gives` (all of them) and `give` (the first — the
2026-08 shape's key, kept for readers); a simple leg carries its `rate`;
the record carries the node `potentials` and the `surplus`, exact, and
`register_roots` when the proposal pins a register. `by_rounds=True` is
the record as versions 1 and 2 stated it (`potentials_by_rounds`,
`surplus_by_rounds`; version 2 with register pins, 1 with none), which is
what the fold holds such a record to.

### `Receipt(accepted, loop_id, reason="", book_root="")` — frozen
`book_root` is the post-clearing root when accepted.

### `Clearing` (Protocol)
`submit(proposal) -> Receipt`.

### `BookClearing(registry, ontology, *, min_surplus=0.0, require_per_node=True, clock=time.time, verifiable_oracles=VERIFIABLE_ORACLES, chain_fills=None, escrow_held=None, register_at=None, span=None, register_latest=None, resolver_profile=None, reads=None, escrow_free=None)`

Called `MockClearing` until 2026-10; that name stays an alias of this class for one release (review item 12).
`VERIFIABLE_ORACLES = frozenset({"countersign", "possession",
"photo-match"})` — the countersign and the door's two witness types
(`witness.py`). `chain_fills(offer_id)` is what the chain has recorded as
taken (`BeatClearing.filled`: the chain is the fill authority), and
`escrow_held(offer_ids)` what the escrow holds behind each deposit
(`escrow_free`, what of it no reservation holds, is what a statement's
floor counts), counted only for a bond that names the escrow asked
(`reads.escrow`, which `held_units` carries);
`register_at(register_id, root)` opens a pinned register, `register_latest`
its newest root (R5; it is also what shows a pinned root to be the
register's own, so without it every leg that rests on a register is
refused: question 67), `span` reads a `time(...)` term's window and
`resolver_profile(key)` a resolver's chain record — together the
`CounterpartyGate` clearing builds itself (`.gate(register_roots, *,
now)`). The checklist of `submit`, in order (U3 — any future backend
keeps this shape):

0. **pins**: `proposal.ontology_root` must *equal* the clearing's own
   `ontology.root` (absence and mismatch both refuse; `'' == ''` keeps
   the in-memory flow working); every offer's registry and contract
   majors are the installed ontodag's (`matching.version_fault`, review
   item 4: the reason names both majors and says to re-post; the beat
   pins the offers' own major, so only this check stops an upgraded node
   clearing them); every offer's catalogue pin is the clearing's own
   root (`matching.catalogue_fault`, question 57, as the contract
   requires of a beat's offers); and every register a leg names as a
   trust root is pinned in `register_roots`
1. every offer exists in the *current* book, is unfilled (in the book and
   on chain), is not tombstoned, is used once, and names an oracle type
   in `verifiable_oracles`
2. every leg re-derived against the current book, what fills have left of
   each give and the clearing's own catalogue and gate (`.verify_leg(leg,
   *, now, available, held=None, gate=None) -> reason | None`, whose
   reason for an offer of another major is `version_fault`'s, as a
   challenger reports it):
   `check_match` for a simple leg, `check_composition`, `check_parts` or
   `check_aggregate` for the others; across legs, an inspector is no
   party to the item it inspects
3. arithmetic: node potentials exist (a simple cycle: product > 1),
   `surplus >= min_surplus`, and `per_node_ok` (while
   `require_per_node`): every maker's want covers its give on its own
   scale, for divisible legs as for indivisible ones, since fills take
   the wants' own quantities (question 56, decided by Peter 2026-11-27;
   the reason reads "no per-node surplus: …")
4. one atomic commit: all fills, the loop record, and the holds,
   exercises and item claims its legs write (`.hold_records`) under one
   new root

`.rehearse(proposal)` runs the checklist without committing — what the
challenger uses. `.balance_fault(loop, *, by_rounds=False)` is step 3 on
its own, `by_rounds` with the arithmetic of a loop record of version 1
or 2.
`.recheck(record, written=None, *, loop_id=None) -> reason | None`
re-derives a cleared loop from its `loop/` record against this clearing's
book with the same steps — every offer present, each leg's `verify_leg`,
the circulation and its id, independence, `balance_fault` — at the
record's `found_at`, and checks `written` (the `fill/` and `option/`
records a book holds naming the loop) against what clearing it writes:
what every reader's fold asks of a clearing book's loops (§11, review item
9). Not asked there, because none is a fact about the loop: the catalogue
pin, other loops' fills, a withdrawal after clearing, the chain, and the
oracle types one clearing verifies. `clearing.option_holds(loop,
loop_id)` is the `option/` records a loop's option legs write.

### `ChainClearing(registry, ontology, *, beat_client, snapshot_of=None, **kw)`
`BookClearing`'s checklist, then the beat: each accepted loop is asked of
the contract's verifier (`beat.BeatClient.verdict_of`) and only then posted
as one optimistic beat on `BeatClearing` with its bond; `chain_fills`
defaults to the contract's `filled`. The receipt's reason names the beat
(§8b).

---

## 8b. `loopmarket.beat` — the beat on chain (P2, 2026-09-15)

| name | one line |
|---|---|
| `submission(proposal, snapshot, *, potentials=None, records=None, gate=None, ontology=None) -> Submission` | pure: every leg as `LoopVerifier.Leg` (value blobs and trie paths under the snapshot's root, quantities taken as `n/d`, each option give's underlying record), `leg_hashes` = keccak of each leg's and its statements' ABI encoding, `fills` (with each give's taker), `holds` and `claims` (C4, I3: an item claim's end from the clearing's `item/` `records`), `registers` (the pinned register roots), `statements` (R3b: the ones `gate.chosen` accepts over the snapshot, with their proofs), `makers`/`potentials`, `pins` (book root, catalogue root, the registry and contract *majors* of the first want, addressing); refuses a snapshot that is not the proposal's book root, and a leg whose evidence it cannot build |
| `commitment(sub) -> (legs, potentials, registers)` | the three hashes `BeatClearing.submit` stores — what a rebuilt submission must equal |
| `find_evidence(state, books, *, ontology=None, register_at=None, span=None)` | the `loop/` record behind a beat whose rebuilt submission hashes to its commitments |
| `BeatClient(rpc_url, address, *, key=None, client=None)` | `.bond()`, `.submit(sub) -> (beat, receipt)`, `.challenge(beat, index, sub) -> reason`, `.finalize(beat)`, `.filled(offer_id) -> Fraction`, `.beat(beat) -> dict`, `.pending_holds/pending_claims(beat)`, `.held_against(offer_id, taker, at)`, `.item_claim(item, maker)`, `.verdict_of(sub, index, ...)`; web3 lazy (`chain` extra) |
| `abi()` | the compiled `BeatClearing` (ABI, bytecode) from `loopmarket/contracts/BeatClearing.json` (inside the package); `LegVerifier.json` and, since 2026-09-29, `StatementVerifier.json` beside it, all three deployed by `deploy(...)` |
| `clearing.ChainClearing(registry, ontology, *, beat_client, ...)` | `BookClearing`'s checklist, then the beat posted; the receipt's `reason` is `beat N` |

## 8c. `loopmarket.auction` — the sealed-proposal beat (P2, 2026-09-18)

| name | one line |
|---|---|
| `bundle_bytes(proposals)` / `seal(bytes, salt)` | a proposal is a bundle of loop records pinning one root; sealed as keccak(bytes ‖ salt) |
| `outcome(beat, revealed, snapshot, ontology, *, now, chain_fills=None, baseline=...)` | re-derive every revealed loop (U3), add the baseline's loops as the reserve bid (`baseline`: what `loopmarket.solver.baseline_proposals` finds on the same snapshot, computed by the caller and re-derived like any other — the clearing side never runs a solver, B3), the fairness filter, select the set worth most under the offers' capacities (`selection.pack`), ties by loop_id then bundle hash |
| `SealedBeatClient` / `MemorySealedBeat` (`open_sealed(spec)`) | commit, reveal, read a beat's phase and reveals, record the outcome; `SealedBeat.sol` |

## 8d. `loopmarket.selection` — loop selection (P2, 2026-09-18)

| name | one line |
|---|---|
| `Item(key, takes, legs, gain, payload=None)` | a candidate loop: what it takes from each offer (`{offer id: quantity}` — a want whole, a give by the leg's quantity), its leg count and uniform gain, the loop itself as `payload` |
| `pack(items, capacity, *, prior=0, factor=None, exact_up_to=24, budget=200_000) -> Packing` | the set worth most under per-offer capacities (`{offer id: what is left}`): exact branch and bound up to `exact_up_to` items within a node `budget`, greedy beyond, `order_key`'s total order (U6); `Packing(chosen, exact, infeasible)` |
| `item_of(loop, key_extra="") -> Item` | the packer's view of a `Loop` or `Circulation`: a want taken whole (a composed want counts as one), a give by what its leg takes; the loop itself as `payload` |
| `weight(item, prior=0, factor=None)` | the objective per loop: Π(1+gain) exactly, or (1−p)^legs·ln(1+gain) in fixed-precision decimal with a failure prior; `factor` the risk-weight hook nobody sets |

## 8e. `loopmarket.escrow` — the crypto escrow (P3 §5a/§5e, 2026-09-19)

| name | one line |
|---|---|
| `EscrowClient(rpc_url, address, *, key=None, client=None)` | `.deposit(offer_id, amount, token=None)`, `.reserve(offer_id, loop_id, wanter, resolver, amount, *, window, claim_seconds, ladder=(), claim_only=False, min_challenge=0, min_ruling=0, deductible=0)`, `.cancel`, `.countersign`, `.cover_of(offer_id, loop_id)` (what a cover covers, what a reservation paid its wanter), `.settle(offer_id, loop_id, to_wanter=None)` (no split: the quiet path after the claim period; a split: this party's signature, the second pays it out), `.assign(offer_id, loop_id, to)` (the wanter's), `.extend_claim(offer_id, loop_id, seconds)` (the giver's), `.hold`, `.resolve(offer_id, loop_id, to_wanter)`, `.collect(token=None)` (a refused payout credited to `owed`), `.notice`, `.withdraw`; reads `.held`, `.free`, `.reservation`, `.owed(to, token=None)`, `.subject(offer_id, loop_id)` (the reservation's key, factbond's subject), `.deposit_of`, `.events(name, from_block=0)` (the contract's `Reserved`, `Settled`, `Deposited`, … log, what `reputation.view` reads); web3 lazy (`chain` extra) |
| `to_wei(qty, decimals=18)` / `floor_wei` | an exact quantity as the asset's smallest unit — refused when not representable (U9) / rounded down (the ladder) |
| `held_units(client)` | offer id → what the escrow holds, in the asset's unit: the `escrow_held` the agent and the clearing take. The callable carries the client's address as `.escrow`, and a solver or a clearing given it counts a holding only for a bond that names that escrow |
| `free_units(client)` | offer id → what of it no reservation holds, in the asset's unit: the `escrow_free` a statement's floor is counted against; it carries `.escrow` likewise |
| `statement_slot(loop_id, requirer_id, statement_id)` | the escrow key's second half for a statement's floor: one per loop, relying offer and statement (the escrow keeps one reservation per offer and loop), 64 hex digits |
| `reservations_for(proposal, *, escrow, resolver, claim_seconds, now, span=None, decimals=18, claim_only=None, min_challenge=0, min_ruling=0, gate=None, ontology=None)` | pure: one reservation per give whose bond names `escrow` — the share in smallest units, the wanter's key, the give's `arbitrator` or `resolver` (never a party, and one the want's `resolvers` admit), the want's `time(...)` term as the window (through `span`), the claim period per leg (the want's `claim_period`, else `claim_seconds`, never past the give's `claim_max`), the ladder converted at the wanter's acceptance price; `claim_only` for cover (`cover_predicate`). And one per statement a leg relies on for an entry with a `min_bond`, when the deposit backing it is in `escrow` (D1, question 27): the floor in the deposit's asset, for the requirer, with the leg's resolver (never the deposit's maker), window and claim period, at (deposit, `statement_slot`), naming `statement` and `relied_in`; the gate chooses the statement, so without `gate` and `ontology` such a leg raises |
| `cover_predicate(ontology, head="insure")` | recognises a give of cover: an `insure(...)` term, whose reservation is never countersigned |
| `abi()` | the compiled `LoopEscrow` from `loopmarket/contracts/LoopEscrow.json` |

`LoopEscrow.sol`: deposit behind the offer id (native coin or ERC-20), the
clearing's key reserves per fill, undisputed cases settle by themselves
(`settle` after the claim period, `countersign`, `cancel` at `ladderAt`),
the resolver fixed at clearing makes two calls (`hold`, `resolve`), the
giver withdraws what no fill holds after a notice period. Since E1
(2026-09-28) a held reservation is released only by a ruling or by both
parties: `hold` opens only the wanter's own claim (naming the giver, within
the reservation, windows at least `minChallenge`/`minRuling`), a retraction
reopens it, and a payout the recipient refuses waits in `owed`. Deployed on
Gnosis at `0xddDB7276F705671673F0885aEf93B99b890Eb5A9` (2026-09-29 night, with assignment and netting; the
earlier `0x7bee…c55F`, `0x299C…69Bf`, `0xA49C…D936` and `0x3936…F3f2` keep their reservations), factbond's
`Assertions` at `0x3c1B4C944398bcc30890d6A6c78f1F9AA2dFe270` as resolver.

## 8f. `loopmarket.gate` — the counterparty gate (R4, 2026-09-29)

### `CounterpartyGate(statements, registers, now, span, offer, held, held_by, capacity, withdrawn, item_claimed, latest, profile, free, escrow, tied)`

Built with `CounterpartyGate.over(book, registers, *, now, span=None, held=None, capacity=None, latest=None, profile=None, free=None, escrow=None, tied=True)`:
the statements presented in `book`'s `cred/`, `registers` (register id →
`Register` at its pinned root), the clock, a `time(...)` span reader, the
escrow's holdings and what of them is free, with the address of the
escrow they were read from (step 6 refuses a statement's deposit that
is in another one), — R5 — `latest(register id)`, the register at its
feed's newest root, and `profile(key)`, a resolver's chain record
(`arbitrators.chain_profile`). `latest` is also what ties a pin to its
register (question 67): a pinned root must be the newest root or one it
superseded (`Register.holds_root`), and a register `latest` does not
read fails every statement that rests on it. `tied=False` leaves that
out, for a gate that rebuilds what a submitter chose and judges nothing
(`beat.find_evidence`). `meets`, every `check_*` and candidate
generator take `gate=`; no gate, no pass (U7).

| member | meaning |
|---|---|
| `.faults(requirer, counterparty, ontology, *, window, taken=None, whole=None) -> [str]` | every failing step of `requirer`'s credential entries against `counterparty`'s statements, one line per entry, the closest statement's steps listed (plan E4); `[]` when every entry is met |
| `.chosen(entry, requirer, counterparty, ontology, *, window, ...) -> Statement | None` | the statement that meets `entry` — what a beat's leg carries on chain (R3b) |
| `.floor(entry, statement, requirer, ontology) -> (Offer, Fraction) | None` | the deposit backing the statement and the floor `entry` asks of it, in its asset at the requirer's acceptance: what a leg relying on it reserves (`escrow.reservations_for`) |
| `.statement_faults(entry, statement, ...)` | the seven steps: 1 category and kind; 2 a path of accreditations to a named trust root, every register on it pinned; 3 not revoked (and a status); 4 every register's pinned root its own (the newest root `latest` reads, or one that root superseded) and fresh — its heartbeat within `max_root_age`, its root extending its predecessor on `revoked/`, and no newer root published by the clock that revokes, suspends or drops a revocation (R5); 5 valid through the window; 6 a deposit put up by the statement's subject or issuer, its free share (after this fill's own and every reservation already made) covering `min_bond`; 7 not suspended |
| `.option_fault(option) -> str` | why an option cannot clear now: its underlying present, a give by the same maker, not withdrawn, not a retired v1/v2 offer, valid through the window, in its unit, with the option's quantity free (C2) |
| `.item_fault(give) -> str` | why a give naming `item(h)` cannot clear: its maker holds an active claim on h through another offer (I2) |
| `.window(want) -> (start, end)` | the handover window: the want's first `time(...)` term through `span`, else the clock's instant |
| `.accredited(subject, category, roots, ontology, window) -> [str]` | why `subject` is not accredited for `category` under one of `roots`: a signed or attested statement in its own book, steps 1–5 and 7, the registers read at their newest roots (what an `Accept` by `root:` reads) |

## 8j. `loopmarket.arbitrators` — resolvers accepted by property (2026-09-29)

| name | meaning |
|---|---|
| `accept_faults(accept, key, *, parties=(), requirer=None, ontology=None, gate=None, category="arbitrator", window=None) -> [str]` | why `key` fails an `Accept`: not one of its `keys` and not accredited as `category` under one of its `roots` (`gate.accredited`), less than `min_deposit` on the requirer's scale at stake on a reversed ruling, a reversal within `clean_for` or a record shorter than it, a party to the leg |
| `admits(accept, key, **reads) -> bool` | `accept_faults(...) == []` |
| `resolver_of(want, give, *, default="", gate=None, ontology=None, window=None) -> str | None` | a leg's resolver: the give's `arbitrator`, then the keys either side names in sorted order, the clearing's default last — the first both sides admit (the gate and `escrow.reservations_for` alike) |
| `constrained(want, give) -> bool` | whether either side names resolvers at all |
| `Profile(rulers, deposit=None, asset=None, reversals=None, since=None)` / `chain_profile(address, *, rpc=None, client=None, asset=(("xdai",), "xDAI"), decimals=18, from_block=0)` | a resolver's chain record: the keys that rule (factbond's adjudicator and arbiter, or a plain key itself), the deposit at stake (`min(deposits, depositWei)` with an arbiter, else none), the `Reversed` events; read through `CounterpartyGate(profile=)` |

## 8k. `loopmarket.case` and `loopmarket.reputation` — the default arbitrator (2026-10-01)

The default form: one arbitrator both sides accept, whose ruling is final
(`counterparty-gate.md` §7a). The escrow gives it its two acts (`hold`,
`resolve` on a reservation naming it as resolver); the book carries the
case, sealed like a notice to each recipient beside a salted commitment.

| name | meaning |
|---|---|
| `case.claim_record(claimant, accused, offer, loop, amount, *, sent_at, evidence_ref="", notice_ref="", text="")` | the wanter's claim: `amount` of the reservation in its smallest units, the notice it follows |
| `case.answer_record(author, claim_ref, *, time, evidence_ref="", text="")` | the giver's answer, naming the claim by its reference |
| `case.ruling_record(arbitrator, claim_ref, to_wanter, *, time, reason)` | the arbitrator's reasons; the money moves by the escrow's `resolve` |
| `case.sealed(record, *, sender, recipient, recipient_public_key) -> (side, opening)` / `case.read(side, private_key_hex)` | seal to one recipient (the claim to the arbitrator and the giver, the answer to the arbitrator and the claimant, the ruling to both parties); open |
| `case.key(loop_id, offer_id, kind, to, writer)` / `case.fault(owner, key, rec)` / `KINDS` | `case/<loop>/<offer>/<kind>/<to>/<writer>`; why a record is not `owner`'s speech under `owner`'s key (the fold's admission); `("claim", "answer", "ruling")` |
| `notice.key(prefix, loop_id, offer_id, writer)` / `notice.fault(owner, rec, key_=None)` | `notice/<loop>/<offer>/<writer>` (or `cure/…`); why a record is not `owner`'s speech, and with `key_`, why the key is not `owner`'s to write |
| `reputation.view(reserved, settled, deposited, *, me, trusted=(), posted=None) -> [Arbitrator]` | from the escrow's `Reserved`, `Settled` and `Deposited` events (`EscrowClient.events(name, from_block=0)`): every arbitrator named on a reservation where I or a trusted maker was a party — its legs, its rulings, and who of us lost a ruling under it and chose it again on an offer *posted* after the loss (`posted(maker, offer, loop)`); sorted by key (U6). Never a score the protocol reads |
| `reputation.Arbitrator(key, legs, rulings, chosen_again)` | one row of the view |

## 8g. `loopmarket.register` — registers (R3a, R5, 2026-09-29)

### `Register(store)`

A register's own recordstore keyspace — `status/<id>`, `revoked/<id>`
(monotone: a revocation stands forever), `suspended/<id>`,
`accredit/<issuer>/<category>`, `heartbeat`, `chain`, `past/<root>` —
announced under the `register` role and never folded into the offer book.

| member | meaning |
|---|---|
| `.issue(id, at)` / `.suspend(id, at)` / `.reinstate(id, at)` / `.revoke(id, at)` | a statement's status; a revoked one stays revoked (`ValueError`) |
| `.accredit(issuer, category, *, by, since, until, scheme="")` / `.accreditation(issuer, category)` / `.accreditations(issuer)` | who may issue what, until when, by which check scheme |
| `.heartbeat(at)` / `.as_of` | the root's publication time: what `max_root_age` bounds |
| `.commit() -> root` | commits what is staged, writing `chain` → {prev, seq, walk}: every root names the one it supersedes (R5), and files it under `past/<root>` → {seq}, the register's index of its own past roots (`walk`: None, or where the roots older than the index begin) |
| `.holds_root(root) -> bool \| None` | was `root` ever this register's own: the root it is read at, or one it superseded? One read of `past/`; roots older than the index are walked by their `prev` links, once. None when a link is out of reach, which the gate reads as failing (question 67) |
| `.predecessor` / `.seq` / `.root` | the superseded root, this root's number in the sequence, the committed root |
| `.extends(base) -> bool | None` / `.extends_predecessor()` | recordstore's extension check on `MONOTONE` (`revoked/`): does this root keep every revocation `base` held; None when it cannot be checked, which the gate reads as failing |
| `.extension_proof() -> dict | None` | the self-contained proof (recordstore's `verify_extension` checks it with no store) |
| `.status(id)` / `.revoked(id)` / `.suspended(id)` / `.prove(key)` | reads; `prove` is recordstore's inclusion-or-absence proof — "not revoked" as a proof |

| function | meaning |
|---|---|
| `named_registers(offers) -> set[str]` | the trust roots the offers' requirements name: what a proposal must pin |

## 8h. `loopmarket.items` — item identity (I1–I2, 2026-09-29)

| function | meaning |
|---|---|
| `vin_id(vin)`, `land_register_id(country, number)`, `serial_id(maker, serial)`, `natural_id(scheme, identifier)` | h from a natural identifier: the same identifier however spelled, the same h (`ValueError` on a malformed VIN) |
| `tagged_id(fingerprint, tagger, binding_evidence="")` | h from a tagger's record: an attested identity |
| `term(h, head="item") -> "item(<h>)"` | the concept naming the item |
| `ids(concepts, heads=ITEM_HEADS)` / `well_formed(concepts, heads=ITEM_HEADS)` | the item ids a concepts tuple names, under the item heads (`("item",)`); whether every item term is a whole 64-hex id (the matching gates refuse the rest) |

`Ontology.declare_item_heads()` puts `item` on ontodag's prefix kind. The
per-item rule: one open claim per maker and item (`item/<h>/<maker>/<loop>`,
written with the fill or an option's hold); across makers nothing is
refused.

## 8i. `loopmarket.witness` and `loopmarket.notice` — the door and the notice (R6–R7, 2026-09-29)

| name | meaning |
|---|---|
| `witness.respond(challenge, bound_id, private_key_hex)` / `witness.signer(challenge, bound_id, response)` / `DoorCheck()` | the `possession` witness: a fresh challenge signed with the bound id; `DoorCheck` spends a challenge on its first response |
| `witness.photo_commitment(photo, salt)` / `photo_opens(commitment, photo, salt)` | the `photo-match` witness: the attester's salted commitment opened at the door |
| `witness.accepted_types(names)` / `DOOR_LEVELS` | a door level as a cumulative category; the CLI writes the types a level stands for into the record (the chain compares exact names), and `accepted_types` still reads a level's name |
| `witness.countersign_ready(give, *, possession=False, photo_confirmed=False, transferred=False) -> str` | why a countersign is not yet due, or `""` (`transferred`: the title register recorded the transfer, for a give declaring `registry-transfer`) |
| `notice.notice_record(...)` / `cure_record(...)` / `sealed(record, *, sender, recipient, recipient_public_key)` / `read(side, private_key_hex)` / `opens(side, opening)` | a notice before a claim and its cure, factbond's shape, sealed to the other party beside a salted commitment anyone checks once opened |
| `notice.lapsed(gives, statements_of, registers)` / `gives_of(loop_record, book)` | the relied-on statements revoked or suspended since clearing — the watch's re-check |

## 9. `loopmarket.solver` — the baseline species

Kept apart from the rest of loopmarket (the 2026-10 review's item 2,
decided by Peter 2026-10-10; boundary B3): built the way an outside solver
would be, it imports only names `loopmarket.__all__` exports or this
manual documents, and nothing in loopmarket but the command line imports
it. `import loopmarket` does not load it; `from loopmarket import
SolverAgent` does, on first use.

### `SolverAgent(registry, ontology, clearing, solver_id="solver-0", min_surplus=0.005, max_loops_per_step=10, receipts=[], chain_fills=None, escrow_held=None, max_legs=5, cycle_limit=2000, cycle_budget=300_000, exact_up_to=24, pack_budget=200_000, failure_prior=0, registers={}, span=None, register_latest=None, resolver_profile=None, reads=NO_READS)`

| member | meaning |
|---|---|
| `.find_loops(*, now=None) -> (book_root, [Loop \| Circulation])` | snapshot → offers (the chain's fills and the escrow's holdings subtracted) → one `DimensionIndex` for the pass → matches → every simple cycle (`enumerate_cycles`) plus the composed, parts and aggregated legs, all four searches asking the one index → `selection.pack` |
| `.matches(*, now=None) -> [Match]` | the simple legs of one pass: `candidate_matches` over the same snapshot, reads, gate and index as `find_loops` |
| `.step(*, now=None) -> [Receipt]` | find, then propose each loop (pinning the snapshot root and `ontology.root`); appends to `.receipts` |

`registers` (register id → `Register`), `span`, `register_latest` and
`resolver_profile` build the `CounterpartyGate` over each snapshot, and
every register a requirement names is pinned in the proposal. A solver
that pins the newest roots passes `register_latest=registers.get`:
without a reader of the newest roots no leg that rests on a register is
found (question 67).
Deterministic and exact by design — the species smarter solvers must
beat, and the sealed beat's reserve bid.

### `baseline_proposals(snapshot, ontology, *, now, solver="baseline", min_surplus=0, chain_fills=None, reads=None) -> [LoopProposal]`
The baseline's loops on a beat's snapshot as proposals pinning its root —
the reserve bid every replica computes and hands to `auction.outcome` as
`baseline=` — past what the chain has filled (`reads.chain_fills`, or
`chain_fills=`). It was `auction.baseline_proposals` until the clearing
side was kept from importing the solver.

---

## 10. `loopmarket.sigs` — detached signatures (U8's off-feed layer)

All functions lazily import swarmfs's shared signer (`swarmfs.signer`,
`[sig]`; libsecp256k1 through coincurve); without it they raise
`RuntimeError` (except `verify_offer_sig`, which returns `False` —
verification failing closed). Recovery works without coincurve; signing
needs it. A signature is stored as hex: `0x`, then r ‖ s ‖ v with v 0 or 1
(the form eth-keys wrote before 0.14.2, unchanged byte for byte); any other
form is refused.

| function | meaning |
|---|---|
| `maker_address(private_key_hex) -> str` | the Ethereum-style address this key signs as — use as `maker` |
| `sign_offer(offer, private_key_hex) -> str` | recoverable 65-byte signature (hex) over the 32-byte offer id |
| `recover_maker(offer_id, sig_hex) -> str` | the address that signed |
| `verify_offer_sig(offer, sig_hex) -> bool` | recovers to `offer.maker`? malformed input → `False` |
| `recover_public_key(offer_id, sig_hex) -> bytes` | the signer's public key — what handoffs, notices and cases are sealed to |
| `sign_contact_card(private_key_hex) -> (address, sig)` / `contact_card_public_key(address, sig) -> bytes` | a contact card: a signature over sha256(`CONTACT_CARD_DOMAIN` + address), `CONTACT_CARD_DOMAIN = b"loopmarket contact card\n"` — the public key of a key with no signed offer |

Signatures live *beside* offers (`sig/` keys), never inside
`canonical_bytes()` — ids stay stable, roots stay pure.

---

## 10b. `loopmarket.handoff` — sealed handoffs (the address reaches the courier)

Settlement text — the door, the gate code — sealed to the leg counterparty's
public key and written into the place-owner's own book after clearing
(`docs/plans/P1-spacetime-terms.md` §4). ECIES over the makers' secp256k1
keys: ephemeral key, ECDH, HKDF-SHA256, AES-256-GCM. Needs the `sig` extra
(coincurve, cryptography); imports lazily.

| function | meaning |
|---|---|
| `seal(text, recipient_public_key) -> dict` | `{"v": 1, "epk", "nonce", "ct"}` (hex); a fresh ephemeral key each call |
| `open_(record, private_key_hex) -> str` | raises on a wrong key or a tampered record |
| `public_key_of(private_key_hex) -> bytes` | compressed SEC1 |
| `sigs.recover_public_key(offer_id, sig_hex) -> bytes` | the signer's public key from a detached signature — no key registry |
| `sigs.sign_contact_card(private_key_hex) -> (address, sig)` / `contact_card_public_key(address, sig) -> bytes` | a contact card: a signature over a fixed message naming the address, so anyone may seal to a key with no signed offer (stored as `key/<address>`, admitted only in its owner's book) |

## 11. `loopmarket.federation` — the aggregator

Constants: `MAKER = "maker"`, `CLEARING = "clearing"` (book roles; a
`register` book is announced but never folded).

### `Manifest(aggregator, book_root, provenance_root, announcement_root)` — frozen
What an aggregator publishes. `book_root` is the pure fold;
`provenance_root` its attributed decisions; `announcement_root` the
input-set commitment (completeness handle, threat T14). No derived root
since 2026-09-12 (the `idx/` index it named is gone).

### `Aggregator(store_factory, *, aggregator_id="agg-0", ontology=None, register_at=None, span=None, register_latest=None, resolver_profile=None, chain=False)`
`store_factory() -> store` must return fresh writable stores over the
**shared blob space** (all books one blob space — Swarm's, or one
`MemoryBytesStore`). `ontology` is the catalogue a clearing book's loops
are re-checked under (review item 9); without one no loop is admitted.
The next four are the counterparty gate's reads, as `BookClearing` takes
them, for loops whose legs require credentials or accept resolvers by
property: such a loop is admitted only where `register_latest` reads the
registers its record pins, and each pinned root is its register's own. `chain`: a chain decides what is filled, so rival loops are
recorded rather than failing U11 (below; question 25).

| member | meaning |
|---|---|
| `.announce(owner, store, *, role=MAKER)` | register "owner's book is store"; one per owner; re-announce replaces; `ValueError` on unknown role |
| `.retract(owner)` | admission-by-reference's teeth: stop folding an owner |
| `.fold() -> Manifest` | sanitize every announced book, re-check every loop of a clearing book against the maker books, merge under `or_set_resolver`, U11-check, commit all three roots. Deterministic in the announced (owner, root) set and the catalogue: same inputs ⇒ byte-identical manifest, any order |

Before a record of a book is read, the book's trie is walked
(`node_met_twice(store) -> ref | None`, recordstore's `refs_under`): a
book that reaches one trie node on two paths is rejected whole,
`reject/<owner>/*` with the reason `NODE_TWICE` ("holds one trie node at
two places"). A node does not say where it sits, so a few blobs could
otherwise read as any number of records (question 55, decided by Peter
2026-11-27); a book written through recordstore repeats none. `loop` and
the market page ask the same before they copy an announced book.

Admission rules per record (fail closed; every rejection is an
attributed `reject/` record):

| key class | maker book | clearing book |
|---|---|---|
| `offer/` | content address re-derived; readable version; `maker == owner` **or** valid detached `sig/` in the same book | silently skipped (contains its base fold; not its speech) |
| `withdraw/` | only for an offer this book holds with `maker == owner` | silently skipped |
| `sig/` | staged when it verifies; foreign-offer sigs stage with their offer | silently skipped |
| `fill/`, `loop/`, `option/`, `exercise/`, `item/` | **rejected** ("clearing keys in a maker book") | staged |
| `handoff/` | only beside an offer the owner made, `from` the owner | silently skipped |
| `cred/` | only in its subject's own book, under its own content address (R2) | silently skipped |
| `notice/`, `cure/`, `case/` | only as the writer's sealed speech under the writer's own key (`from` the owner, the key's last segment the owner, a readable sealed record and commitment); a key that names no writer, the shape before 2026-10-10, is rejected | silently skipped |
| `key/` | only the owner's own contact card, recovering to the owner | silently skipped |
| anything else | rejected ("unknown keyspace") | silently skipped |

**A clearing book's loops** (review item 9, decided by Peter 2026-10-10):
each `loop/` record is re-derived against the maker books folded so far
by `BookClearing.recheck` — every offer it names in a maker book, every
leg through `verify_leg` (so it fits, within the give's quantity, each
side's requirement met, registers read at the roots the record pins),
the legs a circulation whose id is the record's and its key's, no
inspector party to what it inspects, `balance_fault` — at the record's
own time (`found_at`), so every reader reaches the same answer whenever it
folds; and the book's `fill/` and `option/` records naming the loop must
be exactly the ones clearing it writes (`LoopProposal.fills`,
`clearing.option_holds`). A loop that fails is rejected with its reason,
`reject/<owner>/loop/<loop id>`, and its fills, holds, exercises and item
claims go with it; a record naming a loop the book does not hold is
rejected on its own ("names a loop this book does not hold"). What is
left must be whole (U11) against the makers alone, or the book is
rejected whole. Two books each holding a valid loop over one offer fail
U11 loudly where no chain decides (P1-federated-book.md §3, left open).
Under a chain (`chain=True`, question 25, decided by Peter 2026-10-10)
they are rivals: both loops stay with their records, the fold records one
`rival/<loop>/<rival>` per rival in its provenance — `{loop, owner,
rival, rival_owner, offers}`, the offers they claim beyond what each
holds (two whole fills, a whole fill beside parts, parts past its
quantity) — and U11 excuses exactly those claims (`rival_claims(provenance)
-> {(loop, offer)}`); the chain's finalized beats say which loop took
the offer.

### `Omission(owner, key, announced_root, proof)` — frozen
One record an announced maker book holds at `announced_root` that is
absent from `book_root` and has no `reject/` in `provenance_root`.
`proof` is recordstore's absence proof for `key` against `book_root`
(`verify_proof(proof, book_root) is ABSENT`, no store access); `None`
when `book_root` is empty.

### `audit_manifest(manifest, blobs, *, store_type=RecordStore, expected=()) -> list[Omission]`
The T14 cross-audit from the manifest alone: (announced set) − (speech
under `book_root`) over `offer/` and `withdraw/` keys of every
`MAKER`-role announcement, sorted by owner then key. With
`expected=channel.announced()` (§11b) a maker book announced on the
channel and absent from the manifest's announcement set is an omitted
book too (`announce/<owner>`, proven absent under `announcement_root`).
Empty for an honest fold. Not audited: `sig/` (dropped-without-rejection
by design), clearing books (every fold re-checks their loops and U11
covers what it admits) and a book rejected whole (`reject/<owner>/*`:
nothing of it was dropped in silence, and its reason is there to check).

## 11b. `loopmarket.announce` — the announcement channel (2026-09-14)

How a book becomes discoverable: `Announcement(owner, book, role="maker",
seq=0)` — the owner's book spec and role (`maker`, `clearing`,
`register`), latest per owner, retractions applied. Every backend has
`.announced() -> [Announcement]` (sorted by owner), `.announce(book,
role="maker", *, owner=None)` and `.retract(*, owner=None)`.

| name | meaning |
|---|---|
| `open_announcements(spec, *, key=None)` | `chain:RPC_URL@CONTRACT` (`ChainAnnouncements`: the `LoopBookRegistry` event log, `msg.sender` the owner — the announcement authenticates the book, U8; web3 lazy, `chain` extra; the raw logs are decoded here, so an announcement whose `book` is not UTF-8 or holds a control character reads as that owner's latest announcement with U+FFFD in those places, a book no reader opens, and stops nobody), `file:PATH`, `memory:` (`MemoryAnnouncements`); several comma-separated are one channel (`UnionAnnouncements`, the later member winning) |

`LoopBookRegistry` is deployed on Gnosis at
`0xD4379E494a488411D964BebDb210C0bf628d97af`.

---

## 12. The keyspace

One book = one recordstore keyspace = one root per version:

```
offer/<offer_id>        the immutable offer record (v1–v7)
sig/<offer_id>          detached maker signature, hex (never in identity)
withdraw/<offer_id>     1 — monotone tombstone: the offer is closed
fill/<offer_id>         {"loop": <loop_id>} — pure function of the decision (a give taken in part: fill/<offer_id>/<loop_id>)
loop/<loop_id>          the cleared proposal record (v2 since 2026-09-29 with its register_roots)
handoff/<loop_id>/<offer_id>  sealed settlement text, the place-owner's own filled offer (maker books; folded only for the owner)
cred/<subject>/<statement_id>  {"statement", "presentation"} — a statement about a key, in its subject's own book (R2)
notice/<loop_id>/<offer_id>/<writer>    a sealed notice to the giver, the claimant's own speech (R6)
cure/<loop_id>/<offer_id>/<writer>      the giver's sealed cure (R6)
option/<offer_id>/<loop_id>    {"option", "holder", "until", "qty"} — a hold written with an option's fill (C2; clearing books)
exercise/<offer_id>/<option_loop>/<loop_id>  {"qty"} — what an exercise took of a hold (clearing books)
item/<h>/<maker>/<loop_id>     {"offer", "until"} — a maker's claim on an item (I2; clearing books)
key/<address>                  a contact card: the signature its public key is recovered from (the owner's own book)
case/<loop_id>/<offer_id>/<kind>/<to>/<writer>  a sealed claim, answer or ruling to one recipient (kind: claim | answer | ruling; the writer's own book)
auction/<beat>                 {"v", "beat", "book_root", "revealed_set", "winners", "solver"} — a sealed beat's recorded outcome (the clearing's own book; not folded)
origin/<offer_id>       {"owner", "root"}        (provenance store)
reject/<owner>/<key>    {"owner", "reason"}      (provenance store; `reject/<owner>/*` is a book rejected whole)
rival/<loop>/<rival>    two loops over one offer, under a chain (provenance store)
announce/<owner>        {"role", "root"}         (announcement store)
```

Maker books write `offer/`, `sig/`, `withdraw/` (and the sidecars
`handoff/`, `cred/`, `notice/`, `cure/`, `key/`, `case/`); clearing books
add `fill/`, `loop/`, `option/`, `exercise/` and `item/`; a register is
its own store (`status/`, `revoked/`, `suspended/`, `accredit/`,
`title/<h>` — a land or vehicle register's holder of an item, I4 —
`heartbeat`, `chain`, §8g), never folded; there is no index in any book (the `idx/{c,t,g}`
prefixes retired 2026-09-12, and the manifest's `index_root` with them);
`origin/`, `reject/`, `announce/` only in an aggregator's provenance and
announcement stores.

## 13. Record formats

**Offer, v3** (2026-09-12, `docs/plans/P1-spacetime-terms.md`): no
`service`/`where` — where and when the thing changes hands are terms in
`concepts`: a bare geo or time term (`geo(41.85..41.95,12.4..12.6)`, a place node, a region, a
window `time(a..b)`, a named time) and, for a route or a transport, the
two ends `from`/`to`, `depart`/`arrive`. Handover coordinates match when
one side contains the other (the seller delivering anywhere in the city
serves the want at the door; the buyer collecting anywhere is served by the
shop); a want that names none does not care. `valid` may have a `null` end
(stands until withdrawn). A v3 record carrying `service` or `where` is
refused on read, and a v1 or v2 offer matches nothing (`check_match`). A
v3 record:

```json
{"v": 3, "maker": "amara",
 "gives": {"type": "thing",
           "concepts": ["geo(41.85..41.95,12.4..12.6)", "piano-lesson",
                        "time(2026-10-01T00:00:00Z..2026-12-31T23:59:59Z)"],
           "qty": 1.0, "unit": "course", "divisible": false},
 "wants": {"type": "tokens", "issuer": "amara", "amount": 100},
 "valid": [1699999999, null],
 "ontology_root": "…64 hex…", "registry_version": "4.1",
 "contract_version": "0.1",
 "bond": 0.0, "oracle": "countersign", "arbitrator": "", "nonce": 1}
```

**Offer, v2** (read for good under its id — U2 — and never matched or
made since the 2026-10 review's item 12; v1 lacks
`registry_version`/`contract_version` and says `"v": 1`):

```json
{"v": 2, "maker": "amara",
 "gives": {"type": "thing", "concepts": ["piano-lesson"], "qty": 1.0,
           "unit": "course", "divisible": false},
 "wants": {"type": "tokens", "issuer": "amara", "amount": 100},
 "service": [1700000000, 1707776000], "where": [41.9, 12.5, 5000],
 "valid": [1699999999, 1702592000],
 "ontology_root": "…64 hex…", "registry_version": "4.1",
 "contract_version": "0.1",
 "bond": 0.0, "oracle": "countersign", "arbitrator": "", "nonce": 1}
```

**Offer, v4** (2026-09-14): every number a `rat` string; `step` and `min`
in place of `divisible`; a want may be `{"type": "parts", "parts": [...]}`:

```json
{"v": 4, "maker": "buyer",
 "gives": {"type": "tokens", "issuer": "buyer", "amount": "60"},
 "wants": {"type": "parts", "parts": [
     {"concepts": ["ticket"], "qty": "2", "unit": "unit", "step": "2", "min": "0"},
     {"concepts": ["transport"], "qty": "1", "unit": "unit", "step": "1", "min": "0"}]},
 "valid": [1699999999, null],
 "ontology_root": "…", "registry_version": "4.2", "contract_version": "0.1",
 "bond": 0.0, "oracle": "countersign", "arbitrator": "", "nonce": 1}
```

**Offers, v5–v7** add `requires`, a `Bond` deposit (v5), the counterparty,
legs, resolver and claim-period requirements, `claim_max` and an option's
`underlying`/`exercise` (v6), and a deposit's `deductible` (v7) — §1's
`Offer` entry; each re-encodes in its own version, so earlier ids never
move (`tests/test_v5_record.py`, `tests/test_v6_record.py`).

**Loop, record version 3** (`LoopProposal.to_record()`):
legs in sorted `key` order, each naming its want, its gives and the
quantity `taken` from each; a simple leg's exact `rate`; the node
`potentials` (the clearing prices, public while offers are plaintext — P4
§5 item 4; outside `loop_id`, which hashes the legs alone); all numbers
`rat` strings; `register_roots` when the proposal pins a register.
Readers of the 2026-08 shape find `give` (the first give).

The `potentials` are the least ones and the `surplus` is what they bear,
exactly. Versions 1 (2026-09-14) and 2 (2026-09-29, with `register_roots`)
have the same fields, and state the potentials and the surplus that one
round per maker and one more gave: for a loop with a leg that sums its
gives that can be less than the loop bears. A reader re-derives each
record by the arithmetic of its version (`BookClearing.recheck`), so no
clearing book written before stops re-deriving; a clearing writes
version 3.

```json
{"v": 3, "loop_id": "…", "solver": "loop-cli", "found_at": 1700000000,
 "book_root": "…", "ontology_root": "…", "surplus": "611/5000",
 "nodes": ["amara", "bruno", "chen"],
 "legs": [{"give": "<id>", "gives": ["<id>"], "taken": ["1"], "want": "<id>", "rate": "52/25"}, …],
 "potentials": {"amara": "1", "bruno": "26/25", "chen": "…"}}
```

`solver` and `found_at` are the clearing book's claim: the id hashes the
legs, so another book can hold the same `loop/<id>` with other values,
and the fold keeps one of them. `found_at` is the clock of the fold's
re-check (THREATS T21). Where a clearing contract is set, who solved a
loop is the submitter of the finalized beat that recorded it, and when
it cleared is that beat's time; the commands read those (`challenge`,
`watch`, `countersign`) and not the record's fields (question 69).

**Fill** (`LoopProposal.fills()`): a want's, at `fill/<offer>`,
`{"loop": "<loop_id>", "gives": [{"offer": "<id>", "qty": "<taken>"}]}`; a
give taken whole, at `fill/<offer>`, `{"loop": "<loop_id>", "qty": "<taken>"}`;
a divisible give taken in part, at `fill/<offer>/<loop_id>`, the same
record — several loops each take their share, the remainder stays open
(`OfferRegistry.available`), and the fills of one give may not sum past
its quantity (U11 raises "oversold"). Nothing else, ever: no wall clock
(fill determinism), no prices (P4 §5 item 4). The 2026-08 fill was
`{"loop"}` alone and still reads.

## 14. Invariants (binding; tests enforce them)

| id | statement |
|---|---|
| **B1** | the core imports and works with no network, no Bee node, no optional dependency |
| **B2** | dependencies point one way: loopmarket → ontodag → recordstore → (Swarm, lazily) |
| **U1** | exactly one side of every offer is a Thing, one is Tokens, and the token issuer is the maker |
| **U2** | offers are immutable canonical values; `from_record` dispatches on `"v"`, raises on unknown versions and reads a record only if it is the canonical bytes of its offer, every field of its type; offers re-encode in their native version |
| **U3** | clearing trusts no solver: pin equality, per-leg re-derivation against the current book, full re-checks, one atomic commit |
| **U4** | solvers work on snapshots and pin roots in proposals |
| **U5** | rates are positive; no signed prices anywhere |
| **U6** | the baseline solver is deterministic: same book, same loop, every replica |
| **U7** | vocabulary fails closed: unknown categories never match |
| **U9** | exact rationals in everything clearing re-verifies: quantities, amounts, rates, potentials and surplus are `Fraction`s, records spell them `n/d`, no epsilon in a gate (the solver's `-log` search may float) |
| **U11** | no partially-filled loop survives a merge unnoticed: `verify_loop_atomicity` on every reconciled commit and every fold, raising rather than repairing — every loop holds a fill for each leg, every fill (and every `option/`, `exercise/` and `item/` record) names a present loop, and the partial fills of one give never sum past its quantity. Under a chain the fold records rival loops' shared claims and leaves them to the chain (question 25) |

The other planned invariants of **U8–U14** (offer authenticity,
load-bearing pins, cost-borne statistics, no protocol emissions,
numeraire-free scoring) are specified in `docs/plans/` and enter the
binding set as their enforcing code lands — U8's fold rules and U10's
matching half are already running (§11, §5).

## 15. Environment

| variable | used by | meaning |
|---|---|---|
| `BEE_API` | live tests, `demo_federation.py`, `install.sh` | Bee node API, e.g. `http://localhost:1633` (a light node suffices) |
| `BEE_BATCH` | " | a purchased postage batch id (never auto-buys; prefer mutable for feed-heavy work) |
| `BEE_SIGNER` | gated tests, `loop` | throwaway 32-byte hex key for the shared-catalogue/book feeds; at the CLI, the maker's key |
| `LOOP_CORE` | `demo_federation.py` | `0` skips adopting ontodag's `core` pack (needs ontodag>=0.19) and uses the eleven-category toy catalogue |
| `LOOP_HOME` | `loop`, `install.sh` | the CLI's home (`~/.loopmarket`): `config`, the default book `book/`, the setup's catalogue `catalogue/` and record `setup.json` |
| `LOOP_PYTHON` | `install.sh` | the Python version (or range) to install loop with; by default `>=3.11`, `>=3.11,<3.14` for the Swarm version while coincurve has no 3.14 release; an installed one is used when it fits |
| `LOOPMARKET_REF`, `LOOP_SETUP` | `install.sh` | install from GitHub at that ref instead of PyPI; `0` skips the setup at the end |
| `LOOP_<SETTING>` — `LOOP_BOOK`, `LOOP_CATALOGUE`, `LOOP_PEERS`, `LOOP_MAKER`, `LOOP_TERMS`, `LOOP_VALID`, `LOOP_NOW`, `LOOP_CONFIRM`, `LOOP_RENDER`, `LOOP_LIMIT`, `LOOP_REGISTRY`, `LOOP_BEAT`, `LOOP_ESCROW`, … | `loop` | the environment layer of the settings table (§17): every setting `KEY` reads `LOOP_KEY`; `BEE_*` is shared with odag |
| `LOOP_CHAIN_RPC`, `LOOP_CHAIN_KEY` | `scripts/gate_*.py`, `scripts/deploy_*.py` | the chain's RPC and the deploying or clearing key for the live gates (never printed) |
| `ONTODAG_HOME`, `ONTODAG_STORE` | `loop`, via odag | where the inherited odag config and active store (the default catalogue and the personal names layer) live |

Live test suites: `tests/test_swarm_book.py` (the P0 triangle on a live
book), `tests/test_swarm_federation.py` (per-maker feeds, two
aggregators, clearing feed, follower), `tests/test_swarm_register.py` (a
register on a Swarm feed read at its tip, a stale pin refused after a
revocation). All skip without the variables; all use timestamped topics
so reruns inherit nothing.

## 16. Exceptions

| exception | raised by | meaning |
|---|---|---|
| `ValueError` | constructors, `from_record`, `attach_signature`, `announce` | malformed values, unknown record versions, non-recovering signatures, unknown roles |
| `KeyError` | `get`, `withdraw` | no such offer in this book |
| `PartialLoopError` | `verify_loop_atomicity` (reconciled commits, folds) | a merge stranded a partially-filled loop (U11) |
| `MissingExtra(RuntimeError)` | `sigs.*` and sealed handoffs without `[sig]`; the announcement channel, beat, escrow and sealed beat on chain without `[chain]` | a missing extra, the message naming the `pip install` that brings it; `loop` prints it as one line, exit 1 |
| `RuntimeError` | `Ontology.persistent` without `EagerOntoDAG` | missing optional machinery |
| `TypeError` | `Ontology.commit` on in-memory catalogues | nothing to commit to |

## 16b. `loopmarket.browser` — the market page's Python

Runs under Pyodide in the page `browser/` (docs/plans/BROWSER.md §5a,
§5b, §5c); answers are JSON text.

| member | does |
|---|---|
| `MarketPage(js_store, bridge=None)` | over the page's blob store (`download`, `downloadMany`, read through ontodag's `JsBytesStore`); `bridge` defaults to Pyodide's `run_sync` (JSPI); with ontodag's `RETRY` it reads only fetched blobs (`cached`) and a fold that needs more raises `NeedBlobs`, for the page to fetch and fold again (Pyodide on iOS) |
| `MarketPage.fold(books_json)` | `books_json` lists `{owner, book, role, root}`; each maker book is read as its announced owner's and folded by `Aggregator`; clearing books and books without a root are listed with why they were left out, and so is a book that does not read (blobs that cannot be fetched, a record the schema refuses, one trie node at two places), as `loop fold` leaves it out; the answer adds `folded`, `offers` (the records under `offer/`) per book, `book_root` and the fold's `rejections` |
| `MarketPage.offers(text="", now=None)` | the fold's open offers as `loop offers` lists them (`columns`, `rows`), those mentioning `text` |
| `MarketPage.catalogue()` | the default catalogue (ontodag's prelude, core and loop's markers: `cli.setup.fill_catalogue`), built in memory once |
| `MarketPage.search(categories, now=None)` | the fold's open offers with a part that satisfies every category, as `loop offers CATEGORIES` lists them; a category the catalogue does not know is an `error` (U7); relative times are read with the clock |
| `SavedSearches(searches=None, name="searches.json")` | the person's saved searches, a local JSON file (`format: "loopmarket saved searches"`), never on Swarm; `from_text(text, name)` (a `ValueError` for another file, or one holding a search that does not read), `text()`, `saved(name)`, `summary()` |
| `SavedSearches.add(name, categories)` / `remove(name)` | add or change a search (a change forgets what it had seen) / remove one |
| `SavedSearches.run(market, now=None)` | every search against the fold: its `rows`, and which are `new` (not yet seen), or its `error` |
| `SavedSearches.mark_seen(name, ids_json)` | count these offer ids as seen by that search |
| `MakerBook(maker, catalogue, now=None, recover=None)` | your book as a maker, the one `loop setup` names for the key (`topic`: `swarm:loop-` and the address's first 8 hex digits); `recover(offer_id, signature)`, the address a signature recovers to, checks each signature before it is stored (loop's own by default, the page's JavaScript secp256k1 in the page) |
| `MakerBook.prepare(line)` | the offer a line makes, as `loop give` and `loop want` make it (`cli.entry.offer_and_notes`), not yet published: its `id` (what the page signs), the approval `block` `loop` prints with its notes under it, and the `notes` alone (a price reused from an earlier offer is one) |
| `MakerBook.publish(offer_id, signature, feed_root, blobs)` | a prepared offer with the maker's signature over its id, into the book the feed holds (read first, so what another device published stays), committed onto `blobs` (ontodag's `StagedBlobs`): the `root` to point the feed at, and the maker's open offers as they will be (`mine`). Staged only: the book this object holds, and the prepared offer, stay as they were until `confirm` |
| `MakerBook.withdraw(offer_id, feed_root, blobs)` / `fetch(feed_root, blobs)` | withdraw one of the maker's open offers the same way (refused for a filled one; staged until `confirm`) / the book as its feed holds it |
| `MakerBook.confirm(root)` | the feed reads back `root`: the change `publish` or `withdraw` staged under it is the maker's book from now. The page calls it after the upload and the feed's read-back; an `error` when no change waits under that root |

A book whose blobs cannot be fetched, or whose chunks did not match their
addresses, is left out of the fold and listed with why; when no announced
book at all can be read the fold raises, so a node that is down is never
an empty market.

## 17. `loopmarket.cli` — the `loop` command line

Console scripts `loop` and `loopmarket` (alias); `python -m loopmarket`
without installing. Design record: `docs/plans/cli.md`. Tooling, not
protocol: it encodes only what the schema holds, refuses the rest loudly,
and never scales, rounds or tolerates a quantity.

### Invocation

```
loop [GLOBAL-FLAGS] COMMAND [ARGS]     one command
loop [GLOBAL-FLAGS] < script            a batch: one command per line, # comments
loop                                     a prompt on a terminal (quit/exit to leave)
```

Global flags precede the command and are the flag layer of the settings
table: every setting has one, its name with dashes (`--registry SPEC`,
`--bond DEPOSIT`, `--require-point AMOUNT`; `loop help` prints each), and
a few are short: `-f SPEC` (or `--book SPEC`), `--peer SPECS`, `-n N`,
`--raw`/`--render`. Beside them `--version` and `--help`. Read commands
also take `-o FILE` (the prompt has no shell redirect), `-n N` and
`--raw`/`--render` after the command. Exit codes: 0 success; 1 an error,
or a command's own answer "none" or "no" (`loops`, `matches`, `clearing`
with nothing to report; `give`/`want` not published at the question); 2
usage, or an act done in part (`finalize` with a reservation refused).
Errors go to stderr as `loop: ...`; commands are silent on success except
`give`/`want`, which print the new id.

**A batch stops at the first line that fails**: one that does not parse,
one `loop` refuses (`loop: ...`), or one whose command ends with 2. It
says `loop: stopped at line N`, runs nothing after that line and exits
with its code: the lines of a script depend on the ones before them, and
what a later line does is publish. A command's own 1 is an answer and the
batch goes on; with no failure a batch exits with its last command's
code, so a final `loops` or `clearing` is a predicate. The prompt goes on
after every line.

### Grammar (ontodag's, plus two conventions)

A token after `give`/`want` is one of:

| token | meaning |
|---|---|
| bare word | a category (nothing bare is reserved; unknown fails closed, U7) |
| `head(param)` | an ontodag term in ontodag's spelling; quote the parentheses in a shell, bare at the prompt and in scripts |
| bare number **first**, `[MIN..]QTY[UNIT][:STEP]` (`10kg`, `3`, `1000:1`, `50kg..100kg:25`) | the quantity: a unit suffix ⇒ `qty`, `unit`, continuous (step 0); a bare count ⇒ indivisible, unit `unit`; `:STEP` the granularity a fill must be a multiple of; `MIN..` before it the give-side floor, the least one fill may take; omitted ⇒ the schema default. A step or floor on a want refuses (the give's step and floor decide the fill) |
| bare number **last** (`100`, `12.5`, `100/3`) | the price, on the maker's scale: digits, a decimal point, or `N/D` as the block prints a price no decimal holds; omitted ⇒ the maker's last unit price for the same side and bare categories, × quantity, marked in the block; no earlier offer, or a thing with no bare category ⇒ error. A last token `12,50` with no price before it is refused: with a comma it is a place |
| `+` between parts (`want` only) | a **composed want**: each part reads as a want line without its price (a bare number first is that part's quantity, no `valid(...)`), the last bare number of the line prices the whole; refused in a `give` |

Numbers are exact (U9): a decimal as typed is the rational it spells
(`99.99` is 9999/100), and the v4+ record stores every number as a
reduced `n/d` string, so the CLI and the API encode the same offer byte
for byte.

**The one interpreted head** is `valid(DURATION | A..B | A..)` → the
offer's `valid` window (`A..` stands until withdrawn). A startup check
refuses a catalogue that declares `valid` as a dimension head. Everything
else is a catalogue term. Where and when the offer holds are **bare**
terms (2026-09-13: no `where`/`when` head): a place name, a rectangle, a
window — `give vegetable-box shop 5`, `want vegetable-box door 6`. Omit
them on a want and it does not care; omit them on a give and it says
nothing about where or when. A route's ends keep their heads,
`from(...)`/`to(...)`. The `terms` setting adds default terms to every
line that does not already state that coordinate (`set terms my_home`).

**Terms** pass into the description, elaborated by *kind*, never by head
(the CLI names no head). A *catalogue* name stands as spelled (`shop`,
`rome`, `my_home_4th`, `autumn`): ontodag orders it. A *private*
name — one only the personal store holds, which the pinned root cannot
carry — publishes as the dimension term it hangs under (`my_home` →
`geo(41.855033..41.944967,12.439544..12.560456)`) and is printed as a
note; a place filed under a word the catalogue has since gained is the
catalogue's word on the line, and a note says so; a private name with no such term is refused, never read as a
literal. A bare coordinate literal (`41.90,12.50+-5km`, `41.90,12.50`, or
bounds; §2) becomes the rectangle ontodag reads it as, in its canonical
bounds, under the rectangle head the catalogue marks as a handover
coordinate, and a role of geo takes it bare (`from(41.90,12.50+-5km)` →
`from(…)`, its bounds); the old `LAT,LON,RADIUS` is
refused with the fix named; a bare relative time
(`today..+7d`) is elaborated to fixed UTC under the calendar one. A term of a *linear* or
*count* head (`mass(...)`, `count(...)`) is accepted by the parser and
**refused at publish** with the coupling plan named: quantities are
fields today; a private name that stands for such a term is refused the
same way. A floor alone or a ceiling alone in quantity position
(`10kg..`, `..11kg`) parses and refuses, naming the spelling that says how
much. A number is written with the digits 0 to 9, and in full: `1e3` is
refused (it read as one of the unit `e3`), as is a floor with no step
(`3..5`), a step with a unit (`3kg..5kg:2kg`) and a floor in another
unit than the quantity's.

**Time** (input vocabulary, stored absolute UTC): ontodag's relative times
(its question 31) — `now`, `today` (the UTC day), `tomorrow`,
`+90d`/`-2h`/`+90min` (an offset from now is a duration) — any ontodag time
literal (`2026-10`, `2026-10-01`, `2026-10-01T10:00:00Z`), and ranges
`A..B`, `..B` and `A..`, read by ontodag's own code, so a time term reads
the same in `loop` and `odag`: `..B` is open at the start (`now..B` is
from now), and an instant closing a range is the second before it. In
`valid(...)`, the offer's own field, `..B` stands from now and `A..` until
withdrawn. A name whose node hangs under a `time(...)` term is a window
too (`evenings`). **Durations** are ontodag's, read by its duration
arithmetic in its units — `s`, `min`, `h`, `d`, `wk` (`30d`, `2h`,
`90min`, `1wk`, `1/2d`) — and printed as ontodag prints them, in the
largest unit the value is whole in (`90min`, `36h`, `2wk`). A bare `m` or
`w` is refused with the fix named (`90m is metres in ontodag; write
90min`; ontodag has no `w`, `W` is watts), never read as minutes or a
week (review item 11), and `set` refuses one in a duration setting when
it is set. Sizes after `+-` (or `±`) are ontodag's lengths: `5km`, `500m` (a unit
is required).

### Commands

| role | command | does |
|---|---|---|
| maker | `give [QTY] CAT\|TERM... [PRICE]` | resolve, show the block, confirm, publish, commit, print the id. A thing is at every place and time its line names: two places that share nothing, or two days, are refused (for either, two offers); two that overlap are where they overlap |
| | `want [QTY] CAT\|TERM... [PRICE]` | the other side |
| | `withdraw ID` | tombstone one of my open offers (id or unique prefix); filled refuses |
| | `option ID [--until T] [--premium X] [--for WANT]` | write an option on my open give: a give of `option(<its concepts>)` naming it as `underlying`, exercisable from now until T (a duration or an instant), priced at the premium; left out, the window is `option_window` of the lead and the premium `option_premium`'s (suggested from the book's demand by default), both shown with their reasons; `--for WANT` answers a want of an option on a thing like mine (checked to meet it); v6, its hold recorded on chain since the 2026-09-29 clearing contracts |
| | `exercise OPTION... PRICE` | as the options' holder, want their offers (the quantities held) at PRICE while the windows are open; anyone else is refused; several options: one composed want of their offers, all or nothing, open until the first window closes (2026-09-29) |
| | `holds` | every hold in the fold: offer, option, holder, until, what is left, active (named `options` until 2026-09-29) |
| | `mine` | my offers, all states, each state read from the fold (a fill is in the clearing's book or on the chain, not in mine) |
| | `place NAME LAT,LON+-SIZE [ADDRESS...]` | a place node under the rectangle a coordinate literal spells (§2; the square SIZE either way, or a position, or bounds), written to odag's active store (adopts the prelude there if absent); the address is settlement text on the node, shown in the block of an offer naming the place and sealed to the cleared counterparty. A NAME the pinned catalogue holds is refused, with a free name to type: on an offer line that word is the catalogue's |
| | `handoff ID TEXT...` | what my offer's cleared counterparty may read (replaces the place text for this offer); kept in `$LOOP_HOME/handoffs`, sealed by `watch` once filled. A handoff already sealed is not replaced: stderr names whom it is sealed to and for which loop, the text is kept for loops still to come, and the exit code is 1 where the offer is filled and none can come |
| | `watch [--once]` | poll the fold every `interval`: report my fills, seal pending handoffs to the counterparty's key (from the signature on their offer; under a chain only once a finalized beat recorded the loop, question 25), open incoming ones with `bee_signer`, and the notices, cures and case records sealed to me (a notice only from the leg's wanter and a cure only from its giver, anyone else's never read; a claim only from the escrow reservation's wanter, an answer from its deposit's giver, a ruling from its resolver, anyone else's set aside on stderr, and without an escrow none reported, stderr saying how many wait; a record that does not open with my key, or does not read as its kind, reported as unreadable); with `escrow` set, `unbacked ID in loop …` once for each fill of a want of mine that asks a deposit and has no reservation behind it in that escrow (under a chain, once a finalized beat recorded the loop; question 64); `--once` is one pass, exit 1 when nothing new |
| | `handoffs` | every handoff sealed to me, opened (exit 1: none) |
| | `want PART + PART... PRICE` | a composed want on one line: every part resolved, one price for the lot, published as one v4 offer — all the parts or nothing |
| | `draft [NAME] want\|give ...` | stage one resolved offer (price optional) or part in `$LOOP_HOME/drafts` (a file, never the book; no id); re-drafting a name replaces it; numbers name the unnamed |
| | `draft [NAME] A + B ...` | compose drafts (want side only, flattening, a priced part refused); a single name copies |
| | `drafts` | every draft in canonical spelling — the line `offer` will speak — with the typed spelling and notes beneath (exit 1: none) |
| | `offer NAME [PRICE]` | a draft becomes an offer: its own price, the given one, or the price memory; block, question, publish, draft removed; a composed draft publishes as one v4 offer |
| | `discard [NAME\|N ...]` | drop drafts; alone, empty the list |
| reader | `categories [WORD]` | what is above and below WORD in the catalogue, each word below with how many are below it (alone: the catalogue's top); in a pipe, `above\tNAME` and `below\tNAME\tCOUNT` lines; an unknown word is an error naming the near ones (question 36) |
| | `offers [CATEGORY...]` | open offers in the fold, filtered through `satisfies`; the state of one that pins another catalogue root than this session's reads `open, another catalogue` (it matches nothing here until re-posted, question 57) |
| | `show ID` | one offer as the approval block, plus `state`, and a `note` when it is open and pins another catalogue root, when its `require_escrows` list names no escrow, and, for a want of mine that asks a deposit with `escrow` set, for each fill behind which that escrow holds no reservation (question 64) |
| | `matches` | every feasible handoff in the fold, read as `loops` reads it: what is left of each offer, the chain's fills and the escrow's holdings where they are set, and the counterparty gate, so an option's leg and a leg behind a required credential are listed where they hold (exit 1: none) |
| | `status` | book and catalogue specs and roots, counts (the categories as `categories` counts them), settings in force; `maker` is the identity an offer would take, the key's address where no name is set |
| solver | `loops` | profitable loops on a pinned snapshot; prints, never clears (exit 1: none) |
| clearing | `clearing` | `BookClearing` over the fold; with `peers`, my book first absorbs the fold; fills committed to my book (exit 1: nothing cleared). `clear` is an alias. With `beat` set the chain is the fill authority, so what cleared fills nothing until a finalized beat records it: a note on stderr says so and names `propose` (question 65) |
| plumbing | `set [KEY [VALUE]]` | list / show / durably change a setting; unknown keys are errors; a value is read at set time by the reader the commands use, so one that every later offer would refuse is refused here (and one that arrives by a flag or the environment is refused by the command that reads it); a validity that has ended is refused; a path (`catalogue`, and the `rs:` and `file:` paths of `book`, `peers`, `registry` and `registers`) is kept absolute, so the config names one store from every directory, and a `catalogue` with nothing there yet is a note; where a flag or the environment still wins, stderr says what stays in force |
| | `export` | my offers that are neither withdrawn nor filled (by the fold, as `mine` reads them), as JSON lines of canonical records: a withdrawal and a fill do not travel with a record, so a closed offer is left out, and so is another maker's |
| | `import [FILE]` | publish records from FILE or stdin; ids survive. Every line is read before one is published. A record of another maker is published too, with a line that says so: a fold admits it from my book only with its maker's signature |
| | `setup [--defaults]` | the setup dialog (`docs/plans/cli.md` §16): the ontology (core, core with domain packs, or a store of yours), the identity (a key of loop's own, or the Bee node's key), the book (on Swarm or on this machine), and with a node the postage batch, the key's xDAI (paid from the node's wallet only on a yes) and the announcement; writes `config` and `setup.json` (what it chose, never a key). `--defaults` takes every default and spends nothing. A `loop` started on a terminal before any setup runs it first (Ctrl-C skips it) |
| | `help`, `--version` | `help` starts with the User Guide's address |
| chain | `propose` | clear locally as `clearing` does and post each loop as one beat on `beat` (the contract's verdict asked first; the bee_signer key pays the bond); with peers or a registry my book first takes the fold's makers' records, never another clearing's loops and fills (question 25) |
| | `beats [--open]` | every beat on the contract: submitter, root, fills, state |
| | `challenge BEAT [LEG] [--check] [--book SPEC]` | find the record behind a beat, re-derive every leg off chain and by the verifier for free, send only what convicts (exit 2: no record anywhere). The loop's line names the beat's submitter as its solver, and the record's own `solver`, where it differs, as its clearing book's claim |
| | `finalize BEAT` | after the window: fills recorded on chain; with `escrow` set, each bonded give's share reserved per fill. A beat already finalized (by anyone) is not sent again: the command reserves what the escrow does not hold yet. Exit 1 for a cancelled beat, 2 when no loop record was found or a reservation was refused. A reservation is refused, among other reasons, when the give's deposit was declared and never paid in: the beat is finalized all the same (the contract compares the declaration with the requirement, not with the escrow's balance), and the fill stands with nothing reserved behind it (THREATS T22) |
| | `commit` / `reveal [BEAT]` / `outcome [BEAT] [--check]` / `sealed [BEAT]` | the sealed beat on `auction`: seal my loops, open them, derive a closed beat's winners and post them, read a beat |
| | `deposit [ID] [--check]` | fund my gives' declared bonds on the `escrow` contract in the gas token |
| | `reservations [--all]` | the escrow's reservations behind my legs (bonded gives, my filled wants' gives): amount, wanter, resolver, claim period, state |
| | `countersign OFFER` / `cancel OFFER` | the wanter's receipt (the reservation returns; never on cover) / the giver's cancellation (the ladder's amount at this lead to the wanter) |
| | `assign OFFER KEY` | the wanter assigns the claim on the reservation to KEY (not while a claim is open) |
| | `settle OFFER [SPLIT]` | quiet after the claim period; with SPLIT — `all`, `N%`, `NxDAI` or an amount on my scale at my `default_asset` price — my signature of a split, the second settling it |
| | `extend-claim OFFER DURATION` | the giver lengthens the claim period (tail cover) |
| | `collect [--check]` | payouts my address refused, waiting in the escrow's `owed` |
| | `cred [SUBJECT]` / `cred present FILE [--presentation FILE]` | the statements presented about SUBJECT (me) with their state under the registers I read / present a statement about me in my book (R2) |
| | `register issue SUBJECT CATEGORY --until T --evidence HASH --paid-by subject\|relier [--kind K] [--path ROOT]... [--deposit OFFER@ESCROW] [--scheme HASH]` | run a register in this session's book (`-f SPEC`, announced with `announce --role register`): issue a statement, its record printed for the subject; `revoke`/`suspend`/`reinstate STATEMENT`, `accredit ISSUER CATEGORY --until T`, `transfer ITEM KEY` (a title register's holder, I4), `heartbeat`, `status` — each write heartbeats and commits a root naming its predecessor |
| | `contact-card` | write my contact card into my book, so anyone may seal to me (a claim to me as arbitrator, a notice when I have no signed offer) |
| | `claim OFFER AMOUNT [--evidence R] [--text T]` | as a reservation's wanter, when its resolver is one named arbitrator (a key): the claim — `all`, `N%`, `NxDAI` or on my scale — sealed to the arbitrator and the giver |
| | `answer OFFER [--evidence R] [--text T]` | as the giver: answer the claim of the reservation's wanter, sealed to the arbitrator and the wanter (a claim anyone else sealed to me is refused, never answered) |
| | `hold OFFER` / `rule OFFER AMOUNT --reason TEXT` | as the arbitrator: the escrow's `hold` (the timeout stops), and the final ruling — the escrow pays it less any deductible, the reasons sealed to both parties |
| | `cases` | the claims, answers and rulings involving me |
| | `arbitrators [--trust KEYS]` | a personal view, never a gate: the arbitrators named on escrow reservations where I or a maker I trust was a party, their rulings, who among us lost under one and chose it again with an offer posted after the loss, and the accreditation each presents |
| | `notice OFFER --cure DURATION [--fact STATEMENT]` | as the wanter of a cleared leg: factbond's `Notice` to the giver, sealed to its key beside a commitment, in my book; the opening kept locally for a claim |
| | `cure OFFER [--evidence REF]` | as the giver: answer the leg's wanter's notice on my give, sealed back to the wanter (a notice from anyone else is refused) |
| discovery | `announce [--role maker\|clearing\|register]` / `retract` / `announced` / `fold` | say "my book is here" on `registry` (role `maker` by default; a clearing book says `clearing`, a register `register`); take my standing announcement back (readers stop folding my book, which stays where it is; with nothing standing, refused before any transaction); the standing set; fold the announced books myself, print the root, and on stderr what the fold rejected and why (a loop of a clearing book that fails the re-check among them) and, under a chain, the rival loops the chain decides between |

The escrow verbs name a reservation by its offer's id prefix and, when the
book knows more than one loop that took from it, `--loop LOOP` (a prefix,
or the whole id of a loop the book does not know); they act under the
`bee_signer` key, and the contract decides who may.

### The approval block

`give`/`want` print the fully resolved offer through the same renderer
`show` uses — byte-identical for the same offer (gate G4): side and
concepts, maker, quantity with its *reading* ("up to 10 kg, divisible";
"3, indivisible"; "up to 15 seat, in steps of 1 seat, at least 8 seat"),
price and unit price on the maker's scale, the validity window in UTC
and local time ("until withdrawn" when open), the pins, bond / oracle /
arbitrator, nonce, `offer_id`. Below the block, `note` lines: every
name→value and spelling→term substitution, the defaults added from
`terms`, a reused price with its source offer and age, and the handoff
texts that will be sealed to the counterparty. The nonce is `now` in milliseconds plus the
maker's offer count in the book, so a fixed `now` still gives identical
lines distinct ids.

**Confirmation** (`confirm`): `auto` asks `publish? [y/N]` at a terminal
(default no) and proceeds in a batch — except that a line whose price
was reused **refuses** (fail closed; type the price or `set confirm
off`); `on` always asks, via `/dev/tty` when stdin is the script; `off`
never asks.

### Settings

One rule: **flag > `$LOOP_*`/`$BEE_*` > `~/.loopmarket/config` >
`~/.ontodag/config` (for the shared keys) > default.** `set` writes the
loop config (owner-readable, 0600); secrets print masked.

| setting | env | default | meaning |
|---|---|---|---|
| `book` | `LOOP_BOOK` | `rs:~/.loopmarket/book` | my writable book: `rs:PATH` (odag's on-disk layout) or `swarm:TOPIC` (signed with `bee_signer`) |
| `catalogue` | `LOOP_CATALOGUE` | odag's active store | the store offers pin (any odag spec: `.od` file, `rs:PATH`, `swarm:NAME`) |
| `peers` | `LOOP_PEERS` | none | read-only books folded into every answer: `rs:PATH`, `swarm:TOPIC@OWNER`; comma-separated; an `rs:PATH` that is no directory is an error (a book that is only read is never created). A trusted OR-set union today (U8 admission needs owners: the `fold` command) |
| `maker` | `LOOP_MAKER` | none | my identity; unset with `bee_signer` set and `[sig]` installed ⇒ the key's address, and offers get detached signatures |
| `terms` | `LOOP_TERMS` | none | terms added to every offer whose line does not already state that coordinate, e.g. `my_home now..+90d`; unset ⇒ anywhere, any time |
| `valid` | `LOOP_VALID` | `30d` | how long offers stand (`A..` until withdrawn) |
| `interval` | `LOOP_INTERVAL` | `30s` | how often `watch` polls |
| `now` | `LOOP_NOW` | wall clock | the clock: unix seconds or an ISO-8601 literal |
| `confirm` | `LOOP_CONFIRM` | `auto` | `auto` / `on` / `off` |
| `render`, `limit` | `LOOP_RENDER`, `LOOP_LIMIT` | `auto` | as odag: tables and 50 rows at a terminal, raw and unlimited in a pipe |
| `bee_api`, `bee_batch`, `bee_signer` | `BEE_*` | inherited from odag | the Bee node; `bee_signer` is secret |
| `registry` | `LOOP_REGISTRY` | the LoopBookRegistry on Gnosis, `chain:https://rpc.gnosischain.com@0xD4379E494a488411D964BebDb210C0bf628d97af` | the announcement channel: `chain:RPC@CONTRACT` (LoopBookRegistry), `file:PATH`, `memory:`; comma-separated are one channel; `none` (or `off`): no channel, my book alone. The default not being readable (no `chain` extra, no network, no Bee node) is one note on stderr and my book alone; a registry that was set and cannot be read is an error |
| `beat` | `LOOP_BEAT` | none | the clearing contract `chain:RPC@CONTRACT` (BeatClearing; any other spelling is refused by every command that reads it): `propose`, `beats`, `challenge`, `finalize`; where set, its finalized fills are the fill authority for every read of the fold (`offers`, `show`, `mine`, `matches`, `loops`): a fill in a book hides nothing (review item 9) |
| `auction` | `LOOP_AUCTION` | none | the sealed-proposal beat `chain:RPC@CONTRACT` (SealedBeat) or `memory:`: `commit`, `reveal`, `outcome`, `sealed` |
| `escrow` | `LOOP_ESCROW` | none | the escrow contract `chain:RPC@CONTRACT` (LoopEscrow), or its address alone (a declaration: the record names it and nothing reads the contract); anything else is refused; the record names the address; `deposit` funds, `finalize` reserves |
| `resolver` | `LOOP_RESOLVER` | none | who resolves a contested claim on the deposits `finalize` reserves (factbond's `Assertions`; a give's `arbitrator` wins; empty: my key) |
| `escrow_claim` | `LOOP_ESCROW_CLAIM` | `7d` | how long after a leg's window a claim on its deposit may be opened, when the want asks none; never beyond the give's `claim_max` |
| `claim_min_challenge`, `claim_min_ruling` | `LOOP_CLAIM_MIN_*` | none | the least dispute and ruling windows a claim on the reservations `finalize` makes must name (the escrow refuses shorter at `hold`) |
| `arbitrator` | `LOOP_ARBITRATOR` | none | the resolver my gives name for claims on their deposit (never my own key); a want requiring resolvers matches only a give naming one it accepts |
| `claim_max` | `LOOP_CLAIM_MAX` | none | the longest claim period my gives' deposits carry (v6) |
| `deductible` | `LOOP_DEDUCTIBLE` | none | what a ruled claim on my deposit leaves with me, on my scale like `bond`, held in the deposit's asset at the price the deposit states; for the give's whole quantity (v7) |
| `options` | `LOOP_OPTIONS` | `off` | `on`: every plain give I publish also writes its option, both in one approval block |
| `option_window` | `LOOP_OPTION_WINDOW` | `1/4` | an option's window: a fraction in (0, 1) of the lead to the offer's handover time (its validity's end without one), or a duration; it closes before the handover |
| `option_premium` | `LOOP_OPTION_PREMIUM` | `suggest` | an option's premium on my scale: `suggest` (price × ½ × the chance a buyer comes during the hold and none after it, the rate read from the book's wants for the thing over 30 days; with none, price × window/lead × ½, flagged as a guess), `N%` of the price, or an amount; never below 1% of the price |
| `require_claim`, `require_resolvers` | `LOOP_REQUIRE_*` | none | the claim period I ask of a giver's deposit; the resolvers I accept on my wants and gives — keys, `root:ID`, `min:AMOUNT` (on my scale), `clean:DURATION` (v6, §7a) |
| `trust` | `LOOP_TRUST` | none | makers whose choices of arbitrators `arbitrators` counts beside mine (a personal view) |
| `require_transfer` | `LOOP_REQUIRE_TRANSFER` | none | title registers whose transfer of the item my wants accept as the witness: gives declaring `oracle registry-transfer(ID)` for one of them (I4). The transfer counts when recorded since the loop cleared: with `beat` set, since the time of the finalized beat that recorded the loop (none: not cleared); without, since the loop record's `found_at`, its clearing book's word |
| `require_credentials` | `LOOP_REQUIRE_CREDENTIALS` | none | what my wants require the giver to present: `;`-separated `CATEGORY KIND[,KIND...] [root:ID]... [age:DURATION] [min:AMOUNT]` (v6, R4) |
| `registers` | `LOOP_REGISTERS` | none | registers I read beyond those announced under the `register` role: `ID=SPEC` pairs; read at their heads, pinned in my proposals, consulted for credentials, `root:` resolvers and `watch`'s lapsed statements |
| `bond` | `LOOP_BOND` | none | my deposit on every give: an amount on my scale (deposited as `default_asset` at my price) or `QTY[UNIT] CATEGORY... VALUE` (v5) |
| `default_asset` | `LOOP_DEFAULT_ASSET` | none | the asset a bare `bond` deposits and a bare `require_point` accepts, with MY price per unit on my scale (`xdai xDAI 1.2`); the category is a word of the catalogue (`set` notes one that is not, here and in `bond`, `require_accepts` and `require_credentials`, and an offer that takes the setting is refused until it is); no default price — unset, a bare amount is refused |
| `require_point`, `require_cancel`, `ladder` | `LOOP_REQUIRE_*`, `LOOP_LADDER` | none, none, `linear` | on every want: my neutral point on a no-show and on a far cancellation, on my scale, which the deposit of whoever gives to me must cover; the ladder's shape over the lead at posting (`linear`, `late`, `early`, `flat`). On a give they are not applied and the block says so: no deposit stands behind a want |
| `require_accepts`, `require_escrows` | `LOOP_REQUIRE_*` | none | `CATEGORY... UNIT PRICE; ...` — the assets I accept as compensation at my prices; the escrows I accept for a giver's deposit (on my wants): addresses (`0x…`, 40 hex digits), or `mine` for the one `escrow` names, which is written into the record as its address; a deposit in another escrow, or in none, is not matched; empty: any |
| `require_door` | `LOOP_REQUIRE_DOOR` | none | the door witness my wants require: `possession` (control of the key, the default meaning) or `photo` (possession plus the attested photo, which links the counterparty's face to their key — THREATS T19) |
| `oracle` | `LOOP_ORACLE` | `countersign` | the witness my gives settle against: `countersign`, `possession`, `photo-match` (the approval block says what the photo reveals), or, for a registered item, `registry-transfer(ID)` — the title register's transfer (I4) |

Names resolve through the **view** — the catalogue merged with odag's
active store and odag's overlays — while matching runs against the
`catalogue` store alone and only its root is pinned; a private place
never moves a root offers pin. When `catalogue` is unset the two stores
coincide (development), so `place` a location before publishing against
it.

### Programmatic use

`loopmarket.cli.dispatch(argv, session, out=None, err=None) -> int` runs
one command with captured streams; `Session()` opens stores lazily;
`run_stream(session, stream, interactive)` runs a batch, to its first
failing line, or a prompt. **The line as
Python's literal:** `offer_from_line(line, session=None) -> Offer` resolves
an offer line under the session's settings without publishing (a composed
line is one v4 want); `line_for(offer) -> str` renders an `Offer` to its
canonical line, `want 2kg apple geo(BOUNDS) time(A..B) valid(A..B) 9`,
and the two round-trip. `parse_offer_tokens`, `parse_want_line`, `window`,
`duration_s`, `coords`, `render_offer` are the pure pieces.
Gates G1–G6 (`docs/plans/cli.md`) are `tests/test_cli.py`.
