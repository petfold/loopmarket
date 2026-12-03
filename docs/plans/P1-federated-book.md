# loopmarket — P1: the federated book

Status: design, 2026-08-07. Decided here: one book per maker under the
maker's own feed and signer, maker = feed-owner address; two-layer offer
authenticity (U8) with detached signatures and fold-time `origin/` records;
fill determinism and loop-granularity merge (U11); the registry event on
the EVM chain Swarm settles on as the one announcement channel (GSOC
dropped 2026-09-14, §4);
the aggregator — anyone who folds the announced set — publishing the manifest tuple
`{book_root, provenance_root, index_root, announcement_root}` (the
fourth element added 2026-08-21; `index_root` dropped 2026-09-12, so the
manifest is three roots, §1); stamp TTL as the hard
offer-lifetime bound, permissionless top-up as a solver-ecology mechanism;
withdrawal as monotone tombstones; the shared-Swarm-book deployment demoted
to a development tool (flagged); dead `idx/{c,t,g}` writes dropped from
maker books, reborn as the aggregator's derived index. Open here: the
deterministic loop-granularity resolver; resurrection windows; aggregator
economics; the announcement-layer spam floor.

This is the per-maker-book work package: everything between today's
shared-book demo (`tests/test_swarm_book.py`, settled live 2026-08-01) and
a multi-writer network book a solver can read at solver speed. Everything
below was unbuilt on 2026-08-07 unless stated; record-format changes are
marked "lands with the v2 bump". **P1 is done** (`ROADMAP.md` has each
item with its date, the last on 2026-10-11: announced books folded from a
second machine); the open problems above stay open, and the roadmap's one
unticked P1 item is U8 hardened beyond the demo path. Companions: `ARCHITECTURE.md` §5,
`docs/plans/proof-fabric.md` (pins, proofs), `docs/plans/P2-batch-auction.md`
(fees), `docs/plans/THREATS.md` (T2, T8), `docs/plans/P4-privacy.md`,
`docs/plans/ontodag-coupling.md` (derived-index discipline), and factbond's
`docs/plans/records-and-anchoring.md` (anchored time).

## 1. One book per maker, and who an offer is from (U8)

The key layout does not change; write authority does. Each maker publishes
their own recordstore keyspace under their own Swarm feed and signer — no
shared write authority anywhere. Feeds are addressed by (owner Ethereum
address, topic); we make **maker = the feed-owner address**, so one
identity serves three roles: feed ownership authenticates publication,
signature recovery authenticates off-feed copies, and P2's on-chain
settlement gets the same address for free.

Today `maker` is an unauthenticated string — anyone can publish offers
naming anyone (loopmarket-code review, 2026-08-06) — and a fold launders
the forgery: once merged, nothing records which feed an offer came from.
Two layers close this (planned invariant **U8**: "two-layer offer
authenticity (feed ownership primary; detached signature for off-feed
circulation; nothing signed enters canonical bytes)"):

- **Primary: feed ownership.** At fold time the aggregator verifies each
  offer's `maker` equals the owner of the feed it was read from, and
  records `origin/<offer_id> = {owner, topic, feed_index}` in its own
  provenance store (§2) — an attributed observation, so "which feed said
  this" is answerable forever and forged makers cannot reappear at the
  merge layer.
- **Secondary: a detached signature** — secp256k1 over the 32-byte
  `offer_id`, recoverable to `maker` — for offers circulating outside
  their home feed (gossip, solver forwarding, registry events, P2
  calldata). It lives beside the offer (`sig/<offer_id>`), never inside
  `canonical_bytes()`: offer ids stay stable, roots stay pure. (The v2
  bump landed 2026-08-20: `from_record` gained the version dispatch U2
  promised, and the sign/recover primitives plus the registry's
  fail-closed `sig/` sidecar shipped with it.) Fold rule, fail-closed in
  U7's spirit: an offer from a foreign feed without a valid signature
  never enters the fold — **enforced by the in-memory aggregator since
  2026-08-21** (`federation.py`: content address re-derived,
  maker-equals-owner or valid detached signature, rejections as
  attributed provenance); the feed-ownership half becomes real with the
  live-Bee deployment.

Who writes what: maker books carry `offer/` and `withdraw/` (§5) only.
Settlement is its own writer — `fill/` and `loop/` publish under the
settlement instance's feed and fold like any other book, so every keyspace
is single-writer at the source and conflicts exist only at the fold (§3).
**Landed 2026-08-21, live:** the settlement instance bases its own feed on
the aggregator fold with `OfferRegistry.absorb`, and canonical addressing
verifies the base for free — the settlement feed's first head reproduces
`book_root` byte-for-byte (ontodag's clone-verification pattern); both
aggregators then follow the settlement feed by (owner, topic) like any
maker's.
The `idx/{c,t,g}` keys are written today and read by nothing (the solver
full-scans; `DimensionIndex` duplicates their job in memory); on Swarm each
publish would pay ~10+ chunk writes of waste. Decided 2026-08, lands with
P1: **dropped from maker books**, reborn as the aggregator's *derived*
index under `index_root` (§2) — the "wired" half of wired-or-dropped, at
the layer that actually queries. **Landed 2026-08-21** (`index_offers`;
maker books write `offer/`, `sig/`, `withdraw/` only).
**Retirement decided 2026-09-07** (`ontodag-coupling.md` §5, "one
intersection engine"): `idx/{c,t,g}` is a second index of the three
dimensions the `DimensionIndex` already hands to ontodag's planner, and
still read by nothing. It gets no query path; it is dropped from the
aggregator too once spacetime terms enter the shared catalogue (ontodag
#14 lands the one-query generator), and `index_root` carries the
`DimensionIndex`'s published sibling instead. **Retired 2026-09-12**
(#14 landed; `index_offers` and `ids_by_index` deleted, and the
manifest's `index_root` field with them — Peter, same night: a field that
names nothing does not stay; the manifest is three roots until cone
summaries exist and earn one).

## 2. The aggregator and the manifest tuple

Feed lookups cost seconds: Bee 2.7.0 (2026-02-04) made feed resolution
deterministic, but the live triangle still ran ~51 s end-to-end on a
Gnosis-mainnet light node, and a solver polling N maker feeds pays N
lookups. Aggregation is mandatory for solver-speed reads, not an
optimization. An **aggregator** is anyone who (a light node suffices since
GSOC went, §4): subscribes to the announced set; folds maker and
settlement books with `RecordStore.merge` under the loop-aware resolver
(§3), delta-driven via `RecordStore.diff` — the `merge_delta` pattern
ontodag shipped 2026-08-04, O(divergence), never O(store), which raises
loopmarket's recordstore floor from >=0.13.1 to >=0.16.0 (diff landed in
0.15.0; 0.16.0 adds `prove`/`verify_proof`, which
`docs/plans/proof-fabric.md` wants anyway); caches the last-seen feed
index per maker (sequence feeds resume from a known index — cold
multi-second probes become single-chunk reads); and publishes, under its
own feed, a signed **manifest tuple** `{book_root, provenance_root,
index_root, announcement_root}` — the pattern ontodag's cone summaries
pinned:

- `book_root` — the pure fold of the input books. Byte-identical across
  aggregators that saw the same inputs, in any fold order (merge is
  commutative; ontodag CONTRACT G5 is the precedent). The Gates check it.
- `provenance_root` — the aggregator's attributed speech acts: `origin/`
  records, fold decisions, rejections. Per-aggregator by construction
  (two aggregators legitimately observe different feed indices),
  union-merged, never part of `book_root` — ontodag's PROVENANCE split
  (attribution must never enter the knowledge root).
- `index_root` — derived query structures: the book-side cone-summary
  analogue, the `DimensionIndex`'s published sibling. Regenerable from
  `book_root`, short-TTL stamped (§6), ignored when stale, never merged —
  the derived-values-never-merge rule ontodag learned from counts. Not
  `idx/{c,t,g}` in the long run: that prefix index retires (§1,
  2026-09-07) — one intersection engine, no parallel index of the same
  facts.
- `announcement_root` (added 2026-08-21, with the item-4
  aggregator-revenue ruling) — a commitment to the announced input set
  this fold consumed. Completeness becomes first-class: two manifests are
  diffable at the input side, and (announced set) − (makers under
  `book_root`), backed by absence proofs against the registry-log ground
  truth, turns omission — including pay-to-be-indexed — into a proof,
  never a suspicion (T14). Aggregators charge for *serving* (latency,
  indexes, queries); an aggregator charging for *inclusion* is a
  censoring aggregator and is caught as one. **Landed 2026-09-04**
  (memory-backed): `audit_manifest(manifest, blobs)` returns the
  omission set with an absence proof per record, `withdraw/` included
  (a dropped tombstone is a resurrection); the honest manifest audits
  empty, the censor's names exactly the dropped maker's speech.

Solvers read manifests, never poll maker feeds. A thin solver need not
hydrate anything: `LazyOntoDAG` plus published summaries make broad-term
queries affordable (ontodag measured 375 → 3 fetches; live on Swarm,
1 record + 2 index fetches vs 71). Anyone can run an aggregator — inputs
are public feeds and byte-identical `book_root`s make aggregators
auditable against each other, so no solver gets exclusive order flow. U4
is unchanged: solvers solve against the manifest's pinned roots, and
proposals carry the full pin tuple — planned invariant **U10**:
"load-bearing pins {book_root, ontology_root, REGISTRY_VERSION,
CONTRACT_VERSION}, verifiers refuse on mismatch or absence". The
fail-open `''`-pin gate in `check_match` closes with the v2 bump; the
full pin table is `docs/plans/proof-fabric.md`'s.

## 3. Merge discipline: fills, loops, U11

Two code-review findings make today's fills unmergeable. `mark_filled`
stamps wall-clock `at`, ignoring settlement's injectable clock, so the
same logical settlement on two replicas yields different bytes — breaking
"equal content ⇒ equal root"; and `or_set_resolver` resolves `fill/` per
key, so two concurrently-settled loops sharing one offer merge into a
book where the losing loop keeps its `loop/` record and its *other*
fills — a "settled" loop missing a leg, which nothing repairs. Fixes:

- **Fill determinism** (landed 2026-08-20, with a replica-determinism
  test): the `fill/` record drops
  `at` — content is `{"loop": <loop_id>}`, a pure function of the
  settlement decision. Timestamps that matter are attributed provenance;
  when trustworthy time is needed (§5, dispute windows) it is **anchored
  time** — feed index or on-chain anchor — which is factbond's to build
  (factbond `docs/plans/records-and-anchoring.md`). The injectable clock
  still threads through settlement for validity checks; it never enters a
  record.
- **Loop-granularity resolution** — planned invariant **U11**: "no
  partially-filled loop survives a merge". Post-merge, every present
  `loop/<loop_id>` has a `fill/` for every leg pointing at it, and every
  fill points at a present loop. When two loops claim one offer across a
  merge, the resolver keeps one loop *whole* and removes the other
  *whole*. The per-key `min(loop_id)` rule is retired as policy; the
  post-merge invariant checker shipped first (2026-08-20:
  `verify_loop_atomicity`, run on every reconciled commit), as a stopgap
  that fails loudly.
- **The resolver algorithm is a registered open problem** (below): it
  must be deterministic, commutative, and stable as late information
  arrives; conflict chains make greedy-by-sorted-`loop_id`
  order-sensitive in exactly the way that matters. Where a chain decides
  what is filled (ontodag's review question 25, decided by Peter
  2026-10-10, built), the chain is the resolver: the fold keeps rival
  loops over one offer and records each rivalry (`rival/` in its
  provenance), U11 excuses exactly their shared claims, a proposer takes
  only the makers' records of the fold, and `watch` hands a counterparty
  the door only once a finalized beat recorded the loop. The open problem
  stands for a fold without a chain.
- **Lineage**: each writer tracks the `base_root` it last folded, as
  `EagerOntoDAG` does; save-onto-moved-head is the CRDT merge, never
  last-writer-wins or locking (ontodag's 2026-08-04 decision).

Everything derived — `idx/`, `DimensionIndex`, `index_root` — is
re-derived after merge, never merged. Ontodag's descendant counts are the
cautionary tale: derived state conflicts on every concurrent write.

## 4. Announcements: the registry event is the channel (decided 2026-09-14)

A maker must be discoverable: "my book is (owner, topic)". **The channel
is one transaction on the EVM chain Swarm settles on** (Gnosis today) to
the `LoopBookRegistry` contract
(`contracts/LoopBookRegistry.sol`): `announce(book, role)` emits
`Announce(msg.sender, book, role)`, `retract()` ends it, and the standing
set is the event log read with `eth_getLogs`, latest per owner
(`src/loopmarket/announce.py`, `ChainAnnouncements`). `msg.sender` is the
owner — the same secp256k1 key that signs the maker's Swarm feed — so
the announcement authenticates the book it names: U8's primary layer,
with no separate key registry. `book` is the spec without its owner
(`swarm:TOPIC`); a reader opens `swarm:TOPIC@OWNER`. ~5 s blocks, gas
~0.2 gwei in xDAI on Gnosis: sub-cent per announcement, and a maker
announces a handful of times, ever — the announcement is the *book*, not
the offer; offers change inside the feed. Makers need a little of the
chain's gas token beside the BZZ they already hold for postage.

**Chain independence (2026-09-14).** Nothing here is specific to one
chain: the contract is two events of plain Solidity that runs unchanged
on any EVM chain, ordering is block number and log index, the chain id
comes from the node, and the Python side knows the chain as one setting
(`chain:RPC_URL@CONTRACT`). The one coupling is deliberate and is
Swarm's, not ours: the registry lives on **the chain Swarm settles
postage on**, so a maker holds one wallet and one gas token. If that
chain ever changes, the registry is redeployed there and a setting
moves. Three provisions keep the move a non-event: (i) the `registry`
setting takes **several channels**, comma-separated, read as one
(`UnionAnnouncements`: per owner the last-listed channel wins, so the
newer chain is listed last; `announce` writes to every member) — makers
announce on both for a while and readers watching both see no cutover;
(ii) the cost numbers are prose, not code — a per-book announcement is
~25k gas anywhere, cents to a few dollars on Ethereum L1 and sub-cent on
any L2, still fine for "a handful of times, ever", while §4a's optional
per-offer anchoring is what an L1 would price out, which is why it is
optional; (iii) **finality depth** — announcements need only order, and
two announcements by one owner swapped by a reorg are harmless, but the
withdraw-vs-clear race that §4a's anchoring and P2's clearing settle by
transaction order does care (seconds on Gnosis, soft confirmations plus
an L1 wait on an L2, ~13 minutes on L1) — so confirmations-before-a-log-
counts becomes a reader-side setting when anchoring lands, never an
assumption baked into the code. Two more backends behind the same
protocol, chosen by spec the way books are: `file:PATH` (sessions on one
machine discover each other's `rs:` books — the dev stand-in, as `rs:` is
for Swarm) and `memory:` (tests, demos).

**GSOC dropped (Peter, 2026-09-14).** Until this date the plan carried
GSOC — a Swarm-native single-owner chunk mined into an aggregator's
neighbourhood — as the primary channel with the registry event as its
permanent fallback, promoted or demoted by measured loss. Three reasons
it goes entirely: there is no announcement volume to optimise (per book,
not per offer); the chain is what a censored announcement would be
detected against, so the chain is the channel; and GSOC's receivers each
needed a full Bee node and their own mined id, so fan-out grew with the
number of aggregators — the wrong shape for "several aggregators
minimum". The dual-publish burn-in, the loss tripwires and the
full-node requirement on aggregators go with it: an aggregator is now
anyone who folds the announced set and publishes a manifest. PSS stays
out as before. **Upstream watch:** if Swarm pub/sub ever ships with
delivery semantics, revisit it for ephemeral solver gossip (fill
notifications, `watch`), never for discovery.

**What the chain replaces besides GSOC: comparing aggregators with each
other.** With a public announced set, completeness is a computation one
reader runs alone — `audit_manifest(manifest, blobs, expected=channel
.announced())` reports a book announced and never folded as an omission
with an absence proof against `announcement_root`, beside the dropped
records it already caught. Byte-identical `book_root`s across aggregators
remain true for free (merge is commutative) and stay a sanity check, but
they are no longer the trust basis; plurality is a deployment property
(latency, availability), not a security one. One distinction the audit
keeps: a book the chain announces but Swarm cannot serve — postage
expired, never pinned — is the maker's problem (§6), not an omission;
`Aggregator.subscribe` skips it and provenance may record why.

**Built 2026-09-14:** `announce.py` (the protocol, the three backends,
the ABI beside the Solidity source, `scripts/deploy_registry.py`),
`Aggregator.subscribe(channel, open_book)`, `audit_manifest(expected=)`,
and the CLI's `registry` setting with `announce` / `announced` / `fold`:
with a registry set, every session's fold is the announced set folded
through `Aggregator` under U8 as each book's announced owner — the
solver-self-fold as the default read path, manifests as caches. **Deployed
2026-09-14 on Gnosis at `0xD4379E494a488411D964BebDb210C0bf628d97af`** (709 bytes of code; `loop set registry
chain:https://rpc.gnosischain.com@0xD4379E494a488411D964BebDb210C0bf628d97af`); the first announcement — a
maker's Swarm book, `announce` from a `bee_signer` key that is also the
transaction's sender — landed in one block and a clean session with
nothing but the registry setting read it back with `announced`. **The
whole gate passed the same evening** once the Bee node was back: the
maker's `give piano-lesson 100` on the announced `swarm:` book (1m18s, a
Bee 2.8.2 light node), then a clean session with nothing but the
registry setting — `announced` listed the book, `offers` showed the
offer read from the maker's feed, `fold` printed its root — 1m03s for
the three commands together, feed lookups dominating as ever. No peer
was configured anywhere: discovery came from the chain, the bytes from
Swarm, the fold from the reader. The read path is real.

### 4a. Anchoring offers on chain (recorded 2026-09-11, not adopted)

Peter's question, asked while weighing the aggregator machinery: *what if
the chain did everything — no aggregators?* Or, less drastically, *bodies
on Swarm, offer hashes on chain?* An offer is the maker's binding
commitment (trust-nothing clearing depends on it; the maker keeps only
`valid` and withdrawal afterwards), so it "deserves a place on chain" and
a hardware-wallet signature in proportion to its size. Recorded here, next
to the registry-event floor it extends, with the disposition at the end.
Not urgent at zero volume; by the time volume exists the substrate will
have moved — but the shape is decided enough to write down.

**The full version is rejected** (bodies on chain). Not on cost — a
571-byte canonical offer as an event log is ~35k gas, sub-cent anywhere —
but on three grounds: a chain never forgets, and Swarm's postage expiry is
a *feature* for a marketplace (P4 gets strictly harder with permanent
plaintext bodies); the throughput ceiling pushes onto a rollup, whose
sequencer is an aggregator under another name, usually a single one
(worse than "several aggregators minimum"); and the chain gives the
authoritative *set*, not the ontology-shaped index solvers need — someone
still folds and indexes, so aggregators shrink to caches, they do not
vanish. Also: "we were looking for Swarm use cases" is a bias to name, not
a reason — bodies on Swarm and 32 bytes on chain *is* the Swarm use case.

**The half version is not heresy: the chain orders the set, Swarm holds
the bodies.** Extend §4's registry event from "my book is (owner, topic)"
to "I posted offer id X" / "I withdrew Y", emitted by the maker's own
transaction. What it buys, each a named problem elsewhere in this plan:

- **A total order.** The withdraw-vs-clear race and the loop-granularity
  resolver (open problems below, "until P2's on-chain settlement
  serializes it") are settled by transaction order for anchored offers.
- **Inclusion and absence become lookups** for the anchored subset. The
  P2 clearing contract must know the book state anyway; holding the id
  set shrinks `proof-fabric.md`'s trie-proof route to the Swarm body
  check (noted there, open problems).
- **U8 collapses** for anchored offers: `msg.sender` *is* the maker and
  the transaction signature *is* the offer signature — the hardware
  wallet signs the transaction.
- **T14 becomes trivial.** An aggregator that omits an anchored offer is
  convicted by anyone reading the chain. Manifests become pure caches —
  already the stance since 2026-09-04.

Costs: a transaction per post and per withdrawal (expiry is free),
posting liveness coupled to chain congestion, and makers needing the gas
token (they need BZZ for postage already). Modifications adopted into the
record:

1. **Anchoring is a maker option, never a mandate.** The footprint
   scales with the commitment: P3's bond escrow is a transaction anyway
   and carries the offer id for free, so a big offer lands on chain
   *because it is bonded*; a small one stays Swarm-only. Two classes of
   offer in one book: anchored withdrawals are chain-ordered, unanchored
   ones merge-ordered as today. (`cli.md`: an `anchor(...)` term.)
2. **Hardware wallets do not need the chain.** What makes a device
   signature feel right is *seeing the fields*: EIP-712 typed data for
   the offer record, adoptable in U8's detached-signature layer
   off-chain regardless of anchoring; the id stays content-addressed.
   Added to the U8 hardening item in ROADMAP.md.
3. **The clearing contract consumes anchored ids** as its set authority
   where present, proofs otherwise — decided with the P2 contract design,
   not before.

**Numbers (measured/looked up 2026-09-11).** One anchor: the 32-byte id;
~25k gas; ~240 bytes as a standalone L1 transaction (envelope + 65-byte
signature + log), ~120 bytes compressed inside a rollup batch (the
signature does not compress; ~50 bytes only with signature aggregation,
which is a batcher). Lifecycle per offer ≈ 300 bytes if cleared or
expired, ≈ 480 if withdrawn. Card networks for scale: Visa processed
257.5 B transactions in FY2025 (~8,200/s average), Mastercard ~178 B/yr
(~5,600/s); peaks 2–3× average. Bodies on Swarm at that combined volume
≈ 7 MB/s, ~220 TB/yr — bulk, which is what Swarm is for; the ids are 5%
of it.

| system (2026) | anchors/s | per anchor | ordering / permission | Visa 8,200/s | both 13,800/s |
|---|---|---|---|---|---|
| Gnosis L1 (30M gas / 5 s, 0.01 gwei) | ~240 | ~$3·10⁻⁷ | permissionless validators; the ecosystem's home (xDAI, Shutter, Swarm) | 34× over | 58× over |
| Ethereum L1 (60M gas; 200M with Glamsterdam) | ~200 → ~670 | cents | permissionless | 12× over | 21× over |
| Ethereum blobs (14/21 since Jan 2026; 48 planned mid-2026; 128 full danksharding) | ~1,240 → ~4,300 → ~11,400 | sub-cent via a rollup | shared by every rollup; the rollup's sequencer orders | fits only at 128 | 1.2× over at 128; fits with sig aggregation |
| Arbitrum One (7M gas/s) | ~280, blob-bound | ~$0.002–0.01 | single sequencer; forced inclusion ≈ 1 day | no | no |
| Base (125–150 Mgas/s; 400–500 targeted 2026) | 5,000–20,000 execution, blob-bound | ~$0.001 | single sequencer; forced inclusion ≈ 12 h | execution yes, DA no until 48+ blobs | no until danksharding |
| Hedera Consensus Service | 10,000 governed cap (bursts 16,000) | $0.0008 (×8 in Jan 2026) | hashgraph aBFT, fair ordering — built as exactly this service; **council-run nodes** | at average, not peak | no |
| Solana | 1,600–3,800 sustained real; Alpenglow/Firedancer pending | ~$0.001 | permissionless, heavy hardware | no today | no |
| Celestia (8 MB / 6 s) | ~11,000 as DA; 21 MB/s on testnet | fractions of a cent | permissionless DA; execution in a rollup | fits | 1.25× over |
| EigenDA (100 MB/s) | ~800,000 as DA | | a committee = an aggregator | fits | fits |

**Consequences.** (i) Per-offer anchors on Gnosis or Base carry the
first years — a few hundred to a few thousand offers a second is already
a very large marketplace. (ii) *The original design does not fit at card
scale either*: a clearing with per-leg trie proofs costs ~100k gas and
~900 bytes per leg, more than an anchor; at Visa volume that is 7 MB/s
of proof data, 5× full danksharding — so proofs get aggregated into a
validity proof and only the state diff lands, at which point anchoring
and clearing cost the same 32 bytes per leg. (iii) **At full scale the
answer is the same for everyone: batch, then anchor.** The batcher
orders, posts a root, the base chain holds the escape hatch. The design
question is *who batches*: a single sequencer is one aggregator; a shared
sequencer (Espresso, Astria) is a plural one; a hashgraph or any BFT run
by the several aggregators the north star already demands is a plural one
too — ordering anchors among themselves at Hedera-like throughput, then
anchoring roots to Gnosis, with Ethereum-at-128-blobs or Celestia as the
data layer and Swarm holding bodies throughout. That is this plan's
aggregator layer given a consensus instead of an audit, and the rung
after per-offer anchors; `proof-fabric.md`'s trie proofs return on that
rung.

**Disposition (Peter, 2026-09-11).** No change to P1 now. Revisit when
the P2 clearing contract exists — the moment chain infrastructure is in
place anyway — and expect the substrate table above to be stale by then.
Sources: [EF Checkpoint 8](https://blog.ethereum.org/2026/01/20/checkpoint-8),
[EF priorities 2026](https://blog.ethereum.org/2026/02/18/protocol-priorities-update-2026),
[ethereum.org PeerDAS](https://ethereum.org/roadmap/fusaka/peerdas/),
[Base 125 Mgas/s](https://finance.yahoo.com/news/network-increases-gas-limit-125-190944252.html),
[Arbitrum speed limit](https://docs.arbitrum.io/launch-orbit-chain/maintain-your-chain/guidance/state-size-limit),
[GnosisScan gas](https://gnosisscan.io/gastracker),
[Hedera HCS price](https://hedera.com/blog/price-update-to-consensussubmitmessage-in-consensus-service-january-2026/),
[Hedera throttles](https://hedera.com/blog/throttling-in-hedera-ensuring-stability-and-fairness/),
[Solana real TPS](https://cryptobriefing.com/solana-true-tps-surpasses-2500/),
[DA layers 2026](https://blockeden.xyz/blog/2026/02/24/modular-blockchain-wars-data-availability/),
[Visa FY25](https://www.electronicpaymentsinternational.com/news/visa-fy25-net-income/),
[Mastercard Q3 2025](https://www.digitaltransactions.net/a-strong-economy-lifts-mastercards-transaction-volumes-as-well-as-its-top-and-bottom-lines/).

## 5. Lifecycle: withdrawal, expiry, compaction

Today an offer has no exit but expiry, and the book grows forever.
Withdrawal must survive a grow-only merge, and deletion cannot —
ontodag's 0.16.0 `--additions` rationale: "a removal is lossy … and
does not commute with a concurrent addition … a file whose effect depends
on when it is applied cannot be a fold." So withdrawal is an **add**: a
maker-signed monotone tombstone `withdraw/<offer_id>` in the maker's own
book (landed 2026-08-21: `OfferRegistry.withdraw`, refused by matching
and settlement, admitted at the fold only from the book that can close
the offer). Tombstones merge as ordinary OR-set presence;
matching and settlement treat a tombstoned offer as closed, fail-closed
the moment the tombstone is visible at fold time. Re-adding the offer
does not un-withdraw it — a fresh intention is a fresh offer, fresh
nonce, fresh id.

Expiry is judged against anchored time, never wall clocks; until
anchoring exists (factbond `docs/plans/records-and-anchoring.md`), expiry
stays advisory outside settlement, which re-checks validity windows with
its own clock (U3 unchanged). Compaction is **re-publication under a new
root, never in-place deletion**: dropping keys does not merge, so a
compacted book is a new generation — a fresh topic (or generation counter
in the announcement), named in the manifest, folding forward only. The
hazard is the resurrection window: if a generation drops an offer *and
its tombstone*, a stale peer folding old state resurrects the offer
without its withdrawal. How long tombstones must outlive their offers is
a registered open problem.

## 6. Postage economics: TTL is the offer's real lifetime

When a batch's TTL hits zero the data is gone forever — silent, permanent
loss. "Offer validity window > stamp TTL" is therefore a bug class, and
P1 makes it unrepresentable: **publication refuses offers whose validity
window extends past the batch's TTL horizon** (with margin), and a **TTL
monitor** alarms well before expiry — recordstore's
`BeeBytesStore.batch_status()` already warns under one week of validity
and at ≥80%-full buckets; Swarm-CLI v3.2.0 surfaces expiration dates. Bee
has no auto-top-up (open issue ethersphere/bee#4992); the monitor is ours
to run.

The numbers are small: batch cost = 2^depth × amount, minimum depth 17
(131,072 chunk-slots, ≈512 MB theoretical); at the 24,000 PLUR/chunk/block
reference price a depth-17 batch for a year ≈ 2 xBZZ — with BZZ at
$0.04–0.19 (sources disagree 4×: CoinMarketCap $0.0432, CoinGecko
$0.049–0.156, Aug 2026), cents to well under $1 per maker-year. Feeds
use **mutable batches** (immutable ones reject writes when any of
the 2^16 buckets fills; mutable overwrite oldest — right for a
continuously-updated head, wrong for archival blobs, which get their own
immutable batch). Two mechanisms fall out of the stamp design:

- **Permissionless top-up is a solver-ecology mechanism.** Anyone with
  BZZ can top up anyone's batch: a solver that profits from a maker's
  offers keeps that maker's book alive; an aggregator tops up stale
  batches it still values. Offers outliving negligent makers becomes an
  economic choice by whoever the offers feed — the first genuinely new
  economics P1 introduces, with no protocol change at all.
- **Provenance-driven stamping.** Asserted records (offers, tombstones,
  fills, loops) get durable stamps; derived state (`index_root`,
  summaries) gets short-TTL stamps — losing a derived index is a cache
  miss, not data loss (ontodag's provenance routing: asserted = durably
  stamped, derived = lazily recomputed).
- **Write-heavy legs, pre-registered tripwire.** No decided design puts a
  high-frequency stream (fill firehose, proposal flood) on Swarm — beats
  commit one root, proposals go sealed to settlement. If that changes, the
  sanctioned upstream pattern is ontodag's `SWARM_DESIGN_update` §4:
  POT-whirl as a write-ahead log on short-TTL stamps, compacting LSM-style
  into recordstore checkpoints — never a replacement for the canonical
  trie. File the consumer need upstream; do not improvise a hot path.

## 7. Swarm ops honesty

- **Feed CAS is best-effort.** `SwarmFeedPointer.compare_and_set` is not
  atomic — feeds have no index-claim primitive; two writers on one index
  can race. Consequence: **atomicity never rests on it**. Atomicity lives
  in recordstore commits (one root); convergence lives in CRDT merge; a
  raced pointer is repaired by the next fold, not prevented.
- **Discussion agenda #5, ratified by owner sign-off 2026-08-21: the
  shared Swarm book
  (ARCHITECTURE §5 shape 2) is demoted to a development/demo tool.** Its
  cross-process reconcile leans on exactly that best-effort CAS. This
  reframes the just-shipped P1 milestone: what the 2026-08-01 run proved
  — live end-to-end settlement, the follower witnessing atomic fills —
  survives; the deployment shape it used does not. Multi-writer
  production shape is per-maker books + fold, full stop.
- **The network is thin and concentrated.** January 2026 state of the
  network: 4,270 reachable full nodes (down from 4,760), 1,939 staking
  (down from 2,060), Finland 1,723 of 1,939 staking nodes; live swarmscan
  ~4,007 reachable, Germany 1,650 + Finland 1,081, ~14–25 nodes per
  neighbourhood against target redundancy 4. A hosting-provider outage is
  a correlated failure replication math ignores. Mitigation: **one
  self-hosted always-on full node pinning the book** — it doubles as the
  aggregator node, which must be full anyway (Bee 2.7 stopped evicting
  pinned chunks; before that even pinning wasn't airtight).
- **Erasure coding protects blobs, not feed heads.** Reed-Solomon per
  128-chunk group (`Swarm-Redundancy-Level`; Medium = 9 parities, 7.6%
  overhead, tolerates 1% chunk loss; theory arXiv 2409.01259; usable as
  of Bee 2.7+). Single-chunk objects — a feed's SOC head, one small
  record — get no parity; only ~4× neighbourhood replication guards them.
  The pinning node guards the heads; redundancy headers guard payloads.
- **A calendar experiment before trust** (Gates): publish a sacrificial
  book on a short-TTL batch and *watch it die* — when chunks actually
  vanish after expiry, whether pinned copies survive, how GC behaves.
  Postage-expiry/GC behaviour is documented but unmeasured by us;
  ontodag's live Bee runs left the same question open.

## 8. Spam floors (T2)

Publishing costs the maker real money: their own batch (the postage
floor) plus per-commit chunk writes. The design-time rule (shared with
`docs/plans/P2-batch-auction.md`): **no per-offer benefit may exceed the
per-offer cost floor**. In P1 the only benefits an unsettled offer earns
are attention and statistics, and statistics are defended by planned
invariant **U12**: "reward/reputation statistics count settled fee-paid
loops only" — fake offers earn nothing; unsettleable spam only pays rent.
Aggregator-side defense is **admission-by-reference**: an aggregator
folds books it chooses and un-merges a flooder (ontodag PROVENANCE's
stance); no store-side rate limiting to game. Economic spam pricing
beyond these floors arrives later as factbond's layer. Full attack
economics: `docs/plans/THREATS.md` T2 (sybil offer spam & statistics
pollution — primary here) and T8 (reputation gaming). Residual: the
announcement layer is floored only by sub-cent registry events — far
below the storage floor; registered below. The postage floor is per
blob, and a record costs a blob of its own only because the fold rejects
a book that holds one trie node at two places (question 55, 2026-11-27,
THREATS T2); before that, nine blobs read as billions of records.

## 9. Tests: the scorched-earth follower is the template

Ontodag 0.14.0–0.15.0 shipped a store that published a feed **nobody
could follow** — the follower path was never exercised from zero state
(fixed 2026-08-06 with `_bootstrap_root`/`_clone_from_swarm`, the clone
verified by canonical addressing: re-commit must reproduce the root).
`tests/test_swarm_book.py` already has the antidote: a follower built
from nothing but the feed address, no shared Python state, reading the
settled loop and all six fills back from the network. Rule (lands with
P1): **every multi-writer path ships with a scorched-earth follower
test** — follower of a maker book, of an aggregator manifest, after a
fold, after a compaction generation — each with a memory-backed variant
always green in CI (boundary B1) and a gated live variant under
`BEE_API`+`BEE_BATCH`+`BEE_SIGNER`.

## Gates

Unblockers: ~~the v2 record bump (U8 signature sidecar, fill `at` removal,
`from_record` version dispatch, pin fields)~~ and ~~recordstore floor
>=0.16.0~~ — both landed 2026-08-20; ~~owner sign-off on flagged decision
#5 (shared-book demotion)~~ — landed 2026-08-21. All unblockers are
cleared.

- **Convergence.** 3 makers, 2 aggregators folding in different orders,
  1 solver: byte-identical `book_root` on both aggregators; one loop
  settled. Memory-backed in CI; gated live on Bee. **Memory-backed
  variant green 2026-08-21** (`tests/test_federation.py` — all four
  manifest roots byte-identical, not just the book). **Live variant green the same
  day, gate closed** (`tests/test_swarm_federation.py`, 104.6s on a
  local Bee 2.8.1 **light** node — everything here provably needs no
  full node; pinning is what will — GSOC went 2026-09-14): three per-maker
  feeds with maker =
  feed-owner address; two independent aggregators — the second sharing
  no Python state with the publishers, following the maker feeds by
  (owner, topic) over the network, announcing in reverse order — produce
  **all four manifest roots byte-identical**, both before and after the
  settlement book folds in; triangle settled against the fold.
- **Follower.** A scorched-earth follower reconstructs the settled loop
  and every fill from feed addresses alone; a second solver pass over the
  followed book settles nothing. **Memory-backed template green
  2026-08-21; live variant green the same day**: a follower armed with
  nothing but (aggregator address, topic) and a Bee node resolves the
  manifest feed, reads the settled loop and all six fills from
  `book_root`, verifies U11, checks per-offer provenance attribution,
  follows one maker's book independently by (owner, topic), and settles
  nothing on a second pass.
- **Withdrawal.** A tombstone propagates to a deliberately stale peer;
  post-fold the offer is unmatchable everywhere; the U11 checker passes
  on every fold of the run. **Memory-backed variant green 2026-08-21**
  (`tests/test_registry.py`).
- **Fill determinism.** Two replicas settling the same loop produce
  byte-identical `fill/` and `loop/` records, hence equal roots.
- **Read latency.** From cold, a solver reads an aggregator manifest and
  snapshots a 1,000-offer book in ≤60 s on a light node, ≤5 s warm
  (targets ours, set against the measured 51 s triangle).
- **Durability.** The calendar experiment has run to batch death with
  observations recorded; the TTL monitor alarms ≥1 week before expiry; a
  third party demonstrably extends a batch it does not own.
- **Announcements.** Burn-in loss statistics collected against the
  registry-event ground truth; the <1%/30-day and 5%/7-day thresholds
  evaluated with data, not assumed.

## Open problems

- **The loop-granularity resolver** (this work package). U11 needs a
  deterministic, commutative rule that keeps loops whole under merge.
  Greedy over the conflict graph by sorted `loop_id` is order-independent
  only given the *full* conflict set; aggregators see conflicts
  incrementally, so a loop accepted at one fold could be evicted at the
  next — and evicting a settled loop is a finality rollback nobody can
  accept. Honest candidates: partition write authority so overlapping
  settlement cannot happen concurrently (one settlement writer per offer
  partition), or accept fold-stable-but-eventually-consistent settlement
  until P2's on-chain settlement serializes it. Neither is chosen here.
  A third candidate, recorded 2026-09-11 (§4a): anchored offers and
  withdrawals carry a chain-assigned total order, so for the anchored
  subset the race is decided by transaction order and the resolver only
  has to be deterministic for the unanchored remainder.
- **Resurrection windows** (this work package, with factbond
  records-and-anchoring). How long must tombstones outlive their offers
  before a compaction generation may drop them, when peer staleness has
  no bound? Anchored time gives a horizon to declare against; without it
  the crude bound is "maximum offer validity ever issued, plus margin".
  Needs a decided rule before the first compaction ships.
- **Aggregator economics** (adoption-and-thickness). A full Bee node with
  pinning is a real operational footprint. Who runs aggregators and why —
  solvers vertically integrating, a commons funded from settlement fees
  (`docs/plans/P2-batch-auction.md`), makers' cooperatives — decides
  whether neutrality-by-auditability holds when only one aggregator is
  worth reading. See `docs/plans/adoption-and-thickness.md`.
  **Owner directive (2026-08-21, given with the #5 sign-off):
  distributed, permissionless and censorship-proof is loopmarket's main
  value; several independent aggregators are the deployment floor — a
  single-aggregator steady state is a failure condition, not an
  acceptable optimum — and stronger decentralization of the read path
  (e.g., solvers folding maker feeds themselves by default, with
  manifests as disposable caches) is a mandated investigation before P1
  completes.** Registered as threat T14 (`docs/plans/THREATS.md`).
  **Resolved in shape 2026-09-14** (§4): the read path is the announced
  set folded by the reader (`loop fold`, `Session.fold`), manifests are
  caches audited against the chain's set, and plurality is a deployment
  property. What remains open is who runs the always-on folders that
  make reads fast, and their economics.
- **The announcement-layer spam floor** (THREATS T2 residual). Sub-cent
  registry events make *discovery* spam orders of magnitude cheaper than
  *storage* spam. Admission-by-reference contains it operationally; a principled cost
  floor (stake, fees, proof-of-settled-history for announcement priority)
  is undesigned.

## What this document does not promise

Federation is not decentralized settlement: P1 settlement remains a
single trusted writer per instance, and what it certifies is
re-verification against pinned roots, never delivery of goods. There are
no proofs here — inclusion/absence proofs exist upstream (recordstore
0.16.0) but P1 verifiers still re-execute; `docs/plans/proof-fabric.md`
and P2 own that upgrade. There is no privacy: publication is plaintext,
permanently linkable, content-addressed — see `docs/plans/P4-privacy.md`
before assuming anything can be retracted from the world. Durability is
statistical, not guaranteed: a stamped, pinned, erasure-coded book on a
~4,000-node provider-concentrated network is a well-hedged bet, not a
custody arrangement. Spam defense is a cost floor, not a wall. And
byte-identical convergence is a claim about the fold, not the instant:
two aggregators agree on what both have seen, never on what exists.
