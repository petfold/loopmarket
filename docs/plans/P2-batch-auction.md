# loopmarket — the batch auction (P2)

Status: design, 2026-08-07. Decided here: fixed-cadence beats with a
cancellation cutoff pinning the book root; sealed proposals (Shutter on
Gnosis, commit-reveal fallback); numeraire-free scoring (U14); the CIP-67
fairness filter generalized from directed token pairs to cycles; exact-ILP
winner selection with a greedy fallback and a lexicographic tie-break
extending U6; marginal-contribution rewards capped by the solver's own
generated fees plus a weekly consistency pool; the deterministic baseline as
permanent reserve bid, *preconditioned* on the ExchangeGraph recall gap;
permissionless solver entry bonded through the factbond pool; per-leg
external-asset fees under the wash-loop inequality (U13). Open here: beat
length, fairness-filter gaming materiality, null-reference edge cases,
consistency-pool sybils, fee incidence. Everything below was written
before its code (decided 2026-08). **Built 2026-09-18 (0.11.0)**: §2 to §6
in the commit-reveal form (`SealedBeat.sol`, `auction.py`: the cadence,
one commitment per solver per beat, the numeraire-free score, the fairness
filter with the baseline as reserve bid, the offer-disjoint selection).
Not built: Shutter as the sealing, solver bonds, the spread leg. Of the three moves that awaited
discussion-agenda sign-off, two were **ratified 2026-08-21 (agenda item
3)**: `per_node_ok` superseded as policy (touches U3's checklist) and the
baseline's promotion to reserve bid (changes U6's meaning) — the owner
additionally requiring the recall-gap **fix**, not the document-only
fallback, as the promotion's precondition. Agenda item 4 was decided
2026-08-21: **no protocol fees** — §9 carries the ruling, §7's
fee-funded reward machinery is struck accordingly.

This document specifies the **beat**: the per-interval sealed-proposal
auction replacing `MockSettlement`'s first-valid-wins — who may propose,
what a proposal is worth, who wins, what discovery earns, and why colluding
or self-dealing does not pay. It consumes two things it does not own:
`P2-loop-selection.md` owns the optimization inside winner selection
(packing, chains, failure-aware objective, the recall-gap defect gating §8);
`P2-clearing-pricing.md` owns what winning legs pay (equal log-surplus
split, uniform directional clearing). Threats T1/T3 live in full in
`THREATS.md`; solver-bond plumbing is `P3-guarantee-coupling.md` and
factbond's `../../../factbond/docs/plans/loopmarket-coupling.md`.

## 1. Why a beat at all

`MockSettlement` is first-valid-wins: whoever reaches settlement first with
a valid proposal takes the loop. That is Budish–Cramton–Shim's continuous
serial processing, whose equilibrium is known — a latency arms race, sniped
stale quotes, rents to speed rather than discovery; their remedy is
discrete-time uniform-price sealed-bid batch auctions at frequent intervals,
sealed bids essential (otherwise the batch recreates the race). Penumbra
runs the shape in production (per-block batches at a uniform clearing
price, identities shielded — its designed flow encryption is unshipped,
so amounts are revealed; `P4-privacy.md` §7); CoW Protocol is where the
incentive engineering got tested at scale (USD 3.7 billion in October
2024, arXiv:2408.12225v2; on DefiLlama a peak of 12.7 billion in August
2025, and about 3 billion in the 30 days to 2026-10-29), and this design
adopts its mechanism wherever loopmarket's structure permits.

The beat is explicitly *not* for thickness: dynamic-matching theory
(Ashlagi et al., arXiv:1301.3509; the Akbarpour–Li–Gharan JPE 2020 line)
finds batching gains modest unless the market is thin and agents patient —
thin verticals get deliberately longer pooled runs, an adoption decision
(`adoption-and-thickness.md`), not an auction one. Beats are short; they
exist for proposal competition, sealed submission, and deterministic
tie-breaking. The cutoff-calendar precedent is the clearing world: AJPES's
compulsory monthly multilateral set-off has run ~three decades on a fixed
cutoff-and-window discipline, and Cycles (arXiv:2507.22309) clears at
periodic epochs with a cancellation cutoff before the solve, mid-batch
intents rolling to the next epoch. Keep the discipline, shrink the period.

## 2. Beat mechanics

Four phases (decided 2026-08, lands with P2):

1. **Open.** Offers and withdrawal tombstones (`P1-federated-book.md`)
   accumulate as always.
2. **Cutoff.** The beat's book root is pinned. Every proposal must pin
   exactly the tuple of U10 — "load-bearing pins {book_root, ontology_root,
   REGISTRY_VERSION, CONTRACT_VERSION}, verifiers refuse on mismatch or
   absence." Offers and cancellations after cutoff roll to the next beat,
   Cycles-style; nothing cancels mid-solve, so a solver's snapshot (U4) and
   the verifier's book are the same object all beat.
3. **Solve.** Solvers submit sealed proposals (§3) until the deadline; the
   deterministic baseline's proposals are computed by every replica from
   the pinned root and enter the beat unconditionally.
4. **Reveal, filter, select, settle.** Proposals decrypt; the fairness
   filter (§5) discards; winner selection (§6) packs; settlement re-derives
   every winning leg from scratch (U3, unchanged) and commits all fills
   under one root. A hard settlement deadline follows CoW's convention
   (3 blocks on Gnosis in CoW's auctions); winning and missing it is §7's
   `missingScore` event and decays the solver's successRate standing.

**Built 2026-09-15, the optimistic shape (decided with Peter the same
day): `contracts/BeatClearing.sol`.** One outcome per beat: the submitter
posts the beat's pins, the keccak of every leg, the fills the legs imply
and the potentials, with a bond; during a window of `windowBlocks` anyone
re-verifies one leg on chain by supplying its full data — checked against
the committed hash, then `LoopVerifier` — and a leg that fails cancels the
beat and pays the bond to the challenger, while an out-of-gas
verification is a refusal, never a conviction; after the window anyone
finalizes and the contract records the fills exactly, so the chain is the
authority on what is filled (`filled(offer)` as `n/d`). The semantic half
— does the give fit the want — is the arbiter's: an address (factbond's
adjudication, P3) that may cancel within the window. Measured on a local
EVM: submit 0.57 M gas (two legs, four fills), a challenge that
re-verifies one leg 3.7 M, finalize 0.28 M. The sealed-proposal and
scoring machinery of §3–§7 sits *in front of* this contract and is not
built; today one submitter posts one outcome. `tests/test_beat_clearing.py`.
**Deployed 2026-09-15 on Gnosis at `0xFD1022636c2f0Cd3bbE5f4e40E0ee33C39654D08`** (bond 0.01 xDAI, window 720
blocks ≈ one hour, arbiter the deployer's key until factbond's
adjudication): `loop set beat chain:https://rpc.gnosischain.com@0xFD1022636c2f0Cd3bbE5f4e40E0ee33C39654D08`; **redeployed 2026-09-18 at `0x1277B4906b6Aab4dF806dd85c5ED980135C12931`** (the pins carry the root's addressing scheme).
**Live gate the same day:** a pinned catalogue in a record store, three
makers' local books announced through a file registry, and `loop propose`
cleared the triangle into the solver's clearing book and posted it as
beat 1 — six fills, the key as submitter — in five seconds; the contract
read it back, and after the window `loop finalize 1` recorded the six
fills on chain (2026-09-18, 383 k gas), the bond returning. **The
challenger, built 2026-09-18** (`loop challenge BEAT [LEG] [--check]
[--book SPEC]`, `loop beats`): the CLI keeps no copy of what it posted —
the book is the channel — so a challenger reads the beat's pins and
commitments from the contract, finds the `loop/` record in the
submitter's announced clearing book (the beat's `msg.sender` is the
announcing key), rebuilds the submission from the record and the snapshot
at the beat's root and requires it to hash to exactly the commitments,
re-derives every leg off chain with the clearing checklist and puts each
to the contract's own verifier through `eth_call` sent as the contract
(free), and sends the challenge only for a leg the contract would
convict. The semantic half is reported as the arbiter's and costs no gas;
a beat with no record anywhere is reported as unverifiable — the
publication gap of `proof-fabric.md`'s open problem, which the bond alone
deters until Swarm's storer receipts can be demanded. **Live the same
day:** the clearing session on a Swarm feed, announced on Gnosis as
`clearing`, posted the triangle as beat 2; a fresh session found the
record through the announcement, read it from Swarm, held every leg off
chain and heard "node hash mismatch" from the contract on each — the
Swarm-addressed book's BMT proofs against the sha256 verifier — and,
given a key, cancelled the beat and took the bond in 24 s. Consequence
built the same day: `ChainClearing` runs the contract's verifier on every
leg (free) before paying a bond and refuses what it would convict. **The
BMT verifier followed the same day** (`SwarmAddress.sol`; the beat pins
its root's addressing scheme) and the contract was redeployed at
`0x1277B4906b6Aab4dF806dd85c5ED980135C12931`, so a Swarm clearing book's beat verifies — live
that evening: beat 1 on the new contract, *verifies* from a fresh session.
Composed wants followed the same evening (`LoopVerifier` reads `Parts`;
redeployed at `0x6614D98e9659ED5f14DdD68c98C7e223a0CA47Bf`, the triangle gate passing on it
the same hour). What is not built: the
sealed-proposal beat in front of the contract.

**Built 2026-09-18 evening, the commit-reveal form: `contracts/SealedBeat.sol`
and `src/loopmarket/auction.py`.** Beats on a fixed cadence (`period`,
`commitBlocks`), one commitment per solver per beat, reveals emitted, the
outcome recorded once (a divergent record a `Disputed` event); a proposal
is a bundle of loop records pinning one root; `outcome` re-derives every
revealed loop (U3), adds the baseline as reserve bid (§8), applies §5's
filter and §6's selection, posts winners to `BeatClearing` loop by loop
and records `auction/<beat>` in the clearing book. Deployed on Gnosis at
`0xbE1Af10c55dc9969539f5a1de79eD663bdaDDCd5` (240-block beats, 120 to commit, outcomes to `0x6614D98e9659ED5f14DdD68c98C7e223a0CA47Bf`); redeployed late that evening at `0x2014e7D3A097a709c3d27Df67617dcF9879A2A2A` with the v5 clearing contract `0x6699A442630356fcBB4E0DFbD67c2E6D5550F7Ea`, again at `0x79493a82F36B9EEABDE974044020F72055Bf4A32` with `0xe5699BE764CE66209b29D25c22413feffD63433A` (the bond reserved per fill), and on 2026-09-19 at `0xFB533254050087E384DEB98CAF2be4874Ba7c592` with `0x75025e88749963B85c95f2EFB0143D76eA7169B8` (the accepted v5 record). The
beat's root is the outcome submitter's fold — proposals pinning another
root are rejected; anchoring the cutoff root to a block is the
publication open problem of `proof-fabric.md`. Live the same evening on
its third beat: commit, reveal, outcome and record from a Swarm clearing
book, the winner posted to `BeatClearing` and *verifies* from a fresh
session — after the first two beats taught that the fold must be computed
under the book's addressing and that the chain's fills are the authority
the hunt and the checklist subtract. Not built: Shutter (§3's primary),
bonds (§8), the spread leg (§7).

## 3. Sealed proposals

A loop proposal is fully specified by offer ids and rates: once visible it
is free to copy, while discovering it cost real search — the free-riding
problem Paradigm's intent-risks analysis names for permissionless intent
pools (executors are disincentivized to gossip intents onward; "intents
disappear into the dark forest"). Production answers: CoW keeps bids
private to a trusted autopilot until close; UniswapX grants the winning
quoter a brief exclusive fill window; Penumbra shields identities (its
full flow encryption remains unshipped). Loopmarket has no
autopilot and wants none — one verifier, many solvers, no privileged
observer — so the answer is encryption. **Primary: Shutter threshold
encryption** — live on Gnosis since July 2024 (shutterized mempool), with
the Shutter API (March 2025) exposing encrypt-to-the-future as a service;
proposals encrypt to the beat's decryption epoch, nobody reads them before
the deadline, and decryption needs no per-solver reveal action.
**Fallback: commit-reveal** — hash-commit before the deadline, reveal
after, non-reveal penalized against bond and successRate; strictly worse (a
withheld reveal is a free option on others' reveals), kept only for
environments without a keyper set.

Rejected: a trusted auctioneer (CoW's autopilot shape) — it works, but is a
censorship point the rest of the architecture exists to avoid; and
exclusivity windows alone — they protect the quoter, not the beat, and
reintroduce latency competition. Sealed submission composes with
`P4-privacy.md` Tier 1, which uses the same Shutter machinery for offer
bodies; this document requires it only for proposals.

One further decision rides on the proposal format (the ERC-7683 lesson —
intent systems interoperate on the order struct and compete on
execution): the `LoopProposal` and fill record structs, once frozen
(v2 bump + this beat design), are published as the open interface
third-party solvers and future books build against — solvers compete on
discovery, never on private knowledge of the struct.

## 4. Scoring without a numeraire (U14)

CoW scores in a common numeraire — surplus converted to ETH via "native
prices," COW payouts converted at 24-hour-averaged Dune prices specifically
to blunt reference-price manipulation. That works because deep external ETH
markets anchor the reference. Loopmarket has no anchor *by construction*:
personal tokens price only inside their loop, and no external market for
them exists or should. Importing "convert to a reference asset" imports
CoW's native-price manipulation surface without CoW's liquid anchors — a
solver who can nudge any leg denomination's reference price can mint score.
Hence U14, quoted exactly: **"numeraire-free scoring."**

The score of a candidate outcome (a set of offer-disjoint winning loops) is
its total log surplus: Σ over winning loops of log Π(rates) — dimensionless
and invariant under re-denomination of any personal token, since each
maker's unit appears once above and once below the line within its own loop
and cancels. Per-offer shares of that headroom (as the equal log-surplus
split of `P2-clearing-pricing.md` distributes them) are what §5's
fairness floor compares. Failure-aware weighting (expected settled surplus)
belongs to the objective in `P2-loop-selection.md`.

## 5. The fairness filter, generalized to cycles

CoW's CIP-67 fair combinatorial auction (live since mid-2025) exists because
single-winner batching caused surplus shifting and cross-subsidization, and
policing it ex post via EBBO was "significant operational overhead and a
centralization factor." Its rules: per directed token pair, a **reference
outcome** = the best single-pair bid; any batched bid delivering some pair
less than its reference is discarded before winner selection — batching
happens only if every group benefits. The theory (Canidio and Henneke,
arXiv:2408.12225) frames this as cooperative-game fairness against an
*endogenous* reference and proves the trade-off: "stronger fairness
guarantees come at the expense of the market value of the assets
delivered." Loopmarket generalizes from pairs to cycles (decided 2026-08,
lands with P2):

- **Per-offer reference outcome** = the best standalone proposal through
  that offer among the beat's submissions — its best 2-cycle (direct
  barter) or best simple cycle — *always including the deterministic
  baseline's proposals*. Including the baseline is load-bearing: it stops
  solvers collectively withholding standalone bids to deflate references,
  because the free replica-computable solution is always in the reference
  set. An offer no submission reaches standalone has reference = no-trade.
- **Filter**: any proposal whose settlement would give some participating
  offer a worse outcome than its reference is discarded before selection.
  A k-leg loop wins only if every member does at least as well as going alone.

Two consequences. First, `per_node_ok` is **kept as arithmetic fact,
superseded as policy**: the arithmetic stays (a loop whose indivisible legs
cannot cancel is infeasible; U3's re-verification refuses it forever), but
as the *fairness* story it is subsumed — per-node adequacy is the
degenerate case of "no offer does worse than its reference," since a maker
left net-negative does worse than not trading. This touches U3's checklist
(step 3 of `MockSettlement.submit`); ratified by owner sign-off 2026-08-21
(agenda item 3). Settlement enforces both until the fairness filter lands
with P2 — the arithmetic gate stays forever, only the policy role
transfers. Second, ex-post best-execution policing
is not built at all: CoW needed a whole EBBO apparatus (reference routes
for 2–3k orders in under a second, penalties for slippage solvers don't
control, a 72-hour reimburse window) because fairness lived outside winner
selection. The deterministic baseline is loopmarket's free EBBO oracle —
every replica computes the canonical reference score from the pinned root,
so "did the winners beat the obvious solution" is verifiable by anyone.

**Capacity refinement, 2026-09-18 (built with selection).** An offer's
reference is read against *displacement*: a better loop through a
divisible give is the give's alternative only if the two cannot both
clear within what is left of it — a give with room for both trades is not
made worse off by the second, it clears more at its own price. Wants and
indivisible offers compete as before. `auction.fairness_filter(capacity=)`.

**References are nominal (noted 2026-09-18).** An offer's reference is the
best *nominal* gain any candidate offers it; performance risk — the
counterparty's bond, its delivered history — does not enter, so the
filter protects nominal outcomes and a lemons leg at the best rate sets
the reference. Whether references become *expected* outcomes is
`P2-loop-selection.md` §4a's open decision.

## 6. Winner selection

Selection consumes the packing problem of `P2-loop-selection.md`
(offer-disjoint cycle packing; chains when they land). The regime split
follows CoW's empirical fact that ~94% of batches have ≤3 orders — real
combinatorial interaction is sparse, so exactness is affordable where it
matters: **exact ILP for small beats, greedy over surviving offer-disjoint
proposals** for large ones. Greedy selection is approximate, which makes a
winner's marginal contribution (§7) possibly negative; adopt CoW's patch
verbatim — referenceScore_i = min(winning score, counterfactual score),
and if the reward is still negative, re-run selection without solver i.

Determinism: ties break lexicographically by loop_id, then proposal hash,
extending U6 from single-solver replay to batch settlement — same beat
inputs (pinned tuple + revealed proposals) ⇒ same winners on every replica.
Deliberately ahead of Cycles, whose min-cost-flow optimum "is not unique"
with tie-breaking punted to governance (arXiv:2507.22309); loopmarket's
audits need byte-identical replay, not a committee.

**One clearing commit per beat; conflicts are selection's job, not the
block's (made explicit 2026-09-10).** Two proposals that share an offer
are competing candidates for the packing above, never two clearing
transactions. The beat's outcome reaches the chain as one transaction,
so nothing inside a block can conflict with it, and because selection is
deterministic any honest submitter of the beat produces the same
content; the contract accepts one outcome per beat. Contrast the naive
port of `MockClearing`'s first-valid-wins to a contract: there each
proposal would be its own transaction, transactions in a block execute
in the order the proposer chose, the first would write its fills and the
second would revert on the fill check — a winner decided by builder
ordering, not by surplus. That model is what the beat replaces; the
leg-level fill check survives only as the safety net under U3.

**Built 2026-09-18:** `auction.select` is `selection.pack` over the offers'
capacities (`P2-loop-selection.md`): exact branch and bound up to N\*
candidates within a deterministic budget, the greedy beyond, ties in that
document's §8 order — so the beat packs a divisible give's remainder
across loops instead of treating every shared offer as a conflict.

## 7. Solver rewards

**Ruling (2026-08-21, agenda item 4): struck.** The owner decided no
protocol fees, so the fee-funded machinery below — performance rewards,
the β caps, the consistency pool — does not ship. Solver compensation is
**endogenous**: a spread leg priced into the proposal, bounded above by
the solver's marginal discovery over the reserve bid (a proposal must
still beat every reference outcome after the solver's own cut), and
competed down by the beat. What survives of this section: the
successRate standing (win-without-settle is punished through the
solver's settlement bond rather than negative rewards) and the CIP-72
rule for any future quoting tier. The design below is retained as the
evaluated alternative — and as the template, should a §9 revisit trigger
ever fire.

Adopted from CoW's CIP-38/CIP-67 lineage (decided 2026-08, lands with P2):

- **Performance reward** = cap(totalScore − referenceScore_i −
  missingScore_i): solver i's marginal contribution to the beat
  (second-price-like) minus score promised by winning-but-unsettled
  proposals. cap(x) = max(−c_l, min(c_u, x)); rewards can go negative — a
  solver that wins and fails to settle owes the protocol. Upper cap
  c_u = β × settlement fees the solver's own settled loops generated (CoW:
  β = 50% on Ethereum, Arbitrum, Base and BNB, 100% elsewhere; loopmarket
  starts conservative) plus a small fixed floor so young solvers with no fee
  history can earn. The cap is U13's budget discipline: rewards can never
  exceed revenue the solver's own settlements produced.
- **Consistency pool**, weekly, budget = β × fees − performance rewards
  paid: consistencyMetric_i = successRate_i × Σ_o surplus_i(o)/Σ_j
  surplus_j(o) — pays *losing but competitive* solvers proportional to
  proposed surplus, weighted by settle-in-time success rate. Deliberately
  funds a solver ecology, not a monoculture; monoculture is a collusion
  precondition (§8).
- **successRate standing** decays repeated win-without-settle; it gates the
  consistency pool and any future quoting tier.
- **CIP-72 rule, pre-committed**: if a quoting tier ever exists (broker
  software quoting almost-loops — `adoption-and-thickness.md`), a quote is
  reward-eligible only if the quoter later proposed an execution at least
  as good and it survived the fairness filter — CoW's fix after solvers
  baited users with quotes they never solved, worst on cheap L2s. CoW
  has since dropped it: under CIP-88 (in effect since 2026-10-06) a budget
  of about 10% of protocol revenue pays, per executed order, the five
  quotes closest to the executed price, weighted by 1/error². The reason
  bears on this rule: a quote paid only if its quoter later beats it
  teaches quoters to quote low, and CoW measured its solvers' quotes as
  worse on average than their own bids for the same orders
  (forum.cow.fi/t/3560). The pre-commitment stands as written until Peter
  rules on it; it binds only once a quoting tier exists.
- **Considered, not adopted**: a UniswapX-style exclusivity window for the
  first-committed discoverer, as search compensation — right where bids are
  public; under sealed submission it buys little and reintroduces a race
  for the window. Revisit only if reveal-time copying (§10) proves real.

Per U12, quoted exactly: **"reward/reputation statistics count settled
fee-paid loops only."** Proposed surplus enters consistencyMetric only over
reward-eligible offers (§9); nothing unsettled or unpaid enters standing.

## 8. Collusion resistance and the reserve bid

The single cheapest anti-collusion device available to loopmarket is
already written: the deterministic baseline runs in every beat as a
**permanent reserve bid**. A ring can never win with less surplus than the
free in-protocol solution every replica computes; rewards pay only capped,
verified improvement over it. First-price flavor deters ring formation
(Marshall & Marx: a ring must trust its designated winner to shade;
deviation is profitable and invisible), and the transaction-fee-mechanism
impossibility results (arXiv 2402.08564) mean the goal is resistance,
priced and monitored — not proof.

**Precondition — resolved 2026-09-18 (gate G1 of `P2-loop-selection.md`):
the baseline enumerates every simple cycle over the match multigraph and
packs, so the reserve bid has no charted blind spot from the best-rate
reduction or the threshold test.** The original statement, for the
record: `ExchangeGraph` keeps only the best rate per
ordered pair; a lower-rate parallel edge can satisfy per-node feasibility
where the best-rate edge fails. A reserve bid with silent recall gaps
weakens the collusion defense exactly where it matters — a ring profits in
the regions the reserve cannot see. The baseline's promotion from "species
to beat" (ARCHITECTURE.md §7) to normative reserve is therefore **gated on
the recall-gap fix in `P2-loop-selection.md`**, and it changes
U6's meaning (replay determinism → normative floor). Ratified by owner
sign-off 2026-08-21 (agenda item 3), with the gate strengthened at
ratification: the fix is required — the document-only fallback does not
unlock the promotion, because a reserve that is also a
censorship-resistance floor (it guarantees the obvious solution settles
even if every solver ignores an offer) must not have charted blind spots.

**Solver entry** is permissionless-with-bond. Rejected: the 1inch Fusion
shape — a resolver whitelist capped at 10 with stake ≥5% of total Unicorn
Power, an oligopoly its own governance later tried to unwind. Bonds are
sized to damages and adjudication, never notional: CoW's only two real
slashes were operational negligence cured at exact damages ($166,182.97,
CIP-22 Barter hack; $76,783, CIP-55 GlueX allowance bug, reimbursed in full
next day), with a 72-hour cure window the norm — strategic manipulation is
prevented by mechanism shape, not punishment. Loopmarket's bonds target the
residual channels: win-without-settle, submission spam, wash-loop score
inflation. Registration bonds route through the factbond shared pool — the
pool's second customer after assertion bonds (`P3-guarantee-coupling.md`;
factbond side: `../../../factbond/docs/plans/loopmarket-coupling.md`) — so
solver misbehavior adjudicates on the same escalation ladder as everything
else.

## 9. Fees and the wash-loop inequality

**Ruling (2026-08-21, agenda item 4, owner sign-off): loopmarket charges
no protocol fees.** Every actor bears its own real costs. Makers pay
postage — mandatory by construction (nothing unstamped is stored) and
the per-offer spam floor; "makers never need gas" holds mechanically
(announcements post via GSOC or gasless relaying — the payload carries
the maker's detached signature, so relays are trustless). The winning
solver pays settlement gas and earns an endogenous spread (§7's ruling).
Aggregators sell *service*, never *inclusion*: the manifest's
`announcement_root` (P1 plan §2) plus registry-log ground truth and
absence proofs make paid listing provable censorship (T14), and
completeness scores steer solver demand to complete folds. U13 hardens
to factbond F9's shape: **no protocol emissions at all — no fees, no
rewards, no rebates, no treasury; any future emission proposal must
first prove the wash-loop inequality below.** U12 is reworded: statistics
count settled **cost-borne** loops (floor: postage + settlement gas —
lower than a fee floor, so statistics-pollution weight shifts to T8's
tripwires). 2026-09-07, with the settlement→clearing rename: "settled"
here means *cleared* — counted at commit, never at delivery; delivery
adds no credit and adjudicated failures subtract (ARCHITECTURE.md, U12
refinement). Revisit triggers, any of which reopens a *minimal, targeted*
mechanism through the U13 gate: solver monoculture (win Herfindahl),
aggregator scarcity (T14 paging below two), measured statistics
pollution (T8).

The shape rules below were specified when a fee was assumed; they now
bind any *future* emission proposal rather than a live schedule — §7's
rewards were insolvent without a fee and lethal with the wrong one,
which is half of why neither ships.

- **Per-leg settlement fees in an external asset** (xDAI or BZZ), burned or
  to treasury — never personal tokens, never rebated in an asset whose
  price the rebated volume pumps. FCoin refunded 100% of fees in its own
  token: $5.6B/day wash volume within weeks, insolvency Feb 2020, $130M
  shortfall. LooksRare paid volume-proportional LOOKS against a 2% fee: a
  measured 1.34% daily return on wash capital, 98% of platform volume wash.
  Per U13, quoted exactly: **"wash-loop budget-balance by construction,
  fees external-asset only"**; factbond's F9 ("no volume-linked emissions
  anywhere") is the same law on the sister system.
- **The wash-loop inequality.** A legitimate loop *is* a self-financing
  cycle — every wash-trading detector keys on exactly that shape (Victor &
  Weintraud, WWW'21), so graph detection cannot tell wash loops from real
  ones here. The defense is arithmetic: for any loop an attacker can run
  entirely among principals it controls, Σ(subsidies + rewards reachable)
  < Σ(fees paid). A design-time budget-balance check over the fee schedule
  and reward caps — in CI once the schedule is code (decided 2026-08, lands
  with P2), and run against the adversary playbooks in the shared Phase-0
  harness (`../../../factbond/docs/plans/phase0-simulation.md`).
- **Rebates are self-funded only**: anything rebated redistributes the
  loop's own surplus among its own participants — a wash ring rebates its
  own money to itself, minus fees, automatically unprofitable. External
  top-ups of "surplus" recreate LooksRare.
- **Reward-eligible surplus** counts only offers from bonded, aged, or
  fee-paying makers — CoW's "surplus counts only over vetted tokens"
  translated to makers — and per U12 only settled fee-paid loops enter any
  statistic feeding rewards, reputation, or premia.

## 10. Gaming vectors and tripwires

Full register entries: `THREATS.md` T1 (rebate/reward-farmed wash loops),
T3 (solver collusion in batch auctions); T8 (reputation gaming) governs the
standing metrics.

| Vector | Answer | Tripwire |
|---|---|---|
| Overbid standalone to disqualify rival loops (arXiv:2408.12225) | baseline in reference set; missingScore | standalone bids settling below quote |
| Underbid packings expecting weak rivals | reserve bid floors the score | winning−reserve gap trending to 0 |
| Surplus shifting across a maker's offers (CoW "local token conservation") | fairness floor + uniform clearing | per-offer surplus dispersion in winners |
| Ring rotation among top solvers | reserve caps extraction; open entry (no pool since the item-4 ruling) | win Herfindahl; rotation autocorrelation |
| Copying revealed losers next beat | sealed proposals | winners isomorphic to prior beat's losers |
| Win-without-settle (free option) | negative rewards; successRate decay | successRate distribution tail |
| Wash-loop reward farming (T1) | U13 inequality; U12 statistics | common-funder clustering (hildobby filter 4), analytics only |

## Gates

- **G1 — sealed submission works.** A Shutter-encrypted proposal round-trip
  (encrypt → cutoff → decrypt → verify pins) on Gnosis testnet within a
  target beat time, or commit-reveal with measured non-reveal cost.
  Unblocks P2 implementation.
- **G2 — reserve-bid precondition.** The ExchangeGraph recall gap fixed or
  its bound documented (`P2-loop-selection.md`'s gate). Until it passes,
  the baseline stays a benchmark and the reserve-bid collusion argument may
  not be cited as a defense.
- **G3 — wash-loop inequality holds.** The candidate fee schedule + reward
  caps survive the self-dealing adversary playbook in the Phase-0 harness
  with strictly negative attacker EV. No fee schedule ships without it.
- **G4 — determinism replay.** Same pinned tuple + same revealed proposals
  ⇒ byte-identical winner set on independent replicas; the U6 test suite
  extends to the beat.
- **G5 — sign-off.** Discussion-agenda items 3 (`per_node_ok` supersession
  + reserve promotion) and 4 (fees at all) decided by the owner. This
  document proceeds on its stated defaults until then.

## Open problems

- **Beat length calibration** (P2 implementation + simulation). Gnosis
  blocks are ~5s; solve time, Shutter epoch granularity, and offer
  freshness pull apart. Kidney-exchange batch-timing says thickness gains
  from longer batches are modest — start short, lengthen only on measured
  proposal-competition failure.
- **Latency end to end** (to discuss with Peter, who asked for it on
  2026-11-06). An urgent want cannot clear in time on today's deployment.
  The example is the toothbrush wanted at a hotel reception by 00:35, with
  the courier's run at 00:15–00:35 (the Devcon deck's backup slide). It
  waits up to one sealed beat of 240 blocks (about 20 minutes), then
  `BeatClearing`'s 720-block challenge window (about an hour) before
  `finalize`. Under a chain, `watch` seals the courier's handoff only after
  a finalized beat (question 25). That is about 1¼ hours before the courier
  can start. The options:
  1. **Shorter beats**, a parameter and a `SealedBeat` redeploy: 24 blocks
     is about 2 minutes. Solvers must fold and solve inside the window,
     batches get thinner, and the hour stays.
  2. **Deliver on a checked, posted beat.** `watch` seals the handoff once
     the beat is posted, the maker's client has run the challenger's dry
     run on it and no earlier pending beat claims the same offers; the
     maker finalizes it at the end of its window, before any later rival's
     ends. No contract changes, but it revisits question 25: the beat's
     arbiter can still cancel on semantic grounds, and the escrow reserves
     deposits only at `finalize`.
  3. **A fast lane.** Urgent offers skip the sealed beat and post directly
     with `loop propose` (5 seconds in the 2026-09-18 live gate; CoW has
     had fast-path orders since 2026). It is built, but first valid wins,
     which brings back the latency race the beat exists to prevent.

  Recommendation: 3 and 2 for urgent trades, and 1 at the next redeploy,
  because the hour, not the 20 minutes, is what an urgent trade cannot
  wait. Until this is settled, the Devcon deck states no protocol timings.
- **Makers' own challenges** (to discuss with Peter together with the
  latency question; he asked for it on 2026-11-06). A beat is checked only
  when someone runs `loop challenge BEAT` by hand. `watch` does not look at
  pending beats, and nothing picks out the beats that fill one of my
  offers. The optimistic beat relies on watchers, and the makers a false
  beat hurts most are the natural ones: it holds them to a trade they never
  made, reserves their deposits and takes their offers off the market.
  Today they are protected only if they run the command on every such beat
  within the window. For example, a submitter posts a beat that fills Bob's
  ride against a want that is not in the pinned book. Unless someone runs
  `loop challenge` within the 720 blocks, `finalize` records the fill and
  Bob's offer is gone. A second gap: when the submitter's clearing book
  cannot be found, `loop challenge` reports "no evidence", and only the
  bond (0.01 xDAI today) deters that. The options:
  1. **`watch` checks the beats that touch my offers.** It dry-runs every
     pending beat that fills one of my offers, challenges on a fault and
     warns on "no evidence". This is small, on existing code
     (`beat.challenge_beat`), but the maker's `loop` must run while the
     window is open, like other duties with deadlines.
  2. **A separate watcher for every beat**, not only mine: bounty hunting
     on the same code, with more reads, paid only by the bond.
  3. **Leave it manual** until there is real volume.

  Recommendation: 1. It makes the people a false beat hurts into the
  watchers, without paying anyone. The same dry run also serves option 2
  of the latency question: a maker who has checked a posted beat can
  deliver on it. Sizing bonds to the damage (solver bonds through
  factbond) remains the deterrent for "no evidence".
- **Fairness-filter gaming materiality** (P2 + Phase-0 harness). CoW judges
  the overbid/underbid wrinkles negligible because 94% of batches have ≤3
  orders and exact optimization covers them; loopmarket's sparsity profile
  is unknown until real books exist. The harness should search for book
  shapes where filter gaming pays.
- **Null-reference edge cases** (P2 design follow-up). Reference = no-trade
  for offers nobody reaches standalone lets any non-negative inclusion
  pass — is that right for offers only ever reachable inside long loops?
  And should a reference computed only from the baseline's loops bind
  competing solvers while the baseline itself is gated by G2?
- **~~Consistency-pool sybil surface~~ — mooted by the item-4 ruling
  (2026-08-21): no pool exists.** Retained as a known risk of the
  template, to be re-simulated before any revisit trigger reintroduces
  it.
- **~~Fee incidence~~ — mooted by the item-4 ruling: there is no
  protocol fee to incident.** The successor question is monitoring:
  whether the §9 revisit triggers stay quiet as books thicken, and
  whether solver spreads (the endogenous compensation) stay competitive
  rather than becoming a de facto fee — the win-Herfindahl and
  winning−reserve-gap tripwires carry both.
- **Off-chain side payments** (permanent residual, THREATS.md T3). Solvers
  can settle collusion out of band, invisibly; the impossibility results
  say this cannot be designed away. Monitor the tripwires, keep entry
  permissionless so rings face entrants, accept the residual.

## What this document does not promise

- **Settlement certifies re-verification, not delivery.** The beat ranks
  proposals and commits fills; whether the cello ever reaches the crate is
  the guarantee fabric's business (`P3-guarantee-coupling.md`).
- **The fairness floor is endogenous.** "No offer does worse than its
  reference" quantifies over *this beat's submissions plus the baseline* —
  not a best-execution claim against the world; by U14's own refusal there
  is no world price to compare against.
- **Collusion resistance, not collusion-proofness.** The reserve bid caps
  what a ring can extract; it does not make rings irrational, and off-chain
  side payments stay invisible.
- **Rewards are prices for discovery under caps, not measures of solver
  quality**; consistency standing is a payment rule, not a reputation the
  rest of the system may import.
- **Scores compare packings within a beat** — log-surplus totals are not
  welfare measures across beats, participants, or books.
- **Nothing here is built.** Every mechanism lands with P2; the fee system
  additionally awaits discussion item 4, and two invariant changes (U3's
  checklist, U6's meaning) await item 3.
