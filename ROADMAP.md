# loopmarket — roadmap

Phased like the sibling projects: each phase has an exit criterion, and a
phase is done when that criterion is met with tests. Keep this file updated
(mark items DONE with a date).

**This file is an index, not a specification.** Each phase below links to its
plan document under [`docs/plans/`](docs/plans/), which holds the decisions,
the measurable gates, the named open problems and the closing "what this
document does not promise" section. Nothing is restated here that lives there.

---

## P0 — the pipeline, in memory and live on Swarm

Goal: uniform offers over an OntoDAG catalogue, a versioned offer book on
recordstore, and a solver finding loops — running end to end.

- [x] The full pipeline in memory (DONE 2026-08-01).
- [x] Live on a real Gnosis-mainnet Bee node (DONE 2026-08-01): catalogue and
      book on Swarm, book head in a signed feed, fills atomic — the gated
      `tests/test_swarm_book.py`.
- [x] One intersection engine (DONE 2026-09): no set arithmetic in loopmarket
      itself, `idx/` retired, candidate generation issues one query not three.

Alpha; interfaces will move.

## P1 — the federated book · [plan](docs/plans/P1-federated-book.md)

Goal: one book per maker under the maker's own feed and signer, folded by an
aggregator that cannot lie about what it folded.

- [x] Federation live (DONE 2026-08-21): per-maker books under their own feeds
      and signers, an `Aggregator` folding them under the U8 admission rules
      into a manifest on its own feed (three roots since 2026-09-12), withdrawal tombstones, and a
      scorched-earth follower reconstructing the cleared world from
      (address, topic) alone — the gated `tests/test_swarm_federation.py`,
      96.5 s on a Bee 2.8.1 node.
- [x] Catalogue from ontodag's `core` pack, and a censoring aggregator
      convicted from its own manifest (DONE 2026-09-04): `audit_manifest`
      with absence proofs, and a solver folding the announced maker books
      itself recovers the honest fold (T14).
- [x] The command line · [plan](docs/plans/cli.md) (DONE 2026-09-12,
      released 0.2.0; live-checked the same day): `loop` in the package,
      ontodag's grammar with two conventions (quantity first, price last)
      and a third on the want side (`+` between parts), names as catalogue
      nodes, last-price memory, the approval block before publish, batch
      scripts replacing the Python demos; drafts, `place`, `handoff`,
      `watch`, `handoffs`. `loop-mcp` still follows it (deferred by Peter).
- [x] Spacetime as catalogue terms (DONE 2026-09-12/13, 0.3.0–0.5.0 ·
      [plan](docs/plans/P1-spacetime-terms.md)): the v3 record without
      `service`/`where` fields, bare geo and time terms, handover
      coordinates matching when one side contains the other, the operator
      form (`transport(...)`, its argument the operator's own want,
      2026-09-13); ontodag #14–#19 asked and landed (0.25.0–0.26.2).
- [x] The circulation solver (DONE 2026-09-13, 0.5.0): composed legs,
      node potentials, the deterministic hunt; clearing re-derives them.
- [x] The read path (DONE 2026-09-14, 0.7.0): the registry event on the
      chain Swarm settles on is the one announcement channel (GSOC dropped
      — `LoopBookRegistry` deployed on Gnosis at
      `0xD4379E494a488411D964BebDb210C0bf628d97af`), `loop announce` /
      `announced` / `fold`, every session folding the announced set under
      U8 itself; a never-folded book is a proven omission
      (`audit_manifest(expected=)`), so aggregators are caches, not
      trusted by agreeing with each other. Live gate passed the same day
      (maker and reader on one machine).
- [x] The read path from a fresh session (DONE 2026-09-18, one machine,
      two sessions sharing nothing but the chain and the Bee node): the
      challenger read the announced set from Gnosis, opened the
      submitter's Swarm clearing book read-only and rebuilt beat 2's
      evidence from it.
- [x] The read path from a second machine (DONE 2026-10-11): a second
      laptop with its own Bee node and nothing but the registry setting
      folded a maker's offer announced on Gnosis from the first, to the
      same book root byte for byte; a reader through the public gateway
      does too (recordstore 0.22.3).
- [x] Installation and the first start (DONE 2026-10-11, 0.17.0 ·
      [plan](docs/plans/cli.md) §16): `install.sh` in one line, `loop
      setup` (the catalogue, loop's own key, the book, postage and the
      announcement, each spend only on a yes), and the `registry` setting
      defaulting to the `LoopBookRegistry` above, so a fresh installation
      reads the announced books.
- [x] The market in a browser · [plan](docs/plans/BROWSER.md): the
      read-only page (DONE 2026-10-12: the announced books folded by
      loopmarket's own `Aggregator` in Pyodide, in Freedom Browser or any
      browser), your offers from it through your own Bee node (DONE
      2026-10-14: make, withdraw, announce), published with 0.18.0 on
      2026-10-15 behind `loopmarket.gwei` and `loopmarket.eth`. Open:
      drafts and the ledger, and publishing from a real Freedom.
- [ ] Two-layer offer authenticity (U8) hardened beyond the demo path:
      detached signatures and fold-time `origin/` records as the plan
      specifies; the detached signature in EIP-712 typed-data form so a
      hardware wallet renders the offer's fields (added 2026-09-11).
- [x] The three upstream asks in [cli.md §11](docs/plans/cli.md), each
      deleting a loopmarket-only behaviour: a public store opener (DONE
      2026-10-10, ontodag 0.31, loopmarket 0.15.0), coordinate input for
      `geo` and relative time in `time(...)` (DONE 2026-10-11, ontodag
      0.32, loopmarket 0.16.0).
- [x] The 2026-10 review's items for loopmarket (DONE 2026-10-10, 0.15.0;
      ontodag's `docs/plans/REVIEW_2026-10.md` §8): the command line split
      by area, durations in ontodag's units, an offer of another ontodag
      major refused, every loop of a clearing book re-checked by the fold,
      v1/v2 offers read and no longer made or matched, the phase gates
      restated, and one candidate engine with the baseline solver kept
      apart.
- [ ] **Before a public launch** (the review's item 17, 2026-10-10): the
      P2 record-format freeze (P3, below). Its other two items passed on
      2026-10-11: announced books folded live from a second machine, and
      ontodag's coordinates for `geo` and relative times in `time(...)`.

## P2 — verifiable clearing

Design 2026-08-07; the record, the solver's objects and the contracts
built 2026-09-13 to 2026-09-19 (0.5.0–0.11.0). What follows is what stands.

**The contracts in use on Gnosis.** The addresses in the dated lines of
this file are those of their day, kept as history; a new `BeatClearing`
names its predecessors, so a cleared offer never clears again.

| contract | address | since |
|---|---|---|
| `LoopBookRegistry` | `0xD4379E494a488411D964BebDb210C0bf628d97af` | 2026-09-14 |
| `BeatClearing` (version pins by major) | `0x4A35ee6e86C266de94134BaD5523A8D7C8fA5cF4` | 2026-10-07 |
| `LegVerifier` | `0x9E5A4D42B406119321C9d2C18A5064029DeFFD2b` | 2026-10-07 |
| `StatementVerifier` | `0xAF3644Ff2eE6608D94c23EFC8F21f1f6218051b2` | 2026-10-07 |
| `SealedBeat` | `0xfC5519dD267c8C398Cd29Fa1B9748078A180B5cE` | 2026-10-07 |
| `LoopEscrow` | `0xddDB7276F705671673F0885aEf93B99b890Eb5A9` | 2026-09-29 |
| factbond `Assertions` (the escrow's resolver) | `0x3c1B4C944398bcc30890d6A6c78f1F9AA2dFe270` | 2026-09-29 |

- [x] **The v4 record** (DONE 2026-09-14, 0.8.0): exact rationals on the
      clearing path — U9 binding — `step` and `min` in place of
      `divisible`, wants of `Parts`, fills naming every give with the
      quantity taken, a versioned loop record.
- [x] **Integer granularity of a give** (DECIDED 2026-09-14): `step`
      replaces the boolean; the stepped clearing regime is the exact one,
      no rounding, since fills take the wants' own quantities.
- [x] **Partial fills and aggregation by quantity** (DONE 2026-09-14,
      0.9.0): a divisible give's remainder stays open under per-loop fill
      keys, U11 catches an oversold give; several gives of one thing add
      up to one want (the six lifters).
- [x] **Clearing prices as node potentials** (DONE 2026-09-13/14): the
      potentials are computed exactly and carried in the loop record —
      public while offers are plaintext (P4 §5 item 4 ruled conditional
      2026-09-14: receipts arrive with sealed offers). The equal
      log-surplus *split* of [P2-clearing-pricing](docs/plans/P2-clearing-pricing.md)
      §2 is not the rule in force: fills clear at the wants' own
      quantities and the potentials are the least feasible ones. Since
      loop record v3 they are found exactly where a leg sums its gives,
      so a loop clears, and states one surplus, in whatever unit a maker
      counts (the 2026-11 review's question 70).
- [x] **The contracts** (DONE 2026-09-15, 0.10.0; decided with Peter the
      same day: an optimistic beat with a structural verifier on chain,
      fills recorded by the contract): `TrieProofVerifier.sol`
      (recordstore's proofs on the EVM, 1.2–1.6 M gas per inclusion under sha256, 1.0–1.2 M under Swarm's BMT addressing since 2026-09-18),
      `LoopVerifier.sol` (one leg's structural half from the anchored root
      and the record bytes, ~3.7 M gas; 6.3 M for a two-part composed leg), `BeatClearing.sol` (one outcome
      per beat with a bond, a challenge window, fills recorded at
      finalization, an arbiter hook for the semantic half) — deployed on
      Gnosis at `0xFD1022636c2f0Cd3bbE5f4e40E0ee33C39654D08`, redeployed 2026-09-18 at `0x1277B4906b6Aab4dF806dd85c5ED980135C12931` with the Swarm-addressing pin, that evening at `0x6614D98e9659ED5f14DdD68c98C7e223a0CA47Bf` with composed wants, and late that evening at `0x6699A442630356fcBB4E0DFbD67c2E6D5550F7Ea` with the v5 record's declared requirements and at `0xe5699BE764CE66209b29D25c22413feffD63433A` with the bond reserved per fill, and on 2026-09-19 at `0x75025e88749963B85c95f2EFB0143D76eA7169B8` with the accepted v5 record; `beat.py`,
      `ChainClearing`, `loop propose` / `finalize`; beat 1 posted live
      and finalized (2026-09-18).
- [x] **Anchored ids versus proofs** (DECIDED 2026-09-15 with the contract
      design): the contract's own fill set is the authority on "unfilled",
      offers are proven under the beat's book root by trie proof; no
      per-offer anchoring is required (P1 §4a stays maker-optional).
- [x] **The sealed-proposal beat** in front of the contract (DONE
      2026-09-18, 0.11.0, the commit-reveal form) · [plan](docs/plans/P2-batch-auction.md)
      §2–§6: `SealedBeat.sol` (fixed cadence, one commitment per solver per
      beat, reveals emitted, the outcome recorded once), `auction.py`
      (numeraire-free score U14, the fairness filter with the baseline as
      reserve bid, deterministic offer-disjoint selection, every revealed
      loop re-derived first), `commit`/`reveal`/`outcome`/`sealed`.
      Deployed on Gnosis at `0xbE1Af10c55dc9969539f5a1de79eD663bdaDDCd5` (redeployed at `0x2014e7D3A097a709c3d27Df67617dcF9879A2A2A`, `0x79493a82F36B9EEABDE974044020F72055Bf4A32` and `0xFB533254050087E384DEB98CAF2be4874Ba7c592` with the v5 clearing contracts); live the same evening
      (commit, reveal, outcome, record; the winner posted and verified from
      a fresh session). Still open there: Shutter
      threshold encryption as the sealing (§3's primary), solver bonds
      through factbond (§8), the endogenous spread leg (§7).
- [x] **Loop selection** (DONE 2026-09-18, 0.11.0) · [plan](docs/plans/P2-loop-selection.md):
      `selection.pack` — the packing over candidate loops under the
      offers' capacities (an indivisible offer or a want once, a divisible
      give shared up to its remainder), exact by branch and bound below
      N\* within a deterministic budget, the greedy beyond, §8's total
      order, the failure prior as a parameter (G3 not yet open); the
      baseline enumerates every simple cycle over the match multigraph
      (`graph.enumerate_cycles`, the §6 recall-gap fix, gate G1 met) and
      packs; the beat selects through the same packer with the fairness
      filter read against displacement. Not built: chains (G4), netting
      (G5), priors from data, cycle cancelling as a species.
- [x] **The `challenge` verb** (DONE 2026-09-18, 0.11.0): the CLI keeps no copy of
      what it posted — a challenger rebuilds the submission from the
      submitter's announced clearing book's loop record and the snapshot
      at the beat's root, hashing to the beat's commitments; re-derives
      every leg off chain (U3) and by the contract's own verifier for free
      (`eth_call` as the contract); sends only what the contract would
      convict; reports the semantic half as the arbiter's and a beat with
      no record as unverifiable. `loop beats` lists the beats. Live the
      same day: beat 2, posted from a Swarm clearing book, convicted and
      cancelled on Gnosis from a fresh session (see the BMT item below);
      the submitter now asks the verifier before paying the bond.
- [x] **The BMT (keccak) variant of the trie verifier** (DONE 2026-09-18,
      hours after the live gate made it the blocker): `SwarmAddress.sol`
      computes Swarm's chunk-tree address on the EVM, `TrieProofVerifier`
      takes the addressing scheme, the beat pins it (`Beat.addressing`),
      and a Swarm-addressed clearing book's beat posts and verifies —
      live that evening: beat 1 on the new contract from a Swarm clearing
      book, *verifies* from a fresh session. Redeployed on Gnosis at `0x1277B4906b6Aab4dF806dd85c5ED980135C12931`. A compact node
      encoding asked upstream (recordstore issue #1) would still cut the
      gas several-fold.
- [x] **Composed wants (`Parts`) verified on chain** (DONE 2026-09-18):
      give i hands over part i's quantity in its unit, one give per part;
      and the want-quantity rule for plain legs (the thing's give, or the
      aggregated gives together, hand over the want's quantity in its
      unit). Redeployed on Gnosis at `0x6614D98e9659ED5f14DdD68c98C7e223a0CA47Bf`; the
      triangle gate passed on it the same hour.
- [ ] A want-side floor (the partial-fill question mirrored).

## P3 — the guarantee fabric · [plan](docs/plans/P3-guarantee-coupling.md)

**Built ahead of its gates**, on Peter's decisions from 2026-09-19: the
escrow, the counterparty gate, registers, arbitrators, notices, cases,
reputation, witness types and items (nine modules, 1,853 lines on
2026-10-10), with their
contracts live on Gnosis, while factbond's Phase-0 simulation and the P2
record-format freeze, the gates the plans set, had not passed. The
review's item 17 (Peter, 2026-10-10) restates them for what they still
guard:

- the **P2 record-format freeze gates a public launch**: no new record
  version once other people's offers are in the books
  ([P4-privacy.md §5](docs/plans/P4-privacy.md) is the checklist); it is
  declared once the review's decided items have landed;
- **factbond's scored Phase-0 run gates selling insurance from a pool**;
  single-insurer cover between named parties on the escrow is not gated by
  it, and the pre-registration is Peter's, made when Phase 0's answer is
  wanted.

- [ ] Witness-edge emission as derived telemetry at settlement
      re-verification; settlement-attached insurance under the indemnity
      principle; the leg-oracle coupling. Design, 2026-08-07.
- [x] Bonds in selection — **admissibility by declaration** (DECIDED and
      built 2026-09-18, released 0.11.0, [P2-loop-selection §4a](docs/plans/P2-loop-selection.md)):
      the v5 record's `requires` (a bond floor, accepted witness types)
      gates matching off chain and verifies on chain; `set bond`,
      `set require_bond`, `set require_cancel`; a bond reserved per fill
      (2026-09-18, Peter). Who receives a slashed bond: the working
      doctrine of [P3 §3a](docs/plans/P3-guarantee-coupling.md) (obligations
      stand, the floor is liquidated damages, cancelling is cheaper than a
      no-show, the solver repairs first). Open beneath it: the escrow that
      holds a declared bond, the cancellation and repair records, a
      history requirement (U12).

- [x] The crypto escrow (medium term) · [plan §5a](docs/plans/P3-release-and-reclearing.md)
      — the record for it (§5d) accepted and built 2026-09-19, **the
      contract the same day** (`contracts/LoopEscrow.sol`, `escrow.py`,
      `loop deposit`): a smart contract as a maker — signs by state, takes
      no personal tokens, its holding a condition on the giver's give, not
      a leg; deposit behind the offer id, reservation per fill at
      clearing, settled by timeout or the parties' own acts (quiet,
      countersigned, cancelled at the ladder), a contested claim resolved
      by the resolver fixed at clearing — **custody here, adjudication in
      factbond** (§5e, Peter, 2026-09-19: a ruling or a timeout, one
      level, the agreed arbiter the top rung of factbond's ladder);
      withdrawal after notice; the wanter names the durable asset
      categories she accepts with her own prices, conversion once at
      clearing. Deployed on Gnosis 2026-09-19 at
      `0x7bee68244f2Bc2d67F21E5ae2eE7696Afca9c55F`; live gate the same day
      (0.11.0).
- [x] The gate consults the chain's holding (`meets(held=)`, 2026-09-19)
      and `loop finalize` reserves per fill from the loop record
      (`escrow.reservations_for`) with the clearing key.
- [ ] `BeatClearing` reserving from the contract itself at finalization
      (the contract would need the leg's wanter, window, resolver and
      ladder decoded on chain; today the clearing key sends them), and the
      verifier holding the clearing to those numbers.
- [x] factbond as the resolver: its assertion contract's consumer edge
      (`hold`/`resolve` on a subject hash, factbond's
      `loopmarket-coupling.md` §3b) takes the resolver's address; the
      escrow does not change. **Live on Gnosis since 2026-09-19** (0.12.0:
      a claim on beat 2's reservation certified by timeout and paid through
      the escrow); this line was stale until 2026-09-25. The repair
      supersession (a cancellation a re-clearing replaced pays nothing)
      lives in §3's superseding records. factbond's contract changed on
      2026-09-28 and awaits its redeploy, which the escrow's one redeploy
      below names; what changed is factbond's
      [roadmap](https://github.com/petfold/factbond/blob/main/ROADMAP.md).
      The cross-repo gate, `test_factbond_as_the_resolver`, runs against
      factbond's current source.
- [ ] Release prices and re-clearing · [plan](docs/plans/P3-release-and-reclearing.md)
      (direction, 2026-09-18): the required floor as the maker's true
      neutral point, permissionless cancellation at that price, cancel-and-
      replace as one transaction; first the Pareto re-match (superseding
      loop records, a superseding beat within the window), then payments
      through the escrow.

- [ ] **Physical escrow — end of the roadmap:** custodians of goods,
      escrow agents with fees on their own scale, agents that can themselves
      fail (the recursion), deferred by Peter 2026-09-18.

## P3b — credentials, cover and options · [plan](docs/plans/credentials-cover-and-options.md)

Decided 2026-09-25 with the assurance drafts; the cross-repository plan
carries the decisions, three design documents carry the detail, and
`commercial-practice-review.md` is the record they were checked against.
Nothing here blocks P3's open items; the sequencing is the plan's §6,
refined by the development sequence of 2026-09-25 and amended below.

**Order of work (amended 2026-09-29).** The development sequence ran
Track E (E1–E3) beside R1 as independent. They are not wholly independent:
E2's matched claim period and accepted-resolver check read v6 fields
(`claim_max`, `requires.resolvers`), and E3's one escrow redeploy should
name factbond's redeployed `Assertions`. Hence:

1. **E1** — `LoopEscrow`'s four acts and the claim read at `hold`
   (THREATS T18). DONE 2026-09-28, local EVM.
2. **R1** — the v6 record, one bump (`counterparty-gate.md` §1,
   `options-and-cover.md` §2). DONE 2026-09-29: the shapes, `Statement`,
   `requires.claim_period` beside the decided fields, the new requirements
   failing closed until R4 and options until C2.
3. **E2** on v6 — the claim period matched per leg (`claim_max` against
   the want's ask, the catalogue's default and cap), the accepted-resolver
   check in `reservations_for`, `min_challenge`/`min_ruling` from the claim
   class's rule; `claim_only` from `insure` waits for C5's grammar.
   DONE 2026-09-29 but for the catalogue's per-category default and cap
   (no catalogue carries them yet; `escrow_claim` stands in) and the claim
   class's rule (the windows are settings until a policy record is read):
   per-leg claim period, resolver by key in `meets` and at clearing,
   never a party (also on chain, in the source), cover by a catalogue
   category under `insure`, the CLI settings.
4. **factbond: isolate consumer reverts, then redeploy** (factbond's
   roadmap): a consumer that reverts in `resolve` must not strand a case
   and its stakes (T18's residual), fixed before the address loopmarket
   pins is fixed. DONE 2026-09-29: `0x3c1B4C944398bcc30890d6A6c78f1F9AA2dFe270`.
5. **E3** — the one `LoopEscrow` redeploy on Gnosis, naming factbond's new
   address; live gate: a `claimOnly` reservation, a split, an extension,
   and a stranger's claim refused at `hold`. DONE 2026-09-29: `0xA49Cc9F9dab95aAB7093F138A084027ef66dD936`,
   the gate passed live (`scripts/gate_escrow.py`); the old pair
   (`0x299CE4…69Bf` with `0xfa6f…BF99`) is out of the config and keeps its
   history.
6. **R2–R4 with hansa A0** — Milestone M1, the dentist case in memory.
   R2 (the `cred/` sidecar and its fold rule) DONE 2026-09-29; R3a (registers,
   the `register` role, `register_roots`, loop record v2) DONE the same day;
   R4 (the gate, the dentist case in memory, every failing step listed) DONE
   the same night in the solo form — the practice form's door binding is R7's.
   **Milestone M1 met 2026-09-29** in that form: hansa A0 (the attester adapter,
   possession and photo at the door) produces the statement, loopmarket's gate
   passes and the loop clears; revoked in the attester's register, refused
   (hansa `tests/test_a0.py`). Next in Track G: R5 (root sequence), R6
   (`notice/` with the cure deadline), R7 (the door's witness types). R6's
   sidecars DONE 2026-09-29 (`notice.py`; the watch integration remains);
   R7 DONE the same night (`witness.py`: possession, photo-match, door levels,
   the settlement check). R5 (the root sequence and its consistency proofs)
   DONE 2026-09-29 off chain as option A (Peter): recordstore gained
   extension proofs over monotone prefixes and a verifiable feed history
   (signed updates, equivocation proofs; released as recordstore 0.21.0 the
   same day, loopmarket's pin), every register root names its
   predecessor and must extend it on `revoked/`, and clearing reading a
   register's feed tip refuses what a newer root says; the on-chain fraud
   proof goes with R3b's chain half.
7. **Track O in memory** — C1–C3 (options: the `option` head, holds in
   registry and clearing, solver awareness) DONE 2026-09-29; D4
   (argument-only operators and `requires.legs`) DONE the same night; I1–I2
   (items on the prefix stopgap, the per-maker claim) DONE too; next the
   inspection rules E1/E2 (certificate-final, independence), C7's CLI verbs
   (built 2026-09-29 but `examples/apartment.loop`, which needs an id-free
   way to name an offer in a script), then the one clearing-contract
   redeploy (C4 + I3 + R3b) — **built 2026-09-29 on a local EVM**
   (`tests/test_beat_v6.py`: holds on chain with the holder, the non-holder
   convicted and the holder's exercise verifying and consuming the hold;
   item claims committed and raced at finalize; register pins and
   statements, a revoked statement convicted — M2's chain half) and
   **deployed on Gnosis the same day** (`BeatClearing` `0x8beD…72BC`,
   `LegVerifier` `0x1f6D…5B13`, `StatementVerifier` `0x2BC0…82CF`, SealedBeat
   `0x107e…2d38`; `0xaF1BBE…691e` retired to it), the live gate passing in
   all four phases: both beats verify from a fresh session, the forged
   post-revocation beat is convicted, the hold and item claim are recorded
   at finalize, a non-holder's exercise is convicted, and the holder's
   clears, filling the flat once and using the hold up.
8. **C5 stage 1 — cover paid by the escrow** DONE 2026-09-29: the covered
   period as the reservation's window, and the deductible on the deposit
   (Peter), a v7 record; the escrow and the clearing trio redeployed the
   same evening (`LoopEscrow` `0x3936…F3f2`, `BeatClearing` `0xC475…11d4`)
   and gated live. **Stage 2, D-2** (assignment and netting, Peter's taxi
   case) DONE the same night in the escrow, as D3's consequences put it
   (`covers`: the cover's claim opens only after the covered reservation is
   assigned to the insurer; the payout nets what it already paid her),
   redeployed at `0xddDB…b5A9` and gated live (`scripts/gate_cover.py`).
   Open for M4: D-1 (a false presentation reduces the payout — ruled
   2026-10-01 as final-offer arbitration in factbond, not yet built) and
   D-3's doctrine (factbond's
   adjudicators; its structural half holds).
9. **Also built 2026-09-29, outside the sequence** (Peter's calls through
   the day): options made easy (a suggested window and premium, `options
   on`, the demand signal, `option --for`), several options exercised as
   one composed want, the CLI's `options` renamed `holds`, money on each
   maker's own scale with no default price (`default_asset`), possession as
   the door's default (THREATS T19), and — as direction — arbitrators as
   credentialed roles (`counterparty-gate.md` §7a).
10. **Next, in order (2026-09-29 night):** ~~arbitrator acceptance by property
   (accreditation under a trust root, the resolver's deposit floor, a
   clean record; a give's own acceptance, the clearing choosing a resolver
   both admit)~~ **built the same night** (`arbitrators.py`, off chain, no
   record change; three readings for Peter in `counterparty-gate.md` §7a —
   the accreditation's category fixed by the role, freshness by the newest
   root, a clean record that must cover its look-back — and THREATS T20,
   the rung deposit withdrawable after clearing, asked of factbond); ~~C6's CLI verbs for the escrow's acts (`assign`, `settle`,
   `extend-claim`, `collect`)~~ **built the same night**, with
   `reservations`, `countersign` and `cancel`; ~~R6's `watch` re-check with a `notice` verb~~ **built the same
   night** (with `cure`, and the CLI reading registers — `set registers`
   and the `register` role — for every gate it builds);
   the inspection rules — ~~independence (E2)~~ **built the same night**
   (`matching.independence_faults`, at clearing and in the solver);
   certificate-final (E1) **ruled 2026-10-01, recorded and not built**: the
   inspection's catalogue category says what it certifies, a
   `certificate-final` marker makes it final, the report travels as the
   inspection leg's handoff, the routing is doctrine in factbond's
   evidence policy (`items-and-ownership.md` §3). Also built that night:
   C7's `cred` and `register` verbs and `require_credentials` (the dentist
   case from the command line), and I4, the title register's transfer as
   the witness (`registry-transfer(ID)`, the register named in the type —
   ruled to stand, 2026-10-01). Waiting on Peter: ~~D-1's mechanism~~ (ruled
   2026-10-01: final-offer arbitration, recorded in factbond, built with
   its next redeploy), ~~the
   named final rung~~ (ruled 2026-10-01: the stand-in stays, labelled
   test-only; the first real one a multisig of named independent people
   when real money arrives), ~~`examples/apartment.loop`'s naming~~ (ruled 2026-10-01: local labels,
   `cli.md` §15), ~~E1's spelling~~ (ruled 2026-10-01), ~~K1~~ (built
   2026-10-01 on the `k1-identifier` branches of ontodag and loopmarket,
   merged when ontodag's `swarm-sharing` is released). **Also 2026-10-01
   (Peter):** the default resolver is one named arbitrator both sides
   accept, final — built the same day (approval-block notes, contact cards, the
   case channel `loop claim`/`answer`/`hold`/`rule`, the personal view `loop
   arbitrators`; `counterparty-gate.md` §7a); factbond's bonded ladder is
   the option.

- [x] **The counterparty gate** · [design](docs/plans/counterparty-gate.md)
      (R1–R7 DONE 2026-09-29, the list above; R3b's chain half with the
      clearing redeploy of that day) — v6 `requires.counterparty` (category, kinds, deposit floor, trust
      roots, maximum root age), `requires.legs`, `requires.resolvers`; one
      statement shape in a `cred/` sidecar with its own fold rule;
      registers as separately rooted transparency logs under a `register`
      role, pinned per proposal in `register_roots` (proposal, loop record,
      `Beat`); `verifyAbsence` and consistency proofs on the leg path;
      `notice/` with a cure deadline as rung zero of every claim on a
      reservation (a dispute of a live factbond assertion takes none, since
      the dispute is the notice and the asserter's concession its cheap
      ending: factbond, 2026-09-28); the door
      scale and issuance sources as witness types through the roster; the
      rejection record enumerating every failing step. R1–R7.
- [x] **Options and cover** · [design](docs/plans/options-and-cover.md)
      (C1–C7 DONE 2026-09-29, the list above; open: D-1, a false
      presentation reducing the payout, which is factbond's to build, and
      pooled cover, below) — v6 `underlying`, `exercise`, `claim_max`; `option/<P>/<loop>` records
      under the cancellation ladder; `operator-argument` and composed
      cover; `claimOnly` reservations released only by ruling or
      two-signature settlement; `assign` to any key, `settle(split)`,
      `extendClaim`; the insured asserts the trigger, presentation,
      assignment before payout, netting, the indemnity rule. C1–C7.
      *When pooled cover is taken up* (2026-10-01; the mutual itself
      deferred, factbond M5): one deposit backing many policies — today a
      deposit sits behind one offer and a cover give is taken whole by one
      leg, so each policy is its own offer with its own deposit. A mutual
      plugs in as a maker on the existing interfaces, its rules its own
      code; a reference mutual is hansa's (CHARTER §E′).
- [ ] **Items** · [design](docs/plans/items-and-ownership.md) (I1–I4
      DONE 2026-09-29, the list above, on the prefix-kind stopgap; open:
      I5, the inspection history, I6, lots and recall, and the
      certificate-final inspection, ruled 2026-10-01) — `item(h)`
      on ontodag's identifier kind (an upstream ask); the per-maker rule;
      item claims as a clearing keyspace; certificate-final and independent
      `inspect` legs; `registry-transfer` at settlement; priced exclusivity
      in the bump after v6. I1–I6.
- [x] **Small escrow changes first** (plan §6 step 2): `claimOnly`,
      `assign`, `settle(split)`, `extendClaim`, per-leg claim seconds, the
      accepted-resolver check at `reserve`. **The contract half built
      2026-09-28 (E1)**, local EVM only: the four acts; the claim read in
      `hold` — only the wanter's, naming the giver, within the reservation
      and its least windows, one at a time; a retraction reopens; a close
      after the parties settled moves nothing; refused payouts credited for
      `collect` (THREATS T18: before, anyone could void a
      factbond-resolved reservation by asserting and retracting).
      **Per-leg claim seconds and the accepted-resolver check**, which
      read v6's `claim_max` and `requires.resolvers`, DONE 2026-09-29 (E2,
      item 3 above, but for the catalogue's per-category default and cap),
      and the one redeploy paired with factbond's the same day (E3, item
      5).

## P4 — staged privacy · [plan](docs/plans/P4-privacy.md)

- [ ] Tier 1, with zero new cryptography: mixnet transport, Shutter-sealed
      bodies and submissions, adaptive k-enforced coarsening. Tiers 2 and 3
      follow. Design, 2026-08-07.

---

## Later — interfaces

- [ ] **DEX interfaces, Ethereum ecosystem first** (Peter, 2026-09-18):
      a DEX pool as an **exchange operator** — the denomination-moving
      operator of [P2-loop-selection §10](docs/plans/P2-loop-selection.md)
      beside transport (place) and storage (time) — that is a loopmarket
      maker by the contract-maker rule (signs by state), its standing give
      `exchange(from(A) to(B))` at the pool's rate, reposted each beat so
      pricing quantizes to the beat; needs the operator machinery to derive
      an output *quantity and denomination* from a rate, where today it
      derives a place or a time. The other direction — loopmarket books read
      as intents by external solvers — is the open order struct of
      [P2-batch-auction §3](docs/plans/P2-batch-auction.md). Other chains
      once the (chain-agnostic) contracts are deployed there; non-EVM later.
      Framing in [adoption-and-thickness.md](docs/plans/adoption-and-thickness.md).

## Cross-cutting plans

Not phases — they constrain every phase, and each is at design as of
2026-08-07:

- [ ] [Adoption and thickness](docs/plans/adoption-and-thickness.md) —
      vertical selection, and how a market gets thick enough to clear.
- [ ] [Catalogue bootstrap](docs/plans/catalogue-bootstrap.md) — the seed set.
- [ ] [OntoDAG coupling](docs/plans/ontodag-coupling.md) — what loopmarket
      may rely on in ontodag's contract.
- [x] [Proof fabric](docs/plans/proof-fabric.md) — recordstore's canonical
      roots as the substrate for proofs: the on-chain half built 2026-09-15
      (`TrieProofVerifier.sol`, measured gas in §1); the doctrine fork
      (certificates versus U3 re-derivation) resolved in shape the same
      day — structural half on chain, semantic half optimistic.
- [ ] [Threats](docs/plans/THREATS.md) — T1–T21; design 2026-08-07 with
      dated edits 2026-08-21, 2026-09-25 (T15 register liveness, T16
      puppet third parties), 2026-09-28 and 2026-09-29 (T17 to T20) and
      2026-11-27 (T21, a clearing book's own date). T14 is closed in P1
      above.
- [ ] [Commercial practice review](docs/plans/commercial-practice-review.md)
      — the plan read against what merchants, private courts and mutuals
      converged on; entered 2026-09-25, its amendments decided the same day.

## Invariants

U1–U7, U9 (exact rationals, since 2026-09-14) and U11 (loop atomicity,
since 2026-08-20) are binding and live in [`CLAUDE.md`](CLAUDE.md). **U8,
U10, U12–U14 are planned**: specified in the plan documents that motivate
them and summarized in `ARCHITECTURE.md` §11, they become binding
invariants only as the code that honours them lands (U10's pin checks run
in clearing and on chain already; its enforcement entry waits for the
proofs to be demanded, not merely verified). U12 is settled as a rule
already: cleared loops count, delivery never adds credit.
