# loopmarket: counterparty requirements — statements, registers, revocation

Status: design, 2026-09-23; corrected and decided 2026-09-25; entered
loopmarket's plan corpus 2026-09-25 from the assurance drafts. Dn, A1–G5
name decisions in `credentials-cover-and-options.md`. **Built 2026-09-29** (R1 to R7, §9's table; the chain half of R3 with the
clearing redeploy of that day). Proposed: a wanter may require things of the counterparty (a
licence, independence, cover, an identity binding) as **categories** (Peter's
choice), checked fail-closed by the matching gate like everything in v5's
admissibility by declaration; the gate reads one **statement** shape whatever
its source; statements are presented as sidecars in the maker's book,
registers are separately rooted and pinned; revocation is pulled and proven
by absence, with a maximum age chosen by the wanter; the protocol never
requires a government credential (Peter's rule). The statement shape, the
revocation design and the adapter split were the assistant's answers to the
chat's open decisions 4–7, not recorded agreements. loopmarket defines the
shape and the gate; the **hansa** repo produces statements (adapters,
registers, insurers).

Two things in loopmarket's own corpus this draft answers and must be
reconciled with *(added 2026-09-25)*: `P2-loop-selection.md` §4a's open
decision (a), "the declared-requirement field and what it may name (bond
floor, oracle type, history)"; and `P3-guarantee-coupling.md` §4b item 3
(2026-09-19), which already plans "a v6 offer field `credentials` (registry,
identifier) … checked by the same crawler that checks sources". Plan D7
decides one shape and one v6 bump.

## 1. The requirement (v6)

*(applied plan D7, 2026-09-25)* `Requires` gains

```
counterparty: [ { category, kinds, min_bond?, roots: [register id, ...], max_root_age }, ... ]
legs:         [ { category, accept }, ... ]   # plan D4: the loop must contain such a give
resolvers:    accept                          # plan C4: who may resolve this leg's reservation
```

where `accept` (plan C4, E2) names how a third party, an inspector or a
resolver, earns acceptance: by key, by accrediting root, by a deposit
floor, or by the absence of reversals within a look-back window, and
optionally an issuance binding (D8). **Never by a count of rulings or
inspections**, which puppet cases manufacture for the price of the burn
slice. Keys are free; stake and accreditation are not. The give side gains
`claim_max` (plan A1), the longest claim period the giver will carry.

- **`counterparty`** is the other side of the leg, whichever side the
  requirer is on: a wanter may require of a giver (a licence), a giver of a
  wanter (age for alcohol, a prescription, a tenant check). §4 reads "the
  counterparty's book" accordingly.
- `category` — a credential category from the shared catalogue
  (`dentist-licensed-eu-annex-v`, `inspector-type-a`,
  `door-at-least-photo`; plain nodes, not parametric terms, per
  the assurance drafts' `ontodag-asks.md` §2); the counterparty's statement must be of a category
  below it (one-way containment; an unknown category fails closed, U7).
- `kinds` — which statement kinds satisfy this entry, from `signed`,
  `attested`, `self-bonded` (v1; `insured` after pooled cover, D4).
- `min_bond` — a floor that applies whenever the satisfying statement names
  a deposit (D1), whatever its kind; free capacity after this fill's
  reservation must be at least it.
- `roots` — the **trust roots** the wanter accepts: registers at the top of
  an acceptable accreditation path. The registers *on* the path are not
  named; the proposal pins them (§3.3).
- `max_root_age` — how old each pinned register root on the path may be,
  against clearing's clock (§5).

Entries are conjunctive; one statement answers one entry. The only
disjunction is inside an entry: "licensed **or** self-bonded ≥ B" is one
entry with `kinds: [signed, attested, self-bonded]` and `min_bond: B`.
Cross-category alternatives ("an EU or a UK licence") live in the catalogue
as recognition edges under one node, not in the record. Empty
`counterparty` (the default) requires nothing; most trades need nothing.

*(built 2026-09-29, R1)* In `schema.py` the entries are `Credential`,
`RequiredLeg` and `Accept`. Amounts in a requirement are on the requirer's
own scale, as `point` is: `min_bond` and an acceptance's `min_deposit` are
converted at the requirer's acceptance price for the deposit's asset, once,
at clearing (U14). An `Accept` reads *who* as alternatives (a key in `keys`,
or accredited under one of `roots`; neither named admits anyone the floors
admit) and its *floors* (`min_deposit`, `clean_for`, `issuance`) all
together; an `Accept` naming nothing is refused, so "no requirement" has one
spelling. One field was added beside the decided list: `requires.claim_period`,
the want's side of A1's matched claim period ("the want asks for at most
that" needs a place, and a second bump for it would break D7's one bump);
it is met by a give whose `claim_max` reaches it.

`legs` is the composed-cover and inspection requirement (D4): each named
category must appear as a give in the loop whose argument accepts the
wanted thing, composed by the solver like `transport`.

*(Reconciled 2026-09-25 with factbond's `ontodag-first.md`, "who owns
what":)* the `Requires.coverage` (v6) it planned for loopmarket is one
`legs` entry naming `coverage(S)`, and its "composed-leg kind beside the
operator's" is the argument-only operator of `options-and-cover.md` §4.1
(`operator-argument`, declared by its argument with no ends). One field,
one composition path, one v6 bump for cover, inspection and catalogue
coverage alike; `Ontology.assert_edge(bond=)` retired in favour of coverage
gives as that document says (removed from the code 2026-10-10).

This one v6 bump carries, with `options-and-cover.md`'s `underlying` and `exercise`, all the
new fields; P3 §4b's planned `credentials` field is subsumed by the `cred/`
sidecar, which a credential can renew or lose without re-signing the offer.

## 2. The statement — the one shape the gate reads

```
statement: { subject: K,            # the maker key it is about
             category: C,
             issuer: I,
             kind: signed | attested | self-bonded   (| insured, after pooled cover),
             as_of, until,
             evidence: hash of what was presented,
             path: [issuer → ... → root],
             deposit: { offer, escrow }?, # when a deposit backs it (plan D1)
             paid_by: subject | relier,   # who paid the attester (plan G5)
             scheme: hash }               # the check procedure applied (plan E3)
```

Sources (all produced outside loopmarket, by hansa): an EU / W3C
credential (*signed*), an attester who read paper or an online register
(*attested*, including a practice attesting for its practitioners, backed
by the practice's deposit), the subject's own declaration backed by a
deposit (*self-bonded*; the degenerate case of attested with subject =
maker). *Insured* (a standing policy) waits for pooled cover (plan D4, D9);
composed cover in v1 is a `requires.legs` entry, not a statement. The gate
never sees the source format.

## 3. Where statements and registers live

### 3.1 Vocabulary — the shared catalogue

Credential categories and slow recognition edges (`de-approbation ⊑
eu-annex-v`) are categories like any other. Keys never become catalogue nodes
(the catalogue's root is pinned by every offer; per-person facts would churn
it).

### 3.2 Presentations — sidecars in the maker's book

`cred/<maker>/<statement id>` → the statement plus the presentation it was
derived from, beside `sig/` and `handoff/`; covered by the book root the
proposal already pins. Public, because admissibility is a matching gate: the
solver must see it before proposing (`meets` in candidate generation). The
public form carries the minimum (a ZK or selectively disclosed statement);
photos and documents are never published (hansa's binding, §7); where a
door check needs the photo, the statement carries a commitment (hash) to it
and the door presentation reveals it, signed by the issuer.

*(corrected 2026-09-25)* Fold admission cannot reuse `handoff/`'s rule: that
rule is per **offer** (`handoff/<loop>/<offer>` is admitted only beside an
offer this book's owner made and sent, `federation.py`), and a statement
about a key has no offer to sit beside; today the fold rejects it as an
unknown keyspace. `cred/` needs its own rule: admitted when
`statement.subject == book owner`, with the same attributed rejection
record otherwise (U8).

### 3.3 Registers — separately rooted, pinned

A register is a recordstore keyspace owned by an issuer, an accreditor or an
insurer:

```
status/<statement id>   -> issued | suspended | revoked, at t
revoked/<statement id>  -> t                      (the absence-proof set)
accredit/<issuer>/<C>   -> by whom, since, until, scheme  (who may issue what, and how it is checked)
```

*(applied practice review, 2026-09-25)* Three rules on registers:

- **A register is a transparency log** (plan G1): append-only, with a
  consistency proof between one heartbeat's root and the next; the status
  keyspaces above are the current view on the log. "Two inconsistent roots
  signed by register R" is a specific, refutable fact about R, disputable
  against R's bond and grounds for removal as a trust root; anyone may
  monitor for the winner's share, and an insurer's watch duty (charter
  E.6) is the monitor role. An absence proof needs the root to be
  complete; a heartbeat proves only freshness; the consistency proof is
  what makes completeness checkable.
- **Short lifetimes** (G2): a statement's default `until` is weeks, with
  renewal cheap (the sidecar renews without re-signing the offer); a
  register's declared cadence is at or below the shortest plausible
  `max_root_age`. The web abandoned pull revocation for short lifetimes and
  complete pushed sets.
- **`scheme`** (E3): an accreditation and a credential category both name
  the check procedure in the vocabulary pack (what is examined, what a pass
  is, what the examiner signs). "Did they check" becomes a recorded fact,
  and a ruling (plan C5) cites it.

- announced on the announcement channel under a new role `register` (beside
  `maker` and `clearing`). *(corrected 2026-09-25)* The on-chain
  announcement reads `role == 1` as clearing and anything else as maker
  (`announce.py`), so a third role is a change to the announcement
  contract's reading, and the fold keys admission on the role;
- a proposal pins `register_roots` (U4); clearing re-derives against them
  (U3). *(corrected 2026-09-25)* A proposal pins more than two things today:
  the on-chain `Beat` carries `bookRoot, ontologyRoot, registryVersion,
  contractVersion, addressing`. `register_roots` is added to `LoopProposal`,
  the `loop/` record (a version bump), `LoopVerifier.Beat` and
  `beat.submission`;
- external registers (EU trusted lists, EBSI's Trusted Issuers Registry,
  status lists) enter as content-addressed snapshots on Swarm, pinned the
  same way.

## 4. The check at a leg

*(applied plan D7, 2026-09-25)* For each entry of the requirer's
`requires.counterparty`, the counterparty's book holds a statement with

1. `category` below the required one in the catalogue, and `kind` in the
   entry's `kinds`;
2. a `path` from its issuer, through `accredit/` records, to a root the
   entry names in `roots`, with **every register on the path pinned** in
   the proposal's `register_roots` (an unpinned register on the path fails
   closed; the solver discovers and pins them);
3. an **absence proof** of every statement id on the path under each named
   register's pinned root (recordstore's `prove`/`verify_proof` — as
   `audit_manifest` uses; `TrieProofVerifier.verifyAbsence` checks it on
   chain). *(confirmed 2026-09-25)* Both exist: `RecordStore.prove` returns
   an inclusion-or-absence proof because the encoding is canonical, and the
   on-chain verifier has `verifyAbsence` tested under both addressings, at
   about 0.64 M gas. `LoopVerifier` today calls only `verifyInclusion` for
   `offer/<id>`; this gate is the first design that puts absence on the leg
   path, which R3/R4 wire;
4. freshness of every pinned register root on the path (§5);
5. validity (`as_of`, `until`) through the leg's **handover window** — a
   licence expiring before the appointment meets nothing;
6. when the statement names a `deposit` (D1): the deposit is put up by
   whoever stands behind the statement, its subject or its issuer (a
   practice for what it attests; question 27, decided by Peter
   2026-10-10, built: a self-bonded statement once passed every step
   naming another maker's deposit), and its free capacity — what no
   reservation holds, after this fill's own — is at least the entry's
   `min_bond` (the chain as the authority); at finalize the clearing
   reserves that floor on the deposit for the leg's claim period, for the
   relying party, under a slot of its own (`escrow.statement_slot`), and a
   refutation is a claim on that reservation;
7. no `suspended/<statement id>` record under the issuer's pinned root
   (plan D2: a self-knowable claim whose evidence was not produced in time
   is suspended until ruled).

Any step unprovable ⇒ the leg meets nothing (U7). An unnamed or unreachable
register fails closed; nothing is fetched speculatively. *(applied plan
E4)* The attributed rejection record (U8) **enumerates every failing step**
in one record, so a re-presentation cures in one round: most first
documentary presentations fail on formalities, and UCP requires one
refusal listing every discrepancy for that reason.

## 5. Freshness without giving up U4

*(applied plan D7, 2026-09-25)* Freshness is the **pinned register root's
age**, not the credential's issue date: a diploma from 1999 is as valid as
its status register says today. The requirer's Δ (`max_root_age`) bounds
how old each pinned root on the path may be, against clearing's clock:

- a register publishes its root at a **declared cadence** (public, in its
  announcement) and must **heartbeat** at least that often; a requirer
  whose Δ is shorter than a register's cadence simply excludes that
  register; a silent register's statements meet nothing for every requirer
  whose Δ it has outrun. (This is a liveness cost on the register's
  issuees, a denial-of-service surface to record in THREATS: a register
  taken offline invalidates everyone it certified, for strict requirers.)
- the statement's `as_of`/`until` are validity, not freshness, and are
  checked against the handover window (§4 step 5); an attestation's
  `as_of` is its check date and doubles as its freshness, renewed past Δ.

**Which root:** a register's roots form a sequence in its feed, so "the
latest root as of t" is well defined. The proposal pins the latest root as of
its book pin; clearing checks no newer root precedes its own clock. U4 stays
(everything pinned and reproducible) and a solver cannot pick an old root to
miss a revocation. If the contract must decide "latest" itself, registers
anchor their roots on chain.

*(built 2026-09-29, R5, option A — Peter: the consistency proofs are
recordstore's, since a monotone-prefix proof is useful to any store)*

- **Every register root names its predecessor.** `Register.commit` writes
  `chain` → {prev, seq} whenever something is staged, so each root is a link
  and the heartbeat stays the publication time alone. The gate (step 4)
  refuses a root that does not *extend* its predecessor on `revoked/` —
  recordstore's `extends(base, prefixes)`: every record the base held under
  the prefix is still there, unchanged — and a root it cannot check (a store
  without extension proofs, the predecessor's nodes out of reach) fails the
  same way (U7). `Register.extension_proof()` is the self-contained proof
  (`prove_extension`, checked by `verify_extension` with no store), its size
  the change's, not the register's.
- **Latest as of the clock, read from the feed.** With a reader of each
  register's feed tip (`MockClearing(register_latest=)`; the command line
  opens every register at its head), the gate opens the newest
  root published by clearing's clock (its heartbeat at or before; an
  unstamped successor counts) and refuses a leg whose statement is revoked or
  suspended there though not at the pin, or whose newest root drops a
  revocation the pinned one holds. *Deviation from the R5 row, deliberate:* a
  pin is refused for what a newer root **says**, not for being older — a
  register heartbeating every minute would otherwise refuse every proposal
  older than a minute, and Δ is already the requirer's tolerance for age.
- **A pinned root is the register's own** *(built 2026-12-04, question 67
  of the 2026-11 review)*. A pin names a register and a root, and a root
  is opened wherever its blobs are: a store anyone wrote read as the
  register's. `Register.commit` also files the root it supersedes under
  `past/<root>` → {seq}, and the gate (step 4) asks the register's newest
  root, as its reader gives it, whether the pinned root is that root or
  one it lists (`Register.holds_root`): one read, however long the
  history, so a fold that re-checks a loop a year later pays what the
  clearing paid. A register begun before the index names in `chain.walk`
  where its older roots start, and those are walked by their `prev`
  links. No reader of the newest root, or a chain that cannot be read
  back: the statement fails (U7). `StatementVerifier` does not check it
  (a contract reads no feed); with the next contract change the pin
  carries the register key's signed feed update.
- **The refutable fact is recordstore's too.** A register's signed sequence
  of roots is its feed: `SwarmFeedPointer.update(i)`/`updates()` return the
  raw owner-signed chunks as envelopes, `verify_feed_update` checks one with
  no node, and `verify_equivocation` turns two different roots at one index
  into a proof. "Two inconsistent roots signed by R" is then consecutive
  signed updates plus a key present under the first and absent under the
  second — inclusion and absence proofs the chain already verifies.
- **Not built:** that fraud proof on chain (the SOC signature is one
  `ecrecover`; the two trie proofs are `TrieProofVerifier`'s) — the register
  pins it would sit beside are in `BeatClearing` since R3b (2026-09-29);
  anchoring roots on chain for trusted time, per register where the stakes
  ask for it. The feed's timestamps, and
  the heartbeat's, are the register's own claims.

Δ is the exposure window, chosen by stakes: hours for a surgeon's licence,
months for a course certificate.

## 6. Revocation after clearing, before handover

- The leg becomes the giver's non-performance: bond, the wanter's point, the
  solver's repair (the wanter free to refuse).
- **Notices:** whoever watches (an insurer, the register, the `watch` client)
  writes `notice/<loop>/<offer>/<writer>` in its own book — timestamped, provable —
  and the counterparty's client reads it. Notification moves the risk: a
  wanter who proceeds after notice bears it; harm before notice is the
  watcher's (the insurer's, when cover exists — hansa).
- **The notice is also rung zero of every claim** *(applied plan A2, B1)*:
  a claim on a reservation must cite a prior `notice/` record from the
  claimant to the giver, which carries a **cure deadline**; the notice must
  fall within the claim period; the giver may cure within the deadline
  (deliver, refund at the ladder, correct the statement); only refusal or
  silence past it opens the bonded dispute, and nothing is public before
  that; the claim must then be asserted within M days of the notice
  (policy data per category). Three record-checkable clocks, no judgement
  about when the claimant discovered the fault.
- What cannot be revoked: holds and cover already reserved (`options-and-cover.md` §4.4).
- The `watch` client re-checks the registers before each window.

## 7. Binding the key to the person at the handover

A statement binds a key; the person at the door must control it. Two new
witness types. *(corrected 2026-09-25)* How witness types enter: the
**giver** declares its `oracle` (one string, default `countersign`);
`requires.oracles` only filters which declared types the wanter accepts;
and clearing refuses any offer whose type is outside its `verifiable_oracles`
set (`clearing.py`; `P3-guarantee-coupling.md` §3 rule 1). The roster itself
(countersign, locker, digital-proof, attested-photo, location) is consumed
by loopmarket and owned by factbond's `evidence-policy.md`. So a new type is
three changes: the roster, the clearing's verifiable set, and the settlement
adapter. The two types:

- `possession` — a fresh challenge–response from the practitioner's key
  (nothing reusable exists; a copied code dies at once);
- `photo-match` — the counterparty's client shows the photo bound to K in the
  credential (never published, shown locally) and the counterparty confirms.

*(applied plan D8, 2026-09-25)* Binding is **two things**, both nameable in
a requirement: a **door scale** (ordered, cumulative names, the witness
types above: `door-at-least-possession ⊒ door-at-least-photo ⊒
door-at-least-proximity`) and a **set of issuance sources** the requirer
accepts (`issued-by-attester-in-person`, `issued-by-web-of-trust`,
`issued-by-state-document-zk`, `issued-by-state-document-eid`): the
statement records which source bound the key to the person at issuance.
The photo reaches the counterparty's device by selective disclosure at the
door; the public statement carries only a commitment to it (§3.2). A
government credential is one source a requirer may accept; **it is never
required by the protocol.**

*(2026-09-29, Peter: a face resolves to a legal identity almost anywhere
now — THREATS T19)* **Possession is the default.** A photo disclosed at the
door hands the counterparty a provable, transferable link from a face to a
key and its whole history, so `possession` — control of the key, nothing
more — is what a door requirement means unless `photo` is asked for
(`require_door possession|photo` at the command line); a giver declaring
`photo-match`, and a requirer asking for it, each see in the approval
block what it reveals. Still open: the display-only photo form (shown on the
giver's device, only the counterparty's confirmation recorded) and a key
per trade with credentials presented unlinkably (`P4-privacy.md`).

**Identity beyond the deposit.** Everything the deposit covers works
pseudonymously: a ruling is about facts concerning keys, the evidence is
bound to keys (the door witnesses), and the remedy is the escrow's. Where
a loss can exceed any deposit — fraud, injury, a criminal matter — legal
recourse needs a legal person, and the bridge is an attester who checked a
government document, issues a statement about the key, and holds the
key-to-person link in escrow, disclosing it only on a ruling or a court
order. A maker who wants that recourse requires such a statement
(`identity-verified`, from attesters it accepts); the protocol never does.
The disclosure on ruling is hansa's (its attester side); not built.

## 7a. Arbitrators as credentialed roles (discussed 2026-09-29)

*(Terms, 2026-10-01, Peter asked: four words, kept apart.)* **arbitrator** —
who decides a claim in the default form, chosen by the parties, its award
final (the offer record's field and the `arbitrator` setting); **resolver** —
the escrow's word for whichever address may `hold` and `resolve` a
reservation, an arbitrator's key or a contract; **adjudicator** and
**arbiter** — factbond's ladder only, its first rung, whose rulings can be
appealed, and its final one. In law an adjudicator is anyone who decides a
dispute (in UK construction law, adjudication binds only until arbitration
or a court decides), an arbitrator one the parties chose, whose award is
final — which is the default here.

*(Default, Peter 2026-10-01: "make the simple form the default".)* A leg's
resolver is, by default, **one named arbitrator both sides accept, whose
ruling is final** — commercial arbitration's model: no ladder, no deposit,
the arbitrator chosen by reputation or accreditation (an `Accept` by key or
`root:`). The protocol already allows it: a give's `arbitrator`, or a want's
accepted key, names a plain key whose `resolve` is final. factbond's bonded
ladder (adjudicator, arbiter, deposits forfeited on reversal) becomes an
option for makers dealing with strangers at higher stakes, where a
pseudonymous key has no reputation to lose and a stake stands in for one.
Real practice behind the choice: arbitrators are immune short of bad faith
(England's Arbitration Act 1996 s.29; US courts' arbitral immunity; ICC and
LCIA rules), awards are set aside only on narrow grounds (New York
Convention art. V), and liability for negligence attaches to experts who
determine (valuers, certifiers: *Sutcliffe v Thackrah*, *Arenson v
Casson*), who carry professional indemnity — the inspector's side, not the
arbitrator's. Losing a stake when overturned is crypto-native (Kleros).
**What an arbitrator's reputation rests on** *(concluded with Peter the
same day: the winner is always satisfied and the loser almost never, so
satisfaction measures who won, and any count — of rulings, ratings,
acceptances — is manufactured by puppet trades, U12, T16).* Five signals do
not depend on who won: (1) *the choice before the dispute* — both makers
accept the arbitrator at clearing, not knowing who will lose, and the
strongest form is a maker who lost under one and names it again; a personal
judgement ("makers I trust, who lost under X, still choose X"), never a
global count; (2) *delegated reputation*, accreditation by a body that vets,
keeps a disciplinary record and can strike off (the Chartered Institute of
Arbitrators, a bar, an institution) — the `root:` acceptance, its negative
signal revocation, not a rating; (3) *reasons read by peers* — published
reasoned rulings, or a sample, judged by other professionals whatever the
loser thinks, publication needing redaction or consent (T17); (4) *process,
not outcome* — losers judge process far less by outcome than they judge the
result (Thibaut and Walker; Tyler), and comparing losers with losers across
arbitrators cancels most of the rest, a survey and so a personal view;
(5) *spot re-adjudication* — a sample re-decided blind by another
arbitrator as an audit, no money moving, agreement as quality (the ICC
Court's scrutiny of draft awards is a soft version). **For the default:**
named identity (which also covers the end-game bribe: fraud is not immune),
accreditation (2), and each maker's own past choices (1) — nothing the
protocol counts. (3)–(5) are services an accreditor or a reputation provider
may run and a client may fold into a personal score (hansa's personalised
trust score, deferred). A brand-new pseudonymous arbitrator has none of
these, which is where the optional bonded ladder still earns its place.

*Built the same day, in four steps:* the approval block says who would rule
a claim on a deposit; contact cards (`key/<address>`, `loop contact-card`) let anyone
seal to an arbitrator with no offer; the case — claim, answer, ruling with
reasons — travels sealed through the book (`case.py`; `loop claim`,
`answer`, `hold`, `rule`, `cases`), the escrow's key-resolver `hold` and
`resolve` moving the money; and `loop arbitrators` is the personal view of
signal (1), with the accreditation each arbitrator presents (`reputation.py`).
No contract changed.

*(Peter and the assistant, 2026-09-29; direction, not built.)* The resolver
of a reservation — the *arbitrator* (the legal term for whoever hears a
dispute and makes an award; factbond names its ladder's rungs
*adjudicator* and *arbiter*, the final one) — is not one party but a
competitive market of them, and each maker chooses which it accepts.

- **Kinds in the catalogue, individuals as keys.** The catalogue orders
  competences (`ride-dispute-board ⊑ transport-arbitrator ⊑ arbitrator`);
  an arbitrator is a key with a statement in a register ("K is an
  accredited transport arbitrator", issued by an association), the same
  shape §2–§4 read for any credential.
- **Acceptance by property, not by name.** `Accept` already carries the
  fields — accreditation under a trust root, a deposit floor on the
  requirer's scale, a look-back without reversal, never a count of rulings
  (THREATS T16) — and today admits only named keys, the rest failing
  closed. Built, "any transport arbitrator accredited by a register I trust,
  bonded at least this much, unreversed for a year" admits every new
  arbitrator that meets the bar: competition on fee and quality without
  fragmentation. The reads are the gate's (registers, as for credentials)
  and factbond's (the rung's deposit on chain).
- **Both sides accept.** A give names one `arbitrator` today; it should
  state a set too, the clearing choosing one in both sides' intersection
  deterministically.
- **The partition is per leg.** A leg needs its two makers to share an
  acceptable arbitrator, nothing more; a loop crosses communities leg by
  leg. The cost is liquidity in thin markets, not computation (one more
  filter). A deposit floor sorts arbitrators by stake — factbond's rule
  that a rung's integrity cost be at least what rides on its rulings — so
  what partition remains follows the stakes, not taste; acceptance by
  property keeps the network effect of widely accepted arbitrators
  contestable.
- **The final rung is factbond's rule:** named, bonded, independent,
  never a vote of a token (UMA's DVM the counterexample: a vote can be
  bought when more rides on it than the votes cost; factbond's
  `DESIGN.md` records the 2025 Polymarket/UMA cases). Candidates that fit:
  a professional arbitration provider signing on chain with a deposit; a
  domain authority for its own fact class (a chamber for licences, a land
  register for title, a ride-dispute board); a drawn-juror court for small
  stakes; a mutual's committee for the mutual's own claims. Today the
  deployed `Assertions` names a stand-in key. *Ruled (Peter, 2026-10-01):*
  the stand-in stays, labelled test amounts only (the user guide, the
  `resolver` setting's help), until real money arrives; the first real
  final rung is then a multisig of named people independent of the
  operator — a Safe is an address, so no contract change — deployed with
  the per-ruling lock and the fixed adjudicator (T20).

*(built 2026-09-29 night, off chain: `arbitrators.py`, `tests/test_arbitrators.py`;
on Peter's "build acceptance of arbitrators by property". The record is
unchanged — no field was added — so where the v6 `Accept` is silent the
build chose the conservative reading, each listed for a ruling.)*

- **Who rules.** The escrow's resolver is an address; what is accepted is
  the set of keys that can rule on it: a key ruling directly is its own; a
  factbond `Assertions` contract rules through its adjudicator and, above
  it, its arbiter (`Profile.rulers`, read by `chain_profile`). *Every*
  ruler must meet the acceptance, and none may be a party to the leg: the
  final rung decides as much as the first.
- **Accreditation (`roots`).** A statement about each ruler, presented in
  its own book (R2), signed or attested (a self-bonded statement does not
  accredit), of a category under the catalogue's `arbitrator` —
  `triangle.od` seeds it — for a resolver, and under the entry's category
  (`inspect`, `insure`) for a required leg's giver; steps 1–5 and 7 as for
  a credential (`CounterpartyGate.accredited`), the named roots pinned by
  the proposal (`named_registers` now includes them). *Choice 1:* the
  category is fixed by the role because `Accept` has no category field;
  "transport arbitrators only" is today a root that accredits only those,
  and a `category` on `Accept` would be a v8 field (and a verifier
  redeploy). *Choice 2:* `Accept` has no `max_root_age`, so its freshness
  is R5's alone — every register on the path read at its newest root by
  clearing's clock — and a gate with no newest-root reader refuses (U7).
  *Ruled (Peter, 2026-10-01: option C, "keep it simple for now; we can
  add features later if required"):* both conventions stand, and two
  `Accept` fields are reserved for the next record bump that happens for
  another reason — `category` (absent: `arbitrator` for a resolver, the
  entry's category for a required leg) and `max_root_age` (absent: the
  newest root by clearing's clock, no reader no pass). No bump for them
  alone.
- **The deposit floor (`min_deposit`).** What one reversed ruling
  forfeits, on the chain: `min(deposits(adjudicator), depositWei)`, and
  nothing when there is no arbiter (one rung: its rulings are final, the
  deposit never at stake). Converted once at the requirer's acceptance
  price for the chain's coin (U14), as `point` is.
- **The clean record (`clean_for`).** No `Reversed` event of the resolver
  contract within the look-back — the contract's record, not its current
  adjudicator's, so an owner swapping the key does not wipe it. *Choice 3
  (the tenure reading):* the record must also *cover* the look-back (its
  first event of any kind at least `clean_for` ago): a resolver that has
  not existed for a year has not been unreversed for one, and a reversed
  arbitrator returning under a new contract would otherwise pass at once.
  §7a's "admits every new arbitrator that meets the bar" holds for
  accreditation and deposit; a look-back admits it when its record is long
  enough. A key ruling directly has no appeal ledger and meets no
  `clean_for`. *Ruled (Peter, 2026-10-01): the tenure reading stands* — a
  track record needs a track; a maker who wants newcomers to compete sets
  no `clean:`, and accreditation and the deposit floor admit them on day one.
- **Both sides accept.** `require_resolvers` states one acceptance for a
  maker's wants and gives alike. A leg's resolver is the first candidate
  both admit — the give's `arbitrator`; then every key either acceptance
  names, sorted; then the clearing's own `resolver` when the give leaves
  the choice to it (no arbitrator, no acceptance) — so the order is the
  records' and every replica chooses alike; the clearing's default comes
  last so the solver, which cannot see it, chooses what the reservation
  gets while the reads stand. Two acceptances by property with no name
  anywhere have no candidate and meet nothing: a directory of arbitrators
  (announcements under an `arbitrator` role, say) is the missing source.
- **Not built:** `issuance` (D8); the chain's check of any of it (resolvers are the
  semantic half). **Gaps found on the way, factbond's** (THREATS T20,
  corrected 2026-10-01: `rule` requires `depositWei` at the ruling, so the
  floor read at clearing is at stake on every appealable ruling):
  concurrent rulings share one deposit, and the owner can swap the
  adjudicator after clearing. *Ruled (Peter, 2026-10-01):* a per-ruling
  lock and one contract per adjudicator, at the factbond redeploy that
  names a real final rung (factbond ROADMAP).

## 8. Boundaries

- B1: the gate is pure: statement shape, catalogue, absence proofs. Verifying
  EU seals, X.509 or SD-JWTs lives in hansa's adapters (or behind an
  optional extra, lazily imported — B2), and an unverifiable statement meets
  nothing.
- On chain: the statement's signature, inclusion and absence proofs are the
  structural half; category subsumption and source-format verification the
  optimistic half — as `LoopVerifier` today.

## 9. Work packages and gates

| # | Package | Gate |
|---|---|---|
| R1 | v6 `requires.counterparty` + statement type in `schema.py` | round-trip; v5 byte for byte; empty requirement changes nothing — *met 2026-09-29* (`tests/test_v6_record.py`; the checks themselves fail closed until R4) |
| R2 | `cred/` sidecar + its own fold rule (`subject == owner`) | a foreign statement in a fold is rejected with attributed provenance (U8) — *met 2026-09-29* (`tests/test_cred.py`; `OfferRegistry.present`/`statements`) |
| R3 | registers as keyspaces + `register` role (announcement reading) + `register_roots` in `LoopProposal`, the `loop/` record, `Beat` and `beat.submission`; `verifyAbsence` on the leg path | a proposal missing a named register's root is refused; a revoked statement's absence proof fails on chain — *R3a met 2026-09-29 (`register.py`, `tests/test_register.py`; the loop record v2 carries the pins, v1 is unchanged without them); R3b, the chain half, met 2026-09-29 on a local EVM (`tests/test_beat_v6.py`): a beat commits its register pins (`BeatClearing.submit(registers, ...)`, their hash in the beat), each leg's commitment covers its statements, and `StatementVerifier` — split from `LegVerifier` at EIP-170 — checks one statement per required entry per give: presented under the book root as `cred/<subject>/<id>`, about the other side, and unless self-bonded its issuer's register pinned with `revoked/<id>` and `suspended/<id>` absent under that root; a beat pinning the attester's root after a revocation is convicted by challenge. Which statement meets which entry (category, kind, path, validity, the deposit's share) stays the semantic half's; deployed on Gnosis the same day at `0x8beD11c07aC7aCAa542dF5B0F8db94FC6C1F72BC`, the live gate's forged post-revocation beat convicted there* |
| R4 *(met 2026-09-29 in the solo form: `gate.py`, `tests/test_gate.py` — licensed passes and clears; revoked, suspended, expired before the window, unaccredited, a silent or stale register, a floor not free after this fill's reservation, an unpinned register on the path and an unaccepted resolver each refused, clearing's refusal listing every failing step. The practice form — a statement about a practitioner the practice designates, bound at the door — waits for R7's witness; the root's age reads a heartbeat, R5 proves the sequence)* | the gate in `meets` (§4) incl. handover-window validity | the dentist case, in its primary form (plan D1): a **practice** is the maker, its deposit backs an *attested* statement about each dentist's key, and the dentist's key is checked at the door; licensed passes; revoked, expired-before-window, unaccredited issuer, silent register, and a floor not free after this fill's reservation each refused; the solo dentist's *self-bonded* statement is the degenerate case with subject = maker |
| R5 *(met 2026-09-29 off chain, option A: every root names its predecessor and must extend it on `revoked/` — recordstore's extension proofs; the feed tip read by clearing's clock refuses what a newer root says, not the pin's age (§5 for the deviation); signed feed updates and equivocation proofs in recordstore; the on-chain fraud proof is R3b's)* | "latest root as of t" + heartbeat + consistency proofs between roots (§3.3, §5) | a proposal pinning a stale root is refused when a newer one precedes clearing; a root that does not extend its predecessor is refused; two inconsistent roots signed by one register are a refutable fact |
| R6 *(the sidecars built 2026-09-29: `notice.py`, `tests/test_notice.py` — sealed notice and cure with commitments, fold admission, the re-check; the clocks and the refusals are factbond's procedure, already built; the command line the same night: `loop watch` runs the re-check over the registers it reads — `set registers ID=SPEC`, and those announced under the `register` role — against the statements a want's credential relied on, and opens notices and cures sealed to me; `loop notice OFFER --cure D [--fact S]` and `loop cure OFFER [--evidence R]` write them, `tests/test_notice.py`)* | `notice/` sidecar with cure deadline + `watch` re-check (§6) | revocation between clearing and window yields a notice and a non-performance path; a claim without a prior notice, or asserted after M days from it, is refused; a cure within the deadline ends the matter with no public record |
| R7 *(built 2026-09-29: `witness.py`, `tests/test_witness.py`; the roster rows in factbond's evidence policy; `registry-transfer` is items' I-track)* | `possession` / `photo-match` witness types (§7): roster entry (factbond evidence policy), clearing's verifiable set, settlement adapter | countersign requires the witness; a replayed response fails; an offer naming an unrostered type is refused at submit |

## 10. Open

- Alternatives within one entry ("licensed or self-bonded ≥ B") — the record
  shape (plan D7 makes `kinds` part of the entry, which is the same
  question).
- Cross-register matching of a person (a ban recorded under another
  jurisdiction's identifier) — near term by self-bonded completeness
  declarations (factbond doc), longer term P4.
- Linkability of public statements. *(corrected 2026-09-25)* P4 is not
  neutral here: it rules linkage permanent and stealth fills incompatible
  with auditability (`P4-privacy.md` §3 item 4, §5 item 1), and ships no
  unlinkability language before its G2. Unlinkable ZK presentations are
  hansa's and outside P4's scope.

Decided in `credentials-cover-and-options.md` and **applied here on 2026-09-25**: D1
(§2, §4 step 6), D2 (§4 step 7), D4 (§1 `legs`, §2), D7 (§1, §4, §5), D8
(§7). Still open: general alternatives across entries, if a wanter ever
needs them (an outer list, without changing the entry).

The practice review's amendments (`commercial-practice-review.md`, decided
2026-09-25) are applied: A1 and A2 (§1 `claim_max`, §6), B1 (§6), C4 and
E2 (§1 `accept`), E3 and G1, G2 (§3.3), E4 (§4), G5 (§2).
