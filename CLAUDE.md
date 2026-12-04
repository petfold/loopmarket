# CLAUDE.md

Guidance for Claude Code in this repository: what is true now, and which
rules hold. Keep it that way. When the state, a rule or a decision changes,
edit its line here in the same commit, and put the story elsewhere:
`CHANGELOG.md` for what a release changes, `ARCHITECTURE.md` or a plan in
`docs/plans/` for why, and `docs/plans/JOURNAL.md` for what a session did,
deployed and measured. The journal holds this file's diary up to
2026-10-09, moved there unchanged.

## What this project is

`loopmarket` is a universal combinatorial marketplace. Every economic
intention is one uniform, content-addressed **offer**: a thing described
as a conjunction of OntoDAG categories (where and when it changes hands are
terms in that conjunction), priced on the maker's **personal scale**, a
bookkeeping numeraire that is never held or transferred. Each maker keeps
an **offer book**, a recordstore keyspace (on Swarm in deployment), and
aggregators fold the announced books into one. **Solver agents** look for
**loops**: circulations whose exchange-rate product exceeds 1, including
composed legs (an operator such as transport moving a thing), aggregated
legs and declared parts. **Clearing** re-verifies every proposed loop from
scratch and commits all its legs at once; on chain, an optimistic beat
contract verifies the structural half of each leg and records the fills.
Deposits are held by an escrow contract, and contested claims are
adjudicated by factbond.

`ARCHITECTURE.md` is the design rationale, including what is deliberately
not built; read it before structural changes. The design corpus (P1–P4,
the threat register, catalogue bootstrap, the factbond coupling) is in
`docs/plans/`, indexed in `README.md`. User documents:
`docs/USER-GUIDE.md` and `docs/REFERENCE.md`. The background is the Loop
Economy essay (`docs/loop-economy.md`).

## The stack

```
loopmarket  →  ontodag (>=0.35.0,<0.36.0)  →  recordstore (>=0.26.0)  →  swarmfs  →  Swarm (optional)
```

- **ontodag** (`../ontodag`): the shared catalogue. A want's terms are one
  query, `get([...], items_only=True)`, and every term matches by
  containment: a want is the wider cone, a give the narrower. `Ontology`
  (`ontology.py`) is the facade (`covers`, `satisfies`, `accepts` over
  `is_below`) where pinned catalogue roots surface. Names are the identity
  at its boundary. `cli/stores.py` opens the catalogue through ontodag's
  public layer (`ontodag.open`, `ontodag.settings`, since 0.31) and still
  reads recordstore's private `_addressing_name`. Places are ontodag's
  rectangles and time terms its relative times (0.35: registry 6.0,
  contract 0.7, surface 0.2; every offer pins the first two, so the
  guide's tutorial blocks are of one registry, and
  `tests/test_docs.py` holds its first offer to what `loop` prints). **One ontodag minor at a time** (Peter,
  2026-10-29, option A): a minor may move core, and with it the root of
  the default catalogue `loop setup` builds (prelude plus `core`), and
  an offer is matched and cleared only under the root it pins
  (`matching.catalogue_fault`, question 57); so the dependency is
  `>=0.X.0,<0.(X+1).0`, and each ontodag minor is a loopmarket release
  that moves the page and re-posts the test offers. Backward
  compatibility across catalogue versions is not kept yet (Peter: not
  until people use it for real). 0.35: core v14, default root
  `ea5f06c5…` (0.34's was `55b9805e…`).
- **recordstore**: the book's kernel: canonical roots, snapshots
  (`RecordStore.at(root, blobs)`; the attribute is `.blobs`), three-way
  merge, `commit(reconcile=True, resolver=...)`, proofs, extension proofs.
- **Swarm**: reached only through recordstore (`swarm_store(topic,
  signer=/owner=)`, which uses swarmfs). `registry.swarm_offer_book()` and
  `Ontology.persistent()` are the only places that name it.
- **factbond** (`../factbond`): adjudication; its `Assertions` contract is
  the escrow's resolver. Seven chain tests compile its `Assertions.sol` from
  that checkout.

## Dependency boundaries (`tests/test_boundaries.py`, must always pass)

- **B1** `import loopmarket`, the whole model (schema, ontology, matching,
  graph, solver, mock clearing) and the CLI work with no network, no Bee
  node and no optional dependency, and the suite is collected with none:
  a test module that needs an extra skips (`pytest.importorskip` before
  it reaches for it).
- **B2** One-way dependencies: loopmarket imports ontodag and recordstore,
  never the reverse. Swarm's clients (swarmfs, aiohttp, coincurve) and
  web3 load only inside the call paths that need them.
- **B3** The baseline solver is kept apart (review item 2, decided by
  Peter 2026-10-10): nothing in loopmarket but the command line imports
  `loopmarket.solver` (the clearing, the beat and the auction never do;
  `import loopmarket` loads it only when `SolverAgent` is first used), and
  the solver imports only loopmarket's public interfaces, names in
  `loopmarket.__all__` or documented in `docs/REFERENCE.md`, as a solver
  outside loopmarket would.

## Invariants (do not weaken; add tests when touching them)

Binding: U1–U7, U9, U11. U8, U10 and U12–U14 are planned in the plan
documents and enter here only when their enforcing code and tests land.

- **U1 Uniform offer form.** One side of every `Offer` is a thing (a
  `Thing`, or `Parts` on a want), the other `Tokens`, and the token issuer
  is the maker (`Offer.__post_init__`). All loop arithmetic depends on it.
- **U2 Offers are immutable, canonical values.** `canonical_bytes()` is
  deterministic and `offer_id` is its SHA-256. A new field needs a record
  version bump (`"v"`, now 1–7), and `from_record` keeps reading old
  records: it dispatches on `"v"` and raises on an unknown one, and
  `to_record` re-encodes each offer in its own version, so old ids never
  change. `from_record` reads a record only if it is the canonical bytes
  of the offer it reads as, every field of its type, and raises
  `ValueError` otherwise (2026-11-27): a book holds under `offer/<id>`
  only bytes that hash to `<id>`. A description over 512 characters is
  not read either (question 63). v1 and v2 offers are read only: no constructor makes one and no
  check matches one (review item 12). A loop record's version says how
  its potentials and surplus were reckoned (3: exactly; 1 and 2: by the
  rounds), and a reader re-derives each by its own. The golden corpus pins the bytes of
  every offer version and of the loop and fill records
  (`tests/fixtures/golden_records.txt`, read by
  `tests/test_golden_records.py`); it is never regenerated to make a test
  pass (`tests/fixtures/make_golden.py` says when it may be).
- **U3 Clearing trusts no solver.** `BookClearing.submit` checks the
  proposal's ontology pin and register pins, every offer's catalogue pin
  against its own catalogue's root and every offer's registry and
  contract majors against the installed ontodag's, re-derives every leg against
  the current book and its own ontology (`check_match`, or
  `check_composition` for a composed leg), re-checks balance (node
  potentials exist), surplus and fills, and only then commits all fills
  under one root. Any clearing backend keeps this shape.
- **U4 Solve against pinned roots.** Solvers work on `registry.snapshot()`
  and pin `ontology_root` and `book_root` in proposals.
- **U5 Positive rates only.** Disposal is a positively priced service,
  emptiness a positively priced good (ARCHITECTURE.md §7). Never signed
  prices in `Match.rate`.
- **U6 Determinism in the baseline solver.** Sorted iteration; the same
  book yields the same loop on every replica. Smarter solvers may be
  stochastic; the baseline may not.
- **U7 Vocabulary fails closed.** An unknown category never matches
  (`Ontology.satisfies` is strict), and so does every requirement the
  build cannot check: an unpinned register, an unaccepted resolver, a
  suspended statement.
- **U9 Exact rationals in everything clearing re-verifies.** Quantities,
  amounts, rates, potentials and surplus are `Fraction`s (`schema.q`),
  records spell them `n/d` (`schema.rat`), and no epsilon survives in a
  gate. The solver's `-log` search stays floating point: a search is a
  heuristic, clearing is the truth. A float typed by a person is the
  decimal it prints as.
- **U11 No partially filled loop survives a merge unnoticed.** After a
  merge every `loop/` record has a fill for each leg (whole, or per loop
  for a divisible give), every fill points at a present loop, no give is
  filled both whole and in part, and the parts of one give sum to at most
  its quantity; `verify_loop_atomicity` raises `PartialLoopError`. Every
  `option/` hold and `exercise/` record names present loops, and fills plus
  active holds stay within a give's quantity (checked when an option
  clears). Checked, not resolved: the loop-granularity resolver is an open
  problem (`docs/plans/P1-federated-book.md` §3). Under a chain (question
  25) the chain resolves it: the fold records rival loops over one offer
  (`rival/` in its provenance) and excuses exactly their shared claims.

The v6/v7 extensions (`docs/plans/credentials-cover-and-options.md`):
every claim path has a clock (notice and cure, evidence, ruling,
finality); a held reservation is released only by a ruling or by both
parties; and no acceptance criterion ever counts rulings, inspections,
fills or countersigns.

## Running tests

```bash
python3 -m pytest                      # everything (conftest.py puts src/ on the path)
python3 -m pytest tests/test_boundaries.py
PYTHONPATH=src python3 examples/demo_triangle.py    # must find and clear 1 loop
LOOP_HOME=$(mktemp -d) ONTODAG_HOME=$(mktemp -d) PYTHONPATH=src python3 -m loopmarket --catalogue examples/triangle.od < examples/triangle.loop
```

- With every extra installed: about 620 tests in about 8 minutes, most of
  it the chain tests on a local EVM (the `evm` extra). Without `evm` they
  skip (about 75, the rest in a minute).
- **The README's test count is checked in CI only** (`tests/test_docs.py`
  skips elsewhere): a commit that adds or removes a test sets the number
  in the README's "Try it" to what `python3 -m pytest --collect-only -q`
  collects, or every push after it is red. Look at `gh run list` after a
  push.
- **The documents have guards**: `tests/test_reference.py` reads every
  signature heading of `docs/REFERENCE.md` against the code and §17
  against the parser and the settings, and `tests/test_docs.py` holds the
  first offer of the guide's tutorial to what `loop` prints (under the
  ontodag the release depends on), README's index of plans to
  `docs/plans/` and this file's map of the code to the modules. A changed
  signature, a new command, setting, module or plan, or a move of the
  registry version changes the document in the same commit.
- Extras: `[test]` for development; `[sig]` signatures and sealed
  handoffs; `[chain]` the on-chain clients; `[evm]` the local-EVM tests;
  `[swarm]` a Bee node. This Python is PEP 668 managed: use a venv or
  `--break-system-packages`.
- Live-node tests (`test_swarm_book.py`, `test_swarm_federation.py`,
  `test_swarm_register.py`) skip unless `BEE_API` and `BEE_BATCH` are set; always pass a real batch, so nothing auto-buys.
  Those that write feeds need a throwaway `BEE_SIGNER`; they use
  timestamped topics, so reruns don't inherit an old book.
- CI: `tests.yml` on every push to `main` and on pull requests (the suite
  without `evm`, plus pyflakes);
  `chain.yml` every night at 03:17 UTC and on demand, and `publish.yml`
  before each release, both with `[test,sig,evm]` and factbond cloned
  beside the checkout. ontodag's release gate runs this suite (without
  `evm`) against every ontodag candidate.
- Lint: `git ls-files -- '*.py' | xargs python3 -m pyflakes` with pyflakes
  3.4.0. It ignores `# noqa`: fixtures several test modules share (`env`,
  `chain`) live in `tests/conftest.py`, never imported from another test
  module; an optional import goes through `importlib.import_module`; a
  re-export is declared in `__all__`.

## Map of the code

`src/loopmarket/`:

- `schema.py`: the offer form (`Thing`, `Parts`, `Tokens`, `TimeWindow`,
  `Offer`; `Requires`, `Bond`, `Credential`, `RequiredLeg`, `Accept`,
  `Statement`), canonical encoding and ids, record versions 1–7, exact
  numbers (`q`, `rat`). Where and when are terms in the thing's concepts
  (since v3); v1/v2 offers are read, never made or matched (`GeoDisc` is
  an old record's `where`). A place is ontodag's: a `geo` rectangle, typed
  `41.90,12.50±5km` at the prompt; loopmarket has no geometry of its own.
- `ontology.py`: the catalogue facade: build (`load`, the `declare_*`
  methods, among them `declare_place`, the write `loop place` makes: a
  name under a geo rectangle, with its handoff address),
  query (`covers`, `satisfies`, `accepts`), pin
  (`persistent`, `commit`). The matching rules: handover coordinates
  (`geo`, `time` and roles under the `handover` marker) match when one side
  contains the other; categories and descriptive terms match one way (the
  give within the want); an operator's argument matches the other way
  round (want within give). Whoever fixes a value states a fact, whoever
  leaves it open an acceptance, and the fact lies within the acceptance.
- `dimensions.py`: `DimensionIndex`, the one candidate engine (review item
  2): a derived copy of the catalogue with the gives filed in it, asked
  one `get` per wanted thing by every search that pairs gives with wants,
  whatever the size of the book. Recall-exact against the give × want
  product, which survives only as the tests' oracle (`tests/oracle.py`,
  `tests/test_one_engine.py`); `candidate_matches_indexed` is the older
  name of `candidate_matches`.
- `matching.py`: the exact checks (`check_match`, `check_composition`,
  `check_parts`, `check_aggregate`), `meets` (every requirement fails
  closed), `version_fault` (an offer pinned to another major than the
  installed ontodag's, refused by matching, clearing and a challenger) and
  the searches the solver runs (`candidate_matches`, `aggregate_legs`,
  `parts_legs`, `composed_legs`), each taking its candidates from a
  `DimensionIndex` (`index=`; a solver builds one per pass).
- `reads.py`: `Reads`, what the checks, the solver and the clearing read
  beyond the offers: `available`, `held`, `gate`, the chain's fills and
  the escrow's holdings. A solver or a clearing is given the last two and
  derives the first three each pass; the checks take `reads=`. The
  keywords it replaced still work (outside solvers pass them), and a read
  given both ways is refused.
- `graph.py`: `ExchangeGraph`, Bellman–Ford, `Loop`, `enumerate_cycles`,
  `Circulation`, `find_circulations`.
- `selection.py`: `pack`, the set of loops worth most under the offers'
  capacities (exact up to `EXACT_UP_TO` items, greedy beyond).
- `solver/agent.py`: `SolverAgent`: snapshot, match, candidates, select,
  propose (`matches` is the pass's simple legs, what `loop matches`
  lists); `baseline_proposals`, the beat's reserve bid. The baseline
  species, kept apart from the rest of loopmarket (B3); smarter species
  live outside this repo.
- `clearing.py`: `LoopProposal`, `Receipt`, `BookClearing` (the production
  verifier, despite its name; `recheck` re-derives a cleared loop record
  with the same steps, for the fold), `ChainClearing` (`BookClearing` plus
  the beat; it asks the contract's verifier before paying the bond).
- `registry.py`: the book and its keyspaces (`offer/`, `sig/`,
  `withdraw/`, `fill/`, `loop/`, `handoff/`, `cred/`, `option/`,
  `exercise/`, `item/`), snapshots, availability, `or_set_resolver`,
  `verify_loop_atomicity`, `swarm_offer_book`. `LegRecord` is the one
  parser of a `loop/` record's legs (`gives`, else the 2026-08 single
  `give`; quantities parsed when asked), and `OfferRegistry.loop_legs`
  reads a loop's legs. `OfferRegistry(chain_fills=)` is a book read with
  the chain's finalized fills as the fill authority (item 9), and
  `taken_on_chain` the one reading of those fills (a want filled whole).
  No index in the book.
- `federation.py`: `Aggregator` folds announced books under the admission
  rules (rejections kept as attributed provenance) into a `Manifest`,
  re-checking every loop of a clearing book against the maker books under
  its catalogue (`BookClearing.recheck`, item 9); `audit_manifest` checks
  a manifest against the announced set.
- `announce.py`: the announcement channel (`chain:`, `file:`, `memory:`;
  on chain the `LoopBookRegistry` event log).
- `sigs.py`: maker signatures and contact cards, by `swarmfs.signer`.
- `handoff.py`: settlement text sealed to the leg's counterparty after
  clearing. `notice.py`: notices and cures. `case.py`: a case before one
  arbitrator (claim, answer, ruling, sealed).
- `items.py`: item identity (`item(h)`) and the per-item rule.
- `gate.py`: `CounterpartyGate`, the seven checks on a required
  credential; `faults` lists every failing one. `register.py`: registers
  (status, revoked, suspended, accredit), chained roots with an index of
  the past ones (`holds_root`), extension proofs.
  `arbitrators.py`: arbitrators accepted by property; `resolver_of`.
  `witness.py`: door witness types (possession by default, a photo only
  when asked for). `reputation.py`: a personal view of arbitrators from the
  escrow's log, never read by a gate.
- `escrow.py`: the `LoopEscrow` client: deposits behind offer ids,
  reservations per fill, settle, countersign, cancel, hold and resolve,
  cover and the deductible.
- `beat.py`: the `BeatClearing` side: `submission`, `BeatClient` (submit,
  challenge, finalize, `filled`), finding a beat's evidence.
  `auction.py`: the sealed-proposal beat (`SealedBeat`: commit, reveal,
  outcome).
- `browser.py`: what the market page asks, under Pyodide (`browser/`
  holds the page): `MarketPage` (the fold of the announced books, the open
  offers, saved searches) and `MakerBook` (an offer from a line, a
  withdrawal, each taken once the book's feed reads back).
- `_extras.py`: `MissingExtra`, what a missing optional dependency says:
  the command that installs it.
- `cli/` (and `__main__.py`): the `loop` command line, a package by area.
  `settings` (the settings table, the config files, the output streams),
  `stores` (`Session`: my book, the fold, the catalogue and the personal
  layer), `spellings` (times, durations, coordinates and numbers in),
  `render` (the approval block, tables, numbers out), `grammar` (the
  offer line, its terms and places, a resolved `Part`), `guarantees` (the
  guarantee settings as offer fields), `entry` (give, want, offer,
  withdraw, option, exercise, place), `drafts`, `options` (windows,
  premiums, demand; `holds`), `book` (offers, show, mine,
  status, announce, retract, fold, export, import), `categories` (looking through
  the catalogue, near words), `setup` (the first start), `clients` (the clearing
  contract, the escrow, the sealed beat, the registers, and the `Reads`
  they supply), `solving` (matches, loops, clearing, propose, the sealed
  beat),
  `beats` (beats, challenge, finalize), `deposits` (deposit,
  reservations, the escrow's acts), `registers` (cred, register),
  `claims` (contact cards, notices, cures, cases, arbitrators), `watch`
  (watch, handoffs) and `shell` (help, set, the parser, dispatch, the
  prompt, `main`); `cli/__init__.py` re-exports the public pieces. The
  `registry` setting defaults to the LoopBookRegistry on Gnosis (Peter,
  2026-10-11: work right after installation); `none` turns it off, and
  the default not being readable is a note, never an error. A test
  replaces a client on the module that defines it
  (`cli.clients._escrow_client`, `cli.stores._open_book`), where every
  command looks it up. It encodes only what the schema holds.

`contracts/`: the Solidity sources (`LoopBookRegistry`,
`TrieProofVerifier` with `SwarmAddress`, `LoopVerifier`, `LegVerifier`
with `StatementVerifier`, `BeatClearing`, `SealedBeat`, `LoopEscrow`);
the compiled artifacts the package needs ship in
`src/loopmarket/contracts/`. `scripts/build_beat.py` rebuilds them, `scripts/deploy_*.py` deploy, `scripts/gate_*.py` are the
live gates. `tests/test_artifacts.py` (with the `evm` extra) holds each
shipped artifact to its source compiled: a changed `.sol` is rebuilt in
the same commit. `LegVerifier`'s runtime is 24,487 bytes, 89 under
EIP-170's 24,576: a change to `LoopVerifier` needs another split first.

## Deployed on Gnosis (in use)

| contract | address |
|---|---|
| LoopBookRegistry (announcements) | `0xD4379E494a488411D964BebDb210C0bf628d97af` |
| BeatClearing (version pins by major) | `0x4A35ee6e86C266de94134BaD5523A8D7C8fA5cF4` |
| LegVerifier | `0x9E5A4D42B406119321C9d2C18A5064029DeFFD2b` |
| StatementVerifier | `0xAF3644Ff2eE6608D94c23EFC8F21f1f6218051b2` |
| SealedBeat | `0xfC5519dD267c8C398Cd29Fa1B9748078A180B5cE` |
| LoopEscrow | `0xddDB7276F705671673F0885aEf93B99b890Eb5A9` |
| factbond `Assertions` (the escrow's resolver) | `0x3c1B4C944398bcc30890d6A6c78f1F9AA2dFe270` |

`~/.loopmarket/config` names them. A new `BeatClearing` names its
predecessors, so cleared offers never clear again: the next redeploy passes
`--predecessors 0x4A35…5cF4 --retire 0x4A35…5cF4`. Earlier addresses keep
their beats as history (the journal lists them). Deploy only on Peter's
word.

## Known simplifications (deliberate; each has a roadmap home)

1. **Pricing.** Clearing re-checks exact rates, potentials and surplus
   (U9), and a loop carries a uniform per-leg gain. Choosing each leg's
   price and recording it is P2's design (`docs/plans/P2-clearing-pricing.md`:
   the equal log-surplus split, prices in private receipts). Every
   loop passes `per_node_ok`, divisible legs or not, until clearing
   scales quantities (question 56, Peter 2026-11-27: P2's pricing then
   lifts it for divisible legs).
   Selection is built (`selection.py`). Composition by operator,
   aggregation by quantity and declared parts are built; give-side bundles
   stay excluded (the reseller is the route), and a give's floor is in the
   record but the CLI spelling `10kg..` on a give is not wired.
2. **Candidates come from ontodag's index; place and time from the exact
   check.** Every search asks one `DimensionIndex` (review item 2), but a
   want's handover coordinates are not in its query: a give that contains
   the want's place sits above it, not in its cone. The ask upstream, when
   place pruning is worth having, is a "comparable to X" query term
   (`docs/plans/ontodag-coupling.md` §7).
3. **Geo: rectangles.** A place is a rectangle (ontodag's registry 5.0),
   a place node under one, or a region node above rectangles, and
   containment is exact; a region's covering is a lower bound, and two
   squares that only partly overlap do not match. A union of rectangles
   as one value is deferred upstream (ontodag DIMENSIONS.md §22).
4. **Books.** One book per maker (its own feed and signer), folded by
   aggregators (`docs/plans/P1-federated-book.md`). A shared Swarm book is a
   development tool only: feed compare-and-set is best effort.
5. **Guarantees.** A maker's requirements (a neutral point, a ladder,
   accepted assets, witness types, escrows, credentials) are enforced
   off chain and on; deposits are held by `LoopEscrow` and reserved per
   fill at `finalize`, and a relied-on statement's floor on the deposit of
   its subject or issuer per relying leg (question 27); a contested claim goes to the resolver fixed at
   clearing (factbond). Not built: `BeatClearing` reserving from the escrow
   itself, a taker's deposit (question 59: a deposit counts only behind a
   give), and a ruling that states an amount (factbond's to decide). The
   P3 mechanism design is factbond's (`docs/INTEGRATION.md` there).
6. **Batch auctions.** The sealed-proposal beat is built (`SealedBeat`,
   `auction.py`). Not built: Shutter as the sealing, solver bonds, the
   spread leg.
7. **No privacy layer.** Offers are plaintext. P4 is staged in
   `docs/plans/P4-privacy.md`; add no ad-hoc encryption before it lands.

## Roadmap (state)

- **P0**, the in-memory prototype: done.
- **P1**, the Swarm book: done, on two machines (books on Swarm, the
  announcement channel on Gnosis, folds as the default read path, the CLI).
  On 2026-10-11 a second laptop with its own Bee node and nothing but the
  registry setting folded a maker's offer announced from this one, to the
  same book root byte for byte; through the public gateway the same works
  since recordstore 0.22.3. The upstream asks to ontodag (`docs/plans/cli.md`
  §11) are answered: coordinates for `geo` and relative times in
  `time(...)` came with ontodag 0.32 (loopmarket 0.16.0), a public store
  opener with ontodag 0.31.
- **P2**, verifiable clearing: the contracts, the challenger, Swarm
  addressing on chain and the sealed beat are built. Open: Shutter, solver
  bonds and the spread leg, chains and netting (G4, G5), priors from data
  (G3).
- **P3**, the guarantee fabric: escrow, cover, deductible, notices, cases,
  registers and the counterparty gate are built, with factbond as the
  resolver. It went ahead of the README's gates on Peter's decisions from
  2026-09-19; decided (review item 17), the gates are restated for what
  they still guard: the record-format freeze gates a public launch, and
  factbond's scored Phase-0 run gates selling insurance from a pool. The
  README, ROADMAP and ARCHITECTURE say so, as factbond's plans do.
- **P4**, privacy: staged, not started.
- **Later**: price and capacity schedules inside one offer
  (`docs/plans/P2-loop-selection.md`, open problems).

## The 2026-10 review

The joint review is in ontodag (`docs/plans/REVIEW_2026-10.md`;
`docs/plans/review-2026-10.md` here points to it). Decided for loopmarket
so far: it is in ontodag's release gate, its chain tests run nightly and
before releases, and pyflakes runs in CI (item 5, built); one matching
engine, ontodag's index, with the default solver kept apart from the rest
of loopmarket (item 2, built: boundary B3); matching and clearing refuse an offer whose
registry or contract major differs from the installed ontodag's (item
4, built); every reader's fold re-checks a clearing book's loops, and where a
chain is configured only on-chain fills hide an offer (item 9, built:
without a chain, two books each holding a valid loop over one offer
still fail the fold, as decided); `cli.py` split by area,
with a `Reads` object and a `LegRecord` type, built first of these (item
10, built); durations and relative times in ontodag's units, `min` and
`wk`, a bare `m` or `w` refused with the fix named (item 11, built); v1/v2
offers retired after circulator's benchmark and the tests moved to v4+
(old records stay readable, pinned by the golden corpus), and
`MockClearing` renamed `BookClearing` (item 12, built); the
phase gates restated for what they still guard (item 17, under "Roadmap
(state)"). Every review item for loopmarket is decided and built
(items 5, 10, 11, 4, 9, 12, 17 and 2); what needed ontodag 0.31 (the
CLI writing a cell in a role of geo by its own name, ontodag's public
layer for the catalogue and the config) is merged into main since that
release, with the floor `ontodag>=0.31.0`. Of the
tests the review suggested (§7, question 23), loopmarket's half of
suggestions 3, 4 and 9 is built: the golden corpus of record bytes
(`tests/test_golden_records.py`), well-formed hostile records
(`tests/test_hostile_records.py`), `watch` end to end on composed and
aggregated legs (`tests/test_watch.py`) and the examples
(`tests/test_examples.py`). The hostile-record tests found that a
stranger whose address sorted first displaced a party's notice, cure or
case record in every reader's fold: decided as ontodag's question 26 and
built, each is kept under its writer's own key
(`notice/<loop>/<offer>/<writer>`, `cure/…/<writer>`,
`case/<loop>/<offer>/<kind>/<to>/<writer>`), the fold admits one only
under its writer's key, readers ask for the party's, and the old keys are
not read. They also found that `watch` reported a case record from
anyone: decided as question 28 and built, it counts a claim only from
the escrow reservation's wanter, an answer from its deposit's giver and
a ruling from its resolver. The same tests found that a
self-bonded statement passed every gate step naming another maker's
deposit: decided as question 27 and built, step 6 takes a deposit only
from the statement's subject or issuer and counts only what the escrow
has free, and the clearing reserves each relied-on statement's floor per
relying leg (`escrow.statement_slot`). Rival clearing books under a
chain were question 25, decided A and built: there `loop propose` takes
only the makers' records of the fold, the fold records rival loops
instead of failing U11, and `watch` seals a handoff only once a
finalized beat recorded its loop; without a chain U11 stays.

## The 2026-11 review

`docs/plans/REVIEW_2026-11.md` (2026-11-13; questions 54 to 57 decided
2026-11-27, the rest a discussion draft). Eight reviewers, every finding
reproduced by a script. Its §4 tables say for each finding whether it is
fixed, with the test, or which question it waits on.
Fixed that night, each with a test: the fold checks a clearing book's
`item/` and `exercise/` records (`clearing.claims_fault`), a spent hold
cannot be exercised again, an announced book that cannot be read is a
rejection line, a maker's own book is among the maker books of its own
fold (and only its own: another maker's book under the same topic name
is theirs, `cli.stores._announcer`), `ChainClearing` reads the clock
once, a register whose records do not read fails its statement, an
empty offer id names no offer, a reused price and a long decimal stay
exact (U9), and an item id followed by a newline is no whole id. Open:

- **Question 62, decided and built 2026-12-03: no link names where the
  page loads its Python runtime from**, in this page and in ontodag's.
  `?pyodide=` is gone; the address is ontodag's `demo/freedom/runtime.js`
  (copied in by `browser/build.py`), by where the page itself came from,
  and `?gateway=` says only where books are read. `browser/check.py`
  answers the pinned address from the npm copy. The published page takes
  both parameters until its next feed update (Peter's word).
- **Question 61, decided and built 2026-12-03: a batch stops at the
  first line that fails** and exits with its code (`cli.shell.run_stream`):
  a line that does not parse, one `loop` refuses, or a command that ends
  with 2. A command's own 1 is an answer ("none"): the batch goes on,
  and with no failure exits with its last command's code. The prompt
  goes on after every line.
- **Question 60, decided and built 2026-12-03: `export` writes my open
  offers**, neither withdrawn nor filled, by the fold; a withdrawal and
  a fill do not travel with a record. Moving a book with its history
  (tombstones, signatures, fills) waits until someone needs it.
- **Question 59, decided and built 2026-12-03: a deposit is a give's.**
  `bond` and `deductible` go on gives, `require_point`, `require_cancel`
  and `require_escrows` on wants (on a give: a note), and `meets` counts
  a deposit only behind a give, so a give that asks one of its taker
  matches no want. The contracts read the declaration both ways. A
  taker's deposit (a no-show at the door, a thing that comes back) is a
  piece of its own, not built.
- **Question 58, decided and built 2026-12-03: `place` refuses a word
  the pinned catalogue holds** and names a free one (`my_home`): on an
  offer line that word is the catalogue's. A place filed before the
  catalogue gained its word is noted in the block
  (`grammar._place_of_mine`). The user documents name no place with a
  word of the default catalogue (`tests/test_setup.py`).
- **Questions 63 to 85** (the review's §3b), added while the findings
  were being fixed: each is where a fix stopped short of a decision.
  63 to 70 are decided (2026-12-03 and 12-04) and built, but for what
  waits on a contract: 65's default for `beat`, the second part of 67
  (the pin carrying the register key's signed feed update) and the
  verifier's comparison of 68's escrow address. 71 is left open, and 72
  to 85 have not been put. Each decision is recorded under its question
  in the review, with what was built.
- **Decided as it stands (nothing to build):** *66*, a loop holds at
  most one option per underlying, and two holders clear in two loops.
- **Decided, not built yet:** *65*'s default: `beat` defaults to the
  BeatClearing in use wherever the default registry is in force, built
  after the contracts' decisions (it makes the contract the authority
  for every installation; the address then moves with each redeploy,
  which is a release). Built of it 2026-12-04, since neither waits on a
  contract: the guide's typed tutorial is a closed demo that starts with
  `set registry none`, and `clearing` under a chain says that nothing is
  filled until a finalized beat records it and names `propose`
  (`cli.solving.cmd_clearing`).
- **Question 67, decided and built 2026-12-04: a pinned register root
  must be the register's own.** The gate's step 4 asks the register's
  newest root, as `register_latest` reads it, whether the pinned root is
  that root or one it superseded (`Register.holds_root`,
  `gate._tie_faults`): in the clearing, the fold's re-check and the
  solver's pass, whatever the gate's clock. `Register.commit` files each
  superseded root under `past/<root>`, so it is one read; a register
  begun before the index is walked by its links from `chain.walk`. No
  reader of the newest root: every leg resting on a register is refused
  (U7), so a test's gate, clearing or solver is given one. Only a gate
  that rebuilds a beat's evidence is `tied=False`. Not built: the pin
  carrying the register key's signed feed update, with the next
  contract change; until then the contract convicts no forged pin.
- **Question 63, decided 2026-12-03 and built 2026-12-04: a description
  is at most 512 characters** (`schema.MAX_DESCRIPTION`): the concepts
  of one thing in total, and by the same rule an acceptance's
  categories, a credential's, a required leg's and a statement's
  category, which the catalogue compares the same way (found while
  building; an acceptance of 4.3 kB cost a pass 13 s). Held by the
  constructors, so a record over it is not read. A protocol number: a
  release raises it. ontodag's cost of comparing constraints is its own
  piece there, not designed.
- **Question 64, decided 2026-12-03 and built 2026-12-04: the fold
  does not weigh the escrow's holdings** (one fold for every reader), so
  a loop cleared on a deposit declared and never paid in is in every
  fold, and under a chain its beat finalizes with nothing reserved
  (THREATS T22; the guide's §7.2 says what a declared deposit is worth).
  The wanter is told: `watch` (`unbacked`, once) and `show` (a note)
  say when a fill of my want that asks a deposit has no reservation in
  the escrow I have set (`cli.deposits._unreserved`). Not built: the
  clearing contract reserving from the escrow itself.
- **Question 68, decided and built 2026-12-04: `requires.escrows`
  names the escrows a maker accepts, by address.** A deposit meets the
  list only if its `escrow` is one of them, case apart
  (`matching.meets`); an entry that is no address (the word `contract`
  in an old record, one of the golden corpus) names no escrow and is
  met by nothing (U7), and `show` says so. `set require_escrows` takes
  addresses and `mine`, the escrow the `escrow` setting names. Its
  second piece: what an escrow holds counts only for a bond that names
  it (`Reads.escrow`, carried by `escrow.held_units` and `free_units`;
  `meets` and the gate's step 6), since the escrow keeps a balance
  behind any offer id and reserves only for a bond that names it. The
  contracts check only that a deposit names an escrow: the verifier
  compares the address with its next change.
- **Question 69, decided and built 2026-12-04: a `loop/` record's
  `solver` and `found_at` are its clearing book's claim.** Under a chain
  the solver is the submitter of the finalized beat that recorded the
  loop (`challenge` prints it) and "since the loop cleared" is that
  beat's time (`cli.clients._cleared_at`, asked by `watch` and
  `countersign` through `_transfer_faults`); a loop no finalized beat
  recorded has not cleared. Without a chain both stay the book's word,
  as question 54 left the date, and no rule was added to the fold.
- **Question 70, decided and built 2026-12-04: exact potentials.** A
  set clears, and states one surplus, in whatever unit a maker counts
  (`Circulation.potentials`: two rounds, then the limit by elimination
  where a summed leg keeps a maker rising). A clearing writes loop
  record v3; versions 1 and 2 state what the rounds gave and are
  re-derived by them (`potentials_by_rounds`, `to_record(by_rounds=True)`,
  `recheck` by the record's version). Not bounded: the legs of one loop,
  so a loop built of dozens of makers costs every reader's re-check
  seconds, with the rounds as with the limit.
- **Left open on Peter's word (2026-12-04): question 71**, a rectangle
  half the circle wide in another maker's record. None of its options:
  the next discussion is whether the exact check becomes one ontodag
  query (the review has the notes under 71; question 72 is the same
  seam). Questions 72 to 85 have not been put yet.
- **Question 54, decided 2026-11-27: left as it is.** Without `beat` a
  loop's date is its clearing book's word (THREATS T21); with `beat`
  only a finalized beat fills an offer, so a backdated book fills
  nothing.
- **Question 55, decided and built 2026-11-27: no cap on a book's
  size.** The fold rejects whole a book that holds one trie node at two
  places (`federation.node_met_twice`, asked by `Aggregator.fold`, by
  `loop` and by the page before a record is read), so every record costs
  its writer a blob. A register is read by the gate, not folded:
  `Register.accreditations` walks its nodes the same way.
- **Question 56, decided and built 2026-11-27: the per-node check on
  every loop** (the cycle search, the circulation hunt, the clearing and
  so the fold's re-check), until P2's pricing scales quantities. The
  contracts check it for no loop.
- **Question 57, decided and built 2026-11-27:** matching, clearing and
  the fold's re-check refuse an offer whose catalogue pin is not the
  checking catalogue's root (`matching.catalogue_fault`), as the
  contract does; `offers` and `mine` mark such an offer `open, another
  catalogue` and `show` says why. No `repost` command yet.
- **The findings of §4 are fixed** (2026-11-27 and 2026-12-03) but for
  those that wait on a question, each with a test that failed before it
  (the tables name them; the journal has both sessions):
  - *admission*: an offer or statement record is read only if well typed
    and canonical (`Offer.from_record`, `Statement.from_record`,
    `schema.exact`; they raise only `ValueError`); an announcement that
    is no text stops no reader (`ChainAnnouncements` decodes raw logs);
    a loop record's surplus, nodes, legs and potentials are held to what
    its legs give; the fold's mutators use what they admit.
  - *clearing*: a proposal's own fields are asked first
    (`clearing.proposal_fault`) and every record is encoded before any is
    staged; the arithmetic and the records are of the book's offers, not
    the proposal's objects; the legs must hold at `found_at` too; one
    loop cannot take a capacity twice (`shared_fault`); an operator's
    give must be whole; a register that was not read is not pinned;
    `ChainClearing` records its beat before the commit.
  - *the solver*: the aggregation search prunes and has a budget, the
    cycle enumeration a budget of edges (`SolverAgent.cycle_budget`); the
    packer keeps one decimal precision; rates and surpluses are printed
    by `schema.sig` and `schema.fixed`, never through a float.
  - *the command line*: `deposit` funds only the coin and one offer per
    id; `clearing` weighs the escrow; `withdraw`, `option` and `mine` ask
    the fold; a step on a want, a reversed longitude range, an option the
    catalogue cannot read or that could never clear are refused; drafts
    keep exact prices and state files are written whole; no listing or
    error prints a key or an RPC URL; `finalize` can be run again; `watch`
    reads every loop of an offer and, under a chain, only what a beat
    recorded; three `setup` defects. What a failed command staged is not
    published by the next one; a setting is read by one rule, whoever set
    it, and one that is set and not applied is a note; a book that is
    only read is never created; a spelling that made another offer, and
    a line with two places that share nothing, are refused; `matches`
    asks the solver `loops` asks; a composed want has the same id on
    every run of a script.
  - *the documents* (§4.5): the guide's tutorial is of this software,
    the reference's signatures are the code's, and ROADMAP, ARCHITECTURE
    and the plans' status lines say what stands; the guards are under
    "Running tests".
- **The page's findings (§4.4), fixed on 2026-11-27** (BR-4 on
  2026-12-03, question 62) but for BR-7 (question 76): a book that does not read is
  left out of the page's fold; a change to the maker's book is taken
  only once its feed reads back (`MakerBook.confirm`); the registry
  reader takes only the registry's own events; the approval block
  carries loop's notes. `browser/check.py --publish` now runs the write
  path on Freedom's stand-in with the writes kept in memory, so it needs
  no postage; it was run in Chromium in both bridges. The published page
  is unchanged until its next feed update.
- **Still open in §4**: what waits on questions 71 to 85 or on a
  contract change (65, 67, 68), and PKG-1
  (0.18.1 is the version everywhere and was never tagged: a release is
  Peter's word).
- **The contracts' findings are not in the repository** (it is public
  and they are deployed). They are on Peter's laptop,
  `~/claude-night-2026-11-13/reports/`, with every reviewer's full
  report and scripts. They were run again on eth-tester's py-evm on
  2026-12-03; the result is `R4-confirmed-on-eth-tester.md` beside the
  report, the scripts in `review-loopmarket/R4-ethtester/`. Each waits
  on Peter's decision, and a change to a contract on a redeploy on his
  word.
- A fixed finding was reproduced by its test, which failed on the code
  before. A finding that waits on a question is its reviewer's own
  reproduction unless its question says it was run again.

## Conventions

- `src/` layout; tests with pytest from the repo root.
- Names are the identity at public boundaries (strings accepted where
  objects are), as in ontodag.
- **Examples are in Rome** (`41.90,12.50`; Peter, 2026-10-12 and again
  2026-12-03): no example, test, docstring or document names Ljubljana,
  its coordinates or its streets. Two things keep the older point: the
  golden corpus, whose bytes are pinned (U2), and the journal's two lines
  on the offer published on 2026-10-11, under the id it got.
- Docstrings explain why (the decision), comments why not (the rejected
  alternative). Both say what is true now: history goes to CHANGELOG.md,
  a plan or the journal, not into dated notes in the code.
- One invariant, one commit.
- **Loop, cycle, circulation.** A *loop* is any cleared circulation (the
  essay's word, and `Loop`, `LoopProposal`, `loop/`, `loop_id` in code). A
  *cycle* is the strict circle, which is what the reasoning means when it
  depends on going round (products around it, negative cycles, cycle
  packing). *Circulation* is the term when flow theory is invoked
  (`docs/plans/P2-loop-selection.md` §11).
- **Arbitrator, resolver, adjudicator.** An *arbitrator* decides a claim in
  the default form: chosen by the parties, its award final (an offer's
  `arbitrator`, `loop arbitrators`). The *resolver* is the escrow's word for
  whoever may `hold` and `resolve` a reservation (an arbitrator's key or a
  contract). *Adjudicator* and *arbiter* name factbond's ladder rungs only.
  A *contact card* (`key/<address>`, `loop contact-card`) carries only a
  key's public key, signed.
- **Clearing is not settlement.** *Clearing* is the atomic commit that
  turns a proposal into fixed obligations (`clearing.py`, U3).
  *Settlement* is the makers delivering (P3: oracles, bonds, factbond).
  *Commit* is only the recordstore or chain write. Older plan documents
  and ARCHITECTURE.md still say "settlement" for clearing; read them with
  that mapping, and use the new words.

## Working with Peter

- Peter decides; Claude records the decision and builds it. An open
  question is put on its own: the question, a concrete example, the
  options with pros and cons, and a recommendation with the reason.
- Commit and push when a piece is done. Releases (a `v*` tag publishes to
  PyPI), deployments and on-chain spending only on Peter's word.
- Never print key material, and never print an RPC URL from the config
  (it can carry a key). Throwaway signers come from
  `python3 -c 'import secrets;print(secrets.token_hex(32))'`.

## Installation (questions 34–36, decided and built 2026-10-11)

`install.sh` (one line in the README), then `loop setup` (`cli/setup.py`),
which a first `loop` on a terminal also starts: local first (a demo), and
live when a Bee node runs and the user lets setup use its wallet. The
script uses an installed Python that can run loop and fetches one through
uv only when none can; it is functions and one call on its last line, so
a download cut short runs nothing (`tests/test_install.py` runs it
against a stand-in uv). The identity is loop's own key by default, the Bee
node's key an option, and setup offers to fund loop's key from the Bee
wallet (question 35). odag's own store is left alone (it holds private
places); `loop categories` looks through loop's catalogue, and the
unknown-word hint names it (question 36). The flow is in
`docs/plans/cli.md` §16.

## Browser (identity decided 2026-10-11; the read-only page built 2026-10-12; your offers 2026-10-14)

`docs/plans/BROWSER.md`, over ontodag's `docs/plans/BROWSER.md`. The
maker's key in a browser is one key, the same in every client (Peter's
option A). For now it is a random key in a plain file, as `loop setup`
makes one; a wallet signature (dappdata) or Swarm ID will later carry that
same key, so a maker never changes address (ontodag's questions 37 and 38,
2026-10-13, its BROWSER.md §14.3). It owns the book's feed, signs
offers as now and opens sealed records, so the protocol doesn't change;
it needs a little xDAI to announce. Freedom pages read, and publish
through Freedom's own node since it takes a chunk the page signed (their
#647, in the nightly of 2026-11-12; built here 2026-11-13 with ontodag's
`FreedomWriter`, not yet run in a real Freedom). Duties with
deadlines need `loop` on a machine that stays on. The read-only page is
`browser/` with `loopmarket.browser`: the registry through the browser's
chain access or the public RPC, each book's root through its feed, the
fold by loopmarket's own `Aggregator`, the open offers; checked in
Chromium and in real Freedom Browser (`browser/check.py`,
`browser/freedom_check.cjs`). Its Swarm layer is ontodag's
`demo/freedom/swarm.js`, copied in by `browser/build.py`.

Your offers (2026-10-14, BROWSER.md §5c):
- **The maker's half of writing** works through the person's own node:
  `MakerBook` makes an offer from a line with loop's own code under the
  default catalogue, committed so its root equals `loop setup`'s.
- **The page** signs the offer id with the key file (ontodag's
  `publish.js`, `Key.signHash`) and publishes into `swarm:loop-<address>`.
  The signature check recovers in JavaScript (`attach_signature(...,
  recover=)`).
- **Withdraw** works the same way, and `browser/check.py --publish`
  checks all of it through a node.
- **Announce my book** (`browser/announce.js`) builds and signs the
  transaction `loop announce` sends, an EIP-1559 call of
  `announce(string,uint8)` on Gnosis, after asking with the fee; its
  bytes are pinned against eth_account (`browser/test/`). The check
  stops at an unfunded key. Sent live once on Peter's word (2026-10-14)
  from the page maker key (`~/.loopmarket/page_maker_key`,
  `0xE2bFB757…`, its book `swarm:loop-e2bfb757` announced and empty;
  BROWSER.md §5c).
- **Next:** drafts and the ledger.

The published page: `bzz://2abb4979d03acd202fe547cdb1902b86b06bd9ce16c341cd9cfe4d9a2e6b5442/`
(2026-10-15, feed update 5, on Peter's word: loopmarket 0.18.0 with
ontodag 0.34.0, your offers and announcing included), behind the feed
manifest `a0e5384a…` and the names `loopmarket.gwei` and `loopmarket.eth`;
it loads the shared Pyodide. Checked before the feed moved: through the
node (with `--publish`), through Freedom's provider and as an iPhone
reads, each equal to the native fold. Before it, `56f9ce1b…` (2026-10-12,
read-only).
`browser/build.py --publish --no-feed` uploads a version without moving the
names.

## Upstream to watch

- **coincurve on Python 3.14.** coincurve 21.0.0 (March 2025) has no
  Python 3.14 package and its source build fails ("Expected exactly one
  LICENSE file in cffi distribution"), so on Ubuntu 26.04's Python the
  `swarm` and `sig` extras do not install; the user guide's §1 gives the
  workaround (`uv tool install --python 3.12 --with-executables-from
  ontodag "loopmarket[swarm,chain,sig]"`).
  The fix is merged upstream (ofek/coincurve PR #225, "Prepare coincurve
  22.0.0 for Python 3.14"), unreleased as of 2026-12-03; issue #219 asks
  for the release, #223 is the build error. Peter, 2026-10-11: keep
  checking, and keep coincurve rather than any pure-Python secp256k1. When
  a release supports 3.14: install `loopmarket[swarm,chain,sig]` with pipx
  on 3.14, run the suite there, drop the guide's note and this entry.

## Starting a session

1. `git status` and `git log --oneline -5` here, and in ontodag before
   relying on its behaviour. Check "Upstream to watch" above (`gh api
   repos/ofek/coincurve/releases/latest`).
2. Read "The 2026-11 review", "The 2026-10 review" and "Roadmap
   (state)" above.
3. Before changing code, run the suite or the test files the change
   touches; `tests/test_boundaries.py` always.
4. When the state, a rule or a decision changes, update its line here in
   the same commit.
