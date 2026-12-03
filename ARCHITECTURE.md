# loopmarket — architecture

> **Vocabulary note (2026-09-07).** The code now says **clearing** for the step this document calls "settlement": the atomic commit that turns a proposal into fixed obligations (`clearing.py`, `BookClearing`, invariant U3). **Settlement** is reserved for the makers delivering, which is P3's guarantee fabric. This document and `docs/plans/` were written before the rename and are left as they are; read "settlement" here as "clearing" unless the context is delivery, bonds or oracles.


A distributed offer registry and loop-finding system over the
OntoDAG / recordstore / Swarm stack. This document records the design and its
rationale; `CLAUDE.md` records the working rules derived from it.

> **State at 0.13.0 (2026-10-01).** The sections below were written as the
> design and kept as its record; dated update notes say what changed. What
> stands built today: the offer record through v7 (where and when are
> terms since v3, exact rationals and parts since v4, requirements and a
> deposit since v5, credentials, required legs, resolvers, claim periods
> and options since v6, a deposit's deductible in v7); per-maker books
> folded under the admission rules, discovered through one registry event
> on Gnosis; the baseline solver enumerating cycles and composed legs and
> selecting with one packer; clearing re-verifying everything locally and
> posting beats to `BeatClearing` on Gnosis, with the sealed-proposal beat
> in front; the escrow holding deposits, reserving per fill and settling
> by timeout, by the parties' acts, or by a resolver's ruling — by default
> one arbitrator both sides accept, whose ruling is final. `CLAUDE.md`'s
> architecture map is the current inventory and `ROADMAP.md` the status
> by phase.

## 1. The shape of the system

```
                       ┌───────────────────────────────┐
                       │   shared catalogue (OntoDAG)   │
                       │  categories ⊑ categories;      │
                       │  pinned roots via EagerOntoDAG │
                       └──────────────┬────────────────┘
                                      │ satisfies(offered, wanted)
   makers                             ▼
  ┌───────┐  publish   ┌───────────────────────────────┐   snapshot(root)
  │ offer │──────────▶ │   offer book (recordstore)     │◀───────────────┐
  └───────┘            │  offer/ sig/ withdraw/ fill/   │                │
                       │  loop/ handoff/ … (§5)         │                │
       ▲               │  canonical roots, snapshots,   │        ┌──────┴──────┐
       │ fills land    │  reconcile-merge, Swarm blobs  │        │ solver agent │
       │ atomically    └──────────────┬────────────────┘        │ (any number, │
       │                              │                          │  competing)  │
  ┌────┴─────────┐   verified loop    │                          └──────┬──────┘
  │  settlement  │◀───────────────────┼──────────── LoopProposal ───────┘
  │ (re-verifies │                    │              (pinned book_root,
  │  everything) │────────────────────┘               ontology_root)
  └──────────────┘
```

One catalogue, one book, many solvers, one verifier. Discovery is expensive,
competitive and untrusted; verification is cheap, neutral and mandatory.

**Update 2026-08-07 — the book federates.** The diagram above remains the
*logical* shape; the committed *deployment* shape (P1, decided 2026-08) is
one book per maker under the maker's own feed and signer, folded by
aggregators into a published snapshot — deployment shape 3 of §5, promoted
from roadmap item to primary target. What changes is who writes where;
nothing about the keyspace, the solver interface, or settlement's
trust-nothing stance moves. The full work package, including the
announcement channel and the aggregator's operational footprint, is
`docs/plans/P1-federated-book.md`; the design-plan corpus is indexed on
the repo front page (`README.md`).

## 2. The uniform offer (schema.py)

Every offer exchanges a **Thing** (a conjunction of catalogue categories —
since the v3 record, 2026-09-12, including the bare geo and time terms that
say where and when it changes hands, `geo(41.85..41.95,12.4..12.6)`, `shop`, `time(a..b)`, and a
route's `from`/`to` —
plus quantity) against **Tokens** of the maker's personal numéraire, while a
validity window stands (open-ended since v3: until withdrawn). The v1/v2
records carried a service `TimeWindow` and a service `GeoDisc` as fields;
`docs/plans/P1-spacetime-terms.md` is the package that moved them. Those
offers are retired (§3, update of 2026-10-10): their records are read
under their ids, and nothing makes or matches one. Exactly one side is the
maker's own token — enforced in the constructor, not documented as a
convention. This uniformity is what makes the entire marketplace one data
structure: transport, storage, aggregation, compute and cabbages differ only
in their category sets.

The **personal scale** is bookkeeping (a personal numeraire — "personal
token" is this concept's earlier name, kept by the record encoding's
`Tokens` side and older documents; vocabulary settled 2026-08-21): a maker
prices everything on one private scale, so k gives and m wants relate
through k+m numbers, not k×m pairwise rates — and the factoring makes a
maker's quotes transitive by construction, so nobody can arbitrage a maker
against their own rate matrix. Nothing is held or transferred: the scale's
numbers exist only long enough for a loop to pass through the maker
and cancel; liquidity is supplied by offers whose Thing is itself a currency
(bridge offers), never by personal scales.

Offers are immutable values with a canonical encoding (recordstore's
canonical JSON; concept tuples sorted) and a content address
(`offer_id = SHA-256(canonical_bytes)`). The Swarm reference a blob store
assigns is a storage detail; the logical id is the application-layer key.
`bond`, `oracle`, `arbitrator` ride in the encoding from day one (identity
stability for P3). A maker's requirement of them is enforced since
2026-09-18/19: `matching.meets` fails closed on each, the clearing refuses
a witness type it cannot verify, and the escrow holds the deposit (§10).

**Update 2026-08-07 — authenticity and the v2 record (decided 2026-08;
the record bump landed 2026-08-20).** The multi-writer book needs makers
to be unforgeable. The decided design (planned invariant U8) is two-layer:
in per-maker books, *feed ownership* is the primary authenticity — an
offer is the maker's because it arrived on the maker's signed feed — and a
*detached* signature over the offer's id (the hash of its canonical bytes)
covers offers circulating outside their home feed. The signature never
enters the canonical bytes (root purity and `offer_id` stability are the
treaty with ontodag; nothing that varies between honest replicas may enter
identity), and aggregators record `origin/<offer_id>` so provenance
survives the merge. Landed 2026-08-20: the sign/recover primitives
(`sigs.py`, the `sig` extra) and the registry's fail-closed `sig/`
sidecar; the fold rule that makes them an *invariant* lands with the P1
aggregator. The same v2 bump carries: pins widened to
{`book_root`, `ontology_root`, `REGISTRY_VERSION`, `CONTRACT_VERSION`}
(planned U10 — the dimension registry participates in canonical reduction,
so the ontology root alone under-specifies the pinned semantics; the
fail-open empty-pin gate in `check_match` closed 2026-08-20 — a pinned
catalogue refuses unpinned offers, mixed pinning always refuses, and
settlement demands pin equality), `from_record`
version dispatch that *raises* on unknown versions (U2 enforced rather
than assumed), and a decision on `loop_id` encoding leg pairing (decided
and landed 2026-08-20: the id hashes the leg cycle under its
lexicographically minimal rotation — rotation-invariant,
pairing-sensitive — so distinct pairings over the same offer set cannot
collide on one `loop/` key). One scope rule enters schema validation now: flat roles are sound
only for one filler per role per offer (ontodag `BINDING` §1) — composite
offers are separate legs joined by the solver, never bundles.

## 3. Time and place are catalogue dimensions

Interval containment, region containment and category subsumption are the
same partial order — *fits-within*. The prototype kept exact geometry in
`schema.py` (interval overlap/containment; disc containment/intersection via
haversine, gone with the v1/v2 offers on 2026-10-10) and derived
discretised **names** whose prefix structure mirrors containment:

- time: `2026` ⊐ `2026-08` ⊐ `2026-08-14` (day buckets + chains)
- space: geohash prefixes, where every longer cell fits within every shorter
  prefix of itself

These names served as recordstore index prefixes (`idx/t/`, `idx/g/`)
until 2026-09-12, when that index retired (see the 2026-09-12 update at
the end of this section); the plan below — candidate generation as one
native query with exact geometry as the refinement — is what landed, with
ontodag's parametric terms in place of generated bucket nodes.

The full catalogue contract — the completion of this migration, unit
families for quantities and personal tokens, the match-degree ladder, and
the upstream-vs-local tripwire table — is `docs/plans/ontodag-coupling.md`
(2026-08-07); the seeding and governance of the catalogue's *content* is
`docs/plans/catalogue-bootstrap.md`.

**Update 2026-07-30 — ontodag dimension lattices.** ontodag's
parametric-items design is agreed (`ontodag/docs/DIMENSIONS.md`) and
**shipped the same day as ontodag 0.4.0 on PyPI** — including
`get_overlapping`, the possibly-satisfies query op the time/geo gates
want, and `LazyOntoDAG` support. **Adopted here 2026-07-30 as
`dimensions.py`**: a `DimensionIndex` files gives under their exact service
window (one linear-interval value) and centre cell (one prefix value) in a
*derived deepcopy* of the catalogue — never the shared catalogue itself, so
offer-pinned roots stay stable — and `candidate_matches_indexed` generates a
want's candidates from `get(wanted)` ∩ `get_overlapping(window)`, recall-exact
against the baseline product (tests/test_dimensions.py proves equality over
randomized books). Geo deliberately stays with the exact check. The original
plan below is kept for context; the bucket/cell chains it describes are
superseded:
time windows become exact linear-interval terms (`time(a..b)`), queryable
as *virtual* terms — generated time-bucket nodes drop out entirely;
geohash cells become a `prefix-dimension` whose containment is computed
from the name, so only used cells materialize; named service regions
become ordinary nodes over their interior cells (any shape, holes,
disconnected), with coverage queries as ancestor walks; and a
`get_overlapping` query op (ontodag's first follow-up) eventually replaces
bucket fan-out for the overlap-shaped time/geo gates. Two rules to observe
on adoption: **never multi-parent an offer under several cells** — that
asserts the (near-empty) intersection, not the union; use a region node
(ontodag will reject provably-disjoint parametric parents) — and **pin
ontodag's dimension-registry version alongside the ontology root**, since
the computed order participates in canonical reduction. None of this
moves the truth: `check_match` stays exact and self-contained; cells and
cones remain recall-safe hints.

**Update 2026-09-07 — one query, not three.** Keeping description, time
and place as separate *dimensions* is right (each has its own kind, its
own arithmetic and its own match relation: containment for meaning,
overlap for spacetime). Keeping them as separate *searches* is not:
`DimensionIndex.candidates` runs `get(concepts)` and
`get_overlapping(window)` to completion and intersects in Python, and
ontodag's planner — smallest cone first, walk-vs-probe from the exact
running result, stop on empty — only ever sees one call at a time. So a
category offered in few windows or regions cannot cut the search short,
and place, decided by the disc after the fact, cannot prune at all. The
fix is upstream and query-side only: overlap-mode terms inside `get`
(ontodag #14; the overlap result is already a computed cone, the planner
just never received it). Then `candidates` is one call, and the cell or
region term joins it when spacetime terms enter the shared catalogue. A
cost change, never a truth change: recall-exactness against the baseline
and `check_match` stay the guards. Plan home: `docs/plans/ontodag-coupling.md`
§5 and the §7 tripwire row.

**Update 2026-09-12 — the fields go; the head decides the relation.**
The separation this section describes is historic: `service` and `where`
are what the P0 catalogue could not yet hold, not concepts of the model
("ancient Greek amphora" is one concept combining place, time and
description — Peter). Work package `docs/plans/P1-spacetime-terms.md`.
Two rulings: the exact geo truth becomes cell/region containment and the
disc leaves the record at v3 (a disc was never anyone's real service
area; floats leave identity; the check becomes a function of stored
names); and a term's match relation is declared in the catalogue —
heads under the marker node `service-role` (`when`, `where`, `from`,
`to`) match by overlap, all other terms by containment, so `made_in(...)`
under `geo` is descriptive and `from(...)` under `geo` is a handover
place. `Ontology.satisfies` implements the rule since the same day, with
Step 5 landed the same night: the v3 record — `service`/`where` gone,
spacetime as role terms, `valid` may be open-ended, `check_match` refuses
v2×v3 pairs and gates fields only for v1/v2, the CLI interprets only
`valid`; a place typed as `LAT,LON,R` becomes the finest cell containing
that radius, so places near a cell edge honestly name the coarser cell
(the exact covering is a region node, ontodag #15). Step 4 landed the
same evening: the example seeds declare the roles
(`from`/`to` over `geo`, `depart`/`arrive` over `time`; `triangle.od`
carries ontodag's prelude for the purpose), and `DimensionIndex` files a
give under whatever role terms it carries and asks overlap per role head
the want names, plus the gives silent on that head — so place prunes at
last, through cells, the truth for role terms; the v2 disc keeps its exact
check until v3.

**Update 2026-09-12 (night) — one relation.** ontodag closed #15, #16 and
#14 on its main branch the same day, and consuming them exposed the error
in this section's premise. (i) *Role heads take nodes* (#15) stands: a
head declared under a head (`from` under `geo`) reads a parameter that
names a node of the base dimension — a place under a cell, a region above
cells, a floor under a building — stored as spelled and ordered by the
graph; a name outside the dimension is refused. So a catalogue name in a
term stands in the offer (`rome`, `my_home_4th`, bare since the 13th),
and the CLI's value substitution survives only for *private* places
(`cli.md` §12). (ii) *Overlap was a modelling error, not a missing
operator.* Peter, after three revisions of an overlap query mode in one
day: *why is overlap relevant at all? Ontodag is based on intersection.*
And the correction: *a want is a wider cone and a give is a narrower cone*
— the toothbrush wanted within five metres of the reception desk within
thirty minutes is a narrow want, and the give that fits within it is the
match; no home has a five-kilometre radius. This section's "a handover
point exists" read both sides as flexible ranges. It is withdrawn: every
term of an offer, place and time included, matches by containment — the
give fits within the want — so `Ontology.satisfies` is `is_below` term by
term, the `service-role` marker is gone (`declare_roles` puts a role under
its base head, one edge), ontodag's `get(overlapping=...)`, built that
afternoon, is removed, and `DimensionIndex.candidates` is one
`get([line marker, *want.concepts], items_only=True)`: the want's
conjunction is the query, and place and time prune like categories. (iii)
With the one-query generator in place the redundant `idx/{c,t,g}`
recordstore index **retired** as committed 2026-09-07 and the manifest
lost its `index_root`. ontodag #18 (a cache on the dimension walk) stays.
Truth untouched throughout: `check_match` and the recall-exactness guard
are what changed hands, not what they decide — except that a give which
says nothing about where it hands over no longer satisfies a want that
says where, which is the containment reading and the right one.

**Update 2026-09-13 — no `where`, and either side may be the wider one.**
Two corrections from the vegetable-box example. First, the `where`/`when`
heads were unnecessary and are gone: where an offer holds is a bare geo
term in its conjunction — `give vegetable-box shop`, `want vegetable-box
door` — and when it holds a bare time term; a head stays only where
something has two coordinates of one kind (a route's `from`/`to`, a
transport's `depart`/`arrive`) or where a geo/time term describes the
thing (`made_in`, `made`). Second, for handover coordinates the flexible
side may be either party: the seller who delivers anywhere in the city
(`barcelona`, a region) serves the want at the door inside it, and the
seller at a fixed shop serves the buyer who collects anywhere. So
`Ontology.satisfies` answers a handover coordinate when the offered one
of the same head fits within the wanted one *or contains it* — both
directions of `is_below`, never partial overlap — while categories and
descriptive terms stay one-way. Which dimensions are handover coordinates
is seed vocabulary: `geo` and `time` hang under the marker `handover`
(`declare_handover`), every role under them inherits it, and a
descriptive head opts out under `descriptive`. The index queries only the
one-way terms, since a give that contains the want's place sits above it
and no downward walk reaches it; place and time are the exact check's,
and the ask upstream, if book sizes ever need it, is a query term meaning
"comparable to X". The case the example also exposes: the shop's box plus
the courier's `from(barcelona) to(barcelona)` satisfy the want at the door
together — and the same day the baseline solver learned to compose them
(§6 below and `docs/plans/P2-loop-selection.md` §10/§11): `Leg`,
`check_composition`, `Circulation` with node potentials, and a
deterministic circulation hunt after Bellman–Ford's simple cycles;
`examples/delivery.loop` clears it (`tests/test_handover.py`,
`tests/test_circulation.py`).

**Update 2026-10-10 — the v1/v2 forms retire.** The 2026-10 review's item
12, decided by Peter: loopmarket stops making and matching v1/v2 offers,
once circulator's benchmark and these tests write v4 offers, and old
records stay readable, their ids and history standing (U2; the golden
corpus, `tests/fixtures/golden_records.txt`, pins their bytes). The
constructors refuse the field form and name the terms that say the same
thing: the finest cell containing the disc and the window's seconds as a
`time` term. `GeoDisc` stays as the type of an old record's `where`; its
matching, the haversine and the float tolerance in the disc gates go.
Measured before deciding: about 65 lines across the package served the
v1/v2 forms, which matched nothing current (a v1/v2 offer never matched a
v3+ one, and the chain's verifier takes only v4–v7).

**Update 2026-10-11 — places are ontodag's rectangles.** ontodag's
questions 29, 30 and 33, decided by Peter: a `geo` value is a rectangle in
degrees with exact bounds, typed as bounds, as a position (the rectangle
its written precision covers) or as a square around one,
`geo(41.90,12.50±5km)`, turned into bounds when it is read; geohash names
are gone (ontodag's registry 5.0). So loopmarket's own geometry goes:
`spacetime.py` (the geohash encoder and the finest cell holding a radius)
is deleted, a coordinate literal at the prompt is ontodag's parameter
typed bare (`41.90,12.50±5km`; the old `LAT,LON,RADIUS` is refused with
the fix named), a private place hangs under a rectangle, and a role takes
a rectangle bare, `from(…)` (ontodag's registry 6.0; by geo's name,
`from(geo(…))`, before it). `loop place` stays, as the way to
name a private place and give it the address a handoff seals; it no longer
computes anything. One effect to know: a cell rounded a place outwards to
a coarse grid, so places near each other often shared a cell and matched;
exact squares match only when one holds the other, and the triangle
example's shop moved from 4 km to 3 km around its point to lie inside the
flat's square. Offers written under registry 4 keep their records and
ids and are refused for their major (review item 4) until re-posted.

## 4. The catalogue (ontology.py)

`Ontology` wraps an `OntoDAG` with the one primitive matching needs:
`satisfies(offered_concepts, wanted_concepts)` — every wanted category is
covered by some offered concept (equal or an ancestor of it). Unknown
vocabulary fails closed. Since 2026-07-31 the per-pair coverage test runs on
ontodag's Boolean `is_below` (>= 0.7.0): an upward walk from the offered
concept with early exit, bounded by its shallow ancestor cone — never by
enumerating the wanted category's descendants. Division of labor with §6:
*queries* (`get`, the DimensionIndex) generate candidates one-to-many; the
*Boolean* answers the pairwise truth that clearing re-verifies — same
fits-within relation, set-valued for discovery, point-valued for proof.
Since 2026-09-12 night this is the whole story: where and when a thing
changes hands are terms, and they match by the same relation.

Persistence goes through `EagerOntoDAG` over a duck-typed RecordStore;
`commit()` yields a canonical root. Offers pin the root they were written
against, matching and clearing refuse an offer whose pin is not the root of
the catalogue judging it (since 2026-11-27; until then two offers that
agreed with each other were judged under whatever catalogue the node had),
and proposals carry the root they were checked under: the semantic ground
cannot move beneath an offer or a committed loop, and "which catalogue said
the cello fits the crate" is answerable forever. The price is that a
catalogue move strands open offers until their makers re-post them. Bonded assertions (stakes on ⊑ edges, scaled to
centrality) are P3; since 2026-09-25 they take the form of coverage gives
(`docs/plans/counterparty-gate.md` §1).

**Update 2026-08-01 — the P3 mechanism design has a home: factbond**
(github.com/petfold/factbond, design stage; grew out of the
prediction-markets-for-facts discussion). Its bonded-assertion /
optimistic-oracle design — bonds sized to adjudication cost not notional,
odds-weighted disputes set by the asserter's stated confidence, a shared
yield-bearing bond pool, an escalating adjudication ladder — is exactly the
machinery "stakes on ⊑ edges" needs, so P3 should adopt it rather than
redesign it. Two loopmarket-specific consequences worked out in factbond's
`docs/INTEGRATION.md` §8:

- **Settlement-attached information insurance.** A settling loop *relied
  on* specific catalogue edges (`satisfies` walked them; settlement
  re-verified them) — exactly the facts whose falsity costs the
  participants money, i.e. insurable facts with natural consumers.
  Settlement can auto-attach a hedge on those edges; a payout auto-funds a
  dispute on the edge that lied. Loop participants become the shared
  catalogue's verification workforce, and the pool's loss experience
  becomes a per-edge reliability audit of the catalogue — the data P3's
  "aggregated risk markets feeding rate premia" needs.
- **Claims about the pinned catalogue adjudicate mechanically.** "The
  catalogue at root R says the cello fits the crate" settles by certificate
  (ontodag `CONTRACT.md` §7 — `is_below` witness paths, trie
  inclusion/absence proofs), the same proof family as the §8 settlement
  path below; only "and the crate really held it" needs oracles,
  countersigning, or arbitrators. The split keeps the expensive machinery
  off the structural half of every dispute.

**Update 2026-08-07 — the coupling is now committed mechanism, not
analysis.** The two consequences above graduated from "worked out in
factbond's INTEGRATION.md" to a specified work package on both sides:
`docs/plans/P3-guarantee-coupling.md` here (witness-edge instrumentation —
settlement emits the exact ⊑ edges `satisfies` walked per settled loop;
insurance payouts capped by *provable reliance* on those edges, which
settlement roots supply for free; per-edge loss experience feeding solver
rate premia; the oracle roster; solver bonds routed through the shared
pool) and `docs/plans/loopmarket-coupling.md` in factbond (sequencing: the
coupling ships only after factbond's Phase-0 simulation is green *and*
P2's record formats freeze — witness telemetry alone lands earlier, since
it depends on nothing). The boundary discipline is unchanged: the core
model keeps running with no guarantee fabric present.

**Update 2026-10-10 — the gates restated (the 2026-10 review's item 17,
Peter).** P3's mechanics went ahead of both gates on Peter's decisions
from 2026-09-19: the escrow with factbond's contract as a resolver, cover
and the deductible, the counterparty gate and its registers, arbitrators,
notices and cases, reputation, door witness types and items, live on
Gnosis at test amounts, while neither gate had passed (Phase 0 has no
scored run; no freeze was declared, the offer record going from v4 to v7
in September). The gates keep their owners and now guard what they still
protect. The P2 record-format freeze gates a public launch, where other
people's offers and real money enter the books: no new record version
after it, with `docs/plans/P4-privacy.md` §5 as the checklist. factbond's
scored Phase-0 run gates selling insurance from a pool, the
clearing-attached product of the 2026-08-01 update; single-insurer cover
between named parties on the escrow is not gated by it. factbond's
`loopmarket-coupling.md` §5 carries the same update.

## 5. The book (registry.py)

One book = one recordstore keyspace = one root reference per version:

```
offer/<offer_id>                the immutable offer record
sig/<offer_id>                  detached maker signature (U8)
withdraw/<offer_id>             1 — monotone tombstone
key/<address>                   a contact card, so anyone may seal to the key
cred/<subject>/<statement_id>   a statement presented for the counterparty gate

fill/<offer_id>                 {"loop", "qty"} for a give taken whole,
                                {"loop", "gives": [{"offer", "qty"}]} for a want
fill/<offer_id>/<loop_id>       {"loop", "qty"}: a partial fill of a divisible give
loop/<loop_id>                  the cleared loop record
option/<offer_id>/<loop_id>     a hold, written with an option's fill
exercise/<offer_id>/<option loop>/<loop_id>     what an exercise took of it
item/<h>/<maker>/<loop_id>      a maker's claim on one unique item

handoff/<loop_id>/<offer_id>                    sealed settlement text (handoff.py)
notice/<loop_id>/<offer_id>/<writer>            a sealed notice (notice.py)
cure/<loop_id>/<offer_id>/<writer>              the answer to it
case/<loop_id>/<offer_id>/<kind>/<to>/<writer>  a claim, answer or ruling (case.py)
```

The first block is what a maker writes, the second what only a clearing
writes (the fold rejects it in a maker book), the third what the parties
of a cleared leg write into their own books: a handoff by the maker of
the offer it stands beside, a notice, cure or case record under its
writer's own key. `registry.py`'s docstring is the full layout.

(No index: the `idx/{c,t,g}` prefixes retired 2026-09-12 — ontodag is
the one intersection engine, §3.)

recordstore supplies exactly the properties the book needs:

- **Snapshot isolation for solving.** `snapshot()` = `(root,
  RecordStore.at(root, blobs))`; a solver works against a frozen,
  self-consistent book for as long as it likes, at zero cost.
- **Atomic settlement.** All fills of a loop plus the loop record land in one
  `commit()` — a reader sees the loop entirely settled or not at all.
- **Canonical roots.** Equal book content ⇒ equal root, independent of
  history: books are diffable, auditable, and byte-identically reproducible.
- **Multi-writer convergence.** Offers are add-only values of canonical
  content, so concurrent publication is naturally an OR-set;
  `commit(reconcile=True, resolver=or_set_resolver)` merges concurrent
  writers, with the one racy key class (`fill/` — settlement claims)
  resolved first-writer-wins by smallest loop id, deterministically and
  commutatively on every replica.

Deployment shapes, same key layout throughout:

1. **Local / tests:** `RecordStore(MemoryBytesStore()|DirBytesStore(...))`.
2. **Shared book on Swarm:** `swarm_offer_book(topic, signer=...)` —
   recordstore's `swarm_store`: blobs through `BeeBytesStore` (Bee `/bytes`),
   the mutable head an owner-signed `SwarmFeedPointer`, with best-effort
   `compare_and_set` for cross-process reconcile.
3. **Fully peer-to-peer (P1):** one book per maker, each under the maker's
   own feed and signer — no shared write authority at all. Aggregators
   (solvers, indexers) fold maker roots with `RecordStore.merge`, which the
   canonical trie makes O(divergence). Publication authenticity comes from
   feed ownership; nothing about the layout changes.

**Update 2026-08-07 — shape 3 is the production shape; shape 2 is demoted
to a development and demo tool (ratified by owner sign-off 2026-08-21).** The demotion is forced by an honest look
at the substrate, not a change of heart: `SwarmFeedPointer.compare_and_set`
is best-effort (Swarm has no feed index-claim primitive), so two writers on
one feed can race — the one-signer-per-feed rule of shape 3 *is* the safety
model, and settlement atomicity must never rest on the feed CAS. The
2026-08-01 live milestone stands as proof the stack works end-to-end on a
real network; it is the write-authority shape that does not survive
multi-writer production. With federation come the decided mechanics
(`docs/plans/P1-federated-book.md`): the maker's announcement as one
registry event on the EVM chain Swarm settles on — Gnosis today
(`announce.py`, since 2026-09-14 the only channel — GSOC dropped, §4
there; chain-independent by construction, several chains read as one
union); the aggregator (anyone who folds the
announced set) publishing a manifest tuple {book_root, provenance_root,
announcement_root} (the announcement element 2026-08-21: the folded
input-set commitment that makes aggregator completeness provable — T14;
the `index_root` element dropped 2026-09-12 with the `idx/` index)
as a solver-speed *cache* of the read path (feed lookups cost seconds —
polling per-maker feeds does not scale), while the read path itself is
the announced set folded by the reader under U8 (`Session.fold`, `loop
fold`) and any manifest is audited against the chain's set
(`audit_manifest(expected=)`), so trust rests on the audit and not on
the number of aggregators; withdrawal as signed tombstones under
grow-only merge; and two merge-discipline fixes found by code review
(planned invariant U11): fill records lose their wall-clock timestamp —
equal settlements must produce equal roots (landed 2026-08-20, with a
replica-determinism test) — and fill-conflict resolution moves from
per-key to loop granularity, checked by a post-merge invariant that every
`loop/` record has all its `fill/` keys (the loudly-failing checker
landed 2026-08-20; the deterministic loop-granularity *resolver* remains
the registered open problem). The ops posture is
equally explicit: the network is thin (~4,000 reachable full nodes,
provider-concentrated), so the book always keeps one self-hosted pinning
node; blobs get erasure coding, feed heads cannot (single-chunk — they rely
on neighbourhood replication); feed batches are mutable, and postage expiry
is silent data loss, so stamp TTL is treated as a *hard offer-lifetime
bound* with a TTL monitor. **In-memory landing, 2026-08-21:** withdrawal
tombstones, the aggregator fold with the U8 admission rules and a U11
check inside every fold, and the manifest (three roots since 2026-09-12) are code
(`federation.py`), with memory-backed convergence, follower and
withdrawal gate tests green; the feed, announcement and durability
halves remain the live-Bee work. **The fold re-checks loops (review item
9, decided by Peter 2026-10-10).** Anyone may announce a clearing book,
and its fills used to hide offers from every reader on its word alone:
one invented loop took the fixture's open offers from six to four at no
cost to the announcer. Every fold now re-derives each loop of a clearing
book against the maker books with the clearing checklist's own steps
(`BookClearing.recheck`), at the loop record's own time so every reader
reaches the same answer, and admits its fills only if they are exactly
the ones clearing it writes; a failure is an attributed rejection with
its reason. Where a chain is configured the chain decides what is filled
(`OfferRegistry(chain_fills=)`): a book fill hides nothing, and the
contract settles races by cancelling the beat that would overfill. Left
open, as decided: without a chain, two books each holding a valid loop
over one offer still make the fold fail (U11's open resolver).

Postage-stamp economics went from "deliberately not modelled" to a decided
frame (2026-08-07): the stamp is the offer's rent — validity windows must
fit inside batch TTL; anyone may top up a batch permissionlessly, which
makes "solvers subsidize the books that feed them loops" a concrete
solver-ecology mechanism; and the per-offer postage cost doubles as the
sybil floor (§11). Numbers, granularity and the open steady-state question
live in `docs/plans/P1-federated-book.md`.

## 6. Matching (matching.py)

`check_match(give, want, ontology, now)` is the exact, self-contained pairwise
truth: kinds and distinct makers; both offers v3 or later (a v1/v2 offer is
read, never matched); both validity windows open; quantity within capacity
(equality unless divisible); same unit; agreeing ontology pins, and registry
and contract majors that are the installed ontodag's (review item 4: offers
written under an old major agree with each other, and the beat pins their
own major, so only this node's check stops it matching and clearing them
under rules neither was written under; such an offer stays in its book
until re-posted); and `satisfies` under the catalogue. Its
self-containedness is a design requirement, not tidiness: settlement re-runs
it, so no index, cache or heuristic may be load-bearing for correctness.

Candidates come from one engine, ontodag's intersection: a derived index
of the gives (`dimensions.DimensionIndex`, a copy of the catalogue with
every give filed under the terms it carries) answers, per want, the gives
inside every wanted cone in one `get`, and each faces the exact check.
`candidate_matches`, the aggregation search and the parts and composed
searches all ask it, whatever the size of the book (the 2026-10 review's
item 2, decided by Peter 2026-10-10: one engine, no threshold). It is
recall-exact, since a give outside a wanted cone cannot satisfy the want,
and it is the benchmark smarter generators must not fall behind on
recall; the give×want product it replaced survives only as the oracle the
tests prove that against (`tests/oracle.py`). Clearing never asks the
index: it re-runs the exact checks on the legs it is given.

**Update 2026-09-13 — composed legs and circulations in the baseline.**
Peter, after the vegetable-box example: *the whole point of a solver is to
find circulations*. So the baseline now does. `matching.Leg` is one want
met by one or more gives; `check_composition(want, gives)` is the exact
check of a composed leg — the first give is the thing, each further give an
operator the catalogue declares (`Ontology.declare_operator`: `transport`
under the `operator` marker, moving along the dimension whose two ends its
give names, `from`/`to` over geo or `depart`/`arrive` over time), which
must accept the thing (its argument, see below) and whose input coordinate
must be comparable with the thing's as it stands and whose output replaces
it, the moved thing then satisfying the want like any give;
`composed_legs` is the polynomial baseline search, up to two hops, only
where the plain give does not reach. `graph.Circulation`
is a set of legs in which every maker both gives and receives, each offer
once; feasibility is the existence of node potentials — the least ones by
a Bellman–Ford-shaped fixpoint over the hypergraph, which for a simple cycle
is exactly "product of rates > 1" — and `surplus` compounds the largest
uniform per-leg gain, agreeing with `Loop.surplus` on cycles;
`find_circulations` is a deterministic depth-first hunt that extends at the
smallest unbalanced maker so the set stays connected. The agent runs
Bellman–Ford first and the circulation hunt over what it leaves; clearing
re-derives composed legs with `check_composition` and checks the potentials
(U3 unchanged in shape). The `loop/` record's legs carry `gives` and a
composed set its `potentials`, the clearing prices as the dual of §11 of
the loop-selection plan; a simple cycle's record is byte-identical to
before, and U11 reads composed legs. Not built: aggregation by quantity,
operators beyond two hops, declared parts on a v4 record, and the LP/ILP
selection over competing sets.

**Update 2026-09-13 evening — the operator's argument is its want.** Peter,
on why `want transport(bicycle)` should match `give transport(goods)` when
`want apples` does not match `give fruit`: *the parameter of the transport
is a want from the transporter's side*. So the third relation: the
argument of a category under `operator` is matched want-within-give (the
courier's `transport(small-item mass(..8kg))` must contain the wanter's
`transport(bicycle mass(5kg))`, constraint by constraint), the operator
category itself give-within-want, and a give constraint the want is silent
on refuses. The same argument is the payload check of a composed leg
(`Ontology.accepts`): the box goes with the small-item courier, the piano
does not — the gap the 0.5.0 composition had. One rule under all three
relations: whoever fixes a value states a fact, whoever leaves it open an
acceptance, and the fact lies within the acceptance — the giver fixes what
the thing is, the wanter fixes what the courier carries, either may fix
where and when it changes hands (hence the two-way rule for coordinates).
Simplifications this bought: `declare_operator` takes the category and its
two ends, `operators()` is gone (a give's moves are read off the ends it
names, `Ontology.ends`), the operator give is recognised by its term, not
by carrying two role terms, and a direct transport want matches the courier
in `check_match` without composition. The term itself is ontodag's: the
ask (#19) landed the same evening as the *graph kind* (ontodag 0.26.1,
registry 4.2) — a head under `graph-dimension` takes a conjunction of
constraints on the graph, canonicalised (sorted, deduplicated, a redundant
constraint refused, an unknown one failing closed) and ordered by the
graph; `declare_operator` declares the category under that kind, the
facade reads the head and the constraints off the term, and the CLI
stores every term in the catalogue's canonical spelling (`surface.elaborate`)
so the two orders are one offer id.

**Update 2026-09-14 — the v4 record.** Decided with Peter and built the
same day: exact rationals on the whole clearing path (U9 enters
CLAUDE.md: `schema.q`/`rat`, `Fraction` rates, potentials and surplus, no
epsilon in any gate, floats only in the `-log` search); `step` and `min`
on a thing in place of `divisible` — one granularity field says
continuous, indivisible, whole apples or 25 kg sacks, and the floor is the
chartered bus — with `Thing.takes` the one quantity rule; a want of
`Parts`, several things all or nothing under one price, `check_parts` its
exact check and `parts_legs` the baseline search, so the theatre ticket
and the transport to it clear as one leg; fills naming every give with
the quantity taken (`LoopProposal.fills`), a versioned loop record
carrying `taken` per give and exact numbers. The settled prices stay in
the public loop record for now: P4 §5 item 4 was ruled conditional the
same day — receipts arrive with sealed offers, since while offers are
plaintext the potentials are a function of public inputs — and four doors
stay open for them (no prices in fills, potentials outside every id, the
loop record's version field, a deterministic split rule).

## 7. The arithmetic of loops (graph.py)

Nodes are personal tokens; a `Match` is an edge giver→receiver with rate
`r = want.unit_price / give.unit_price`. Around a cycle the product telescopes
into Π(node's want price / node's give price): **product > 1** means positive
surplus. With divisible quantities that scale this is exact — each node's
token inflow and outflow can be made to cancel, and the slack is genuinely
distributable surplus. Quantities do not scale yet: a fill takes the
want's own quantity. At fixed quantities exact cancellation needs the
conservative **per-node condition** (the lot a node receives, at its want
price, covers what it hands over at its give price), which
`Loop.per_node_ok` reports and clearing enforces for every loop, divisible
legs or not (question 56, decided 2026-11-27): without it a maker hands
over what it priced at 100 for what it priced at 45 whenever the other
makers' prices make up the product. It refuses loops that scaling would
resize and clear, and goes when quantities scale. Real settlement pricing
— choosing actual prices inside each [give, want] interval, scaling
divisible quantities and distributing the surplus — is P2.

**No negative prices, ever (invariant U5).** −log of a rate requires the
rate positive; a minus sign anywhere breaks the cycle arithmetic. Disposal
is a positively-priced *service* ("removal of X"); emptiness is a
positively-priced *good*. The waste/recycling economy needs no signed
numbers, only the right category names.

Search: weights `w = −log r`, so profitable cycles are negative cycles;
Bellman–Ford with predecessor extraction finds one in O(V·E), deterministic
by sorted iteration (same book ⇒ same loop on every replica — reproducible
audits). `find_profitable_loops` greedily extracts disjoint loops. This is
the *baseline species*: exact, slow, honest. The solver ecology is expected
to beat it (motif libraries, planners over the index prefixes, learned
candidate generators); nothing they do is trusted, so nothing they do is
restricted.

**Update 2026-08-07 — the boundary has a name, and the baseline has a
recorded defect.** The divisibility caveat is exactly the complexity
boundary of the clearing literature: with divisible legs the clearing
problem is a min-cost-flow LP (polynomial — the Cycles protocol's
formulation, validated against Slovenia's compulsory set-off data); with
indivisible
legs and bounded cycle length it is maximum-weight vertex-disjoint cycle
packing, NP-hard (Abraham–Blum–Sandholm), solved exactly at realistic beat
sizes by ILP. Greedy negative-cycle extraction provably blocks better
packings, so at P2 it is demoted from settlement-facing selector to the
protocol's *reserve bid* (§8) — a promotion to normative status (ratified
by owner sign-off 2026-08-21, agenda item 3) that is
**preconditioned** on *fixing* a recorded defect — the document-only
fallback was withdrawn at ratification: the
best-rate-per-pair edge reduction can lose feasible loops (a lower-rate
parallel edge may satisfy the per-node condition where the best-rate edge
fails), and the post-hoc `min_surplus` check can mask qualifying cycles
behind a sub-threshold one. Two further commitments land with P2: *chains*
alongside cycles — receive-before-give ordering degrades gracefully
(renege = truncation, the kidney-chain result), while any give-before-
receive leg is a bridge donor and needs a bond, i.e. P3 machinery — and
*exact arithmetic* (planned invariant U9): every quantity, price and rate
settlement re-verifies becomes a reduced rational via ontodag unit
families; `−log` weights remain a search heuristic, never a truth an
on-chain verifier is asked to reproduce. Formulations, the failure-aware
objective and pre-commit netting: `docs/plans/P2-loop-selection.md`.

**Update 2026-09-07 — the primitive is a circulation, and the loop is its
smallest case.** Composed wants (a toothbrush delivered to a hotel needs a
shop *and* a courier; a heavy object needs six lifters; a shipped pallet
is paid for by four payment legs through two exchanges) are not cycles
and do not decompose into cycles. The cleared object is a **circulation**:
a flow on the maker graph conserved at every node, conservation measured
in value on that node's own scale, with *hyper-legs* where one want is
composed from several unconditional gives — a hyperedge with the givers
as tails and the wanter as head, one flow variable, so it fills every
tail or none (`P2-loop-selection.md` §10–11).
"The numbers cancel in-loop" is exactly "the numbers cancel at every
node". This is generalized network flow (flows with gains, Goldberg–
Plotkin–Tardos 1991): the rate is the edge gain, a profitable cycle is a
flow-generating cycle, `graph.py`'s Bellman–Ford is the classical
detector for the one-cycle case, and cycle cancelling (Klein 1967;
minimum-mean-cycle for U6 determinism, Goldberg–Tarjan 1989) is the
classical way to build the whole circulation from repeated Bellman–Ford.
The LP's dual variables are node potentials and they *are* the personal
scales: clearing prices are a potential assignment (Π ρ = 1 on every
cycle is Kirchhoff's voltage law in logs; `P2-clearing-pricing.md` §10),
so clearing can verify a proposal by checking potentials in O(legs)
rather than by searching. Algorithms this suggests, records it touches
(`loop_id` generalizes to the content address of a leg multiset) and
what stays fixed: `P2-loop-selection.md` §11.

## 8. Settlement — clearing (clearing.py)

`LoopProposal` = the loop + the pinned `book_root` and `ontology_root` (and,
since 2026-09-29, the pinned `register_roots`) + the solver's identity.
`BookClearing.submit` (the module was `settlement.py` and the class
`MockSettlement` until the 2026-09-07 rename):

0. the proposal's catalogue pin equals clearing's own, and every register
   a leg names as a trust root is pinned;
1. every offer exists in the *current* book, is unfilled (in the book and
   on chain), not withdrawn, used once, with a verifiable oracle;
2. every leg re-derived — `check_match`, or `check_composition`,
   `check_parts`, `check_aggregate` for a composed leg — against what fills
   have left of each give and clearing's own catalogue and counterparty
   gate; the solver's matches are never believed;
3. node potentials exist (a simple cycle: product > 1), surplus ≥ the
   minimum, the per-node condition for every loop;
4. one atomic commit: all `fill/` records, the `loop/` record and the
   holds, exercises and item claims its legs write, under a single new
   root.

The interface (`Clearing.submit(proposal) → Receipt`) is the stable
boundary. The P2 on-chain backend keeps its shape: a contract on the EVM chain Swarm settles on (Gnosis today)
receives the loop plus **inclusion proofs** that each offer is present under
the pinned book root.

**Update 2026-08-07 — the proof route is reversed (ratified by owner
sign-off 2026-08-21).**
An earlier revision of this section committed to the Proximity Order Trie
(`ForkPathProof` + `POTProofVerifier`). That commitment is withdrawn:
recordstore's canonical-trie **inclusion and absence proofs shipped**
(`RecordStore.prove` / `verify_proof`, recordstore ≥ 0.16.0) and prove
against the very root the book already pins — no mirroring step, and
absence proofs come free (a settlement dispute can prove "offer X is *not*
in book root R"). POT remains the conditional fallback if the on-chain
verifier demands BMT-native proofs, adopted only after a mirroring step
(recordstore roots are not POT roots), self-benchmarked gas (none
published), and pinning a vetted commit of a pre-1.0 repo whose proof
logic saw fixes as late as 2026. The decision rule, the certificate
envelope policy, the four-element pin table, and the role of `is_below`
certificates in settlement (double-check now; whether they may ever
*replace* re-derivation is a flagged doctrine fork on U3) are
`docs/plans/proof-fabric.md`.

The vague "rank by participant surplus, rebate it" is replaced by a
committed beat design (2026-08-07): sealed per-beat proposals (a loop
proposal is trivially copyable), numeraire-free scoring, a per-offer
fairness floor generalized from CoW's CIP-67 (subsuming `per_node_ok` as
policy), marginal-contribution solver rewards capped by the fees the
solver's own loops generated (struck 2026-08-21 with every protocol fee,
§11's update), and the deterministic baseline as permanent reserve bid —
`docs/plans/P2-batch-auction.md`; §2–§6 of it built 2026-09-18
(`SealedBeat.sol`, `auction.py`), the optimistic beat behind it
(`BeatClearing.sol`, `ChainClearing`) since 2026-09-15. The pricing rule that
turns a winning loop's surplus into per-leg prices — equal log-surplus
split under uniform directional clearing — is
`docs/plans/P2-clearing-pricing.md`.

**Update 2026-09-29 — who you deal with, what is held, which thing.** The
credentials track (`docs/plans/credentials-cover-and-options.md`, decided
2026-09-25) was built as the v6 record and four pieces around clearing,
each keeping the checklist's shape rather than adding a second one:

- **Statements and registers.** A want's `requires.counterparty` names
  categories; the other side answers with one statement shape, presented
  as a sidecar in its own book (`cred/`), issued under a **register** — a
  separately rooted store of statuses, revocations, suspensions and
  accreditations, announced under its own role and never folded. A
  proposal pins every register it relies on (`register_roots`, U4 extended
  to a second kind of root), and clearing re-reads them at those roots
  (U3). The counterparty gate is a matching gate like v5's admissibility:
  it fails closed (U7) and lists every failing step. Freshness is the
  pinned root's age, and since the same day a register's roots are a
  checked sequence: each names its predecessor and must keep every
  revocation it held (recordstore 0.21.0's extension proof), and a newer
  root published by clearing's clock refuses what it says. "Latest as of
  t" is the register's feed; trusted time would be an anchor on chain.
- **Holds.** An option does not reserve anything by a write that must
  later be undone: clearing writes a **hold** with the option's fill, and
  whether it is active is a function of time (now before its end), so
  expiry needs no transaction. Availability subtracts active holds; the
  holder's own exercise adds its hold back.
- **Items.** One particular thing is a term, `item(h)`, with h derived from
  its own identifier; ownership stays out of clearing (not being the
  seller's to sell is non-performance, which deposits cover). The only
  rule is one open claim per maker and item.
- **On chain.** The beat commits holds, item claims and register pins
  beside the fills; the chain records them at finalize and becomes their
  authority as it is for fills. A leg's commitment covers its statements,
  checked in a separate `StatementVerifier` (the leg verifier had reached
  the contract size limit): presence under the book root, absence of a
  revocation and a suspension under the issuer's pinned register root.
  Which statement meets which entry stays the optimistic half's.

## 9. The solver agent (solver/agent.py)

> **2026-09-07.** The baseline here is deliberately the whole of loopmarket's solving; smarter species live outside the protocol, propose, and are verified like anything else. The algorithms such a species would build on are listed in `docs/plans/P2-loop-selection.md` §11.

`step()`: snapshot → load active offers (the chain's fills and the
escrow's holdings subtracted) → one candidate index for the pass → exact
matches → every simple cycle up to a length cap (`enumerate_cycles`, since 2026-09-18; Bellman–Ford over the
best-rate graph tops up when the cap cut it) plus the composed, parts and
aggregated legs and their circulations → one packing under the offers'
capacities (`selection.pack`) → proposals. Deliberately trust-poor in both directions:
solves only against pinned roots (reproducible), and produces nothing that
is believed (settlement re-derives). `find_loops` is the hunt alone,
`matches` the pass's simple legs, and whoever wants a book watched calls
`step()` again. Multiple
agents against one book are safe by construction: first valid proposal
wins, the rest are rejected on the `fill/` check.

**Kept apart (the 2026-10 review's item 2, decided by Peter 2026-10-10).**
Solvers should be separate, some hopefully outside loopmarket entirely and
run by others; so the baseline is built like any outside solver would be,
against the same public interfaces (names in `loopmarket.__all__` or
documented in the reference manual, by their absolute paths), and nothing
in loopmarket but the command line imports it. The clearing, the beat and
the auction never load it: the auction's outcome takes the reserve bid
from its caller, who computes it with `solver.baseline_proposals`, and
`loopmarket.SolverAgent` is loaded on first use. Boundary B3 tests both
rules.

## 10. What is deliberately absent

Bonds/oracles/arbitrators (carried, unenforced — P3; the mechanism design
now lives in the **factbond** sister repo — see the §4 update; *since
2026-09-18/19 a maker's requirement of them is enforced and a deposit is
held by the escrow, since 2026-09-29 credentials are checked, and since
2026-10-01 a leg's default arbitrator rules finally on the escrow — the
§8 update and `CLAUDE.md`'s map*), aggregated
risk markets and rate premia (P3, fed by factbond's per-edge loss
experience), batch auctions and settlement pricing (P2 — now specified in
`docs/plans/P2-batch-auction.md` and `docs/plans/P2-clearing-pricing.md`;
the sealed beat built 2026-09-18, clearing pricing not yet),
privacy — staged disclosure, committed offers, ZK fits-within proofs (P4 —
now staged in `docs/plans/P4-privacy.md`, whose Tier 1 needs no new
cryptography and whose format-freeze list *constrains P2*),
bridges to legacy inventory (thin adapters that publish GIVE/WANT pairs plus a
currency leg; they are ordinary makers and need no new mechanism, so they
live outside this repo — their economics as the cheapest thickness
multiplier are in `docs/plans/adoption-and-thickness.md`), and
postage-stamp economics (framed in the §5 update, numbers in
`docs/plans/P1-federated-book.md`). Each absence is a scheduled decision,
not an oversight; see CLAUDE.md "Known simplifications" and the plan index
on the front page (`README.md`).

## 11. Economic security (planned; specified 2026-08-07)

One structural fact shapes everything here: **legitimate loops are
self-financing cycles** — the exact graph shape every wash-trading detector
keys on. Shape detection would flag the product itself, so the defenses are
by construction, not by policing:

**Update 2026-08-21 — agenda item 4 ratified: no protocol fees.** The
bullets below were specified assuming a per-leg fee; the ruling deletes
the assumption and strengthens the position. There are **no protocol
emissions at all** — no fees, rewards, rebates, or treasury — so U13
hardens to factbond F9's shape and the inequality below becomes the gate
any *future* emission proposal must pass. U12's ledger is settled
**cost-borne** loops (floor: postage + settlement gas). Solver
compensation is an endogenous spread bounded by the reserve bid;
aggregators sell service, never inclusion (T14); revisit triggers
(monoculture, aggregator scarcity, measured statistics pollution) are the
only path back to any emission, through the U13 gate.

- **The wash-loop inequality (planned invariant U13).** For any loop a
  single principal could run through sybils, the sum of all subsidies and
  rewards it can reach must be strictly less than the fees it pays — a
  budget-balance condition checkable at design time. Corollaries: fees are
  charged per leg in an external asset (never personal tokens, never
  rebated in anything volume-linked), and surplus rebates redistribute only
  the loop's *own* surplus.
- **Statistics count settled, fee-paid loops only (planned U12).** A sybil
  cannot appear in a settled loop without a real counterparty on every leg,
  so that ledger is the one thing sybils cannot cheaply populate; every
  reward, reputation, centrality and premium statistic reads from it and
  nothing else. **Refined 2026-09-07 (clearing ≠ settlement).** The ledger
  is *cleared*, cost-borne loops — counted when the loop commits, never
  when it is delivered. Reliance is created at clearing (the loop committed
  under a root that pinned the edge) and only clearing is recomputable from
  pinned roots by every replica (U4). Delivery never adds credit: the
  default oracle is optimistic countersign, so colluders manufacture a
  "delivered" loop as cheaply as a cleared one, and it arrives late through
  oracles. Delivery enters statistics in two ways only: negatively, as
  adjudicated failures — lost disputes, paid claims, slashed bonds
  (factbond) — and as the *exit* of exposure: a leg's open reliance leaves
  the centrality ledger when it settles, by attestation or undisputed
  timeout (factbond `loopmarket-coupling.md` §2 and its epoching note).
  Standing is therefore cleared volume against loss experience, and
  nothing positive ever flows from the settlement layer.
- **Sybil defense is a cost curve, not detection.** Per-offer postage plus
  per-commit fees set a floor; no per-offer benefit may exceed it.
- **Scoring is numeraire-free (planned U14).** No external price of any
  personal token is ever assumed in scoring, fairness, or rewards.

The threat register — nine attacks ordered by expected damage to a *young*
system, each with its economics, by-construction defense, residual risk and
tripwire metric — is `docs/plans/THREATS.md` (mirrored in factbond). The
full set of planned invariants U8–U14 is specified across the plan docs
that motivate each (index: the front-page `README.md`; U8/U10 in §2's update
note above, U11 in §5's, U9 in §7's, U12–U14 here); they enter CLAUDE.md
as binding invariants only when the enforcing code and tests land.

## 12. What this architecture does not promise

The honesty discipline every design document in this programme carries,
stated once at architecture altitude. Settlement certifies *re-verification
against pinned roots*, not delivery — the physical world can still renege;
that gap is priced (P3), never closed. The catalogue certifies asserted
structure, never world-truth (ontodag L1); "the cello fits the crate" at
root R is a fact about R. factbond's `Certified` means *nobody found it
profitable to dispute under a named procedure at named stakes* — and every
consumer surface must preserve that wording (factbond invariant F7).
Premiums and odds are prices under capital constraints and attack, not
probabilities. And a green simulation certifies nothing about model risk:
Phase-0 gates can kill designs, never prove them.
