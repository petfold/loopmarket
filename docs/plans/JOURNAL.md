# Journal: CLAUDE.md up to 2026-10-09

Until 2026-10-09 the repository's `CLAUDE.md` was also its working diary:
each session added what it built, deployed, measured and decided, most of
it inside the module map. That day (the joint review's question 10,
ontodag's `docs/plans/REVIEW_2026-10.md` §8 item 6) `CLAUDE.md` became a
short guide to the current state, and the diary moved here unchanged,
everything below the rule. It is history. Each claim in it was true when
written, and some are not now (version floors, contract addresses since
redeployed, "not built yet"). For what is true now, read `CLAUDE.md`,
`CHANGELOG.md`, `ARCHITECTURE.md` and the plan documents.

When a session's story is worth keeping (a deployment, a live gate, a
measurement), add it at the end under a dated heading, and change
`CLAUDE.md` only where the state, a rule or a decision changed.

---

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

`loopmarket` is a **universal combinatorial marketplace**: every economic intention is one uniform, content-addressed **offer** (a thing described as a conjunction of OntoDAG categories, a service time window, a service region, a validity window — priced on the maker's **personal scale**, a pure-bookkeeping numeraire that the record encoding calls the maker's personal token: nothing is ever held or transferred, the numbers cancel in-loop); a distributed **offer book** holds them as a versioned recordstore keyspace (Swarm-backed in deployment); competing **solver agents** hunt profitable **loops** (cycles whose exchange-rate product exceeds 1 ⇔ negative cycles under −log weights — the P0 case; the general cleared object is a value-conserving **circulation** with composed legs, `docs/plans/P2-loop-selection.md` §11, reframed 2026-09-07); a **clearing** layer re-verifies every proposed loop from scratch and commits all its legs atomically. The full design rationale — including the parts deliberately not built yet — is in `ARCHITECTURE.md`. Read it before structural changes. The forward design corpus (P1–P4 work packages, threat register, catalogue bootstrap, factbond coupling) lives under `docs/plans/` — indexed on the front page, `README.md` (doc table, phase↔doc map, reading order); planned invariants U8–U14 are specified there and enter this file only when their enforcing code and tests land (U11 entered 2026-08-20).

The conceptual background is the "Loop Economy" essay (offers, loops, bridges, bonds, nano-bets, solver ecology). This repo is phase P0 of that programme: the in-memory/prototype track that must stay runnable end-to-end at all times.

## The stack and its direction

```
loopmarket  →  ontodag (>=0.26.1)  →  recordstore (>=0.21.0)  →  Swarm (optional)
```

- **ontodag** (github.com/petfold/ontodag): the shared catalogue. One query primitive — intersection of descendant cones, `get(terms, items_only=True)` (Peter, 2026-09-12: *ontodag is based on intersection*; a want is the wider cone, a give the narrower — an overlap query mode was built and withdrawn that day). `Ontology` in `src/loopmarket/ontology.py` is a thin matching-oriented facade (`covers`, `satisfies` over `OntoDAG.is_below`) and the place where pinned catalogue roots surface. Identity at ontodag's public boundary is the *name* (plain strings accepted anywhere an `Item` is). **Pin (2026-10-08):** `ontodag>=0.30.6` (0.30.1 fixed role-head answers after a native load, which loopmarket's `from`/`to` under `geo` need; 0.30.6 stores a graph-kind compound as its parts and drops a redundant constraint instead of refusing it, so `transport(bicycle small-item)` is known and means `transport(bicycle)`) and `recordstore>=0.22.1` (diff/merge load ahead: the aggregator's folds). Earlier pin (2026-09-13): `ontodag>=0.26.1` — the release that carries the graph kind (#19: `transport(mass(..8kg) small-item)` as a term the graph orders), after 0.25.0's #14, #15, #16.
- **recordstore** (github.com/petfold/recordstore): the book's kernel. Canonical roots (equal content ⇒ equal reference), snapshot isolation via `RecordStore.at(root, blobs)` (note: the blob-store attribute is **`.blobs`**), three-way `merge`, `commit(reconcile=True, resolver=...)` for multi-writer convergence. The interface summary lives in ontodag's `docs/recordstore-interface.md`; treat it as the API reference.
- **Swarm**: reached only through recordstore (`BeeBytesStore` + `SwarmFeedPointer`, assembled by `swarm_store(topic, signer=/owner=)`). `registry.swarm_offer_book()` and `Ontology.persistent()` are the only places that name it.

## Dependency boundaries (tests/test_boundaries.py — must always pass)

- **B1 The core works offline.** `import loopmarket` and the whole model (schema, ontology, matching, graph, solver, mock clearing) must function with no network, no Bee node, and no optional dependency. Swarm is a persistence backend chosen at the edges, never a requirement of the model.
- **B2 One-directional dependencies.** loopmarket imports ontodag and recordstore; never the reverse, and never `requests`/`swarm_bee` at module import time (they load lazily inside the Swarm call paths, as in recordstore itself).

## Core invariants (do not weaken; add tests when touching them)

- **U1 Uniform offer form.** Exactly one side of every `Offer` is a `Thing`, exactly one is `Tokens`, and the token issuer **is** the maker. Enforced in `Offer.__post_init__`; the whole loop arithmetic depends on it.
- **U2 Offers are immutable, canonical values.** `canonical_bytes()` is deterministic (concept tuples sorted, recordstore's canonical JSON); `offer_id` = SHA-256 of it. Never add a field without bumping the record's `"v"` and keeping `from_record` reading old records. Enforced since 2026-08-20: `from_record` dispatches on `"v"` and *raises* on unknown versions (v7 since 2026-09-29: a deposit's `deductible`, the only v7 form), and `to_record` re-encodes each offer in its native version, so old records keep their ids (v5 since 2026-09-18/19: `requires` and a `Bond` deposit; a requirement or a deposit selects v5, everything else stays v4; v6 since 2026-09-29: `requires.counterparty`/`legs`/`resolvers`/`claim_period`, a give's `claim_max`, an option's `underlying`/`exercise` — any of them selects v6, and `tests/test_v6_record.py` pins a v4/v5 corpus's ids as computed before the bump).
- **U3 Clearing trusts no solver.** `MockClearing.submit` asserts the proposal's ontology pin equals its own (step 0 — U10's rehearsal) and, since 2026-09-29 (R3a), that every register a leg's requirement names as a trust root is pinned in the proposal's `register_roots`, re-derives every leg against the *current* book and its own ontology — `check_match` for a simple leg, `check_composition` for a composed one (the thing's give moved by an operator give, since 2026-09-13) — re-checks balance (node potentials exist; a simple cycle: product > 1), surplus and fills, and only then commits — all fills under one root (atomicity = one recordstore commit). Any future clearing backend keeps this shape.
- **U4 Solve against pinned roots.** Solvers work on `registry.snapshot()` (a frozen `RecordStore.at`) and pin `ontology_root`/`book_root` in proposals. Reproducibility and auditability beat freshness.
- **U5 Positive rates only.** The loop math is products of positive ratios / sums of logs. There are no negative prices anywhere: disposal is a positively-priced service, emptiness a positively-priced good (see ARCHITECTURE.md §7). Reject any change that introduces signed prices into `Match.rate`.
- **U6 Determinism in the baseline solver.** `ExchangeGraph.find_profitable_loop` iterates nodes/edges in sorted order; the same book must yield the same loop on every replica. Smarter solvers may be stochastic; the baseline may not.
- **U9 Exact rationals in everything clearing re-verifies.** (Entered 2026-09-14 with the v4 record; the id is the plan corpus's.) Quantities, amounts, rates, potentials and surplus are `Fraction`s on the clearing path (`schema.q`), records spell them `n/d` (`schema.rat`), and no epsilon survives in a gate; the solver's `-log` Bellman–Ford search stays floating point because a search is a heuristic and clearing is the truth. A float typed by a person is the decimal it prints as (`99.99` is 9999/100).
- **U7 Vocabulary fails closed.** Unknown categories never match (`Ontology.satisfies` is strict). Silent drift must break loudly.
- **U11 No partially-filled loop survives a merge unnoticed.** (Entered 2026-08-20; the id is fixed by the plan corpus, hence the gap after U7.) Post-merge, every `loop/` record holds a `fill/` for each of its legs — whole (`fill/<offer>`) or, for a divisible give taken in part, per loop (`fill/<offer>/<loop>`, since 2026-09-14) — every fill points at a present loop, no give is filled both whole and in part, and the partial fills of one give sum to at most its quantity (oversold); `verify_loop_atomicity` checks this on every reconciled commit and raises `PartialLoopError`. Checked, not resolved — evicting a cleared loop would be a finality rollback; the deterministic loop-granularity resolver is a registered open problem (`docs/plans/P1-federated-book.md` §3). Since 2026-09-29 (C2) every `option/` hold and `exercise/` record names present loops too; the capacity clause (fills plus active holds within the quantity) is checked when an option clears (`CounterpartyGate.option_fault`), because whether a hold is active is a function of time.

Extensions decided 2026-09-25 (`docs/plans/credentials-cover-and-options.md`; built from 2026-09-29, released in 0.13.0, except where noted): **v6** as one bump carrying `underlying`, `exercise`, `claim_max`, `requires.counterparty`, `requires.legs`, `requires.resolvers` (U2) — **the record built 2026-09-29 (R1)**, with `requires.claim_period` as the want's side of the matched claim period, and every requirement the build cannot yet check failing closed — a credential meets nothing without the gate's reads (the gate itself built the same day, R4, `gate.py`), a required leg only in a composed leg that answers it (D4, the same day), a resolver acceptance by key (by property since that night: `arbitrators.py`), an option clears nowhere until C2; **U11 extended** so that fills plus active option records on a give never exceed its quantity and every `option/` record names a present loop; the new requirement fields fail closed like vocabulary (U7): an unpinned register on a statement's path, an unaccepted resolver or inspector, a suspended statement, or a fact-type class with no named final rung meets nothing; **every claim path has a clock** (notice with cure deadline, evidence period, ruling period per rung, finality window) and a held reservation is released only by a ruling or a two-signature settlement; and **no acceptance criterion ever counts** rulings, inspections, fills or countersigns (U12).

## Running tests

```bash
python3 -m pytest tests/ -v            # everything (conftest.py puts src/ on the path)
python3 -m pytest tests/test_boundaries.py -v   # B1/B2 — must always pass
PYTHONPATH=src python3 examples/demo_triangle.py  # end-to-end smoke: must find & clear 1 loop
LOOP_HOME=$(mktemp -d) PYTHONPATH=src python3 -m loopmarket --catalogue examples/triangle.od < examples/triangle.loop  # the same triangle as text
```

Installing deps: this environment's Python may be PEP-668 externally managed — use `pip install --break-system-packages` (or a venv). `pip install -e ".[test]"` for development; add `.[swarm]` only when running against a Bee node.

CI (2026-10-09, review question 9): the tests workflow runs the suite without the `evm` extra, so the 61 chain tests skip there; `chain.yml` runs the whole suite with `[test,sig,evm]` every night and on demand, and the publish workflow runs it the same way before every release; both clone factbond beside the checkout, which six chain tests compile `Assertions.sol` from (on GitHub: 324 passed + 3 skipped, the live-node tests, in 6.4 minutes; 10 on a laptop). Both workflows lint every tracked `.py` file with pinned pyflakes, which ignores `# noqa`; so shared fixtures (`env`, `chain`) live in `tests/conftest.py`, never imported from another test module, and an optional import is tried with `importlib.import_module`. ontodag's release gate runs this suite (without `evm`) against every ontodag candidate.

Live-node runs follow ontodag's convention: skip unless `BEE_API` **and** `BEE_BATCH` are set, and always pass a real purchased batch id so nothing auto-buys. The Swarm-book test additionally needs `BEE_SIGNER` (a throwaway key: it writes feeds under timestamped topics so reruns don't inherit an old book); so does `tests/test_swarm_register.py` (2026-09-29 night: a register on a Swarm feed read by the CLI's `registers` setting at its tip, a stale pin refused after a revocation).

## Architecture map (one line per module)

- `src/loopmarket/schema.py` — the offer form (**v6 record, 2026-09-29 (R1):** `Credential`, `RequiredLeg`, `Accept` in `Requires` beside `claim_period`, a give's `claim_max`, an option's `underlying`/`exercise`, and `Statement` — the one shape the counterparty gate reads, content addressed, `v` 1; shapes only, `meets` refusing what R4 does not yet check. **v5 record, decided 2026-09-18 and accepted in its final shape 2026-09-19, `docs/plans/P3-release-and-reclearing.md` §5d — admissibility by declaration:** `Requires(point, ladder, accepts, oracles, escrows)` on every v5 offer — the maker's *neutral point* on a no-show on its own scale, the cancellation *ladder* over lead time (ordered `(lead seconds, amount)` points read linearly at the cancellation's lead before the leg's handover window, the CLI deriving it over the lead at posting in one of four shapes), the durable, escrowable asset categories it accepts as compensation each with its own price per unit (`Acceptance`), the witness types and escrow kinds accepted; and `Bond(asset, value, escrow)` on a give — a deposit (a `Thing`: category, quantity, unit) worth `value` on the giver's scale, held by an escrow contract, reserved per fill as bond × taken / quantity. A leg is admissible when the deposit's category falls under one the wanter accepts (the catalogue, one-way) in that entry's unit and the reserved quantity covers her point at her price for it — two conversions each inside one maker's scale, one comparison in the asset's unit, no asset named by the protocol, nothing converted after clearing (U14); a point with no acceptance is met by nothing (U7). A requirement or a deposit makes an offer v5; v4 re-encodes byte for byte; the escrow contract exists since 2026-09-19 (`escrow.py`) and with an escrow set the gate counts a deposit only up to what the contract holds): `TimeWindow` (open-ended allowed since v3), `Thing`, `Parts`, `Tokens`, `Offer` (+ `give`/`want` helpers; `ask`/`bid` kept as order-book synonyms), canonical encoding, content-addressed ids, `q`/`rat` (exact numbers, U9). **v4 record (2026-09-14, decided with Peter):** every number a reduced `n/d` string; `step` and `min` on a thing in place of `divisible` (`step` 0 continuous, the whole quantity indivisible, 1 whole apples, 25 sacks; `min` the give-side floor, the chartered bus); a want may be `Parts`, several things all or nothing under one price; `Thing.takes(qty)` is the one quantity rule. v1–v3 re-encode byte for byte. **v3 record (2026-09-12, `docs/plans/P1-spacetime-terms.md`):** no `service`/`where` fields — where and when a thing changes hands are role terms in `Thing.concepts`; `valid` may have no end; `GeoDisc` and the haversine survive only to read and match v1/v2 records among themselves (passing `service`/`where` to `give`/`want` yields a v2 record). No new disc is ever created.
- `src/loopmarket/spacetime.py` — geohash cells: `geohash`, `cell_bounds`, `cell_for_coords` (the finest cell containing a radius — what a bare `LAT,LON,R` becomes); input vocabulary only, ontodag's prefix kind orders the stored name. The day-bucket/cell-prefix chains retired with the `idx/` index (2026-09-12).
- `src/loopmarket/ontology.py` — the catalogue facade: `assert_edge`/`load` to build, `covers`/`satisfies` to query (`known` = a node, or a parametric term of a declared head the DAG can order — computed containment for `from(u2e4x) ⊑ from(u2e)`, and since ontodag #15 a bare place node or a role term naming one, `shop`, `rome`, `my_home_4th`, `from(my_home)`, ordered by the graph; undeclared heads, malformed values and a name outside the dimension fail closed, U7), `persistent()`/`commit()` for pinned roots via `EagerOntoDAG`. **Three relations, declared in the catalogue (Peter, 2026-09-13).** Where and when a thing changes hands are *bare* geo and time terms in the conjunction — `give vegetable-box shop`, a cell, a region, a window, a named time; no `where`/`when` head (they lived one day, 2026-09-12, and were unnecessary). A head stays only for two coordinates of one kind (a route's `from`/`to`, a transport's `depart`/`arrive` — `declare_roles({head: base})`, one edge each) or for a descriptive geo/time term (`made_in`, `made`). **Handover coordinates match when one side contains the other**: the seller delivering anywhere in the city serves the want at the door, the shop serves the buyer collecting anywhere; both directions of `is_below`, never partial overlap. **Categories and descriptive terms match one-way**: the give fits within the want. The seed says which is which: `geo` and `time` hang under the marker `handover` (`declare_handover`; roles under them inherit it), a descriptive head opts out under `descriptive` (`declare_descriptive`) — the two names the core knows besides the dimensions'. **An operator's argument matches want-within-give** (Peter, 2026-09-13 evening: *the parameter of the transport is a want from the transporter's side*): `transport(mass(..8kg) small-item)` on the courier's give is what the courier accepts, `transport(bicycle)` on the want is what the wanter hands over, and `bicycle ⊑ small-item` decides — the operator category itself (`transport`, under the marker `operator`, `declare_operator({"transport": ("from", "to")})`) goes the usual way; a conjunction in the argument is several constraints, `transport(A B)` ≡ `transport(A) transport(B)`, and the CLI stores every term in the catalogue's canonical spelling (`surface.elaborate`, U2); a give constraint the want does not answer refuses. One rule under all three: whoever fixes a value states a fact, whoever leaves it open an acceptance, and the fact lies within the acceptance. The operator term is ontodag's graph kind (#19, 0.26.1): `declare_operator` puts the category under `graph-dimension` as well as `operator`, ontodag canonicalises and orders the term, and a spelling it refuses (an unknown or redundant constraint) matches nothing. A head the want does not name constrains nothing; a coordinate the give does not state answers nothing (an internet service has no place). The 2026-09-12 `service-role` marker and its overlap relation ("a handover point exists") were the same idea read as ranges on both sides; partial overlap was the error, not the two directions (`docs/plans/P1-spacetime-terms.md` §3, superseded).
- `src/loopmarket/registry.py` — the book: `offer/`, `sig/`, `withdraw/`, `fill/`, `loop/` keyspace over a duck-typed RecordStore — **no index in the book**: the `idx/{c,t,g}` prefixes (maker books until 2026-08-21, aggregator-derived after, read by nothing throughout) retired 2026-09-12 with the one-query generator — ontodag is the one intersection engine, `docs/plans/ontodag-coupling.md` §5, and the manifest's `index_root` went with it; `snapshot()`, `withdraw()` tombstones, `attach_handoff`/`handoff`/`handoffs`/`loop_of` (the `handoff/` sidecar), `present`/`statements` (the `cred/<subject>/<statement id>` sidecar, R2 2026-09-29: a statement about a key, presented in its subject's book), `holds`/`held`/`held_by`/`exercisable`/`exercise_records` and `available(oid, now)` (options, C2 2026-09-29: `option/<P>/<loop>` holds written with an option's fill, `exercise/` what an exercise took; a hold is active while now < until, expiry needs no write), `or_set_resolver` for multi-writer merges, `verify_loop_atomicity` (U11), `swarm_offer_book()`.
- `src/loopmarket/items.py` — item identity (I1, 2026-09-29, `docs/plans/items-and-ownership.md` §1): `item(h)`, h derived from a natural identifier (`vin_id`, `land_register_id`, `serial_id`: the same identifier however spelled, the same h) or a tagger's record (`tagged_id`); `Ontology.declare_item_heads` puts `item` on ontodag's prefix kind until the identifier kind (K1) ships, and `well_formed` — read by the matching gates — refuses any item term that is not a whole 64-hex id, which makes prefix containment an equality. **The per-item rule (I2), per maker (plan D5):** clearing writes `item/<h>/<maker>/<loop>` → {offer, until} with the fill or the option's hold (until the leg's handover window, the option's exercise end, else the give's validity); `CounterpartyGate.item_fault` refuses a leg on a maker's give naming h while that maker holds an active claim through another offer; across makers nothing is refused.
- **Argument-only operators and `requires.legs` (D4, 2026-09-29):** `Ontology.declare_argument_operator(["insure", "inspect"])` puts a graph-kind category under `operator` and the marker `operator-argument` with no ends; `check_composition` lets such a give attach to the thing when its argument accepts it, moving nothing; `matching.legs_faults` checks a want's `requires.legs` — an operator give under each named category, from a giver the entry admits, never a party to the leg — and `meets` leaves a want's legs to the composed leg (`legs_checked`); `composed_legs` composes them; `escrow.cover_predicate` recognises an `insure(...)` term; `triangle.od` seeds both.
- **Options (C1–C3, 2026-09-29, `docs/plans/options-and-cover.md` §3), in memory:** `Ontology.declare_graph_heads(["option"])` makes `option(...)` a non-operator graph-kind head matching by plain containment (C1; `triangle.od` seeds it); an option give names its `underlying` and `exercise` (v6), `CounterpartyGate.option_fault` checks the underlying (present, the writer's, unwithdrawn, valid through the window, same unit, free capacity), clearing writes the hold with the fill (`MockClearing.hold_records`), availability subtracts active holds and a holder's own exercise adds its hold back at the gate (C2); the solver's capacity counts what holders may exercise (C3). Not built: holds on chain (C4), the priced exit through the escrow beyond the reservation that already exists, transfers.
- `src/loopmarket/witness.py` — the door's witness types (R7, 2026-09-29, `counterparty-gate.md` §7; **possession the default, photo an opt-in** since the same day — a photo links a face to a key and its history, THREATS T19; CLI `require_door possession|photo`, `oracle`): `possession` (a fresh challenge signed with the bound id, spent on its first response by `DoorCheck`) and `photo-match` (possession plus the attester's salted photo commitment opened at the door); `DOOR_LEVELS` makes a door level a cumulative category (`accepted_types`, read by `meets`) — the CLI writes the types a level stands for into the record since 2026-10-01, because the on-chain verifier compares witness types by exact name; `countersign_ready` is the settlement check; both types are in `MockClearing.VERIFIABLE_ORACLES`. hansa's `binding` is the device side over it.
- `src/loopmarket/notice.py` — notices before claims (R6, 2026-09-29, `counterparty-gate.md` §6): the claimant's `notice/<loop>/<offer>` sealed to the giver and the giver's `cure/<loop>/<offer>` sealed back (handoff's ECIES), each beside a salted commitment, admitted by the fold only as the writer's own speech — a cured matter leaves nothing readable, a claim discloses the opening and anyone checks it (`opens`); the content is factbond's `Notice`/`Cure` shape (`notice_record`, `cure_record`) and the three clocks are factbond's procedure; `lapsed(gives_of(...), ...)` is the watch's re-check for a relied-on statement revoked or suspended since clearing, `ref` a record's reference as factbond computes it; the CLI's `watch` runs the re-check and opens notices and cures, `notice`/`cure` write them (2026-09-29 night).
- `src/loopmarket/case.py` — a case before one named arbitrator (2026-10-01, Peter: the default resolver of a leg is one arbitrator both sides accept, whose ruling is final): the escrow gives a key resolver its two acts (`hold`, `resolve`); the book carries the case between them as sealed records in the writer's own book, admitted by the fold only as the writer's speech to the recipient the key names — `case/<loop>/<offer>/claim/<to>` (the wanter's claim, to the arbitrator and the giver), `answer` (the giver's, to the arbitrator and the claimant), `ruling` (the reasons, to both parties). CLI `claim OFFER AMOUNT`, `answer`, `hold`, `rule OFFER AMOUNT --reason`, `cases`, and `watch` opening each; a reservation whose resolver is a contract (factbond's ladder) is claimed there.
- `src/loopmarket/reputation.py` — a personal view of arbitrators (2026-10-01, `counterparty-gate.md` §7a), never read by a gate: from the escrow's log (`EscrowClient.events`: `Reserved`, `Settled`, `Deposited`), the arbitrators named on reservations where I or a maker I trust was a party, their rulings, and who among us lost a ruling under one and chose it again with an offer posted after the loss (`posted(maker, offer, loop)` reads the book; an unknown posting counts nothing); nothing outside the circle is counted, so a puppet flatters nobody. CLI `arbitrators [--trust KEYS]` (the `trust` setting), with the accreditation each presents.
- `src/loopmarket/gate.py` — the counterparty gate (R4, 2026-09-29, `docs/plans/counterparty-gate.md` §4): `CounterpartyGate` (the statements presented in the snapshot's `cred/`, the registers at their pinned roots, the clock, a `time(...)` span reader, the escrow's holdings) checks each `requires.counterparty` credential by seven steps — category and kind; a path through `accredit/` to a named trust root with every register on it pinned; not revoked; every register fresh (its heartbeat within `max_root_age`); valid through the handover window; a named deposit's free share after this fill's reservation covering `min_bond` at the requirer's price; not suspended — and `faults` returns every failing step (plan E4), which clearing's refusal lists. `meets`, `_gates`, every `check_*` and candidate generator take `gate=`; no gate, no pass (U7). The solver's `registers`/`span` build it over its snapshot and pin every register; `MockClearing(register_at=, span=)` re-reads the pinned roots (U3). A self-bonded statement needs no register. Not yet: the practice form's door binding (R7).
- `src/loopmarket/arbitrators.py` — arbitrators accepted by property (2026-09-29 night, `counterparty-gate.md` §7a): `accept_faults`/`admits` read an `Accept` against a resolver's every ruling key — accredited as an `arbitrator` under a named root (`CounterpartyGate.accredited`: a signed or attested statement in the key's own book, steps 1–5 and 7, registers read at their newest roots since an `Accept` names no maximum age), at least `min_deposit` on the requirer's scale at stake on a reversed ruling, no reversal within `clean_for` on a record at least that long, never a party; `Profile` is the chain's record (`chain_profile` over factbond's `Assertions`: adjudicator and arbiter, `min(deposits, depositWei)` with an arbiter else nothing, `Reversed` events), read through `CounterpartyGate(profile=)`; `resolver_of` picks a leg's resolver — the give's arbitrator, the keys either side names in sorted order, the clearing's default last — the first both admit, for the gate and `escrow.reservations_for` alike. A required leg's giver is admitted by accreditation for the leg's category. `issuance` (D8) is not read.
- `src/loopmarket/register.py` — registers (R3a, 2026-09-29, `docs/plans/counterparty-gate.md` §3.3): `Register` over its own store — `status/`, `revoked/` (the absence-proof set, monotone), `suspended/` (D2, `reinstate` clears it), `accredit/<issuer>/<category>` with `scheme` — announced under the `register` role and never folded; `named_registers(offers)` is what a proposal must pin; the gate that reads it is R4's. **R5 (2026-09-29, option A):** `commit` writes `chain` → {prev, seq} into every new root, `extends(base)`/`extends_predecessor()` (recordstore's extension check on `MONOTONE` = `revoked/`; None when it cannot be checked, which the gate reads as failing) and `extension_proof()`; `newest_reader(pointer_for, blobs)` is the gate's `latest` over registers' feed tips (`MockClearing(register_latest=)`): a newer root published by the clock refuses what it says — a revocation or suspension since the pin, a dropped revocation — not the pin's age. Needs recordstore's extension proofs: the pin is `>=0.21.0` since the same day.
- `src/loopmarket/announce.py` — the announcement channel (2026-09-14): how a book becomes discoverable — `Announcement(owner, book, role)` (roles `maker`, `clearing`, and since R3a `register`, uint8 2 on chain — the contract emits it unread), latest per owner, retractions; three backends behind one protocol, chosen by spec like books: `chain:RPC_URL@CONTRACT` (the `LoopBookRegistry` event log on the EVM chain Swarm settles on — Gnosis today; nothing chain-specific in contract or code; `contracts/LoopBookRegistry.sol`, ABI beside it, `scripts/deploy_registry.py`; **deployed 2026-09-14 on Gnosis at `0xD4379E494a488411D964BebDb210C0bf628d97af`**, first announcement read back through the chain the same day; web3 lazy behind the `chain` extra, B2), `file:PATH` (sessions on one machine), `memory:`; several comma-separated are one channel (`UnionAnnouncements`, the newer chain last) so a chain move is a setting. `msg.sender` is the owner, the feed-signing key, so the announcement authenticates the book (U8). GSOC dropped the same day (Peter): per-book announcements have no volume to optimise, the chain is what censorship is detected against, and a full-node receiver per aggregator was the wrong shape.
- `src/loopmarket/federation.py` — the federated book: `Aggregator` folds announced per-maker and clearing books under the U8 admission rules (rejections as attributed provenance, U11 per fold) into the three-root `Manifest` {book, provenance, announcement} (a `cred/` record is admitted only in its subject's own maker book, under its own content address — R2, 2026-09-29) (`index_root` dropped 2026-09-12 with the `idx/` index it named); `audit_manifest` is the T14 cross-audit — (announced set) − (speech under `book_root`) as absence proofs anyone verifies without a store; since 2026-09-14 with `expected=channel.announced()` a never-folded book is an omission too, so completeness is one reader's computation and aggregators are no longer trusted by agreeing with each other; `Aggregator.subscribe(channel, open_book)` folds exactly the announced set.
- `src/loopmarket/sigs.py` — detached maker signatures (U8's off-feed layer): sign/recover over offer ids (and `recover_public_key`, the key handoffs are sealed to), and since 2026-10-01 contact cards (`sign_contact_card`/`contact_card_public_key`: a signature over a fixed message naming the address, `key/<address>` in its owner's book, so a key with no signed offer — an arbitrator's — can be sealed to; CLI `contact-card`), swarmfs's shared signer (`swarmfs.signer`, libsecp256k1 via coincurve; eth-keys until 0.14.2, byte-identical outputs pinned in tests/test_sigs.py) loaded lazily behind the `sig` extra.
- `src/loopmarket/handoff.py` — sealed handoffs (2026-09-12, `docs/plans/P1-spacetime-terms.md` §4): the address is settlement text on the place node, never vocabulary or record; after clearing the place-owner's client seals it to the leg counterparty's public key (ECIES over the makers' secp256k1 keys) and writes `handoff/<loop>/<offer>` beside its own filled offer; the counterparty opens it from the fold. No side channel; the book is the channel. Fold admission: only beside an offer the book's owner made.
- `src/loopmarket/matching.py` — the exact pairwise check (`check_match`) and the O(gives×wants) baseline candidate generator; since 2026-09-18 every gate (simple, composed, parts, aggregated) refuses a leg unless each side's `requires` is met by the other side's declaration (`meets`: the witness type and escrow kind accepted, the deposit's category under an accepted one through the catalogue, the share reserved for this fill covering the point at the acceptance's price) — fail closed like vocabulary (U7), so no inadmissible leg is ever a candidate, the reserve bid honours requirements for free, and clearing refuses what a solver hand-builds.
- `src/loopmarket/graph.py` — `ExchangeGraph` (best rate per pair), Bellman–Ford negative cycles, `Loop` (product, surplus, per-node check, `loop_id`); **`enumerate_cycles` (2026-09-18, the §6 recall-gap fix, G1):** every simple cycle over the *whole* match multigraph up to `max_legs`, each judged on its own surplus and per-node feasibility, canonical order, a `complete` flag when the cap cut it — the candidates the packer chooses among; Bellman–Ford tops up only when the enumeration was cut.
- `src/loopmarket/selection.py` — loop selection (`docs/plans/P2-loop-selection.md`, 2026-09-18): `Item` (what a loop takes from each offer — a want whole, a give by the leg's quantity), `pack(items, capacity)` — the set worth most under the offers' capacities (an indivisible offer or a want once, a divisible give shared up to its remainder, U11 seen from the front), exact by depth-first branch and bound up to `EXACT_UP_TO` items within a deterministic node `BUDGET`, the `greedy` beyond, §8's total order (`order_key`: score, fewer legs, sorted keys); the objective Π(1+gain) exactly, or Σ (1−p)^legs·ln(1+gain) in fixed-precision decimal when a failure `prior` is given (uninformative, G3). One packer for the baseline and the beat.
- `src/loopmarket/clearing.py` — `LoopProposal`, `Receipt`, the `Clearing` protocol, `MockClearing` (injectable `clock` for deterministic tests), `ChainClearing` (2026-09-15: the same checklist, then the beat posted on chain via `beat.BeatClient`; the receipt's reason names the beat).
- `src/loopmarket/cli.py` (+ `__main__.py`) — the `loop` command line (built 2026-09-12, design `docs/plans/cli.md`): odag's settings table/config/REPL lifted, ontodag's grammar plus exactly two conventions (bare number first = quantity, last = price; a third, `+` between the parts of a composed want, want side only — `draft`/`drafts`/`compose`/`discard` and the `+` line parse, resolve and render today and refuse to publish until the v3 record carries parts, `cli.md` §13), every term the catalogue's (since the v3 record the same day, and since 2026-09-13 with no `where`/`when` head: a bare place name, cell, coordinate literal or time spelling is where/when the offer holds; the one interpreted head is `valid`, incl. `valid(A..)` until withdrawn; `set terms 'home ...'` adds default terms whose coordinate a line does not already state; the CLI knows kinds, never heads), places as catalogue nodes under their `geo(cell)` (`place`, the dated bridge; `LAT,LON,R` anywhere becomes the finest cell containing that radius), a *catalogue* name standing as spelled (`shop`, `rome`, `my_home_4th`, `from(my_home)` — ontodag #15 orders the node by the graph) and a *private* place (a name only the personal store holds, which the pinned root cannot carry) as the term it hangs under (`geo(u24)`, the name stays private; a private region or floor is refused); `set terms home` — quantity terms still refused at publish (the field owns them), the price memory read from the book, the approval block = `show` renderer, bands accepted and refused at publish; `place ... [ADDRESS]`, `handoff ID TEXT`, `watch [--once]` (fills reported, handoffs sealed and opened) and `handoffs` since 2026-09-12; `option ID [--until T] [--premium X] [--for WANT]` (left out, the window is `option_window` of the lead and the premium `option_premium`'s — `suggest`ed from the book's demand by default; `--for` answers a want of an option, the demand `show`/`watch` report; `set options on` writes a give's option with it), `exercise OPTION... PRICE` (several options: one composed want of their offers, all or nothing), `holds` since 2026-09-29 (C7; the list verb was `options` for a day — renamed, Peter: it lists holds, and "options" reads as settings); the escrow's acts since 2026-09-29 night (C6): `reservations`, `countersign`, `cancel`, `assign`, `settle [SPLIT]`, `extend-claim`, `collect`; `notice`/`cure` and `watch`'s lapsed-statement re-check (R6); the `registers` setting (`ID=SPEC`, plus books announced under the `register` role) and the resolvers' chain records feeding every gate the CLI builds (solver, clearing, `finalize`, `challenge`). Tooling, not protocol: it encodes only what the schema holds. One private import from `ontodag.__main__` (`_open_catalogue`), pending a public opener.
- `contracts/` — Solidity: `LoopBookRegistry.sol` (the announcement channel, deployed on Gnosis) `TrieProofVerifier.sol` (2026-09-15: recordstore's trie proofs verified on the EVM, the P2 clearing contract's evidence layer — `tests/test_trie_verifier.py` on a local EVM, the `evm` extra; measured 1.2–1.6 M gas per inclusion, 0.64 M per absence; `docs/plans/proof-fabric.md` §1; **since 2026-09-18 under either addressing** — `addressing` 0 sha256 / 1 swarm, `SwarmAddress.sol` computing Swarm's chunk-tree address on the EVM: keccak of the little-endian span and the BMT root over 32-byte segments zero-padded to 4096, zero subtrees a constant per level, the 128-ary chunk tree above one chunk, verified against swarmfs's `content_address`; 57 k gas per 400-byte blob, 1.0–1.2 M per Swarm-addressed inclusion) and `LoopVerifier.sol` (the structural half of one leg: envelope and id, inclusion, v4 and pins, sides, quantities on step/floor/remainder, potentials by cross-multiplication; **since 2026-09-18 evening** the want's quantity and unit handed over by the thing's give or the aggregated gives together, and composed wants — one give per part, part i's quantity in part i's unit; ~3.7 M gas per one-give leg, 6.3 M per two-part composed leg; `tests/test_loop_verifier.py` on real proposals; which give among operators is the thing stays the semantic half's) and `BeatClearing.sol` (the optimistic beat: commitments plus a bond, a challenge window re-verifying one leg on chain, fills recorded at finalization so the chain is the fill authority, an arbiter hook for the semantic half; submit 0.57 M / challenge 3.7 M / finalize 0.28 M gas; `tests/test_beat_clearing.py`; **since 2026-09-23 each committed fill carries its offer's cap** — the give's quantity, a want's 1/1 — and `finalize` checks every fill against what the chain has recorded since, cancelling the beat whole and refunding its bond when two beats sound at one root would together overfill an offer (a race, not a fraud; before, `finalize` summed blindly and only a challenge on the second beat caught it); a cap that is not the record's quantity, a want fill that is not whole, or a give fill that is not the leg's quantity convicts on challenge instead of reverting; runtime 24.3 kB, just under EIP-170's 24,576; **redeployed 2026-09-23 at `0x8997131ABD1a7A9a11A60cf828D82d6cEAA42913`** with SealedBeat at `0x2161FB768fDc5e9331dcF3aa04178ADDF1b44cba` in front of it, same parameters; **live gate the same day:** one loop posted twice from a scratch clearing book, both beats verifying from a fresh session, then `finalize 1` recorded four fills (315 k gas) and `finalize 2` cancelled the racing beat and returned its bond (80 k gas) — apples filled 40 once; **since the same evening a contract names its `predecessors`** — its `filled` is its own `recorded` plus theirs, so a redeploy no longer lets cleared offers clear again, and `retire(successor)` (the arbiter, once) stops new beats and makes open ones count the successor's fills — with leg verification in a separately deployed `LegVerifier.sol` (10.2 kB + 16.8 kB runtime; `beat.deploy` deploys both); **redeployed that evening at `0xaF1BBE184bb52981841919FBAc9BfF9f2a04691e`** (LegVerifier `0x21fD83C2A3DEee6042a359E4ad3A4a4537F41803`, SealedBeat `0x6E8f425eb89d20cB3B85F26dE1EDC17E3218E40C`) naming the six earlier contracts that recorded beats as predecessors — live, the loop cleared on `0x8997…` found no candidate from an unaware book and, posted straight to the new contract, was convicted from a fresh session (*more than is left of the give*); the next redeploy passes `--retire 0xaF1BBE…691e`); **since 2026-09-29 (C4 + I3 + R3b — `tests/test_beat_v6.py`; deployed the same day, below)** `LoopVerifier` reads v6 records (the requirement bounded at `"underlying"`, the acceptance table at its own closing bracket, an option's `underlying`/`exercise`, validity, the counterparty entries), a leg carries each option give's underlying record (the writer's give, its unit, valid through the window, capacity free of fills and active holds), and a beat commits beside its fills the holds its option legs write, the item claims its gives write (each naming its leg) and its register pins, each give's fill naming its taker; `finalize` records holds and claims and consumes a holder's holds with its fill, and cancels a beat whose hold or claim races what the chain recorded since; the remainder a leg is checked against is fills plus every active hold but the taker's own exercisable ones (`heldAgainst`), so a non-holder's exercise is convicted; a leg's commitment covers its statements, which `StatementVerifier.sol` (split from `LegVerifier` at EIP-170: 24.3 kB, statements 9.1 kB, clearing 18.8 kB) checks one per required entry per give — `cred/` inclusion under the book root, `revoked/`/`suspended/` absence under the issuer's pinned register root; the record scanning went word-at-a-time in assembly the same day (an option leg had cost ~11 M gas; measured after: 4.2 M an option leg, 2.4 M a plain one, the challenge ~0.1 M above); `beat.deploy` deploys the `StatementVerifier` too; **deployed 2026-09-29 at `0x8beD11c07aC7aCAa542dF5B0F8db94FC6C1F72BC`** (LegVerifier `0x1f6Da29dC92422Dfecec3D0cc0A7704C58aC5B13`, StatementVerifier `0x2BC03bb1750464e3Ca45BA07Fb5063bA513f82CF`, SealedBeat `0x107eA9Bd27115ea7Bfce64c275ff823eE9042d38`; same parameters), its one predecessor `0xaF1BBE…691e` — whose `filled` already chains the six older ones — retired to it; **live gate the same day** (`scripts/gate_beat_v6.py`): the option loop and the dentist loop posted through `ChainClearing` as beats 1 and 2, both verifying from a fresh session off chain and on, a forged copy of the dentist beat pinning the attester's root after the revocation convicted (*the statement is revoked under its register's pinned root*), and the 2026-09-23 gate's fills reading as filled through the predecessor chain; after the window both finalized with the hold and the item claim recorded, a non-holder's leg on the held flat was convicted (*more than is left of the give*), and the holder's exercise cleared, verified and, finalized an hour later, filled the flat once and used the hold up — every bond back; `BeatClient.beat` reads older contracts' nine-field beats; **redeployed that evening at `0xC47575b57E08b389c344AaBf415606Cd0B3011d4`** (LegVerifier `0xf3c3cbC774641aea48Fa7aced4441C75F835468B` reading v7 records, StatementVerifier `0x9b961FF48d374066846b91AfbaeC6E57eBefD9c7`, SealedBeat `0x513731eC7ca8012F296E54e1b148044c5e9B0Bd9`), `0x8beD…72BC` its predecessor and retired to it — a v7 give cleared through it live the same hour; **redeployed 2026-10-07 at `0x4A35ee6e86C266de94134BaD5523A8D7C8fA5cF4`** (LegVerifier `0x9E5A4D42B406119321C9d2C18A5064029DeFFD2b`, StatementVerifier `0xAF3644Ff2eE6608D94c23EFC8F21f1f6218051b2`, SealedBeat `0xfC5519dD267c8C398Cd29Fa1B9748078A180B5cE`; same parameters) with **version pins compared by major** (ontodag contract 0.4, G7: a beat pins `"4"`/`"0"` and admits offers pinned 4.2 and 4.3 alike), `0xC475…11d4` its predecessor and retired to it; checked live the same hour by `eth_call`: a loop whose offers pin 4.2/0.1 and 4.3/0.4 verifies leg by leg on the new contract and is refused ("registry pin") by the retired one; the next redeploy passes `--predecessors 0x4A35…5cF4 --retire 0x4A35…5cF4`. `src/loopmarket/beat.py` is the Python side: `submission(proposal, snapshot)` builds exactly what the contract commits to (leg hashes over the ABI encoding, fills, potentials, pins — the fifth pin the root's addressing scheme, read from the proof envelope, since 2026-09-18) and `BeatClient` submits, challenges, finalizes and reads `filled`; `clearing.ChainClearing` is `MockClearing` plus the beat — the book keeps the data, the chain the commitments and, after `finalize`, the fills; a proposal the local checklist rejects never reaches the chain. CLI: the `beat` setting, `propose`, `beats [--open]`, `challenge BEAT [LEG] [--check] [--book SPEC]`, `finalize BEAT`. **Deployed 2026-09-15 on Gnosis at `0xFD1022636c2f0Cd3bbE5f4e40E0ee33C39654D08`** (bond 0.01 xDAI, window 720 blocks, arbiter the deployer's key); the live gate the same day posted the triangle as beat 1 from `loop propose` in five seconds. **Redeployed 2026-09-18 at `0x1277B4906b6Aab4dF806dd85c5ED980135C12931`** with the addressing pin, and that evening **at `0x6614D98e9659ED5f14DdD68c98C7e223a0CA47Bf`** with composed wants — the triangle posted from a Swarm clearing book as its beat 1 and verified from a fresh session the same hour — and, late that evening, **at `0x6699A442630356fcBB4E0DFbD67c2E6D5550F7Ea`** accepting v5 records and checking the declared requirement, then **at `0xe5699BE764CE66209b29D25c22413feffD63433A`** comparing the bond's share reserved per fill, and on 2026-09-19 **at `0x75025e88749963B85c95f2EFB0143D76eA7169B8`** reading the accepted v5 record's deposit and acceptance table (same parameters; `scripts/build_beat.py` rebuilds the shipped artifact; each address keeps its beats as history). **The challenger since 2026-09-18:** the CLI keeps no copy of what it posted (the book is the channel, as for handoffs) — `challenge` reads the beat, finds the `loop/` record behind it in the submitter's announced clearing book (or `--book`, or mine) by rebuilding the submission from the record and the snapshot at the beat's root and hashing to the commitments (`beat.find_evidence`/`proposal_from_record`/`commitment`), re-derives every leg off chain with `MockClearing.verify_leg` (factored out of `submit`; `rehearse` = the checklist without a commit) against what the snapshot and the chain leave of each give, asks the contract's verifier for free (`BeatClient.verdict`: `verifyLegExternal` via `eth_call` sent as the contract, funded by a state override where the node has one, a priced call within the bonds otherwise), and sends only for a leg the contract would convict; a fault only the off-chain check sees is reported as the arbiter's, a beat with no record anywhere as unverifiable (exit 2). **`ChainClearing` asks the verifier before paying the bond** (`verdict_of` on every leg, the same day): a beat the contract would convict is a rejection, never posted. **Live gate 2026-09-18:** beat 2 posted from a *Swarm* clearing book and challenged from a fresh session — evidence found through the Gnosis announcement and read from Swarm, legs holding off chain, and the contract answering "node hash mismatch": a Swarm-addressed book proves under BMT roots the sha256 verifier cannot check, so the honest beat was convictable and was cancelled on chain by the challenge. The BMT verifier was built the same day (above), the contract redeployed, and the gate rerun that evening: a fresh Swarm clearing book posted beat 1 on the new contract and the fresh session's `challenge 1` answered *beat 1 verifies* — every leg holding off chain and on. Composed wants verified on chain since that evening (`LoopVerifier`, redeployed), and the sealed-proposal beat in front of the contract the same evening (`SealedBeat.sol` at `0xbE1Af10c55dc9969539f5a1de79eD663bdaDDCd5`, `auction.py`). The P2 design (decided 2026-09-15): an optimistic beat contract verifying the structural half on chain — pins, inclusion, unfilled, quantities within step/floor/remainder, potentials by cross-multiplication — with fills recorded by the contract, and the semantic half (fits-within) optimistic: anyone re-derives a cleared leg off chain and a wrong match is challenged within a window.
- `src/loopmarket/auction.py` — the sealed-proposal beat (2026-09-18, `docs/plans/P2-batch-auction.md` §2–§6): a proposal is a bundle of loop records pinning one root, sealed as keccak(bytes || salt) and revealed on `SealedBeat` (`contracts/SealedBeat.sol`: fixed cadence, one commitment per solver per beat, reveals emitted, the outcome recorded once and a divergent record a `Disputed`); `outcome` re-derives every revealed loop with the clearing checklist (U3), adds the baseline's loops as the reserve bid (§8; a revealed loop outranks the reserve's copy), applies the fairness filter (§5: an offer's reference is the best gain any candidate through it offers, the measure today's uniform per-leg gain) and selects the offer-disjoint set with the highest numeraire-free score — the exact product of (1 + gain), Σ log surplus (U14) — exactly up to twelve survivors, greedily beyond, ties by loop_id then bundle hash (U6 extended to the beat); winners go to `BeatClearing` loop by loop through `ChainClearing` and the book records `auction/<beat>`. `SealedBeatClient` / `MemorySealedBeat` behind `open_sealed`; CLI `auction` setting, `commit`, `reveal`, `outcome`, `sealed`. **Deployed on Gnosis at `0xbE1Af10c55dc9969539f5a1de79eD663bdaDDCd5`** (240-block beats, 120 to commit; redeployed at `0x2014e7D3A097a709c3d27Df67617dcF9879A2A2A`, `0x79493a82F36B9EEABDE974044020F72055Bf4A32`, 2026-09-19 `0xFB533254050087E384DEB98CAF2be4874Ba7c592` with the v5 clearing contracts, and 2026-09-23 `0x2161FB768fDc5e9331dcF3aa04178ADDF1b44cba` with the capped-fill BeatClearing) and **live the same evening**: commit, reveal, outcome and record on its third beat, the winner posted as a clearing beat and *verifies* from a fresh session — after two live runs surfaced (a) the fold must be computed under the book's addressing (`_fold_blobs`: a Swarm-addressed book folds in a scratch directory under Swarm addressing, so the pinned root is one the book and the chain resolve) and (b) the chain's fills are the authority everywhere the book's remainder is asked (`MockClearing(chain_fills=)`, `SolverAgent.chain_fills`, `auction.outcome(chain_fills=)`, the CLI passing `BeatClearing.filled` whenever `beat` is set). Not built: Shutter as the sealing (§3's primary), solver bonds (factbond), the spread leg (§7).
- `src/loopmarket/escrow.py` + `contracts/LoopEscrow.sol` — the crypto escrow (P3 §5a, built 2026-09-19; **custody here, adjudication in factbond** — §5e, Peter the same day: *a ruling or a timeout*, rulings for contested claims only, the claim mechanism factbond's and not a second copy): a smart contract as a maker — signs by state (`registerOffer`; a reader authenticates against `offers` instead of a signature, U8) and takes no personal tokens (its holding is a condition on the giver's give, never a leg). A giver's declared `Bond` is deposited behind the *offer id* (`deposit` in the chain's native coin, `depositToken` for an ERC-20); the clearing's key reserves a share per fill (`reserve`: bond × taken / quantity, §3a rule 8, with the leg's wanter, handover window, the *resolver* both offers declared acceptable, the claim period and the ladder in asset units). Every undisputed case settles without a ruling: `settle` after a quiet claim period (anyone; to the giver), `countersign` (the wanter's own act; to the giver now), `cancel` (the giver's own act; the ladder's amount at that lead to the wanter, `ladderAt` linear between points, the rest back). A contested claim is factbond's bonded assertion about (offer, loop): the resolver makes two calls, `hold` (the quiet timeout stops) and `resolve(toWanter)`, and can move that reservation only between that giver and that wanter — spelled by (offer, loop) for people and by the reservation's key alone (`hold(bytes32)`, `resolve(bytes32, uint256)`, the `subject` factbond's `Assertions` names; `EscrowClient.subject`). **factbond's contract exists since the same evening** (`../factbond/contracts/Assertions.sol`, custody here and adjudication there): `tests/test_escrow.py::test_factbond_as_the_resolver` compiles it from the sibling checkout and runs a claim on a real reservation both ways (certified by timeout, disputed and refuted); the CLI's `resolver` setting names it for the reservations `finalize` sends (a give's declared `arbitrator` wins; empty: my key rules directly) — **deployed on Gnosis 2026-09-19 evening at `0xfa6f9367A283A8c53AA876C1416D4B49027bBF99`** (fee 0.001 xDAI, floor 0.01, challenge 1 h, ruling 1 d) — **and gated live the same night**: the bonded triangle deposited on the redeployed escrow, posted as beat 2, `finalize 2` reserving with factbond as resolver, a claim asserted on factbond holding the reservation live, and after its hour `certify` resolving the escrow and paying the wanter 0.01 xDAI: custody here, adjudication there, end to end on Gnosis. The giver leaves only with what no fill holds and only after a notice period (`notice`/`withdraw`, `free = held − reservedTotal`). **The chain is the authority on a deposit as on the fills (the same day):** `matching.meets(held=)` counts a deposit that names an escrow only up to what the contract holds (`escrow.held_units`; `MockClearing(escrow_held=)`, `SolverAgent.escrow_held`, the CLI passing it whenever `escrow` is set), so a declared, unfunded bond meets nothing; and **`loop finalize` reserves** — the fills becoming the chain's authority is when the deposits behind them lock per fill: `escrow.reservations_for` turns the beat's loop record (found as `challenge` finds it) into one reservation per bonded give — the share in smallest units, the wanter's key, the give's `arbitrator` or my key as resolver, the want's `time(...)` term as the window, `escrow_claim` (default 7d) as the claim period, the wanter's ladder converted at her acceptance price into the asset — and sends each with the clearing key. `BeatClearing` reserving from the contract itself is not built; the notice period guards the gap between clearing and finalization. Nothing is converted on chain: `escrow.to_wei` turns the exact quantity into smallest units and refuses one the asset cannot hold (U9). `EscrowClient` behind the `chain` extra, `scripts/deploy_escrow.py CLEARING NOTICE_BLOCKS`, the artifact from `scripts/build_beat.py`; CLI `set escrow chain:RPC@CONTRACT` (the record names the address only, so the id is RPC-free) and `deposit [ID] [--check]` funding each of my gives' bonds in the gas token. `tests/test_escrow.py` on a local EVM (native and ERC-20, the three undisputed paths, the resolver's bounds); the held gate and `reservations_for` in `tests/test_v5_record.py`. **Deployed 2026-09-19 on Gnosis at `0x7bee68244f2Bc2d67F21E5ae2eE7696Afca9c55F`** (clearing and stand-in resolver the deployer's key, notice 720 blocks) and **redeployed that evening at `0x299CE499fdDA61bCB006718E5Ac551B5006269Bf`** with the key-only calls (the first keeps beat 1's reservation); the live gate the same day: the bonded triangle found no loop while bruno's bond was declared and unfunded, `loop deposit` held 0.01 xDAI, the loop appeared, `propose` posted it as beat 1 on the current `BeatClearing`, and after the window `finalize 1` recorded the six fills and reserved the share (0.01 xDAI for the wanter's key, the clearing key as resolver, a 7-day claim period) — read back from a fresh client, held 0.01 and free 0: a bond held end to end. **Redeployed 2026-09-29 night at `0xddDB7276F705671673F0885aEf93B99b890Eb5A9`** with cover covering a reservation (D-2; `scripts/gate_cover.py` live: Peter's taxi case by assignment and by netting), after **`0x3936E3B8A736814Ae8850Da3e75C02B476CdF3f2`** (that evening) with the deductible (C5; `scripts/gate_deductible.py` live: a claim within the deductible refused, a certified 0.005 claim on a 0.002 deductible paying 0.003; `scripts/gate_escrow.py` rerun there too), after **`0xA49Cc9F9dab95aAB7093F138A084027ef66dD936`** (2026-09-29, E1 and E2) (clearing the deployer's key, notice 720 blocks; resolver in `~/.loopmarket/config` factbond's `Assertions` `0x3c1B4C944398bcc30890d6A6c78f1F9AA2dFe270`, redeployed the same day) with E1 and E2 — **the live gate passed the same day** (`scripts/gate_escrow.py`): a cover reservation refusing the countersign, the giver's own claim refused at `hold`, the wanter's claim holding it and, retracted, reopening it, a split settling on the second signature, the giver's `extendClaim`. **E1 (built 2026-09-28):** a held reservation is released only by a ruling or by both parties — `hold` reads a contract resolver's claim and opens only the wanter's own (naming the giver, within the reservation and its `minChallenge`/`minRuling`, one at a time), a retraction reopens, a close after the parties settled moves nothing, refused payouts wait in `owed` for `collect` (THREATS T18: before, anyone could void a factbond-resolved reservation by assert-and-retract); `claimOnly` cover is never countersigned; `assign` to any key, the two-signature `settle(offer, loop, toWanter)`, the giver's `extendClaim`. **C5 stage 1 (2026-09-29, `tests/test_cover.py`):** a cover reservation's window is the covered period — the `time(...)` inside the insured's `insure(...)` want, else the insurer's, else the leg's handover (`escrow._period`) — and a ruled claim is paid out of the deposit, the limit; money is the accepter's (factbond's decision): the insured names what she accepts. **The deductible (v7, the same day, Peter: on the deposit):** `Bond.deductible`, an amount of the deposit's asset for the give's whole quantity (a fill takes its share; `deductible_share`, `payable`) — the only v7 form, v4–v6 ids unchanged; the escrow's `Terms.deductible`, a claim within it refused at `hold`, a ruling paying the claim less it; a deposit counts against a point only up to `payable` (`meets`, the gate's step 6, `LoopVerifier`); `set deductible`. **Stage 2, D-2 (the same evening, Peter's taxi case):** a cover composed with a bonded thing records the reservation it `covers` (`reservations_for`, `escrow.reservation_key`); the cover's claim opens only after `assign` of the covered reservation to the insurer (unless nothing is left there), and its payout nets what the covered reservation already paid her (`paidTo`/`paidToWanter`, every settlement path). Not yet: D-1 (presentation: a ruling that states an amount — factbond's decision); D-3's doctrine is factbond's adjudicators', its structural half holds.
- `src/loopmarket/solver/agent.py` — the baseline `SolverAgent`: snapshot → match → **candidates** (every simple cycle by `graph.enumerate_cycles`, since 2026-09-18; the circulation hunt over simple, operator-composed, parts and aggregated legs — `matching.composed_legs`/`parts_legs`/`aggregate_legs`, `graph.find_circulations`) → **select** (`selection.pack` under what is left of every offer, the chain's fills subtracted) → propose; `max_legs`, `cycle_limit`, `exact_up_to`, `pack_budget`, `failure_prior` are its knobs; the species other solvers must beat, and the beat's reserve bid. Smarter species live *outside* this repo by design: they propose, clearing verifies, and loopmarket never imports any of them.

## Known simplifications (deliberate; each has a roadmap home)

1. **Divisibility caveat.** The product condition (Π rates > 1 around a cycle) prices out exactly only when quantities can scale so per-node token balances cancel. Indivisible legs get the conservative `per_node_ok` gate in clearing. Proper clearing pricing (choosing actual prices between each give and want, distributing surplus) is P2 — now specified: equal log-surplus split under uniform directional clearing (`docs/plans/P2-clearing-pricing.md`); the divisible/indivisible line is the LP/ILP complexity boundary (`docs/plans/P2-loop-selection.md`) — **selection built 2026-09-18** (`selection.py`): one packing with per-offer capacities covers both sides while fills are the wants' own quantities, exact below N\*, greedy beyond, §8's order; the baseline and the beat select through it. **Composition decided 2026-09-07** (`P2-loop-selection.md` §10): one want may be satisfied by several unconditional gives — by operator along a dimension (transport moves place, storage moves time, exchange moves denomination) or by aggregation along quantity (six lifters) — the conjunction lives in the single want so all-or-nothing is free, and the buyer's divisible money give is split at clearing; give-side bundles stay excluded. **Declared parts decided 2026-09-12, built 2026-09-14 on the v4 record** (`P2-loop-selection.md` §10, `cli.md` §13): the buyer names the parts (`draft`/`+`/`offer` at the CLI, `Parts` in the API), the want publishes as one v4 offer, `check_parts` is its exact check, `parts_legs` the baseline search, and the fill names which give served which part with the quantity taken; no prices on parts, no cross-part constraints, drafts never enter the book. The give side gets a *floor*, never parts — the chartered bus, the cow: a minimum fill on one give, the mirror of aggregation, a flow lower bound (`Thing.min`, v4; the CLI spelling `10kg..` on a give is not wired yet); the kit is one indivisible thing; heterogeneous give bundles stay the shut door (the reseller is the route). **Granularity decided 2026-09-14:** `step` replaces the boolean. **Partial fills built the same day:** a fill takes exactly the want's quantity from a divisible give and the remainder stays open (`OfferRegistry.available`/`taken`/`loops_of`; matching takes `available=`, the agent passes `book.availability`, clearing re-derives against its own book's remainders), the fills of one give are keyed per loop and may not sum past its quantity (U11), and a remainder below the floor or one step is dust that exhausts the offer (`Thing.exhausted`; the U13 rule). So the stepped clearing regime is the exact one, (a): no rounding, ever — the LP with rounding is not needed while fills are the wants' own quantities. **Aggregation by quantity built the same day** (the six lifters): `Leg.quantities` carries an aggregated leg's shares, `check_aggregate` is its exact check (each share within what that give may give, the shares summing to the want's quantity), `aggregate_legs` the deterministic depth-first baseline search over the gives of the want's thing, wired into the agent beside the operator and parts searches; clearing re-derives the split, and the fill names every give with its share. **The baseline solver composes since 2026-09-13** (Peter: *the whole point of a solver is to find circulations*): `Leg` (one want, one or more gives), `check_composition` (the thing's give moved by an operator give — a category under `operator`, `declare_operator({"transport": ("from", "to")})`, whose argument the thing must fit (`Ontology.accepts`: the box goes with the small-item courier, the piano does not — the payload check, 2026-09-13 evening) and whose input end is comparable with the thing's coordinate, its output replacing it), `Circulation` (a set of legs in which every maker both gives and receives; feasibility = node potentials exist, the dual of §11; `surplus` compounds the uniform per-leg gain and equals `Loop.surplus` on a cycle; `loop_id` agrees with `Loop` there) and `find_circulations` (deterministic depth-first, after Bellman–Ford's simple cycles). Clearing re-derives composed legs; the `loop/` record's legs carry `gives` and the set its `potentials`. One hop, one operator per leg; `examples/delivery.loop` clears the grocer's box at the shop plus the courier's run to the door. The reseller form (courier wants the box at the shop, gives it at the door) also clears as a plain cycle and is the *maker's* choice; §10's reason to prefer composition stands (unconditional offers).
2. **Candidate generation is O(gives×wants) by default.** Correct and fine in memory. **The dimension-backed generator landed 2026-07-30** (`src/loopmarket/dimensions.py`): `DimensionIndex` + `candidate_matches_indexed`, recall-exact vs the baseline (tests/test_dimensions.py); the index is a derived deepcopy of the catalogue — never file offers into the shared catalogue, that would churn pinned roots. **The want's categories are the query (2026-09-12/13):** `candidates` is exactly one `get([line marker, *one-way terms], items_only=True)` — an operator term filed and queried as its category, its argument the exact check's — ontodag's planner orders the cones and loopmarket does no set arithmetic on the answer (`docs/plans/ontodag-coupling.md` §5); `items_only` is ontodag #14's surviving half. Handover coordinates are left to `check_match`: a give that *contains* the want's place (the city-wide seller) sits above the want's term, not in its cone, and loopmarket does not stitch a downward and an upward walk together — the ask upstream, when book sizes want place pruning, is a query term meaning "comparable to X" (`ontodag-coupling.md` §7). Gives are filed under exactly the terms they carry plus a private record-line marker (a disc is not a cell: `check_match` refuses v2×v3 pairs); the v1/v2 window and disc are fields the exact check gates, not terms. The day's detours — three queries intersected in Python, ontodag #14's `overlapping=` planner argument, a whole-space value for roles a give is silent on — are all withdrawn: overlap was a modelling error, not a missing operator. Suite 54 s → 11 s. The baseline remains the default in `SolverAgent` and the recall benchmark; wire the indexed generator into the solver when book sizes ask for it.
3. **Geo cells: the truth for v3, a hint for v2.** Since the v3 record (2026-09-12) a place *is* a cell, a place node under a cell, or a region node above cells, and containment on it is exact (the graph's, since ontodag #15 landed the same night: `rome` stands in the offer as a bare term and the exact covering of a place is a region node whose covering is a lower bound — CONTRACT G2); `LAT,LON,R` input becomes the finest cell containing the radius, so a place near a cell edge names the coarser cell unless a region names its covering. Peter's covering-as-a-value (`where(u24m+u24q)`, no node, no name) is deferred upstream to the anonymity tripwire (ontodag DIMENSIONS.md §14). For v1/v2 records the disc is the truth. Neighbour-cell fan-out or S2 coverings: P1, only if profiling says so.
4. **Single shared book in the demo.** The decentralized shape is one book per maker (own feed, own signer), aggregated with `RecordStore.merge` under `or_set_resolver`. The key layout is already identical; the aggregator loop is P1 — now specified end-to-end (announcement channel, aggregator manifest, merge discipline incl. the fill-determinism and loop-granularity fixes, tombstones, postage economics) in `docs/plans/P1-federated-book.md`. Note the 2026-08-07 demotion: the *shared* Swarm book (one feed, many writers) is a dev/demo tool only — feed CAS is best-effort, so one-signer-per-feed is the safety model.
5. **`bond`, `oracle`, `arbitrator` are carried, not enforced — but since 2026-09-18 a maker's *requirement* of them is enforced.** They are in the canonical encoding from day one so ids don't churn when P3 lands (bond escrow, oracle adapters, arbitration hooks, bonded ontology assertions — `Ontology.assert_edge` already takes `bond=`); the v5 record's `requires` (a neutral point, a ladder, accepted assets with prices, witness types, escrow kinds) against a give's `Bond` deposit is a matching gate off chain and a structural check on chain (an acceptance equal to the deposit's category *by name* is checked there; subsumption is the semantic half's), so the declared values already decide admissibility; what P3's escrow adds is that a deposit is *held* — **`LoopEscrow` built 2026-09-19** (`escrow.py`): held, reserved per fill, settled by timeout or the parties' own acts, a contested claim resolved by the resolver fixed at clearing (factbond's assertion market once it exists — custody here, adjudication there, `P3-release-and-reclearing.md` §5e); and, the same day, the gate consults the contract's holding wherever an escrow is set (`meets(held=)`) and `loop finalize` reserves the share per fill — so a bond is *held* end to end; what remains is `BeatClearing` reserving from the contract itself and factbond as the resolver. **Who receives a slashed bond** (working doctrine from Peter's examples, 2026-09-18, `P3-guarantee-coupling.md` §3a): obligations stand and the failed leg is replaced by a payment; the wanter's required floor is liquidated damages covering its whole reliance (payments to innocent counterparties of the leg, the substitute, the inconvenience); adjudication off the top, the remainder back to the defaulter; several defaulters split the one loss by their shares; repair is the wanter's choice, funded by the payout as a bridge leg; claims are staked; a bond is reserved per fill; **what a bond is held in** (`P3-release-and-reclearing.md` §5–§5a): never a personal unit (internal, instantaneous), never an asset the protocol names — the wanter names durable, escrowable categories with her own prices, conversion once at clearing on private scales; the escrow is a service, medium term a smart contract as a maker (signs by state, takes no personal tokens, its holding a condition not a leg), physical escrow at the roadmap's end; the v5 `bond`/`requires` shape was accepted 2026-09-19 and built the same day; a cancellation before the window owes the `cancel` floor and the solver repairs first, the wanter told only when no quick fix exists and free to refuse the offered one (§3a rules 8–10). **The P3 mechanism design now has a dedicated sister repo (2026-08-01): factbond** (github.com/petfold/factbond — bonded assertions/optimistic adjudication, odds-weighted bonds, shared bond pool, information insurance). Adopt, don't redesign: the loopmarket coupling (clearing-attached insurance on the ⊑ edges a loop relied on; per-edge loss experience as the catalogue reliability audit; certificates clearing the structural half of disputes) is worked out in factbond's `docs/INTEGRATION.md` §8 and ARCHITECTURE.md §4's update note here. **Decided (Peter, 2026-09-18): admissibility by declaration** — bonds enter selection as a maker's declared counterparty requirement (the v5 record's `requires`), a matching gate and an on-chain check rather than a weight; `docs/plans/P2-loop-selection.md` §4a records the alternatives, and `selection.weight(factor=)` stays as the hook for a risk weight nobody sets.
6. **Batch auctions: the sealed beat since 2026-09-18.** `MockClearing` is first-valid-wins locally; since 2026-09-15 `ChainClearing` posts each accepted loop as one optimistic beat on `BeatClearing`; since 2026-09-18 the sealed-proposal beat sits in front of it (`SealedBeat.sol`, `auction.py`: commit-reveal on a fixed cadence, numeraire-free scoring, the fairness filter, the baseline as reserve bid, deterministic selection — `docs/plans/P2-batch-auction.md` §2–§6). Not built there: Shutter as the sealing, solver bonds, the endogenous spread leg (§7; the fee-funded rewards were struck 2026-08-21).
7. **No privacy layer.** Offers are plaintext. Coarse-first disclosure, commitments, ZK fits-within proofs: P4 — now staged in `docs/plans/P4-privacy.md`; its Tier 1 needs no new cryptography, and its format-freeze list constrains P2 record formats. Do not add ad-hoc encryption before that design lands.

## Roadmap phases

- **P0 (this repo, done)** — in-memory prototype: uniform schema, book over recordstore, exact matching, negative-cycle solver, trust-nothing mock clearing, triangle demo green.
- **P1 Swarm book** — ~~run the demo against a Bee node (`swarm_offer_book`)~~ **done 2026-08-01**, permanent as the gated `tests/test_swarm_book.py` (needs `BEE_API`+`BEE_BATCH`+`BEE_SIGNER`): catalogue on Swarm, offers pinning its root end-to-end, book head in a signed feed, triangle solved and cleared in ~51s on a Gnosis-mainnet light node, a scorched-earth follower reading the cleared loop and all six atomic fills back from the network, second pass empty. The v2 record bump and its gates landed 2026-08-20 — version dispatch, widened pins with the `''`-gate closed, fill determinism, leg-paired loop ids, U8 sidecar primitives, the U11 stopgap checker; the P1 plan's code unblockers are cleared. The in-memory federation landed 2026-08-21: withdrawal tombstones, per-maker books folded by `Aggregator` under the U8 admission rules, the manifest (incl. `announcement_root`; its `index_root` and the `idx/` index it named are gone since 2026-09-12), and memory-backed variants of the convergence/follower/withdrawal gates. The T14 investigation's first code landed 2026-09-04: `audit_manifest` (omission as absence proofs from a manifest alone, tombstones included) and the solver-self-fold pattern (a solver folds the announced maker books itself and lands on the honest `book_root`; manifests are caches, never authority) — both in `examples/demo_federation.py`, which since the same day adopts ontodag's `core` pack (4,157 categories, ontodag>=0.19; core's `service` is the *financial* sense, so trades hang from a local layer under `lesson`/`work`/`produce`). **The read path decided and built 2026-09-14**: the registry event on Gnosis is the one announcement channel (GSOC dropped), `loop announce`/`announced`/`fold` and the `registry` setting, and with a registry set every session's fold is the announced set folded under U8 as each book's owner — the solver-self-fold as the default, manifests as caches audited against the chain's set. Still open in P1: the live-Swarm variants (per-maker feeds against a deployed registry, read-latency + durability gates); spacetime as ontodag parametric dimension terms in the *shared* catalogue (the derived DimensionIndex landed 2026-07-30 — see ARCHITECTURE.md §3; **work package `docs/plans/P1-spacetime-terms.md`, 2026-09-12 — built the same day through step 5**: the role-head rule in `Ontology.satisfies`, the role-aware `DimensionIndex`, and the v3 record — `service`/`where` gone, `valid` may be open-ended, v2×v3 pairs refused, the CLI interpreting only `valid`; cells are the exact geo truth; **and the three upstream asks landed the same night** — ontodag #15 (role heads take nodes: names stand in role terms, regions and floors match by the graph), #16 (`overlaps`/`meet`: `satisfies`' overlap half is ontodag's), #14 (overlap terms in `get` + `items_only`: `candidates` is one call, the `idx/{c,t,g}` index retired) — and, the same night, the overlap relation itself withdrawn, ontodag's overlap query mode gone, #18's dimension cache kept; **2026-09-13, from the vegetable-box example**: the `where`/`when` heads gone (bare geo/time terms), handover coordinates matching when one side contains the other under the `handover`/`descriptive` markers, `examples/delivery.loop` and `tests/test_handover.py` pinning the case and the P2 gap — and, the same day, the circulation solver: the shop's box plus the courier's run clear as one composed leg); the rest of the read-path decentralization investigation (T14: cross-audit as a running tripwire, solver-side folding as the default read path); ~~the command line~~ **built 2026-09-12** (`loop` / `python -m loopmarket`, `src/loopmarket/cli.py`, gates G1–G6 in `tests/test_cli.py`, the triangle as `examples/triangle.loop`; Peter's rulings the same day: the binary is `loop`, and a reused price in a batch under `confirm auto` refuses the line; **live-checked the same day** on a Bee 2.8.2 light node: `loop -f swarm:TOPIC < examples/triangle.loop` published, solved and cleared in ~2 min — seven feed commits — and a fresh session read the six filled offers and the same root back; the two gated suites passed the same evening in 9 min total, slower than the 51s/96s first recorded, feed lookups dominating; re-run the next morning after the draft/`+`/`offer`/`clearing` work: suites 5m38s, the triangle script 58s with the identical `loop_id` and book root — a fixed `now` makes the live book byte-reproducible; **0.3.0 live-checked 2026-09-12 evening**: both gated suites on the v3 record 4m41s, the triangle script on a fresh feed 1m51s with the in-memory G1 `loop_id`, a fresh session reading six fills back in 11s, the federation demo live with the core pack 4m25s, every check true). Still open there: live-Swarm announced books folded from a second machine (the 2026-09-14 gate ran maker and reader on one), and the three upstream asks in `cli.md` §11 (coordinate input for `geo`, relative time in `time(...)`, a public store opener) each of which deletes a loopmarket-only behaviour.
- **P2 Verifiable clearing** — a contract on the EVM chain Swarm settles on (Gnosis today) verifies offer inclusion/absence under the pinned book root via recordstore's shipped canonical-trie proofs (`prove`/`verify_proof`, ≥ 0.16.0); POT ForkPathProof is the conditional fallback only if the on-chain verifier demands BMT-native proofs (decision rule in `docs/plans/proof-fabric.md`); batch auctions over competing sealed proposals (`docs/plans/P2-batch-auction.md`); real clearing pricing (`docs/plans/P2-clearing-pricing.md`); loop selection as flow-LP/packing-ILP, reframed 2026-09-07 as circulation selection in a generalized flow network — cycle cancelling as the next solver species, clearing prices as node potentials, verification by potentials in O(legs) (`docs/plans/P2-loop-selection.md` §11) — **the potentials and composed legs are in the baseline since 2026-09-13; the v4 record with parts, per-fill quantities, `step`/`min` and U9's rationals since 2026-09-14, partial fills and aggregation by quantity the same day; and the contracts since 2026-09-15** — `TrieProofVerifier`, `LoopVerifier` and the optimistic `BeatClearing` (deployed on Gnosis at `0xFD1022636c2f0Cd3bbE5f4e40E0ee33C39654D08`, beat 1 posted live from `loop propose`; redeployed 2026-09-18 at `0x1277B4906b6Aab4dF806dd85c5ED980135C12931` with the Swarm-addressing pin and at `0x6614D98e9659ED5f14DdD68c98C7e223a0CA47Bf` with composed wants), the structural half verified on chain and the semantic half optimistic with an arbiter hook, fills recorded on chain at finalization. The `challenge` verb, the BMT/keccak verifier for books on Swarm, composed wants on chain and the sealed-proposal beat (commit-reveal; `SealedBeat.sol`, `auction.py`, §2–§6 of the batch-auction plan) landed 2026-09-18. Loop selection landed the same evening (`selection.py`, `enumerate_cycles`; G1 met). Remaining in P2: Shutter as the sealing, solver bonds and the spread leg, chains and netting (G4/G5), priors from data (G3).
- **P3 Guarantee fabric** — bond escrow and slashing, oracle adapters (countersign, locker, photo, digital proof), arbitrator hooks, bonded ontology assertions, aggregated risk markets feeding rate premia. Design home since 2026-08-01: the **factbond** sister repo (see Known simplifications #5).
- **P4 Privacy** — staged disclosure, committed offers, ZK fits-within/range proofs, private matching experiments.
- **Later (post-P4) — price and capacity schedules in offers** (owner-added 2026-08-21): the offer's single price generalizes to a static, immutable schedule over quantity (supply/demand curves) and/or validity time (a pre-committed Dutch/English ladder in one offer — no oversell, unlike a ladder of short-validity offers); the same record family covers **capacity/slot schedules** (k seats, one lesson per non-overlapping hour), with fills becoming slot/quantity-parameterized — until then the working forms are one-offer-per-slot/seat (strict today) and P2's qty-as-flow-capacity partial fills. Divisible-leg clearing stays a polynomial flow-LP under piecewise-linear convex costs; details and the standing rejections (continuous in-protocol price dynamics: speed races, U4/U6) in `docs/plans/P2-loop-selection.md` open problems. Until then, dynamic pricing quantizes to the beat: tombstone + repost.

## Review (2026-10-09)

`docs/plans/review-2026-10.md` points to the joint review kept in ontodag
(`docs/plans/REVIEW_2026-10.md`): goals against code, complexity,
compatibility, performance, coverage, recommendations. They are proposals;
nothing in it is decided. Its fixes here are unreleased (CHANGELOG
[Unreleased]). Two open findings matter before touching the fold or the
solver. The fold admits a clearing book's fills unchecked (review §4). The
solver still matches by the give × want product, which is 8–13× slower
than the indexed generator with the same matches (§6).

## Conventions

- `src/` layout; tests via pytest from the repo root (conftest handles the path).
- Names are identity at public boundaries (strings accepted where objects are), matching ontodag.
- Docstrings explain *why* (the design decision), comments explain *why not* (the rejected alternative). Keep both current when changing behaviour.
- One invariant, one commit — mirror ontodag's fix history style.
- **Vocabulary (2026-09-07): loop, cycle, circulation.** A *loop* is any cleared circulation — the essay's word and the name in code (`Loop`, `LoopProposal`, `loop/`, `loop_id`). A *cycle* (or simple loop) is the strict circle, which is all the P0 solver can find and all today's `Loop` can hold; use it wherever the reasoning depends on going round (products around it, negative cycles, cycle packing). *Circulation* is the technical term when the flow theory is invoked (`docs/plans/P2-loop-selection.md` §11). Audit of the corpus done 2026-09-07; new text follows the rule.
- **Vocabulary (2026-10-01): arbitrator, resolver, adjudicator.** An *arbitrator* decides a claim in the default form — chosen by the parties, its award final (the offer's `arbitrator` field, `loop arbitrators`); the *resolver* is the escrow's word for whichever address may `hold` and `resolve` a reservation (an arbitrator's key or a contract); *adjudicator* and *arbiter* name factbond's ladder rungs only. A *contact card* (`key/<address>`, `loop contact-card`) carries nothing but a key's public key, signed.
- **Vocabulary (renamed 2026-09-07): clearing ≠ settlement.** *Clearing* is the atomic commit that turns a solver's proposal into fixed obligations (`clearing.py`, `MockClearing`, U3). *Settlement* is the makers actually delivering — P3's oracles, bonds and factbond. *Commit* is only the recordstore/chain write. The `loopmarket.settlement` import alias, kept one release, was removed 2026-09-14. `P2-clearing-pricing.md` (ex `P2-settlement-pricing.md`) follows the rename in full; the rest of the plan corpus under `docs/plans/` and `ARCHITECTURE.md` predate it and still say "settlement" for the clearing step — read them with that mapping, and use the new words in anything you write. factbond and ontodag's docs were updated the same day.

## 2026-10-10: the review's loopmarket items built, Peter away

Peter decided ontodag's review questions 11 to 23 on 2026-10-09/10;
loopmarket's share (items 2, 4, 9, 10, 11, 12, 17 and its half of the
suggested tests) was built that night by agents in worktrees, each branch
verified by a full `CI=1` suite on this machine and merged here. What each
change does is in CHANGELOG [Unreleased]; why, in ontodag's
`docs/plans/REVIEW_2026-10.md` §8.

**Order and merges.** The CLI split (item 10) went first, as decided, and
`MockClearing` became `BookClearing` right after it (alias kept for
circulator). Three branches then ran in parallel from that point: items
11, 4 and 9; the golden corpus and the v1/v2 retirement (item 12, with
circulator's benchmark moved to v4 offers on its own main first); and the
hostile-record and `watch` tests, the examples in CI, the dead code and
the gates (item 17). Item 2 (one engine) started once items 4, 9 and 11
were in. Merging them surfaced what no branch saw alone: item 9's new
federation tests built v2 offers the retirement refuses, and the dead-code
commit dropped the `datetime` import the retirement's teaching error had
started to use (git merged it cleanly; pyflakes caught it).

**Found and fixed here, beyond the items.**
- The fold merged each maker book into the growing union, and a merge
  with no common base costs about the size of both sides: N books cost N²
  (400 books 10.8 s, the time per book doubling with N). Rounds of pairs,
  earlier books on the left, keep the root and cost N log N (0.84 s).
- An option on a retired v1/v2 offer still cleared, writing a hold no
  exercise could take; the gate refuses it.
- Matching on `time(...)` and `geo(...)` terms (circulator's books after
  the retirement) was 30 times slower than on the old fields, nearly all
  in ontodag re-parsing typed values and re-canonicalizing `is_below`'s
  arguments; ontodag main now caches both (19.6 s → 5.4 s at 400 offers),
  and its `deepcopy`, most of the index's build, copies counts instead of
  recounting (92 → 30 ms for the core pack).

**Measured (G3, item 2).** The table is in
`docs/plans/ontodag-coupling.md` §5: at 200 offers a side the index
matches in a tenth of the product's time on both catalogues; below about
40 a side on the core pack the product was faster, by about 85 ms a step,
mostly the catalogue copy (since reduced upstream).

**Put to Peter.** Rival clearing books under a chain (ontodag's question
25) and a stranger displacing a party's notice, cure or case record in the
fold (question 26, pinned by a strict expected failure). Also open, from
the agents' reports: `watch` reports case records from anyone; handoffs on
multi-give legs reach only the first give; handoffs sealed under the wrong
sender name when makers share one home; a self-bonded statement may use
another maker's deposit; the ask/bid synonyms, unused but promised.

**Waiting on ontodag 0.31**, on branch `ontodag-0.31`: the CLI writing a
cell in a role of geo by its own name and refusing a bare word that is no
place, and the catalogue and config through ontodag's public layer. The
index's respelling of older offers' bare cells is on main, version
tolerant, so ontodag 0.31's release gate (which runs this main) finds
those offers.

## 2026-10-11: places as rectangles, relative times, 0.16.0

ontodag's questions 29–33 (decided by Peter) taken on the branch
`ontodag-0.32`: the geohash code deleted, the prompt's coordinate literal
ontodag's `geo` parameter typed bare (`41.90,12.50+-5km`; the old
`LAT,LON,R` refused with its fix), `loop place` kept for the handoff
address, computing nothing, and time terms read by ontodag's code (`..`
an open end; `valid(..B)` still from now). Exact squares match less often
than cells did, so the triangle's shop is 3 km around its point; the
chain tests' registry pins now follow the installed major; the user guide
was re-executed. The branch merged into main just before ontodag 0.32.0's
tag (its gate ran this main green against the candidate); 0.16.0 followed
with the floor `ontodag>=0.32.0`, every publish job green, the chain
tests included, and both examples clear from the PyPI install.

**A maker's offer folded through the public gateway (2026-10-11).**
recordstore 0.22.3 (released on Peter's word) stopped asking a reader for
a postage batch. The maker, on this laptop's node with the chain key as
its `bee_signer` (`0xE9d6D1D4…`; the key in ontodag's config holds no
xDAI), published `give piano-lesson 46.05,14.50+-5km 100` to
`swarm:loop-gateway-1791724973` and announced it on the registry (one
transaction, about 2×10⁻¹³ xDAI). A reader whose venv held only released
packages (loopmarket 0.16.0 with `[swarm,chain]`, ontodag 0.32.0,
recordstore 0.22.3), fresh homes, no key and nothing but the registry
setting, with `bee_api` at `api.gateway.ethswarm.org`: `announced` listed
the book, `offers` showed the offer (`4a31c2327c88`), `fold` built its
root (`4293cb66…`, 1 offer), about 5 s each. Two findings: the registry
keeps one standing announcement per owner, so this one replaced the same
key's v5-gate clearing book (`swarm:loop-v5-gate-1789734484`); and a
reader without the `chain` extra got a traceback where a one-line
instruction belongs. Still open: a second machine with its own node.

**Tidied after the gateway run (Peter's word).** The test offer withdrawn
from `swarm:loop-gateway-1791724973` (a tombstone; followed through the
gateway the book shows nothing open), and the v5-gate clearing book
re-announced from the chain key under its role (`clearing`), so the
registry stands as before the run (one more transaction, about 2.5×10⁻¹³
xDAI). The missing-extra traceback fixed: every such error is a
`MissingExtra` (a `RuntimeError`), and `loop` prints it as one line.

**0.16.1 released** (Peter's word): the missing-extra fix; verified from
PyPI (one line for a missing `chain` extra, both examples clear).

**Two machines, two nodes: P1's last launch item passes (2026-10-11).**
Peter started a second Bee light node on another laptop (Ubuntu 26.04,
overlay `74f7e74f…`, funded by him; this laptop's node is `bd5da217…`).
`loop` went on there with uv and its own Python 3.12 (Python 3.14 cannot
install coincurve yet; CLAUDE.md, "Upstream to watch"). The maker, on this
laptop's node: a test maker key `0x300f4daA2653102Abde4c66F75Ea512C0BB81571`
(kept in `~/.loopmarket/test_maker_key`, funded with 0.01 xDAI from the
chain key, tx `4ee776b3…`) published `give piano-lesson
46.05,14.50+-5km 100` (`d7b5ba6a…`) to `swarm:loop-twonode-1791730596` and
announced it, leaving the chain key's clearing announcement alone. The
reader, on Peter's laptop with fresh homes and nothing but the registry
setting: `announced` listed both books, `offers` showed the offer, and
`fold` built book root `d24ec279e5334e84…`, the same root a reader on this
laptop built, byte for byte. The first try printed "no registry": the
setting had been exported in another terminal; one line in one terminal
did it. Lessons: give a reader's settings on the same line as its
commands; and on a fresh install, nothing works yet without settings (no
registry, no catalogue, no identity), which the install script Peter
asked for next is to fix.


**The installer, the setup and 0.17.0 (2026-10-11).** Peter: "very easy,
work straight away with the default installation, ready to make offers",
"ideally an install script should do everything". Questions 34 and 35
decided, then built: `install.sh` and `loop setup` (cli.md §16). Peter
then asked that Python be installed only when no usable one is: the
script asks uv for `>=3.11` (`>=3.11,<3.14` for the Swarm version) with
the system preferred. In sandboxes: this laptop's 3.12 was used and
nothing was fetched; on a PATH like Ubuntu 26.04's (only 3.14), the local
version ran on 3.14 and the Swarm version fetched 3.13. Asked whether it
installs and configures ontodag too, the answer found question 36: after
the setup, odag's own store is not loop's catalogue, so the unknown-word
hint's `odag put WORD PARENT` led nowhere (followed in a sandbox: odag did
not know `tool`, loop still refused the word). Decided B: `loop
categories`, and a hint that names the near words and the catalogue loop
reads. The wheel's smoke test then found `loop --version` printing 0.14.5,
stale in `__init__.py` since 0.15.0; a test now pins it to pyproject.toml.
Released on Peter's word ("B, then release 0.17.0"): the full suite 456
(450 passed and 4 skipped, then the one hint test whose old wording
changed, and the new version test), CI green, `publish.yml` green. From
PyPI, as a new user (the install script downloaded from GitHub into fresh
homes; the safety check refused piping it into `bash -c`): without a node,
0.17.0 on the system's Python, the setup's defaults, an offer, `loop
categories fruit`; with this laptop's node, the first run got 0.16.1 from
a lagging index and failed at the setup, the second got 0.17.0, made its
own key and a Swarm book on the node's batch, spent nothing, and `loop
announced` read the registry on Gnosis by default (the test maker's book
and the v5-gate clearing book). The script now asks for `>=0.17.0`, so a
lagging index fails at the install instead. Lessons: run anything that
prints the version after a bump (the release step says so; a test now
does it); and a release's first install can meet the old index.

**The v5-gate clearing announcement retracted (2026-10-11)**, on Peter's
word: the chain key `0xE9d6…17aE` called the registry's `retract()` (tx
`41b3c97d74760e9b…`, block 48705510). Every fresh fold had listed that
book's old loops as rejected. Now only the test maker's book stands, and a
fresh fold from the PyPI install reads one offer with no rejected lines.
There is no `loop retract` verb; the client's `retract()` was called
directly.

**0.17.1 released (2026-10-11/12)**, on Peter's word ("release loopmarket
0.17.1 with loop retract"): `loop retract`, and the install script's floor
in the CHANGELOG. Full suite 453 passed and 4 skipped (the README's 457),
lint clean; the wheel smoke-tested in a fresh venv (version 0.17.1; a
reader saw the offer, then none after the retract; a second retract
refused, exit 1); CI and `publish.yml` green. From PyPI: the first fresh
install got 0.17.0 although PyPI's HTML and JSON index pages already
listed 0.17.1, and uv resolved 0.17.0 for a few minutes even with its
cache off; asked for `==0.17.1` it resolved at once. Once uv's own
`>=0.17.0` resolution gave 0.17.1, the installer in a fresh home installed
it, `loop retract` worked, and the registry on Gnosis read by default.
Lesson: after a release, check what uv resolves (`uv pip compile
--no-cache`) before testing an install, not only the index page.

**The read-only market page (2026-10-12, night)**, on Peter's word ("start
both browser implementations mainly for Freedom browser, starting with the
read-only Freedom page"). `browser/` with `loopmarket.browser.MarketPage`
(BROWSER.md §5a): the registry's events in the page (decoded by hand;
owners checksummed, since the fold compares them with makers as strings),
each book's newest root through its feed, the fold by loopmarket's own
`Aggregator` under Pyodide, the open offers as `loop offers` lists them.
Its Swarm layer is ontodag's `demo/freedom/swarm.js`. Checked: in Chromium
through a stand-in for Freedom's provider, through the Bee node over HTTP,
and through the public gateway, the offers equal the same fold computed
natively; in real Freedom Browser the registry came through
`window.ethereum`, the book through `window.swarm` (5 chunks, a feed
lookup on recordstore's format), the market in 7.7 s. Published at
`bzz://b25a77e389e8b0d08a33553cc55feb04ca17be0bb14d5b72b7c927f80ce5bd13/`.
It needs ontodag's and recordstore's unreleased mains, which the page
bundles. Clearing books are listed, not folded (their loops are re-checked
under the catalogue, which the page does not load).
Republished the same night at
`bzz://151f5739ec1d707c09bfc538606d709d6cec8dc71d04f6f8653f45586724f2e0/` with
ontodag's newer `swarm.js`, which also joins erasure-coded trees: Bee 2.8
codes `/bytes` uploads without a level, and books are written through
`BeeBytesStore`, which sends none, so a book's blobs over 4 KB come back
coded (ontodag's journal has the finding). Checked again in Chromium and
in real Freedom Browser.

**Your offers from the page (2026-10-14, night)**, on Peter's word
("start similarly on writing loopmarket from the web, and see how far you
can get"); BROWSER.md §5c. Peter was away; nothing was announced and the
names were not moved.
- **`MakerBook`** makes an offer from a line with loop's own code
  (`offer_from_line`), standing in for loop's session. Offers go into the
  book `loop setup` names, `swarm:loop-<address[2:10]>`, and the feed is
  read first, so another device's offers stay.
- **Signing** uses ontodag's `publish.js` (`Key.signHash`). The signature
  check recovers in JavaScript (`attach_signature(..., recover=)`),
  because coincurve does not install under Pyodide.
- **Found on the way:** built in plain memory, the page's catalogue had
  no root. Its offers would have pinned nothing, and offers made with
  `loop` refuse mixed pinning. It is now committed over a
  `MemoryBytesStore`, and its root (`55b9805e…`) equals the `rs:`
  catalogue's. It builds in 3.7 s in memory, against 4.6 s on disk.
- **Announce my book** (`browser/announce.js`) builds the transaction
  `loop announce` sends: an EIP-1559 call of `announce(string,uint8)` on
  chain 100, RLP-encoded and signed in the page. Its bytes equal
  eth_account's for the same key and fields (`browser/test/`, run by
  `tests/test_page_js.py`).
- **The fees:** Gnosis asked 9 wei base fee and a 1 wei tip, so a fee is
  about 10⁻¹² xDAI. The page prints it with enough digits rather than
  "0.000000".
- **Checked:** the suite, lint, and `check.py --publish` through this
  laptop's node against
  `bzz://1a6bb105eedd1a0cd7f83a0099da520cc5eddbb91a18d92d47378a7570393308/`.
  - **Key and publish:** key file, prepare, then publish in 14 s (feed
    update 0). Read back natively, the offer had the right maker, a
    signature that recovers to it, and the default catalogue's pin.
  - **Announce:** with the unfunded throwaway key it stopped at the
    balance.
  - **Withdraw** took 12 s (update 1).
  - **The fold:** the market fold still equals the native one.
- **Next:** one live announcement with a funded key (Peter's word),
  retract from the page, drafts and the ledger (§5b), Freedom after #647.

**The first announcement from the page (2026-10-14, morning)**, on
Peter's word. A fresh key (`0xE2bFB7579ed1Be00c2A471f35a39003c997FeA8f`,
`~/.loopmarket/page_maker_key`) got 0.001 xDAI from the chain key.
- **Publish and announce:** with that key opened as a key file, the test
  version `1a6bb105…` published `give piano-lesson 41.90,12.50+-5km 90`
  (16 s) and announced `swarm:loop-e2bfb757`.
  - The confirm said "costing at most 0.00000000000052 xDAI".
  - Block 48747073, tx
    `0xebb44dfbcacde58057eff95af47599593597c7825683c8a56e4edddddb59bd7a`,
    4 s.
- **Read natively:** a keyless reader in a clean home (loopmarket's main
  from the checkout) listed both books with `loop announced`, and `loop
  offers` folded the page's offer beside the test maker's.
- **Withdraw:** from the page in a fresh session it first failed on the
  node's 500s for the missing next feed update (ontodag's `publish.js`
  gave up after about 8 s). With recordstore's retry budget in
  `publish.js` and the page rebuilt (`5e0e4643…`), it went through in
  72 s. The book stays announced, with no open offer.
- **Rome:** the test maker's offer moved to Rome with `loop give` and
  `loop withdraw` (`75337293…`, pinning the default catalogue
  `55b9805e…`; the old one withdrawn). The book root `7249e198…` is
  retrievable.
- **The installed `loop`:** the system Python's `loop` is loopmarket
  0.7.0, so these runs used the checkout with `LOOP_HOME`, `ONTODAG_HOME`,
  `LOOP_CATALOGUE` and `BEE_*` set. Without its own home, `loop` took
  odag's active store (Peter's `store.od`) as its catalogue.

## 2026-10-15 (evening): 0.18.0, the market page with your offers, Rome under registry 6

On Peter's word ("do 1, 2, 3"), after ontodag 0.34.0 (registry 6.0):
- **0.18.0 released.** The market page and its Python (MarketPage,
  SavedSearches, MakerBook), `attach_signature(recover=)`, and the bare
  spelling of a role's rectangle, floor `ontodag>=0.34.0`. Suite 471
  passed, 4 skipped (the README's 475), lint clean; the wheel in a fresh
  venv cleared both triangle examples; `publish.yml` green. From PyPI: uv
  resolved 0.18.0 at the first try (`uv pip compile --no-cache`); the
  installer in a fresh home without a node installed 0.18.0 with ontodag
  0.34.0, and `give`, `offers` and `categories` worked; a venv from PyPI
  cleared the triangle to the same book root as the local wheel.
- **The market page, feed update 5:** `bzz://2abb4979…`, built from 0.18.0
  and ontodag 0.34.0. Before the feed moved it was checked through the
  node, with `--publish` (a throwaway key's book: publish 14 s, withdraw
  13 s, read back natively), through Freedom's provider and as an iPhone
  reads, each equal to the native fold. The feed's chunk at index 5 names
  it (index 4 the read-only page), and the manifest, `loopmarket.eth` and
  `loopmarket.gwei.domains` serve it.
- **Rome under registry 6:** the test maker's offer re-posted as
  `ff0abfa99a92…` (pins registry 6.0, contract 0.7, valid to 2026-11-14),
  the registry 5 one (`75337293…`) withdrawn. A keyless reader in a clean
  home, reading the registry on Gnosis and the books through the node,
  lists exactly that offer, and so does the page.

## 2026-10-30: CoW Protocol compared, our CoW facts corrected

- **The comparison** for the Devcon Q&A,
  `docs/talk/cow-protocol-comparison.md` (2026-10-29): CoW's documentation
  read from its source, its CIP threads on forum.cow.fi, all four versions
  of arXiv:2408.12225 and DefiLlama; `BeatClearing` and `SealedBeat` on
  Gnosis read with free `eth_call`s.
- **The corrections**, on Peter's word ("fix them in the docs"); the
  comparison's §9 lists each: arXiv:2408.12225 is Canidio and Henneke's,
  not "Cramton et al." (THREATS T3, P2-batch-auction §5); a batch-size
  figure that paper does not contain (P2-loop-selection §3), replaced by
  a production solver's report; CIP-67 "live since mid-2025"; CIP-72
  replaced by CIP-88 (P2-batch-auction §7, adoption-and-thickness §6);
  BNB in the β list; CoW's volume; the essay's CoW paragraph and its
  "drive out the incumbent aggregators" line; the Swarm talk's slide 19.
- **Open for Peter:** CoW dropped CIP-72 on 2026-10-06 because paying a
  quote only if its solver later bids at least as well taught solvers to
  quote low. loopmarket's pre-committed "CIP-72 rule" for a future
  quoting tier stands as written until Peter rules on it.

## 2026-11-05: the Devcon 8 lightning talk

- **The deck**, `docs/devcon2026/` (`slides.tex`, `slides.pdf`,
  `talk.md`), from Peter's brief `devcon.txt`: nine slides for five
  minutes (the problem, the idea, the offer, loops, OntoDAG, Swarm, offer
  to delivery, where it stands) and four backup slides. A QR code to the
  repository is on the title slide and the last (Peter: "the QR code
  would be good on the title slide too"), ontodag's on the last. The
  three-way loop pays one leg in money, $8 (Peter: first "traditional USDC
  money", then "replace USDC with $ on all slides"), and every leg shows
  its rate. The footers give the repository and loopmarket.eth.limo
  (ontodag's two on its slide), and @petfold stands beside the name.
- **Checked against the code:** the ontodag words on the catalogue slide
  against core v14 (`odag get food produce`: 117 items); the offer line on
  slide 4, run in a scratch home; the challenger's reward in
  `BeatClearing.challenge`.
- **Devcon 8's speaker guidelines** (India) forbid promoting crypto assets
  and QR codes or links that lead to trading, and ask speakers not to
  call digital assets "currency". The deck links only to the
  repositories and the projects' pages, and its main slides name no
  crypto asset.
- **Open for Peter: timings** (2026-11-06). On today's deployment an urgent
  loop, such as the backup slide's toothbrush, waits about 1¼ hours before
  the courier gets the address. Peter took the protocol timings off the
  slides ("Anyone may challenge a leg on chain") and will discuss them
  another day. The question, its three options and a recommendation are in
  P2-batch-auction's open problems, "Latency end to end".
- **Open for Peter, with the timings: makers' own challenges**
  (2026-11-06). `loop challenge` exists, but nothing runs it for a maker:
  `watch` does not check the pending beats that fill one's offers. The
  question and its options are in the same open problems, "Makers' own
  challenges".
- **The 30-minute version** (2026-11-06), `docs/devcon2026/30min/`: the
  short deck's slides unchanged, plus a loop of five, the negative cycle,
  selection, a circulation (a bookcase and a courier's
  `transport(furniture)`), aggregation and capacity, parts, the
  hypergraph, five OntoDAG slides (put and get, typed values, matching,
  the pinned catalogue), the fold, the market page as a dynamic website
  on Swarm, the sealed batch, optimistic clearing and settlement.
  `notes.md` has the timing and speaker notes; its OntoDAG commands were
  run in a scratch store.

## 2026-11-13 (night): the page publishes from Freedom

Peter away, with Meinhard's message that the meeting's list is done.
Freedom #647 is closed: its nightly of 2026-11-12 publishes a
single-owner chunk the page signed (`swarm_publishSingleOwnerChunk`). So
the page's writer in Freedom is ontodag's new `FreedomWriter`
(`browser/app.js`, `setUpWriting` and `commitBook`): the offer's blobs
chunk by chunk, the book's feed update as the chunk the maker's key
signed, the batch chosen by Freedom, which asks the person. A node that
served the page or one named with `?node=` still comes first. The story,
what was checked (a stand-in written from Freedom's source, bee-js) and
why nothing ran in a real Freedom are in ontodag's journal of the same
night; `browser/check.py` did not run here either, since this laptop has
no Playwright. BROWSER.md §5c has the state.

## 2026-11-13 (night): the review

Peter, before leaving: "start a full code review of loopmarket and its
documentation. You have 5 hours (until 6am)." Eight reviewers, one area
each (the model and matching, loops and clearing, the fold, the
contracts, the command line in two halves, the newcomer documents, the
reference documents with the browser page), each told to reproduce a
finding with a script before reporting it. 157 findings came back, some
of them one defect seen from two sides.

Fixed as the reports came in, each with a test that fails on the code
before it: `ebe4903` (the fold checks a clearing book's item claims and
exercises), `cdd503d` (an announced book that cannot be read is a
rejection), `b1ae2ef` (a maker's own book in its own fold), `e1d1a6f`
(`ChainClearing` reads the clock once), `99ff8e6` (a register whose
records do not read), `e44cdd2` (a spent hold cannot be exercised
again: the reviewer of clearing found that gap in `ebe4903` within the
hour).

The usage limit ran out at about 02:30 and came back at 05:30, so the
second pass (re-running every reviewer's reproduction, and the plain
fixes of §4) was not done. The review document says which findings were
re-run. R5b-18, a gap in `b1ae2ef`, was fixed in the last half hour
(`8ba89c1`: another maker's book under my topic name is theirs), and
with it R5a F18 (`bde3afc`: an empty offer id names no offer), two U9
slips of the command line (`d6d3068`, R5a F7 and F8) and R1-8
(`7165575`: an item id followed by a newline).

The contracts' findings were kept out of the repository, which is
public: they are on the laptop under `~/claude-night-2026-11-13/`, with
all eight reports in full and the reviewers' scripts. The reviewer ran
the shipped artifacts on an interpreter of its own (no eth-tester on
this laptop), so they need confirming before any is acted on.

Nothing was released, deployed or spent. `docs/plans/REVIEW_2026-11.md`.

## 2026-11-27: the review's questions, one by one

With Peter, who could not find the review's session (it was started in
`/home/test/projects`, the folder above, so `claude --resume` here does
not list it; its id begins `8065051d`).

**Question 54: decided, 1 (left as it is).** Before the question was
put, the check the review asked for: the reviewer's
`t03_backdated_loop.py` run with and without a chain. Without one the
backdated book fills 6 of 6 withdrawn offers; with `chain=True` and the
chain's fills as the authority it is admitted the same and fills 0 of
6. So the finalized beats already are the anchor the review's option 2
would have built. Recorded as THREATS T21, a paragraph in the guide's
§11.1 and a test of both readings in `tests/test_federation.py`. Seen
on the way: `beat` is unset by default, so a new installation reads the
chainless way; T21's residual says so.

**Question 55: decided, the fold rejects a book that holds one trie node
at two places; no cap.** Checked before it was put: the reviewer's
book on recordstore 0.26 (5 node blobs, 4.7 kB, 65,536 records: 3.5 s
and 300 MB to fold), `refs_under` as the walk (0.26 s to find the
repeat in a book of 4.3 billion records; 25 ms on an honest book of
2,500 records beside 23 ms to read them, no repeat), and that the
review's "format change" would have moved every root. Built in
`federation.py` (`node_met_twice`, `NODE_TWICE`), `cli/stores.py` and
`browser.py`, each before the book is copied; `audit_manifest` skips a
book rejected whole, which it would otherwise have read to the end.
Four tests, each failing on the code before (the fold as a maker book
and as a clearing book, `loop fold`, the page). The floor moved to
`recordstore>=0.26.0`. Left open and written into the review: a
register is read by the gate, not folded, and lists accreditations
under a prefix. The published page gets the check with its next
publish.

**Question 56: decided, "1 now, 2 when P2's pricing is built".** The
review's example run on the day's code before the question (it
cleared), then with the exemption taken out of the cycle search and the
clearing as a trial: the example refused, the same makers clearing
with the want at 104, and the suite passing unchanged, so nothing
depended on it. Built as tried, plus a per-node filter in the
circulation hunt (`graph._search`), which had none and takes the first
set it finds. Three tests, each failing on the code before: a simple
divisible loop through every search and the clearing, a composed
circulation, and the prompt. Not checked: whether a challenger can win
against a beat whose loop fails per-node (the contracts do not ask it).

**Question 57: decided, refuse everywhere; recorded, not built.**
Checked before it was put: R1's `f7_root_pin.py` on the day's code (two
offers pinning X clear under Y), the contract's "ontology pin" line
(read), and a scratch comparison in `matching._gates` (the example
refused, two tests of `tests/test_matching.py` failing, both on made-up
roots), taken out again. Peter chose the option and stopped the
questions there for the day.

Left for the next session: building question 57 (the review document
lists the pieces); questions 58 to 62; whether `beat` should default to
the deployed contract as `registry` does (raised with question 54, not
yet put as a question); the hostile book of question 55 announced as a
register, which the gate reads and no fold checks.

## 2026-11-27 (night): question 57 built, then the review's findings

Peter, leaving: "build 57, and then continue with the 'about 100'
findings of the review that you mentioned has not been fixed yet. I
will be away from the computer, so no questions but you can add more
questions to be resolved later."

**Question 57, built.** `matching.catalogue_fault`, asked in `_gates`,
in `BookClearing`'s step 0 and in `verify_leg` (so in the fold's
re-check and by a challenger); `offers` and `mine` show `open, another
catalogue`, `show` a note. Three tests failing on the code before, and
two of `tests/test_matching.py` moved from a made-up root to a pinned
catalogue.

**The chain tests ran here for the first time.** This laptop's shared
venv has no `evm` extra, and questions 56 and 57 change what a clearing
accepts, so a second venv was built for the night
(`~/.cache/loopmarket-evm-venv`: uv, Python 3.12, the sibling checkouts
editable, `.[test,sig,evm]`; solc 0.8.24 fetched by py-solc-x). The whole
suite with it: 12 failures, all from question 57 and all in tests:
`tests/test_beat_clearing.py` and `tests/test_loop_verifier.py` pinned
their offers to `"ab" * 32` and cleared them under an unpinned
catalogue. They now build a catalogue with a committed root
(`tests/catalogues.py`, `pinned`) and pin that, in the offers and in
the beat. Question 56 broke no chain test. The suite takes about five
minutes with the chain tests on this machine, not twelve.

**Admission of offer records** (the review's R1-1, BR-3, R1-2, R1-9,
R1-11, BR-8; its suggested order, step 2). One change in `schema.py`:
type checks in the constructors (`_text`, `_whole`, `_names`), a strict
reader of a record's numbers (`exact`), and in `Offer.from_record` a
comparison of the record with the canonical bytes of the offer it reads
as, with every reading error turned into `ValueError`. The whole suite
passed unchanged with it, the golden corpus among it, so no record this
package wrote was non-canonical. Tests: R1's 36 probes and more as a
table of wrong types, R1-9's variants and more as a table of spellings,
`exact` and `q` on digit groups under a time bound, control characters,
and the fold over a book holding ten such records. October's mutator
test stopped at the offer's id; it now asserts the admitted record is
canonical and pushes each admitted offer through `is_open_at`,
`render_offer`, the index and `check_match`. Seven tests fail on the
code before. Not done here: R1-3's bound on a concept's length (a
protocol number, put as a question) and the statement, loop and fill
records, which have readers of their own.

**BR-5, the announcement that is no text.** `ChainAnnouncements.announced`
reads raw logs (`eth.get_logs` with both topics in one call) and decodes
the owner, the string and the role in `announce.py`; the two topics are
constants, checked against web3's hash where web3 is installed. Run
against the live registry before and after: the same two announcements,
in 3.3 s where two decoded calls took 6.2 s. Seen on the way, with a
scratch home and the default catalogue (`ea5f06c5…`): the registry holds
four offers in two books, three withdrawn and one expired on
2026-11-14, pinned to 0.34's root or to none. So nothing is open on the
live market today, question 57 strands nothing there, and the test
offers were not re-posted after ontodag 0.35.

**R5b-2, rival clearing books under a chain.** `Session.fold` commits
the folded book with the rivals excused (`OfferRegistry.commit(rivals=)`),
and `PartialLoopError` is a line at the prompt, not a traceback. One
test through the command line, both ways. The two `watch` defects the
reviewer found behind this one (a handoff refused when the chain
finalizes the rival; "filled" reported before any beat) are left with
R5b-6 and R5b-7.

**The findings, one commit each** (2026-11-27, through the night).
Method: the reviewer's script run on the day's code first, the fix, a
test that fails on the code before it (checked each time by stashing
`src/`), the suite, then the chain tests on a copy of the tree
(`rsync` into the scratch directory with `factbond` linked beside it)
while the next fix was written, and the push once they passed. The
suite went from 430 to 480 tests here and from 505 to 540 with the
chain tests.

What turned out differently from the review's reading:

- **R2-15 was not a plain fix.** Exact potentials were written (the
  limit of the rising makers solved by elimination over `Fraction`s) and
  found the reviewer's potentials, and they moved the surplus of
  composed loops that clear today: the golden corpus's `ae67fb0b…` from
  25.33% to 64.32%. The surplus is found by bisection on "do the rounds
  settle", so the recorded number is an artefact of the rounds, and it
  is pinned. Taken out again; question 70.
- **R3-4 was already closed** by the fixes of 2026-11-13 and by the
  offer admission; the scripts ran clean. The fold's two mutators were
  extended to use what they admit, and a mutator of a presented
  statement found the same gap offers had (a time spelled as a string
  admitted under the canonical id), fixed the same way.
- **The chain tests were needed.** They caught question 57's effect on
  two test modules and nothing after it, which is the point: 26 further
  changes to clearing, the gate and the command line went out with them
  green.
- **A power-off stand-in was refused.** Peter asked for the laptop to
  be shut down "when done or when you run out of the weekly usage
  limit". A session that runs out cannot act, so a small process was
  written to power off when the session had been silent for an hour
  and nobody was at the desk; the permission system refused to start
  it, and it was dropped. Every piece is pushed as it is finished
  instead.

Questions 63 to 75 were added to the review document as fixes met
decisions: a bound on a concept (63), the fold and the escrow (64),
`beat` by default (65), two options on one underlying (66), what ties a
pinned root to its register (67), `requires.escrows` (68), two clearing
books holding one loop (69), a composed circulation's surplus (70), a
rectangle half the circle wide in a record (71), two places on one
thing (72), the 2026-08 loop shape (73), an option on part of a give
(74), and whether `clearing` clears over the fold (75).

### The page, and where the night stopped

The page's findings were fixed and, for the first time in this
repository, run: Playwright and its Chromium went into the chain-test
venv (`~/.cache/loopmarket-evm-venv`), Pyodide's npm copy into
`../ontodag/demo/pyodide/node_modules`, and `browser/check.py` got a
write half for its Freedom stand-in that keeps the page's chunks in
memory. `check.py --publish` then published and withdrew an offer under
a throwaway key in both bridges with nothing uploaded, declined one feed
update halfway (the page held no offer of its own making, and published
on the second press), and showed the reused price's note. Nothing was
uploaded to Swarm and the page behind `loopmarket.gwei` was not moved.
Question 76 (where a feed update's signature is checked over HTTP) was
added.

Of the command line's low findings: no error of a kind a person can act
on is a traceback any more, `show` survives a stranger's far date and
lists only the maker's own options, `import` reads every line first,
and `-o FILE` is written on success. Reopening the book after a failed
command (R5b-20) was written and taken out again, since two tests of
`tests/test_hostile_records.py` hold the session's book across a
failing command; it is open in the table with that note.

The session ended on the weekly usage limit. Chain tests: 549 passed at
`5eb54e0`; the last commit (the dispatcher's errors) was pushed on the
suite without `evm` (490 passed) and is the nightly chain run's to
confirm.

## 2026-12-03: CI was red for a week, for the README's count

Every push of the night of 2026-11-26/27 failed `tests.yml`, and every
nightly `chain.yml` since: one guard, `tests/test_docs.py`, which
compares the README's test count with what CI collects and skips
everywhere else. The night added 67 tests and the README still said 493.
Nothing else failed: the nightly chain run of 2026-12-03 had 554 passed
at `f81e0f8`, which is also the first chain run of that commit (it was
pushed on the suite without `evm`). The count is 560 now, CLAUDE.md
carries the rule under "Running tests", and the lesson is to look at
`gh run list` after a push, which that night nobody did.

The laptop did shut down that night, 80 seconds after the last push
(the boot ends at 03:08 local time): GNOME's session manager answers its
`Shutdown` call only when the 60-second dialog is over, so the caller
sees a timeout and the machine powers off all the same.

R5b-20 is fixed the same day: after a command that did not succeed the
session reads its book again from the store, and the fixture of
`tests/test_hostile_records.py` hands out the session's book as it is
now instead of the object it had when the loop cleared.

## 2026-12-03 (later): the review's §4 is down to the questions

Peter: "Now we are below the usage limit, so continue." Every finding of
`REVIEW_2026-11.md` §4 that needed no decision is fixed now, each with a
test that failed before it; what is left waits on questions 58 to 85, or
on Peter's word (PKG-1: 0.18.1 was never tagged).

- **The command line** (R5b-20 to R5b-25, R5a F14 to F19): what a failed
  command staged is not published by the next one; `handoff ID TEXT` says
  when the handoff is already sealed; a setting is read by one rule,
  whoever set it; a book that is only read is never created; `install.sh`
  does nothing when its download is cut short; a guarantee that is set
  and not applied is a note; a line with two places that share nothing,
  and a spelling that made another offer, are refused; a draft is offered
  as its line would be.
- **The newcomer's findings** (D1 F01 to F19): the suite runs after
  `pip install -e ".[test]"` and is collected with no optional package
  (B1 says so now); `matches` asks the solver `loops` asks
  (`SolverAgent.matches`); a composed want has the same id on every run;
  `help` prints each setting under its name and flag; `set catalogue
  market.od` names one file from every directory; `status` says what the
  other commands say; an asset the catalogue lacks is said when it is
  set.
- **The documents** (§4.5): the guide's tutorial was run again under
  registry 6.0 and every id in §2 to §7 is that run's; the reference's
  signature headings are the code's; ROADMAP, ARCHITECTURE, CLAUDE.md's
  map and the plans' status lines say what stands.
- **Guards that came of it**: `tests/test_reference.py` (signature
  headings and §17 against the code), and in `tests/test_docs.py` the
  guide's first offer against what `loop` prints, README's index of plans
  against `docs/plans/`, CLAUDE.md's map against the modules. The
  triangle is typed once in the default catalogue's own words
  (`tests/test_setup.py`). 586 tests.
- **Questions 77 to 85** were written where a fix stopped at a decision
  (the review's §3b): replacing a place, what `setup --defaults` may
  send, withdrawing a held offer, the install script's pin, the case of
  a category, the word for the chain's coin, how option, item and
  operator heads reach the shared catalogue, whether the setup asks
  where you are.

Two things about the work itself. CI was red on two pushes of the
morning for a reason the laptop could not show: GitHub's runner has an
`odag` on its PATH (pip installs ontodag's), and the install tests'
stand-in machine inherited it; the fixture now builds its PATH without
any directory that holds one. And a pipe into `tail` hid pytest's exit
code once, so a commit went through behind a line that said "1 failed":
the failure was the README-count guard run on a subset of the files
under `CI=1`, not a defect, but the gate is now pytest's own exit code
(`set -o pipefail`) on the whole suite.

The contracts' findings (R4) were then run on eth-tester, which the
review had put first among the next steps. The reviewer's scripts took
their EVM from one module, an interpreter written that night with no gas
in it; a module of the same names over py-evm let them run unchanged
(one needed a compiled token where it had a Python callable), and what
had only been read was run with `EscrowClient` and `BeatClient` on web3.
The result is on the laptop beside the review's report
(`R4-confirmed-on-eth-tester.md`), not here.
What came of it for the repository: `tests/test_artifacts.py`, five
tests that each shipped artifact is its source compiled (they are; only
the 32-byte metadata digest differs, which follows the build's
directory), and one measured number, `LegVerifier`'s 89 bytes under the
size limit. 591 tests. Nothing was deployed and no chain was written to;
one block's gas limit was read from Gnosis's public RPC.

One more refusal, seen while writing the triangle in the default
catalogue's words and no finding of the review: `from(41.3..41.5,2.0..2.3)`
under a catalogue with no `from` was read as a bare time, for the `..` in
it, and refused as `time(from(...))`. A token with a head is now never a
bare literal, the hint for an undeclared head is about the head, and the
advice for a catalogue with no handover head was tried: `odag put geo
rectangle-dimension handover` named `geo` for a time, wrote to odag's
store and not loop's, and odag refused it where `handover` was no word
yet. The test runs the printed lines through odag's own command line.
593 tests.

Not done: PyPI's 0.18.0 installs with ontodag 0.35.1, which its
`ontodag>=0.34.0` allows, so a fresh installation builds the default
catalogue of ontodag 0.35 and not that of the 0.34 it was released with
(the bound `<0.36.0` is in the repository, unreleased; a release is
Peter's word).

## 2026-12-03 (evening): questions 58 onward, with Peter

Peter asked why Ljubljana kept appearing in the examples and to remove
it. It came with the first prototype (2026-07-29), whose example point
was `46.05,14.50`; the commit of 2026-10-12 ("Rome, not Ljubljana")
changed the names and the README's point and left the point itself and
the street in the guide, the reference, the docstrings and the tests,
so the review of 2026-11 named the city again. Now moved everywhere by
one mapping (latitude less 4.15, longitude less 2.00, the wide region
`45.5..46.5,14..15` to `41.4..42.4,12..13`), every printed rectangle
computed again by ontodag, and the guide's tutorial replayed for the ids
it prints (the rows of `mine` and the legs of a loop are in the order of
the new ids). Kept: the golden corpus and its generator, and the
journal's two lines of 2026-10-11 on the offer that was published.
CLAUDE.md's conventions say so.

Question 58, decided: option 1 with the note. Before it was put, the
example was run again under the default catalogue, and twenty everyday
names for a place were looked up in it: seventeen are categories. Built
as REVIEW_2026-11 §3 records; `test_place_says_once_that_it_adopted_the_prelude`
now runs under a catalogue without the prelude, because `dimension`,
the name it files to fail, is a word of any catalogue that has it. The
page's `MakerBook` stands in for a session and keeps no personal layer,
so the note asks for one and finds none there. 597 tests.

Question 59, decided: gives only. Run before it was put: a give with
`require_point 5` matched a want whose maker had `bond 5` set and not a
want without, and `reservations_for` makes its reservations per give.
Peter asked what a want's deposit would mean; the answer is recorded
with the question (the taker's duties at the handover, not payment).
Built on both levels, the settings and `meets`; the contracts read a
requirement both ways and were not touched. 599 tests.

Question 60, decided: the first option now. `export` is my offers that
are neither withdrawn nor filled; validity is not asked, because an
offer whose window has not opened yet is listed as expired and is one
to keep. The test's first two-maker loop did not clear: bruno asked 10
for what he gave and would pay 8 for what he wanted, and the per-node
check refuses a maker who loses on his own scale. 600 tests.

The chain run on question 60's commit had one failure, in a test the
commit does not touch: `test_seal_and_open_round_trip` tampered with a
sealed record by writing `00` over the last byte of its ciphertext, and
one ciphertext in 256 ends in `00` already (15 of 3000 seals when
counted). It flips a bit of that byte now.

Question 61, decided: stop at the first failure (the third option; the
review had recommended running every line). Run before it was put: a
refused `place home` followed by `give apple home 5` published the
category `home` and exited 0. What counts as a failure had to be said,
since an error and a predicate's "none" are both code 1: a line that
does not parse, a line `loop` refuses, and a command that ends with 2
(five places, all in `finalize`, `challenge` and the sealed beat's
clearing) fail; a command's own 1 is its answer. Two older tests had
relied on the line after a failed one being run
(`test_batch_skips_comments_and_reports_shell_errors` and the `import`
without FILE in a batch). 601 tests.

Question 62, decided: drop `?pyodide=`, in ontodag's page too. Run
before it was put (two local servers, Chromium, nothing left the
machine): the link's site was asked for `pyodide.js` and its script ran
in the page, by `?pyodide=` anywhere and by `?gateway=` on a page served
from a web address. The second was not in the review, and dropping
`?pyodide=` alone would have left it. Built as one file in ontodag
(`demo/freedom/runtime.js`, its commit there), copied into this page by
the build, so both pages have one pinned address. `browser/build.py`
got `copy_page`, the page without its wheels, which the Chromium test
serves. The checks had used `?pyodide=/pyodide/` themselves; they answer
the pinned address at the network instead. 603 tests.

After the change `browser/check.py` was run on a fresh `dist/` (read
only, through this laptop's node): the page was ready with Pyodide
answered at the pinned address, and its offers matched the native fold
(two standing announcements, no open offer). ontodag's check stopped at
a later step, a race in its page that the runtime's address only
uncovered (a suggestion box hidden by a blur the field had come back
from); fixed there as its own commit, and its check passes.

From question 63 on Peter decides the questions in one round and the
building comes after it ("record it but don't start implementing now").
Each decision is recorded under its question in REVIEW_2026-11 with what
is to be built, and listed in CLAUDE.md as decided and not built.

Question 63, decided: both, with a bound of 512 characters on a thing's
concepts in total. Run before it was put: the finding's example costs
15 s a pass under the default catalogue (the review had 7 s under a
small one); a thing of 1600 catalogue words costs 14 s by another path,
ontodag's edge pruning; and the bound the review suggested, 512
characters a concept and 32 concepts, lets through a record that costs
103 s. The numbers are in the review.

Question 64, decided: the fold is left as it is, with two additions to
build. Run before it was put, the example held, and the review's own
sentence on the chain did not: the contract compares declarations, so a
leg whose deposit was never paid in is nobody's to convict, and
`finalize` reserves nothing behind it.

Found while question 65's example was being run: six example offers
went to Swarm today without Peter's word. The examples for questions 58
and 61 were run in scratch homes made with `loop setup --defaults`, and
on this laptop a Bee node runs, so setup went live in each: a key of
loop's own, `book = swarm:loop-<address>`, the node's existing postage.
The offer lines typed there afterwards (2, 3 and 1 offers, in
`swarm:loop-977b3c97`, `swarm:loop-5f4caf3e` and `swarm:loop-a46eb6c9`)
were uploaded through the node and stamped from its batch. The keys
hold no xDAI, so nothing was announced and no reader's fold has them;
they stay on Swarm until the batch runs out. The three homes now point
at local books, and a scratch home for an example gets `LOOP_BOOK=rs:…`
before any offer line. It bears on question 78: `--defaults` "spends
nothing" and leaves a book whose next offer spends postage.

## 2026-12-04: the questions, continued

Question 65, decided: `beat` gets a default, after the contracts'
decisions. Run before it was put: the review's third option, a default
only under the default registry, is its first for every newcomer, and
the tutorial's `clearing` then says "cleared" and fills nothing.

Question 66, decided: the refusal of two options on one underlying in
one loop stands. Nothing to build.

Question 67, decided: the pinned root on the register's chain now, the
signed feed update with the next contract change. The reviewer's script
gave the same answers on today's code. The review's bound on the walk
back holds at clearing time only, which the record of the decision
says.

Question 68, decided: `requires.escrows` becomes the escrow addresses a
maker accepts, the contract's comparison with its next change. Run
before it was put, twelve cases of want and bond: the want's word made
no difference in any. The run found a second thing, decided with it: a
reader counts its own escrow's holding for a bond that names another
address, and the clearing reserves nothing for such a bond.

Question 69, decided: under a chain a loop's solver and date are the
beat's, without one the clearing book's word. Run before it was put: a
copy of a cleared loop under a name that sorts first displaces both
fields in every fold, and its date can be anywhere inside the offers'
windows. The date is the one that does harm today: it is "since the loop
cleared" for a register transfer in `watch` and `countersign`.

Question 70, decided: exact potentials under a new loop record version,
built with the other decided questions. The run before it was put found
what made it urgent: `examples/delivery.loop` states 104.08%, 77.78% or
10.80%, or is refused, by the unit one maker counts in, and can bear
104.94% in each. Peter asked whether that is a bug. It is: the rounds
start every potential at 1 and stop at n + 1, which is enough only where
no leg sums its gives.

Question 71, left open: Peter liked none of its options and asked why
ontodag does not do all the matching. The answer as it stands today is
under the question in the review, with what a single engine for the
exact check would take. Questions 72 to 85 were not put. Peter then
asked for everything decided to be built.

Question 70, built. `Circulation.potentials` is exact: two rounds, then
the limit of the legs that raised each maker last, by elimination over
whole numbers, and a round to see whether anybody is still short. The
least potentials are the same whenever the limit is taken, so the
schedule was chosen by cost: with a round per maker first a set of 48
makers took 11 s, with two rounds 3.7 s (1.5 s by the old rounds), and
6 makers 0.03 s. An independent check, the plain iteration run long, on
3000 random sets agreed everywhere. Loop record v3; versions 1 and 2
re-derived by the rounds. `tests/fixtures/make_golden.py` had not run
since ontodag made places rectangles (one scenario's catalogue was of
geohash cells); with that catalogue as rectangles it writes the 249
lines of before byte for byte and 65 new ones. `examples/delivery.loop`
now clears at 104.94%.

Question 68, its first piece built. `meets` compares a deposit's escrow
with the addresses in the want's list; the first version compared the
words, and a bond whose escrow was the word `contract` then met a list
saying `contract`, so only entries that are addresses count. At the
prompt `require_escrows` takes addresses and `mine`. The `escrow`
setting still takes a short `0x…` as a declaration nothing reads (a
test sets `0xE`), and `mine` refuses such a one, since no deposit could
be compared with it. The chain test's v5 book names a full address on
both sides now; the contract reads only that an escrow is named.

Question 68, its second piece built. Two places weigh a holding, `meets`
and step 6 of the gate, and both have the bond at hand, so the rule is
there and the address comes to them in `Reads.escrow` and the gate's
`escrow`. `held_units` and `free_units` carry the client's address, so
the command line and anyone using them need say nothing more. Tests
that pass a plain mapping or lambda as the holdings still pass: with no
address known the old reading stands.

Question 63, built: `schema.MAX_DESCRIPTION`, 512 characters for the
concepts of one thing. Measured before writing it whether the thing is
the only door: an acceptance's categories are compared by the same
`satisfies`, and a want with one acceptance of 4.3 kB cost a pass 12.9 s
(0.21 s at 1 kB). So the same number is on an acceptance's categories
and on the single categories of a credential, a required leg and a
statement. The first tests failed on the old code only because the
constant was missing; they were reordered so that the old code fails on
the behaviour (a long record that folds, a line that publishes).

Question 69, built. Two commands read the two fields: `challenge`
printed the record's `solver`, and `_transfer_faults` (for `watch` and
`countersign`) read `found_at` as the day the loop cleared. Both now ask
the beat where a clearing contract is set. The rule for "this beat
recorded this loop" was already in `watch` (question 25) and moved to
`cli.clients` so that both use one. `challenge` printed the surplus
through a float; it uses `schema.fixed` now.

Question 64, built: the documents (guide §7.2, the reference's `meets`
and `finalize`, a new threat entry T22) and the wanter's two lines. One
function, `cli.deposits._unreserved`, answers for `watch` and for
`show`, with the chain's rule for which loop is a fill. What it cannot
know is said in the line: a reservation made a moment after the beat's
finalization reads as missing until then.

Question 67, built (its first part). The register keeps an index of the
roots it superseded, `past/<root>`, written at each commit, and
`holds_root` is one read of it at the newest root. A register committed
before the index has only its `prev` links: its first commit by this
software names in `chain.walk` the root where those begin, and every
later commit carries that on, so the walk is of the old roots alone and
never grows. The gate asks the newest root in step 4. What it changed
beside the finding: sixteen tests built a gate, a clearing or a solver
with no reader of the newest roots and passed credentialed legs on the
age bound; each is given one now, since a pin that cannot be shown to be
the register's own is refused (the decision's "a register nobody here
follows"). `find_evidence` rebuilds a submitter's choice of statements
and must not judge it, or a forged pin would hide its own evidence from
the challenger; its gate is `tied=False` and `challenge_beat` judges
with the reader `loop challenge` passes. The chain tests that use
registers ran in the evm venv: 66 passed.

Question 65, the two pieces that wait on no contract. The decision puts
the default for `beat` after the contracts' decisions, and gives the
reason: it makes the contract the authority for every installation. The
note in `clearing` and the tutorial's `set registry none` are in the
same list and that reason does not reach them, so they are built and
the default is not. The test is the run the question was put with: the
triangle, a contract that has recorded none of its offers, `cleared …`
and six offers still open; it failed on the missing note.

Where the session ends. Built on 2026-12-04, a commit each and CI green
on each: question 68 (two commits), 63, 69, 64, the first part of 67,
and the two pieces of 65 that wait on no contract. The whole suite with
the chain tests ran on the last tree (`6029973` and these closing
lines): 615 passed, 7 skipped, in seven and a half minutes; without the
`evm` extra 547 pass and 75 skip. The guide's tutorial was typed once
more in a scratch home with its new `set registry none`: the ids are
the guide's. Left, each on Peter's word: the default for `beat` (65),
the pin carrying the register key's signed feed update (67) and the
verifier's comparison of the escrow address (68), all with the next
contract change; question 71, open; questions 72 to 85, not put.
Nothing was released, deployed, spent or uploaded.
