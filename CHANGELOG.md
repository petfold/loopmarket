# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/), and this project adheres to
[Semantic Versioning](https://semver.org/).

Started 2026-09-11. Releases are tag-driven (`v*` tags run
`.github/workflows/publish.yml`, PyPI trusted publishing).

## [Unreleased]

### Added

- **The market page publishes from Freedom Browser** (`docs/plans/BROWSER.md`
  §5c). Freedom's nightly of 2026-11-12 takes a single-owner chunk the
  page signed (asked for as freedom-browser#647), so a maker's key file
  owns the same book, `swarm:loop-<address>`, there as through a node.
  Making and withdrawing an offer go through Freedom's own node with
  ontodag's `FreedomWriter`; Freedom pays, chooses the batch and asks the
  person. Checked in ontodag against a stand-in written from Freedom's
  source and against bee-js; not yet run in a real Freedom. The page
  behind `loopmarket.gwei` gets it with its next feed update.

### Changed

- **`clearing` under a clearing contract says that nothing is filled
  until a beat records it** (question 65, decided by Peter 2026-12-04).
  With `beat` set every read of the fold asks the chain what is filled,
  so the fills `clearing` writes into my book hide no offer: it printed
  `cleared …` and exited 0, and every offer stayed open with not a
  word. A note on stderr now says so and names `propose`, the command
  that clears and posts the beat. The guide's typed tutorial is a closed
  demo: it starts with `loop set registry none`, as
  `examples/triangle.loop` does, so nothing others announced is folded
  into its answers. The default for `beat` itself, decided with these,
  is not built: it waits for the contracts' decisions.
- **A pinned register root must be the register's own** (the 2026-11
  review's R2-02; question 67, decided by Peter 2026-12-04). A proposal
  pins each register at a root, and the clearing opened that root
  wherever its blobs were: a store anyone wrote, holding a status record
  and a fresh heartbeat, pinned under a trust root's name, cleared a
  loop with the real register readable beside it, and every fold
  admitted the record. The gate's step 4 now asks the register's newest
  root, as `register_latest` reads it, whether the pinned root is that
  root or one it superseded (`Register.holds_root`), in the clearing, in
  the fold's re-check and in the solver's pass. A register files each
  root it supersedes under `past/<root>` at `commit`, so the answer is
  one read however long its history; a register begun before that index
  is walked back by its `prev` links (`chain.walk` says where they
  begin). **For callers:** a gate, a `BookClearing`, an `Aggregator` or a
  `SolverAgent` with no reader of the registers' newest roots now
  refuses every leg that rests on a register (U7); a solver that pins
  the newest roots passes `register_latest=registers.get`, as `loop`
  does. `beat.challenge_beat` takes `register_latest` too.
  `CounterpartyGate.over(..., tied=False)` is for rebuilding what a
  submitter chose (`find_evidence`). Not checked on chain: the contract
  reads no feed, and the pin will carry the register key's signed feed
  update with the next contract change.
- **`require_escrows` names the escrows I accept, by address** (the
  2026-11 review's R1-10; question 68, decided by Peter 2026-12-04).
  `requires.escrows` was documented as "the escrow kinds accepted" and
  compared with nothing: a want listing `contract`, any other word, or
  an address was met by every deposit that named any escrow at all, one
  of the giver's own making included. Now the list holds escrow
  addresses, and a give's deposit meets it only if its `escrow` is one
  of them (compared without regard to case). At the prompt
  `set require_escrows` takes addresses and `mine`, which stands for the
  escrow the `escrow` setting names and is written into the record as
  that address; any other word is refused with the fix named. **A want
  already posted with `require_escrows contract`** keeps its record and
  its id, but the word names no escrow, so no deposit meets it and
  nothing is matched with it: `loop show` says so, and the want has to
  be withdrawn and posted again. The record's shape and version do not
  change. The contracts still check only that the deposit names an
  escrow; comparing it with the want's list comes with their next
  change, so until then this is held by matching, the clearing and
  every reader's re-check, and a challenger cannot convict it.

- **`watch` and `show` say when a fill of my want has no reservation
  behind it** (the 2026-11 review's question 64, decided by Peter
  2026-12-03). The fold does not weigh what an escrow holds, so that
  every reader computes one fold: a loop cleared on a deposit that was
  declared and never paid in is in every fold, and with `beat` set its
  beat finalizes too, `finalize` reserving nothing. The wanter is the
  one exposed. With `escrow` set, `loop watch` prints `unbacked ID in
  loop …` once for each fill of a want of mine that asks a deposit and
  has no reservation in that escrow, and `loop show` on the want notes
  it for as long as that is so. The user guide (§7.2), the reference
  (`meets`, `finalize`) and the threat register (T22, new) say what a
  declared deposit is worth with a chain and without.

- **Under a chain a loop's solver and its date are the beat's** (the
  2026-11 review's R2-13; question 69, decided by Peter 2026-12-04). A
  loop's id hashes its legs, so a second clearing book can hold the same
  `loop/<id>` with another `solver` and another `found_at`, and the fold
  keeps the record of the owner that sorts first. Where `beat` is set,
  the commands no longer read either field for what it claims.
  `loop challenge` names the beat's submitter as the loop's solver, and
  the record's own word, where it differs, as its clearing book's claim.
  For a give performed by a title register's transfer, "since the loop
  cleared" in `watch` and `countersign` is the time of the finalized
  beat that recorded the loop, and a loop no finalized beat recorded
  has not cleared. Without `beat` both stay the clearing book's word, as
  before (THREATS T21). `challenge` also prints the surplus exactly now,
  as the other commands do.

- **A description is at most 512 characters** (the 2026-11 review's
  R1-3; question 63, decided by Peter 2026-12-03). The catalogue compares
  the constraints of a description with each other, so the cost of a
  matching pass grows much faster than the description: one well-formed
  give whose concept was `about(count(1) … count(400))`, 4.6 kB, added
  15 s to every reader's every pass, and 1600 catalogue words as
  separate concepts as much. Now the concepts of one thing total at most
  512 characters (`schema.MAX_DESCRIPTION`), and so do the other
  descriptions the catalogue compares: an acceptance's categories, a
  bond's asset, a credential's or a required leg's category, a
  statement's. `Thing` and the other constructors raise `ValueError`
  over it, a record holding one is not read (the fold rejects it as
  unreadable), and `loop give` and `want` refuse the line with the
  count. The longest thing the grammar makes, a route with both ends and
  both times at full precision, is about 350 characters. **An offer
  already posted over the bound is no longer read by anyone.** No record
  version changes.

- **What an escrow holds counts only for a bond that names it** (the
  second piece of question 68, decided by Peter 2026-12-04). A reader
  with an escrow set asks it by offer id, and `LoopEscrow` keeps a
  balance behind any id, whoever paid it in. So a give whose bond named
  an escrow of the giver's own, with the amount paid into the escrow in
  use behind its id, was matched and cleared, while `finalize` reserves
  only for a bond that names its escrow: nothing was reserved for the
  wanter, and the giver could take the amount back. Now `matching.meets`
  and step 6 of the counterparty gate count what was read only for a
  bond that names the escrow it was read from. The address travels with
  the reading: `escrow.held_units` and `free_units` carry it as
  `.escrow`, `Reads` has an `escrow` field, and a solver or a clearing
  takes it from the readings it is given. A solver outside this package
  that passes its own callable as `escrow_held` should set
  `Reads(escrow=ADDRESS)` beside it; without an address the holdings
  count for any bond that names an escrow, as before.
  `CounterpartyGate` and `CounterpartyGate.over` take `escrow`.

- **A loop clears, and states the same surplus, in whatever unit a maker
  counts** (the 2026-11 review's R2-15; question 70, decided by Peter
  2026-12-04). A maker's scale is its own unit of account, so multiplying
  all of one maker's amounts changes no trade. The potentials were found
  by raising whoever is short for one round per maker and one more,
  every maker starting at 1, and a set still rising then was refused.
  Where a leg sums its gives (a composed leg, an aggregated one, a want
  of parts) the least potentials can be a limit those rounds approach
  for ever, and whether they do depended on the units:
  `examples/delivery.loop` stated 104.08% as written, 77.78% with the
  grocer's amounts times 11/10, 10.80% with them times 3/2, and was
  refused with them doubled. It bears 104.94% in each. Now the limit is
  solved for exactly (`Circulation.potentials`), and the surplus is the
  bisection on that test. Nothing unsafe cleared before: where the
  rounds settled the potentials were right and the surplus erred low.
  **Loop record v3** states the exact potentials and surplus; a clearing
  writes it, and `register_roots` no longer decides the version. Records
  of versions 1 and 2 are re-derived by the rounds as before
  (`potentials_by_rounds`, `surplus_by_rounds`,
  `LoopProposal.to_record(by_rounds=True)`), so every clearing book and
  the golden corpus keep re-deriving; the corpus gains two v3 records. A
  composed loop found by this release states a surplus that an older
  `loop` re-derives differently: readers of clearing books move with the
  release. The contracts hold no surplus and check the posted potentials
  leg by leg, so they are untouched.
- **A batch stops at the first line that fails** (the 2026-11 review's
  R5b-17; question 61, decided by Peter 2026-12-03). `loop < script` ran
  every line and exited with its last command's code, so a refused
  `place` was followed by the give that named it, published without the
  place, and the script exited 0. Now the batch stops at a line that does
  not parse, that `loop` refuses, or whose command ends with 2, prints
  `loop: stopped at line N` and exits with that line's code. `loops`,
  `matches`, `clearing`, `drafts` or `handoffs` with nothing to report
  (exit 1) is an answer: the batch goes on, and with no failure it exits
  with its last command's code, as before. A script that relied on the
  lines after a failed one being run has to be changed. The prompt is as
  it was.
- **`loop export` writes my open offers** (the 2026-11 review's R5a F6
  and D1 F16; question 60, decided by Peter 2026-12-03). It wrote every
  offer record of the book and nothing else, so `import` into a new book
  brought a withdrawn offer and a filled one back open, and other makers'
  offers along with mine. Now it writes my offers that are neither
  withdrawn nor filled, their states read from the fold as `mine` reads
  them. `import` publishes what a file holds, as before, and says when a
  record is another maker's. Moving a book with its tombstones,
  signatures and fills is not built.

- **A deposit is a give's, and what asks one a want's** (the 2026-11
  review's R5a F14; question 59, decided by Peter 2026-12-03). `bond`,
  documented as "my deposit on every give", landed on wants as well, and
  a want's declared deposit met a give's `require_point`, though no
  command funds it and no clearing reserves it. Now `bond` and
  `deductible` go on gives only; `require_point`, `require_cancel` and
  `require_escrows` on wants only, with a note in a give's block that
  they were not applied; and `matching.meets` counts a deposit only
  behind a give, so a give that asks a deposit of its taker matches no
  want. A taker's deposit, against a no-show at the door or for a thing
  that comes back, is not built.

- **`loop place` refuses a word the catalogue holds** (the 2026-11
  review's R5a F1; question 58, decided by Peter 2026-12-03). On an offer
  line a catalogue word is the catalogue's, so a place filed as `home`
  under the default catalogue, where `home` is a category, made offers
  with no rectangle and no handoff address, and two makers 760 km apart
  matched. `place` now refuses the name, writes nothing and prints the
  line to type (`loop place my_home ...`). A place filed before the
  catalogue gained its word still reads as the catalogue's word, and the
  approval block has a note saying so. The README, the guide and the
  reference name their places `my_home`, `bruno_farm`, `chen_shop` and
  the like: most everyday names (`home`, `shop`, `farm`, `venue`) are
  categories of the default catalogue.

- **The examples are in Rome throughout.** The point every example,
  test, docstring and refusal used (`46.05,14.50`) and the places around
  it are now `41.90,12.50` and its neighbours, and the handoff address a
  street there; the guide's tutorial prints the ids those offers get.
  The golden corpus keeps its records (U2).

- **`browser/check.py --publish` runs on Freedom's path, and uploads
  nothing there** (the 2026-11 review's BR-14). The check's stand-in for
  Freedom's provider answers `swarm_getCapabilities`, `swarm_publishChunk`
  and `swarm_publishSingleOwnerChunk` as Freedom's node would, each
  address computed and each feed update's signature checked, and keeps
  what the page writes in memory. The maker check then publishes and
  withdraws an offer under a throwaway key with no postage used, reads
  the book back from what the stand-in holds, and declines one write
  halfway to see that the page holds no offer nobody can see.
  `tests/test_browser.py` no longer reads the developer's own
  `~/.loopmarket/config` (BR-13).
- **An offer is matched and cleared only under the catalogue root it
  pins** (the 2026-11 review's R1-7 and R5b-5; question 57, decided by
  Peter 2026-11-27). Matching compared a give's catalogue pin with the
  want's and clearing compared the proposal's with its own, and nothing
  compared an offer's pin with the catalogue judging it: two offers
  written under one root were paired by a node whose catalogue had
  moved, under knowledge their makers never saw (under the old root an
  apple was no fruit; under the new one it is, and the pair cleared).
  Now matching, clearing's step 0, the fold's re-check and a challenger
  refuse an offer whose pin is not their catalogue's root
  (`matching.catalogue_fault`), as the clearing contract already
  requires of every offer in a beat. The offer stays in its book; `loop
  offers` and `loop mine` show it as `open, another catalogue`, `loop
  show` names the two roots, and it matches again once re-posted. What
  it costs: after a catalogue move (an ontodag minor that moves core,
  or a write into a catalogue you keep yourself) open offers match
  nothing until re-posted, and a reader's fold rejects loops cleared
  under the old root, so without a chain those offers read as open
  again; with one the chain's fills stand. An unpinned catalogue takes
  only offers that pin nothing.

- **A price is a limit for divisible quantities too** (the 2026-11
  review's R2-03; question 56, decided by Peter 2026-11-27). A loop
  clears only if every maker's want, at its own price, covers what that
  maker gives at its own price (`per_node_ok`). The check was skipped
  when every leg was divisible, on the ground that quantities scale, and
  since 2026-09-14 they do not: a fill takes the want's own quantity.
  At the prompt every quantity with a unit is divisible, so `give 10kg
  apple 100` and `want 10kg vegetable-box 45` cleared 10 kg each way
  when the other maker's prices made up the product. Now the cycle
  search, the circulation hunt and the clearing ask it of every loop,
  and the clearing's reason reads "no per-node surplus: a maker would
  give more than it gets on its own scale". Fewer loops clear: a trade
  that resizing a quantity would make fair is refused, until clearing
  scales quantities (`docs/plans/P2-clearing-pricing.md` §6). The fold
  re-checks clearing books by the same step, so a loop cleared earlier
  that fails it is rejected by a reader's fold from this version on.

- **In Freedom the page saves your searches back to their file**
  (ontodag's question 48): the file pickers are on by default there now
  that Freedom 0.8.8 is released, which grants a page the file it was
  given. An older Freedom refuses them once and downloads from then on,
  as before.

### Fixed

- **No link names where the market page loads its Python runtime from**
  (the 2026-11 review's BR-4; question 62, decided by Peter 2026-12-03).
  The page took `?pyodide=URL` and loaded Pyodide from there, and served
  from a web address it took the runtime from `?gateway=URL` too, so a
  link was enough to run its writer's script in the page where a maker
  opens their key file. The address is fixed in ontodag's `runtime.js`,
  which both pages share, and follows only where the page itself came
  from: Freedom, the node that served it, or the public gateway.
  `?gateway=` still says where books are read. The page behind
  `loopmarket.gwei` gets it with its next feed update.
- **A term of an undeclared head is refused as it was typed.** A
  `head(value)` token whose head the catalogue does not declare, with a
  range in its value (`via(41.3..41.5,2.0..2.3)`), was read as a bare
  time and refused as `unknown category: time(via(...))`, a term nobody
  typed. It is now an unknown category under its own spelling, and the
  hint is about what is missing, the head (`via` is no head in the
  catalogue, the heads near it, `odag -f CATALOGUE put via PARENT`),
  where it advised a `put` of the whole term. And where a catalogue marks
  no handover head, the refusal of a bare time or place names lines that
  work: for the kind that was typed (it said `geo` for a time), in the
  catalogue loop reads, and `handover` first where the catalogue has no
  such word (odag refuses a parent it does not know). The test runs the
  lines as printed.

- **An offer record is read only if it is well typed and canonical** (the
  2026-11 review's R1-1, BR-3, R1-2, R1-9, R1-11 and BR-8). A record is a
  stranger's bytes, and `Offer.from_record` checked versions and shapes,
  never types or spelling:
  - a field of another type (a window starting at `"a"`, a number as a
    category, a list as the witness type) read, re-encoded to the bytes
    it came from, passed the fold, and raised in the first listing or
    matching pass of every reader of the registry;
  - a quantity spelled `1e999_999_999` made every reader's fold compute
    that power of ten (the exponent guard stopped at the underscore);
  - a record with a field left out, a key its version does not define, a
    number spelled `6/2` or a list out of order was admitted under the id
    of the canonical offer, which its own bytes do not hash to (the
    chain's verifier asks `sha256(record) == id`);
  - one record whose id could not be computed rejected its maker's whole
    book;
  - a concept holding a newline and tabs wrote a row of its own into
    `loop offers` in a pipe.

  Now every field is asked for its type when an offer is built (text
  without control characters for the names, whole numbers within 64 bits
  for the nonce and the times), a v4+ record's numbers are read by the
  new `schema.exact` (`n` or `n/d`, the one spelling `rat` writes), and
  `from_record` returns an offer only when the record is the canonical
  bytes of that offer. It raises `ValueError` and nothing else, so the
  fold rejects the one record. No record this package ever wrote is
  affected: the golden corpus reads as before.

- **One book that does not read no longer stops the market page** (the
  2026-11 review's BR-1 and BR-2). `MarketPage.fold` copied every
  announced book with no guard, and counted its offers by parsing them:
  a book whose blobs were gone (a maker's postage ran out), or one
  holding a single `offer/` record the schema refuses, ended the fold
  for every reader of the page, where `loop fold` left that book out.
  The page now leaves it out the same way, with its reason in the books
  table, counts the records under `offer/`, and fails only when no book
  at all could be read (a node that is down is an error, not an empty
  market). Checked by the Python tests; the page itself was not run in a
  browser after this change.
- **A change to your book in the page is yours only once its feed reads
  back** (the 2026-11 review's BR-6 and BR-9). The page asked its Python
  to publish, and uploaded afterwards; by then `MakerBook` had dropped
  the prepared offer and taken the new book as the maker's. When the
  upload or the feed write failed, Publish again answered "that offer was
  not prepared here", and the next line with no price took its price
  from an offer nobody could see. `publish` and `withdraw` now only stage
  the change, and `MakerBook.confirm(root)`, which the page calls after
  the feed has read back, takes it. The page also reads the key, its
  topic and the writer once per change (a key file opened in the seconds
  of a publish had its feed signed for the other key's book root), lets
  no key be made or opened and no book be read until the change is
  through, and takes a second click on Withdraw as the first.
- **The page's approval block carries the notes `loop` prints** (the
  2026-11 review's BR-11). `loop give` marks a price reused from an
  earlier offer with a note and refuses it in a batch nobody watches;
  the page showed the block without it. `MakerBook.prepare` answers the
  block with its notes under it, and the notes alone as `notes`
  (`cli.entry.offer_and_notes`).
- **The page takes only the registry's own events** (the 2026-11
  review's BR-10). `registry.js` applied every log the RPC answered
  with: a `Retract` from another contract removed a maker's
  announcement, and a log with one topic, or a block number that is no
  number, stopped the page. Only this contract's `Announce` and `Retract`
  in the shape the contract emits are taken now; the rest are counted,
  said in the page's registry line, and left out.
- **A saved-searches file that does not read says so** (the 2026-11
  review's BR-12). A file of the right format holding a search with no
  name, or a list where text belongs, raised past the page's handler, and
  Open did nothing. `SavedSearches.from_text` raises `ValueError` for
  every such file, naming the search, and the page shows it.
- **What a command raises is one line** (the 2026-11 review's R5b-19,
  R5a F12 and F13, and part of R5b-25). End of input at a question, an
  extra that is not installed (recordstore's message named its own
  extra, not `loopmarket[swarm]`), a division by a price of zero and
  web3's own errors reached the person as tracebacks; each is now one
  line and exit 1, and a setup that stops at the first start no longer
  ends `loop`. `show` prints a time no calendar holds as `@seconds`, and
  lists under an offer only its own maker's options: a stranger's give
  naming mine as its underlying, with a window ending past every
  calendar, made `show` of my own offer raise. `import` reads every line
  before it publishes one and names the line that is no offer record,
  and with no FILE it is refused in a batch, where it swallowed the
  commands after it. `-o FILE` is written once the command has
  succeeded; opened first, a failed command left the file empty.
- **What a failed command staged is not published by the next one** (the
  2026-11 review's R5b-20). A batch or the prompt keeps one book open
  for all its lines, and a record a command had staged before it failed
  went out with the next command's commit. After a command that did not
  succeed the book is read again from its store.
- **A setting is read by one rule, whoever set it** (the 2026-11 review's
  R5b-22 and R5a F15). `set` had rules of its own: it took `claim_max 0`,
  a `default_asset` priced at zero, a `bond` in words and a
  `require_cancel` above `require_point`, each of which every later give
  or want refused, and a validity that had ended, under which every
  offer was published expired. And what `set` did refuse arrived
  unchecked by a flag or the environment: `LOOP_ORACLE=junk` went into
  an immutable give, and a `beat` typed without `chain:RPC_URL@` read as
  no clearing contract, so the book's fills were the authority again.
  Each guarantee setting now has one reader, run by `set` and by
  publishing; `beat`, `escrow` and `auction` are refused wherever they
  are read unless they are `chain:RPC_URL@CONTRACT` (an escrow's address
  alone stays a declaration, an auction may be `memory:`); an offer
  whose validity has ended, or that requires a credential the catalogue
  has no word for, is refused; and `set` under a flag or a variable
  that wins says what stays in force.
- **The reference's signatures are the code's** (the 2026-11 review's
  REF-2 to REF-6). Eleven headings were a refactoring behind: `reads=`
  was in none of the seven checks that take it, `free` not in the gate,
  `receipts`, `cycle_budget` and `reads` not in `SolverAgent`.
  `tests/test_reference.py` now reads every signature heading against
  the code, and §17 against the parser and the settings. `LegRecord`
  and `OfferRegistry.loop_legs` are documented; a dozen small
  inaccuracies are corrected (`notice.fault`'s keyword is `key_`, the
  pins are gate 7, a beat pins the majors `"6"` and `"0"`).
- **The roadmap, the architecture and the plans say what stands** (the
  2026-11 review's D1 F11, ARCH-1 to ARCH-7, CLAUDE-1 to CLAUDE-4 and
  PLAN-1 to PLAN-3). ROADMAP ticks what passed (the second machine, the
  upstream asks, the counterparty gate, options and cover, the escrow's
  changes), has lines for the October review's items, the installation
  and the market page, and names the contracts in use on Gnosis.
  ARCHITECTURE §5 lists the book's keys of today, §2 what is enforced,
  §9 the solver's methods. README's index of plans has the journal and
  the pointer to the October review, and eight plans' status paragraphs
  say what is built since. Two tests hold the index to `docs/plans/` and
  CLAUDE.md's map of the code to the modules.
- **The guide's small errors** (the 2026-11 review's D1 F07, F08, F17,
  F18, F19). Installed by hand, `odag` was not on the PATH: the lines
  for uv and pipx now put it beside `loop`. The triangle line set
  `LOOP_HOME` only, so the script's `place` lines went into the reader's
  own ontodag store: it sets `ONTODAG_HOME` too. An offer with no place
  is not "anywhere": a give that names none meets only wants that name
  none. The draft example names its draft; the guide says which
  snippets run as written; the README's first block is called a sketch.
- **The guide's tutorial is of this software again** (the 2026-11
  review's D1 F06). Since ontodag's registry 6.0 every offer pins `6.0`,
  and the guide's blocks of §3 to §7 still printed `registry 5.0` with
  the ids and roots that followed from it. They are the output of a run
  under the guide's clock again, and a test holds the first offer of §3
  to what `loop` prints.
- **An asset the catalogue lacks is said when it is set** (the 2026-11
  review's D1 F02). The guide's `set default_asset 'xdai xDAI 1'` went
  through without a word where the catalogue has no `xdai` (the default
  one has none), and every give and want after it was refused with the
  advice `odag put xdai money`, which writes to odag's own store. `set`
  notes a category the catalogue lacks, in `default_asset`, `bond`,
  `require_accepts` and `require_credentials`; the refusal names the
  catalogue loop reads and says what a word added to it does to its
  root. The guide says which lines the tutorial's catalogue needs for
  guarantees, options and items, and that the default catalogue has
  `money` and no `xdai`, and none of the option, item and operator
  heads (D1 F03).
- **`loop status` says what the other commands say** (the 2026-11
  review's D1 F19). It printed `maker = (unset)` where the identity in
  force was the key's address, and counted the catalogue's root among
  the categories, one more than `loop categories` says.
- **`loop set catalogue market.od` names one file from every directory**
  (the 2026-11 review's D1 F15). The config kept the path as typed and is
  read from every directory, so from the next one the catalogue was
  another file or none, empty without a word, and a give answered
  `unknown category`. `set` keeps the path absolute, as ontodag keeps its
  own store, and likewise the `rs:` and `file:` paths of `book`, `peers`,
  `registry` and `registers`; a catalogue with nothing there yet is a
  note.
- **`loop help` prints each setting under its name and flag** (the
  2026-11 review's D1 F14). The table gave a name eleven columns and a
  flag eighteen, so half the flags ran into their text and most rows ran
  off the screen. A setting's text is wrapped at 80 columns now.
- **A composed want has the same id on every run of a script** (the
  2026-11 review's D1 F12). Its nonce was the wall clock where every
  other offer's is the session's clock and the count of the maker's
  offers, so under `set now` a script's composed wants changed id with
  each run.
- **`loop matches` lists the legs `loop loops` goes through** (the
  2026-11 review's D1 F13). It asked the offers with no reads and no
  gate, and matching refuses an option without a gate, so an option's
  leg was in a loop and in no listing; an offer the chain had filled was
  still listed. Both commands ask one solver now (`SolverAgent.matches`,
  the simple legs of a pass).
- **The suite runs after `pip install -e ".[test]"`** (the 2026-11
  review's D1 F01). `tests/test_handoff.py` made a signer's address while
  it was imported, so without the `sig` extra pytest stopped at
  collection and ran nothing; it skips now, as the six modules beside it
  do, and a boundary test collects the suite with every optional package
  hidden (B1). The README and the guide say that a test skips without
  its extra.
- **Spellings that made another offer are refused** (the 2026-11 review's
  R5a F19). `give 1e3 apple` was one of the unit `e3`; `٣kg apple ١٠٠`
  was three kilos for a hundred; `give 5kg apple 12,50` took a reused
  price and a square of the Earth for its place; a thing with no bare
  category took whatever price was last, an option's premium included;
  `--premium 5_000` and an `exercise` price of `1.5e3` were read by
  Python's rules; and a private name for `mass(10kg..)` went into an
  offer where the term typed out is refused. Each is refused now, and
  the refusals of `3..5`, `3kg..5kg:2kg` and `3g..5kg` name what is
  wrong. A price the block prints as `100/3` reads back as typed.
- **A draft is offered as its line would be** (the 2026-11 review's R5a
  F17). A composed draft took `valid(3d)` and was offered for the
  setting's 30 days: it is refused, as on a simple draft. `offer NAME`
  refuses a draft whose words the catalogue in force does not know (a
  draft holds its terms resolved, and a new ontodag minor moves the
  catalogue). And it reads the drafts again before writing them back:
  a draft made in another terminal while the question waited was lost.
- **A guarantee that is set and not applied is a note** (the 2026-11
  review's R5a F14). A `deductible` with no `bond`, a `require_cancel`
  with no `require_point`, and a `require_cancel` on an offer with no
  time ahead of it (none named, one that has begun, an open start) were
  left out of the offer without a word. Each is now a line in the
  approval block that says why.
- **A line with two places that share nothing is refused** (the 2026-11
  review's R5a F16). `give apple HERE THERE 5` and `give apple today
  tomorrow 5` were published and could meet nothing: a thing is in the
  intersection of its terms, so the index filed no such give. The line
  is refused with the two terms named; for either of them, make two
  offers.
- **`install.sh` does nothing when its download is cut short** (the
  2026-11 review's R5b-25). Under `curl ... | bash` a script of plain
  commands ran whatever part of it had arrived. It is now functions and
  one call on the last line. A uv already installed that is too old for
  `--with-executables-from` is named, with the fix, before anything is
  installed, and an `odag` of your own is named before loop's replaces
  it.
- **A book that is only read is never created** (the 2026-11 review's
  R5b-23). A peer's book, a register's or the one `challenge --book`
  names was opened as the session's own book is: a mistyped `rs:` path
  made an empty directory and read as a book with nothing in it. Such a
  path is now an error that names it; an announced book that is not
  there is a book not read, as before.
- **`loop handoff ID TEXT` says when the handoff is already sealed** (the
  2026-11 review's R5b-21). It changed nothing and said nothing, and the
  counterparty went on reading the first text. It now names whom the
  handoff is sealed to and for which loop, keeps the new text for loops
  still to come, and exits 1 where the offer is filled and none can come.
- **`loop deposit` no longer sends the coin for a bond in another asset**
  (the 2026-11 review's R5b-4). `deposit` funds a give's bond in the
  chain's native coin, and it sent the bond's quantity as that coin
  whatever asset the bond named: with `bond = '1000sat btc 5'` it asked
  the key for 1000 xDAI and printed "1000sat btc: deposited". A bond is
  funded only when it is the coin as `default_asset` names it (its
  categories and its unit; with no default asset, the unit `xDAI`).
  Another asset is refused when the give is named and left out of the
  sweep with a line saying why.

- **Three `loop setup` defects** (the 2026-11 review's R5b-10, R5b-11
  and R5b-13).
  - Setting up again with another choice of ontology filled the
    catalogue into the store already there: "core" after "core with
    physics" still held physics, under a root nobody else pins, and
    setup said "done". The catalogue is now built afresh beside an
    existing store, which is kept under a dated name when it differs.
  - "A key of loop's own … separate from the node" kept the configured
    key when an earlier run had chosen the node's key; a new key is made
    in that case.
  - The dated copy of Bee's `config.yaml` that setup keeps before adding
    an address to the withdrawal whitelist was created with the umask's
    mode, though the file holds the node's keystore password. It is
    0600. An address already listed is not added again, a trailing
    comment and a block list's own indentation are kept, and a list
    written over several lines is refused with what to add.

- **`watch` reads every loop of an offer, and under a chain only what a
  beat recorded** (the 2026-11 review's R5b-6, R5b-7 and the second half
  of R5b-2). `watch` read a filled offer by the first of its loops:
  - A divisible give filled by two loops was reported once, its handoff
    sealed to one taker, and one of the two handoffs sealed to its maker
    opened; the other taker never got the pick-up address. Every loop
    is now told, sealed for and read.
  - Under a chain it printed "filled" from a fill in a book, which is a
    pending beat's or a rival's, while `mine` showed the offer open, and
    never spoke of it again. It now prints `pending` until a finalized
    beat has recorded the loop, then `filled`.
  - When the chain recorded the rival of the loop the fold's fill
    names, the handoff was refused and every pass ended in an error.
    The handoff now goes to the counterparty of the loop the chain
    recorded, and theirs is opened.

  A `seen` file from before this change names an offer where it now
  names an offer and a loop; it is read as that offer's first loop.

- **`loop clearing` says what it clears over, and `propose` asks for its
  contract first** (the 2026-11 review's R5b-15). With a registry set
  and no peers, `loop loops` found a loop over the announced books and
  `loop clearing`, which runs over my own book, exited 1 without a word;
  it now says that the announced books are not cleared over there.
  `loop propose` with no clearing contract set failed only after
  copying every maker's offers into my book and committing; it opens
  the contract first.

- **`loop finalize` can be run again, and says when a reservation
  failed** (the 2026-11 review's R5b-9). The command sent `finalize`
  first and exited 0 whatever followed. With every reservation refused
  by the escrow a script saw success; a reservation lost to an RPC error
  was lost for good, since a finalized beat cannot be finalized again
  and the second run reverted before reaching the escrow; and once
  anyone else had finalized the beat, the clearing's own run reserved
  nothing. It now reads the beat's state first, skips the transaction
  for a finalized beat, reserves what the escrow does not hold yet, and
  exits 2 when a reservation was refused.

- **A second `loop commit` in a beat leaves the first one's salt** (the
  2026-11 review's R5b-8). `commit` keeps the sealed bundle and its
  salt, then sends the commitment. A second `commit` in the same beat
  was refused by the sealed beat only after it had overwritten the kept
  salt, so `reveal` failed and the solver was out of the beat it had
  committed to. The second commit is now refused first, and a
  commitment the beat refuses keeps no file.

- **No listing and no error line prints a key or an RPC URL** (the
  2026-11 review's R5b-14). An RPC URL can carry a provider's key
  (`https://host/v2/KEY`). `loop set` and `loop status` printed
  `registry`, `beat`, `escrow` and `auction` whole, and when the RPC
  could not be reached the error line carried the URL's path. An
  endpoint is now shown as its scheme and host
  (`chain:https://host/…@0xContract`; a URL with no path or login is
  shown as it is), and error lines are stripped of the configured
  endpoints' paths, queries and logins. `bee_signer` was shown as
  `<hidden, ends c0de>`, sixteen bits of the key; it is `<hidden>`.

- **An option that could never clear is not written** (the 2026-11
  review's R5a F11). An option is for its give's whole quantity, held
  from now. `loop option` wrote one, with exit 0 and no note, over a
  give that was partly filled (the hold then finds no capacity), over a
  give that stands only later than the hold begins, and `--for` a want
  of less than the whole, which `show` and `watch` had named as demand.
  The first two are refused with the reason, and only a want of the
  whole quantity counts as demand for an option.

- **A step on a want is refused, whatever it is** (the 2026-11 review's
  R5a F10). The reference says a step or floor on a want is refused; the
  check let a step of 0 and a step equal to the quantity through, so
  `want 10kg:10 …` made an indivisible want where `want 10kg …` is
  continuous. The two cleared differently and printed the same approval
  block. A want now takes only the step its bare spelling means, and a
  want made elsewhere with another one says so in its reading.

- **`withdraw`, `option` and `mine` know a fill in another book** (the
  2026-11 review's R5a F5). The fill of a cleared offer is in the
  clearing's book or on the chain, never in its maker's. The three
  commands asked my own book alone, so for a give another book had
  cleared `show` said "filled" while `mine` said "open", `withdraw`
  wrote the tombstone and exited 0, and `option` wrote an option on it.
  They now ask the fold, as `show` does. `mine` therefore reads the
  announced books; where they do not fold, it reads my own book and
  says so.

- **A draft keeps a decimal price, and loop's state files are written
  whole** (the 2026-11 review's R5a F4 and R5b-24). `loop draft NAME want
  … 12.5` raised `TypeError` (the price is exact once read and the file
  could not hold it), and because the drafts file had been opened for
  writing first, every draft after the failing one was lost.
  A draft's price is now kept in the spelling a record uses. The drafts
  file, `watch`'s `seen` file, the pending handoff texts and a sealed
  beat's salt are each written to a temporary file and renamed into
  place, private to the user; and `watch` takes a `seen` file that does
  not read as empty, with a line, where it failed every pass until the
  file was removed by hand.

- **`loop option` publishes no vocabulary the catalogue does not read**
  (the 2026-11 review's R5a F3; U7). `give` and `want` refuse an unknown
  term. `loop option` built `option(<concepts>)` and asked nobody, so
  under a catalogue with no `option` head (the default one, where
  `option` is an everyday word) it published a give no want can name,
  and `set options on` added one to every give. The option is refused
  with the reason; under `options on` the give is published alone and
  its notes say why.

- **A longitude range typed the long way round is refused** (the 2026-11
  review's R5a F2). ontodag reads a longitude range as the arc east from
  its first bound, so `41.85..41.95,12.6..12.4` is 359.8° wide, all the
  world but the strip that was meant, and `-122.3..-122.5` likewise.
  `loop give`, `want` and `place` took it, with a note that read as a
  small box; the index could not file the give, so it never matched,
  and the exact check paired it with a want on the far side of the
  world. A place of half the circle of longitude or more is now refused
  when typed, with the range the other way round.

- **A register of a few blobs that lists as millions of records fails
  its statement** (question 55's neighbour). The fold rejects a book
  that holds one trie node at two places; a register is anyone's book
  too, read by the counterparty gate and not folded, and the gate lists
  an issuer's accreditations in it. `Register.accreditations` now walks
  the nodes under its prefix first and raises on a repeat, which the
  gate reports as a register that does not read (U7).

- **A statement record is read only if it is well typed and canonical**
  (found on 2026-11-27 by mutating a presented statement and folding
  it, after the review's R3-4). As for an offer's record:
  `Statement.from_record` took a time spelled as a string or a float and
  a key the record does not define, and the fold admitted under
  `cred/<subject>/<id>` bytes that do not hash to `<id>`. It now reads a
  record only if it is the canonical bytes of the statement it reads as,
  with text where text is read, and raises `ValueError` otherwise; the
  fold also refuses a presented statement carrying a field it does not
  have.

- **A posted beat is known whatever the book then says** (the 2026-11
  review's R2-11). `ChainClearing.submit` rehearses, posts the beat with
  its bond, then commits to the book. When the commit refused or raised
  after the rehearsal had accepted, the receipt said "rejected" and
  `ChainClearing.beats` held nothing of a beat that would finalize. The
  beat is now recorded before the commit, and a receipt that follows a
  failure names it ("beat N is posted, and …"). A rehearsal also encodes
  the records it would write, a proposal of the wrong shape posts
  nothing, and the evidence, the rehearsal and the commit are all of
  the loop as the book records it, so a proposal handed in with float
  shares is posted and recorded under one id.

- **With a failure prior, the packer finds the best set of its own
  order** (the 2026-11 review's R2-17). The prior-weighted score is a sum
  of 50-digit decimals; the search added them and the order's key
  negated the sum at the default 28 digits, so the bound left a branch
  that tied the incumbent and the tie-break (fewer legs) never ran: a
  loop with no surplus stayed in the chosen set. The whole search now
  runs at the weights' precision and prunes only beyond rounding. The
  default prior, 0, compares exact products and was not affected.

- **Exact numbers where a float stood** (the 2026-11 review's R2-10 and
  R2-08; U9). A record's amount may have 4300 digits, and `float()` of a
  rate or a surplus beyond 1.8e308 raises: one want priced at 401 digits
  against an ordinary pair made the solver commit the loop and then
  fail in its own log line, losing the pass, and made `loop loops`,
  `matches` and `clearing` end in a traceback for every reader. Rates and
  surpluses are now printed by `schema.sig` and `schema.fixed`, which
  give what `%.4g` and `%.2f` gave, reckoned in integers, and the
  Bellman-Ford search takes the log of a rate's numerator and
  denominator. And a minimum surplus is the decimal typed: compared as
  a float, a loop whose surplus was exactly 0.005 was refused as "below
  minimum" and dropped by the baseline solver.

- **A copy of a cleared loop cannot restate what its legs give** (the
  2026-11 review's R2-13). A loop's id hashes its legs alone, so anyone
  can write `loop/<id>`: a second clearing book that copied a cleared
  loop's legs and fills passed the fold's re-check whatever its record
  said of surplus, rates and potentials, and displaced the honest record
  in every fold where its owner sorted first. The re-check now holds a
  record's `surplus`, `nodes`, `legs` and `potentials` to what the legs
  give and rejects one that differs.

- **A loop is cleared only if it holds at the time it names** (the
  2026-11 review's R2-05). `BookClearing.submit` judges a proposal at
  its own clock and wrote the proposal's `found_at` into the record
  unchecked, and every reader's fold re-checks the record at that time.
  An honest clearing handed a valid loop dated 0 committed it: its
  offers were filled in the clearing's book and, the loop being
  rejected by every fold, open in everyone else's. `submit` now
  verifies the legs at `found_at` too, read as a fold reads them, and
  refuses with the reason otherwise.

- **Clearing reckons with the book's offers, not the proposal's
  objects** (the 2026-11 review's R2-09; U3, U9). Each leg was
  re-derived from the book, and the balance, the fills and the loop
  record were then read off the `Offer` and `Leg` objects the solver
  handed in. Offers whose rates multiply to 1/4 cleared when the
  proposal's objects carried other prices under the book offers' ids,
  and shares handed in as floats wrote a float potential into the record
  under a loop id no reader could re-derive. `BookClearing.submit` now
  rebuilds the loop from the book's own offers once the legs verify, and
  the arithmetic, the loop id in the receipt and every record written
  are that loop's.

- **A proposal of the wrong shape is refused, and nothing is staged**
  (the 2026-11 review's R2-06, R2-20 and R2-12). `BookClearing.submit`
  copied a proposal's `solver` and `found_at` into the loop record and
  staged the fills before that record: a solver id in bytes raised on
  the last write, leaving six fills staged with no loop, which the next
  honest commit landed, and the book failed U11 from then on. Register
  pins that were no pairs raised, and a register pinned twice was
  checked under one root and recorded under the other. `submit` now asks
  the proposal's own fields first (`clearing.proposal_fault`) and
  refuses with the reason, and `OfferRegistry.mark_filled` encodes every
  record before it stages any.

- **The cycle enumeration is bounded by its work** (the 2026-11 review's
  R2-07). `enumerate_cycles` stopped after `limit` cycles found, and a
  cycle below the minimum surplus counts for nothing: twenty makers each
  giving an apple at 100 and wanting one at 99 cost every `loop loops`
  six seconds, thirty a minute, a hundred hours. The walk now follows at
  most `budget` edges (300,000, about a third of a second;
  `SolverAgent.cycle_budget`), then reports the cut as it reports
  `limit`'s, and the solver adds what Bellman-Ford certifies.

- **The aggregation search ends** (the 2026-11 review's R1-4). For a
  want that no six gives add up to, the baseline solver tried every
  subset of up to six of the gives that serve it: one want for 1000 kg
  beside thirty gives of 1 kg cost every `loop loops`, `clearing` and
  `propose` ten seconds, a hundred such gives hours. `aggregate_legs`
  now leaves a branch the remaining gives cannot fill (which cuts no
  branch holding a set, so the leg found is the same) and ends a want's
  search after `budget` nodes, 10,000 by default, with no leg.

- **One loop cannot take a capacity twice** (the 2026-11 review's
  R2-04). Clearing weighs each leg against the book as it stood before
  the proposal and asks "an offer used twice" of offer ids, so capacity
  that two different offers draw on was asked of nobody. One loop sold a
  flat and an option on it (a hold on the whole flat that could never be
  exercised), two options on one flat (their holds share one key, so one
  holder's replaced the other's), or the same car through two offers of
  its seller. Each was refused as two proposals in a row. The clearing
  now totals what a loop's fills and new holds take of an option's
  underlying, refuses two options on one underlying in one loop, and
  applies the per-item rule across the loop's own legs
  (`BookClearing.shared_fault`); the fold's re-check asks the same of a
  loop in a clearing book.

- **An operator's give is weighed against what is left of it** (the
  2026-11 review's R2-16). A composed leg takes an operator's give whole
  (the courier's run that moves the box), and `check_composition` skipped
  the quantity gate for it without asking what was left. A courier's ten
  runs with three booked directly were composed and sold again as ten:
  the commit landed, then U11 raised, and the clearing's own book failed
  the check at every later commit. The leg is now refused unless the
  whole of the operator's give is still there.

- **A register a clearing cannot read is not pinned** (the 2026-11
  review's R2-01; U7). A clearing reads each register a proposal pins,
  and its reader may answer `None` for one it does not read, as the
  command line's does. The gate then held `None` under the register's
  name, counted it as pinned, and skipped every check of it: a statement
  resting only on registers this node could not open passed its path,
  freshness, revocation and suspension steps with nothing read, for any
  proposal or announced loop record that pinned them at any string. Such
  a register is now left out, and the statement fails as unpinned, in
  `BookClearing.submit`, in the fold's re-check and in a challenger's
  evidence.

- **`loop clearing` weighs what the escrow holds** (the 2026-11 review's
  R5b-3). With `escrow` set, `loops` counted a give's deposit only as far
  as the contract holds it, and `clearing` built its solver and its
  checklist without those reads: a leg whose required deposit was
  declared and never paid in found no loop and cleared all the same,
  into fills that without a chain are the truth for every reader. Both
  now read the escrow's holdings and free shares.

- **`loop deposit ID` names one offer** (the 2026-11 review's R5b-16).
  A prefix that two of my gives share funded both, where `withdraw` says
  "ambiguous", and an empty id (a script's unset variable) swept every
  give. An id is now resolved as `withdraw` resolves it; an unknown one
  reads "no such offer of yours".

- **Two rival clearing books under a chain no longer end the fold** (the
  2026-11 review's R5b-2). Where a clearing contract is set, two announced
  clearing books that each hold a valid loop over one offer are rivals
  the chain decides between (question 25). `loop` recorded them and then
  committed the folded book with the plain U11 check, which raised: every
  folding command of every reader ended in a traceback, for two
  announcements by anyone. The commit now excuses the recorded rivals
  (`OfferRegistry.commit(rivals=)`). Without a chain the fold still
  fails, as decided, and says so in one line where it printed a
  traceback.

- **An announcement that is not text stops no reader** (the 2026-11
  review's BR-5). The registry's `announce(string, uint8)` emits whatever
  bytes it is given. `loop` read the log through web3's event decoder,
  which is strict about UTF-8 and decodes every log of the call at once,
  so one announcement whose book was the bytes `ff fe` raised for every
  reader of that registry, for good: with the default registry each
  `loop` then read "my book alone", with a registry that was set every
  read command failed. The page, with its own decoder, was not affected.
  `ChainAnnouncements.announced` now asks for the raw logs (one call for
  both events) and decodes them itself: such an announcement is its
  owner's latest, of a book nobody can open, with U+FFFD where bytes or
  control characters stood, and the other announcements stand.

- **A book of a few kilobytes no longer reads as millions of records**
  (the 2026-11 review's R3-5; question 55, decided by Peter 2026-11-27).
  A recordstore trie node does not say where in the trie it sits, so one
  small node could be the child of every branch above it: five blobs,
  4.7 kB, announced as a book read as 65,536 records and cost every
  reader's fold 3.5 s and 300 MB, and nine blobs read as 4.3 billion.
  The fold now walks a book's nodes before reading a record and rejects
  whole one that reaches a node on two paths ("holds one trie node at
  two places", `federation.node_met_twice`); `loop` and the market page
  ask the same before they copy an announced book, and
  `audit_manifest` counts a book rejected whole as accounted for. A book
  written through recordstore repeats no node. No cap on a book's
  records is set. Needs `recordstore>=0.26.0` (its `refs_under`), which
  is the new floor.

- **A clearing book's item claims and exercises are checked at the fold**
  (the 2026-11 review, `docs/plans/REVIEW_2026-11.md`). The fold re-checked
  a clearing book's loops, fills and holds (review item 9) but took its
  `item/` and `exercise/` records on the loop's id alone. So anyone could
  announce a clearing book holding one valid loop, their own or a copy of
  someone's, and add records under it:
  - a claim on another maker's item, after which that maker's offer of it
    cleared for no reader (the per-item rule read the planted claim);
  - an exercise that emptied a hold its holder had paid for, or one with
    a negative quantity that held an offer back from everyone;
  - a record that was no record, which raised in every solver pass that
    read it.

  Each such record must now be one clearing its loop could have written
  (`BookClearing.claims_fault`): a claim for a give of the loop, under its
  maker, on an item it names, with that offer and an end clearing could
  have set; an exercise of a give the loop took, from a hold the book
  holds for the leg's wanter, of no more than the leg took. Otherwise the
  loop is rejected with its records, as for a wrong fill. All of a book's
  exercises of one hold together take no more than the hold keeps, so a
  hold spent in one loop is not spent again in the next; and a hold whose
  exercises outrun it keeps nothing, never less (`OfferRegistry.held`),
  so it cannot take from another holder's hold.
- **An announced book that cannot be read no longer stops the fold.** The
  command line read every announced book whole before the fold's own guard
  saw it, so one book whose bytes did not read (a root naming a blob that
  is gone, a value that is not JSON, a key that is not UTF-8, a value
  nested 100,000 deep) ended `offers`, `fold`, `loops` and `watch` for
  every reader of the registry, and the default registry is public. Such
  a book is now a rejection with its owner's name (`loop fold` prints
  it), as the aggregator's own rule has it since 2026-10.
- **A maker sees the loop that cleared its own offers.** A reader's own
  book was folded in whole but left out of the maker books a clearing
  book's loops are re-checked against. So in the fold of each party to a
  loop that loop was rejected ("unknown offer: … is in no maker book"):
  its offers stayed open there and `watch` reported no fill, while every
  other reader saw them filled. A reader's own announced book is now
  among the maker books of its own fold.
- **Two makers under one Swarm topic name see each other.** The fold
  took an announced `swarm:TOPIC` for the reader's own book whenever
  the topic was the reader's, whoever announced it. Another maker's book
  under the same topic was then never read: its offers were missing
  from the reader's fold, without a word. A book is the reader's own
  when the announcement's owner is the reader's identity and its book
  the reader's.
- **An empty offer id names no offer.** `loop withdraw "$ID"` with the
  variable unset withdrew the maker's only offer, for good: every id
  starts with the empty prefix. `withdraw`, `show`, `option` and
  `exercise` now refuse it.
- **The command line keeps two more numbers exact (U9).** A price reused
  from the memory with no quantity typed was multiplied by the float 1.0,
  so `give 3 apple 100` then `give apple` stored the decimal a float
  prints as where 100/3 was meant. And a decimal of more than about 16
  digits was printed through a float, so the approval block, `show` and
  `offers` showed another number than the offer holds.
- **An item id followed by a newline is no whole id.** `item(<64 hex>\n)`
  passed the guard that makes an item term an equality, and lay below
  the real item: a maker's second offer of one item went past the
  per-item rule.
- **A beat that is posted is a loop the book takes.** `ChainClearing`
  read the clock three times: for the beat's evidence, for the rehearsal,
  and again for the commit after the beat was on chain. An offer whose
  validity ended in between passed the rehearsal and failed the commit,
  so the beat and its bond were posted for a loop the clearing's own book
  then refused. A proposal is now judged at one instant, read once
  (`submit` and `rehearse` take `now`).
- **A register whose records do not read fails its statement.** A
  register is anyone's book, and the counterparty gate read its heartbeat,
  chain link and accreditations as they came: one that was no record of
  its kind raised out of the gate, and with it out of every solver pass
  and clearing that weighed a statement resting on that register. The
  statement now fails with its step named, as every requirement that
  cannot be checked does (U7); so does a title register's item record
  that does not read (`witness.transfer_faults`).

## [0.18.1] — 2026-10-29

ontodag 0.35.0, and one ontodag minor at a time. ontodag 0.35.0 ships core
v14, and the default catalogue `loop setup` builds (ontodag's prelude and
its `core` pack) moves with it: root `55b9805e…` under 0.34.0,
`ea5f06c5…` under 0.35.0. Offers pinned to different catalogue roots never
pair, and 0.18.0's open floor let installs since 2026-10-25 take 0.35.0
while the market page and earlier installs stayed on core v13, so the
market had quietly split in two.

### Changed

- **`ontodag>=0.35.0,<0.36.0`** (Peter, 2026-10-29): core v14 for
  everyone, and a ceiling at the next minor, since a minor may move core
  and so the default catalogue's root. Each ontodag minor becomes a
  loopmarket release. Backward compatibility across catalogue versions is
  not kept yet: an offer pinned to core v13 no longer pairs with one made
  now, and a home set up under 0.34 keeps its v13 catalogue until `loop
  setup` builds it again.

## [0.18.0] — 2026-10-15

The market in a browser, and your offers from it; and ontodag 0.34's
registry 6.0. A role of geo takes its rectangle bare, so an offer whose
`from` or `to` names a rectangle gets a new spelling and so a new id;
offers written under registry 5 keep their records and ids and are
refused for matching until re-posted. Floor `ontodag>=0.34.0`.

### Added

- **Your offers in the market page** (`loopmarket.browser.MakerBook`,
  BROWSER.md §5c). Opened through your own Bee node, the page makes an
  offer from a line with loop's own code (`cli.entry.offer_from_line`),
  shows loop's approval block, signs the offer id with a key the person
  keeps in a file, and publishes it at once into the book `loop setup`
  names for the key (`swarm:loop-<address>`). It reads the book's feed
  first, so what another device published stays, then uploads through
  the node, checks the upload is retrievable, and moves the feed. Withdraw
  goes the same way. `browser/check.py --publish` does all of it through a
  node under a throwaway key and reads the book back natively.
- **Announce my book from the page** (`browser/announce.js`): the
  transaction `loop announce` sends, an EIP-1559 call of
  `announce(string,uint8)` on Gnosis, built, RLP-encoded and signed in the
  page with the key file, after the page has shown the key's balance and
  the most it can cost and asked. Its bytes equal eth_account's for the
  same key and fields (`browser/test/`, run by `tests/test_page_js.py`).
- **`OfferRegistry.attach_signature(..., recover=)`**: the recovery that
  checks a signature (fail closed) may come from elsewhere; the page
  recovers with its JavaScript secp256k1, where loop's signer does not
  install.

- **Saved searches in the market page** (`loopmarket.browser.SavedSearches`,
  `MarketPage.search`, BROWSER.md §5b): a name and categories, as `loop
  offers` takes them, run after every reading of the market, with the
  offers not seen before marked. Kept in a local JSON file, never on
  Swarm; saved back in place where the browser allows it, downloaded
  where it does not (ontodag's `localfile.js`). The page builds the
  default catalogue in memory for them (`cli.setup.fill_catalogue`, the
  same root as `loop setup`'s; about 8 s, once per visit). `browser/check.py`
  drives it through the page's buttons against the native search.
- **A read-only market page for Freedom Browser** (`browser/`,
  docs/plans/BROWSER.md §5a). The page runs loopmarket under Pyodide:
  - it reads the books announced on Gnosis, through the browser's chain
    access (`window.ethereum`) or the public RPC;
  - it finds each book's newest root through its feed, over Freedom's
    `window.swarm` or a node over HTTP;
  - it folds the books with loopmarket's own `Aggregator` and lists the
    open offers.

  `loopmarket.browser.MarketPage` is its Python. Checked in Chromium
  against a real node (the offers equal the same fold computed natively)
  and in real Freedom Browser.

### Fixed

- **The page's catalogue pins the root `loop setup`'s catalogue has.**
  Built in plain memory it had no root, so offers made under it would
  have matched no offer made with `loop` (mixed pinning is refused). It
  is now committed over a memory store, and its root equals the `rs:`
  catalogue's (equal knowledge, equal root).

- **The market page works on iPhones.** On iOS, Pyodide calls function
  pointers through a JavaScript trampoline, and JSPI cannot suspend Python
  across it (Meinhard saw "JavaScript frames found between
  WebAssembly.Suspending and WebAssembly.promising" in Freedom on an
  iPhone). The page now reads by retrying there (ontodag's `pycall.js`,
  `MarketPage(js_store, bridge=RETRY)`): a fold that reaches a blob not yet
  fetched stops, the page fetches it and folds again. `browser/check.py
  --iphone` runs the page as an iPhone does (ontodag BROWSER.md §15).

### Changed

- **A role of geo takes its rectangle bare**, following ontodag's
  registry 6.0 (its question 50): `from(48.1..48.3,16.1..16.3)`, as `geo`
  itself does. `from(geo(…))` is still taken, and offers, drafts and the
  approval block show the bare spelling. Under registry 6, offers pinned
  to registry 5 are refused here until re-posted, as at every major.
  Floor `ontodag>=0.34.0`.

## [0.17.1] — 2026-10-11

### Added

- **`loop retract`** (Peter, 2026-10-11): takes my standing announcement
  off the registry, so its readers stop folding my book. The book itself
  stays where it is, and a reader who names it as a peer still reads it.
  With nothing standing it is refused, so no transaction is sent for
  nothing. Until now, only the API could retract.

### Changed

- **The install script asks for `loopmarket>=0.17.0`**, the first release
  with `loop setup`. Right after the 0.17.0 release a fresh install met a
  lagging index, got 0.16.1, and failed at its setup step; now a lagging
  index fails at the install, with uv's message.

## [0.17.0] — 2026-10-11

### Added

- **One line installs loop** (questions 34 and 35, Peter, 2026-10-11):
  `curl -fsSL https://raw.githubusercontent.com/petfold/loopmarket/main/install.sh | bash`.
  It needs no `sudo`. It installs uv if missing, installs the Swarm
  version when a Bee node answers at `BEE_API` (else the local one), and
  uses an installed Python that can run loop. Only when none can does it
  fetch one for loop alone: 3.11 or later, and 3.11 to 3.13 for the Swarm
  version until coincurve supports 3.14. `odag` is installed beside
  `loop`, and the setup runs at the end. `--uninstall` removes loop and
  asks before deleting `~/.loopmarket`.
- **`loop setup`**, the first start's dialog. It asks for the ontology
  (ontodag's core by default, the same root everywhere; domain packs; or a
  store of yours) and the identity: a key of loop's own by default, or the
  Bee node's key. It asks where the book lives (`swarm:loop-<address>` or
  this machine). With a node it then handles the postage (the node's
  batch, or a purchase only on a yes), the key's xDAI (0.01 from the
  node's wallet only on a yes, adding the key to Bee's withdrawal list if
  asked, with a dated copy of `config.yaml`) and the announcement.
  `--defaults` spends nothing. A `loop` started on a terminal before any
  setup runs it first; `setup.json` records what was chosen, never a key.
- **`loop categories [WORD]`** (question 36, Peter, 2026-10-11): what is
  above and below a word in loop's catalogue, and its top when no word is
  given. For an unknown word it names the near ones (`lawnmower`: near it
  `lawn-mower`).

### Fixed

- **`loop --version` printed 0.14.5** from 0.15.0 to 0.16.1: the string in
  `loopmarket/__init__.py` was not bumped with `pyproject.toml`. A test
  now pins one to the other.
- **The unknown-word hint pointed at the wrong store.** It said "`odag put
  WORD PARENT` adds it to the catalogue", but after the setup loop's
  catalogue is `~/.loopmarket/catalogue`, not odag's own store, so the
  word landed where loop never looks. The hint now names the near words,
  `loop categories`, and `odag -f CATALOGUE put WORD PARENT`. It also warns
  that a word of your own gives your catalogue a root no one else has, so
  none of your offers match theirs.

### Changed

- **`loop` reads the registry on Gnosis by default** (Peter, 2026-10-11:
  it works right after installation, with nothing to set). The `registry`
  setting defaults to the deployed LoopBookRegistry through Gnosis's public
  RPC, so `loop announced`, `offers` and `fold` see the announced books on
  a fresh install; `loop set registry none` (or `off`) keeps a session to
  its own book. If the default cannot be read (no `chain` extra, no
  network, no Bee node), `loop` says so once on stderr and answers from
  your book; a registry that was set and cannot be read is still an error.
  The example scripts set `registry none`, and the suite runs with it.
- **`loop help` starts with a link to the User Guide** (Peter,
  2026-10-11).
- The `swarm` extra asks for `recordstore[bee,feeds]>=0.22.3`, whose
  stores never ask for a postage batch only to read. So a fresh node with
  no batch folds the books announced on the registry.

### Documentation

- The user guide's installation section starts from the install script
  and the setup. By hand, it covers a recent Ubuntu (`pipx`) and Python
  3.14, where coincurve, the `swarm` and `sig` extras' secp256k1 library,
  has no release yet (`uv tool install --python 3.12`).

## [0.16.1] — 2026-10-11

### Fixed

- **A missing extra is one line naming the command, not a traceback.** A
  reader of a chain registry without the `chain` extra got a Python
  traceback from `loop` (found reading through the public gateway,
  2026-10-11). Every missing-extra error (the chain clients without
  `[chain]`, signatures and sealed handoffs without `[sig]`) is now a
  `MissingExtra`, a `RuntimeError` as before, and `loop` prints it as one
  line naming the `pip install`, exit 1.

## [0.16.0] — 2026-10-11

Places are ontodag's rectangles (its questions 29, 30 and 33, decided by
Peter 2026-10-11; ontodag 0.32's registry 5.0 and contract 0.7), and time
terms read ontodag's relative times (its question 31).
Offers that name a place get new spellings and so new ids; offers written
under registry 4 keep their records and ids and are refused for their
major (review item 4) until their makers re-post them.

### Changed (with ontodag 0.32; the floor is `ontodag>=0.32.0`)

- **A place is a rectangle, typed as ontodag types it.** At the prompt a
  coordinate literal is ontodag's `geo` parameter typed bare:
  `41.90,12.50+-5km` (the square 5 km either way; `±` works too),
  `41.90,12.50` (the rectangle its digits cover) or bounds
  `41.85..41.95,12.4..12.6`; offers carry ontodag's canonical bounds,
  `geo(41.855033..41.944967,12.439544..12.560456)`, and a role writes one
  by geo's name, `from(geo(…))`. `loop place NAME LAT,LON+-SIZE [ADDRESS]`
  files a private place under its rectangle. The old `LAT,LON,RADIUS` is
  refused with the fix named (`41.90,12.50+-5km`); its radius is the size
  either way of the square that holds its circle.
- **Exact squares match less often than cells did.** A cell rounded a place
  outwards to a coarse grid, so nearby places often shared one; handover
  places match only when one holds the other, and partial overlap is no
  match. The triangle example's shop is now 3 km around its point (it was
  4 km), inside the flat's square.
- **A time term is read by ontodag's code** (its question 31, decided by
  Peter 2026-10-11): `now`, `today`, `tomorrow` and offsets from now are
  ontodag's relative times, so a term reads the same in `loop` and `odag`.
  `..` is an open end there: `..+90d` in a time term is now everything up
  to 90 days from now, where it meant "from now"; `now..+90d` says the next
  90 days (the `terms` example is `home now..+90d`). `valid(..B)`, the
  offer's own field, still stands from now. A relative instant alone
  (`time(+2h)`) is now taken, as `odag` takes it, where it was refused.
- `examples/*.od` carry ontodag's prelude 5 (`geo` under
  `rectangle-dimension`), and the examples' Barcelona is
  `geo(41.3..41.5,2.0..2.3)`.
- `Ontology.cell_term` is `Ontology.geo_term`; `declare_place(name, where)`
  takes any parameter of `geo`.

### Removed

- `loopmarket.spacetime` (`geohash`, `cell_bounds`, `cell_for_coords`), and
  `cli.radius_m` and `cli.parse_coords` (`cli.coords` checks a coordinate
  literal).
- `Ontology.current_spelling` and the index's respelling of a pre-0.31
  offer's bare cell in a role: such offers pin registry 4 and are refused.

### Tests

- The tests' cells are readable rectangles that nest as the cells did,
  with gaps between siblings (exact cells touch, and touching rectangles
  share an edge); `tests/test_places.py` replaces `test_cells.py` and
  `test_spacetime.py`.
- The chain tests' registry pins follow the installed registry's major
  instead of naming 4, so they survive a major.

## [0.15.0] — 2026-10-10

The 2026-10 review's items 10, 11, 4, 9, 12, 17 and 2 (ontodag's
`docs/plans/REVIEW_2026-10.md` §8): the command line split by area, with
a `Reads` object and a `LegRecord` type; durations in ontodag's units;
offers of another ontodag major refused; every loop of a clearing book
re-checked by the fold; v1/v2 offers retired, made and matched no more,
their records read as before; and the phase gates restated. No record
byte or id changes, which a golden corpus now pins. Beside them, the
tests the review suggested (§7) found faults, fixed below: what `watch`,
`cure`, `answer` and `rule` do with a sealed record they cannot read or
that comes from someone who is not the leg's party, and `watch`'s fill
line for an operator's give. Item 2 changes how the searches
find their candidates, not what they find, and keeps the baseline
solver apart from the rest of loopmarket.

### Changed (with ontodag 0.31; the floor is `ontodag>=0.31.0`)

- **A cell in a role of geo is written by its own name, `from(geo(u2e4x))`**
  (ontodag's review question 14, decided by Peter 2026-10-10: in a role
  of geo a bare word names a place). `loop` publishes a cell that way —
  from coordinates (`from(41.90,12.50,5km)`), a private place's cell, or a
  cell typed by its name — and refuses a bare word that is neither a
  catalogue place nor one of your own, naming both ways out
  (`from(sydney)` used to be read as a block in southern Turkey), and a
  `geo(...)` cell outside the geohash alphabet. New offers therefore get
  new ids where an older offer spelled the same cell bare; those older
  offers keep their ids and still match (the index's respelling, below).
- **ontodag's public layer instead of its CLI's private names.** `loop`
  opens a catalogue with `ontodag.open` and puts its Bee flags in
  `ontodag.settings.OVERRIDES`, where it reached into `ontodag.__main__`;
  its config file is read and written by `ontodag.settings`'s
  `read_config(path)` and `write_config(cfg, path)` (the review's item 10,
  the settings half), where it carried copies. The floor is
  `ontodag>=0.31.0`.

### Changed

- **Under a chain, the chain decides proposals too** (ontodag's review
  item 22, question 25, decided by Peter 2026-10-10: A). `loop propose`
  (and `outcome`) absorbed the whole fold into the proposer's clearing
  book, so a valid loop in anyone's clearing book kept every proposer
  off its offers, posted or not: announcing loops and never posting them
  froze those offers. Now, with peers or a registry, my book takes only
  the makers' records of the fold (`OfferRegistry.absorb(clearing=False)`,
  `CLEARING_KEYSPACES`). Where a clearing contract is set, two announced
  clearing books that each hold a valid loop over one offer are rivals,
  not a failed fold: both loops stay, the fold records one
  `rival/<loop>/<rival>` per rival with both owners and the offers they
  share (`Aggregator(chain=True)`, `rival_claims`, `Session.rivals`,
  printed by `loop fold`), and U11 excuses exactly those claims
  (`verify_loop_atomicity(rivals=)`). And `watch` seals a handoff only
  once a finalized beat recorded the loop (its book root pinned, its
  offers all in the beat's fills), so no door code goes out on a pending
  beat or a rival's fill. Without a chain U11 stays as it was.
- **A statement's deposit is its backer's, and its floor is reserved per
  relying leg** (ontodag's review item 24, question 27, decided by Peter
  2026-10-10: A; D1). The gate's step 6 checked that a statement's
  deposit was a bond in the escrow with enough free, never whose it was,
  so Mallory's self-bonded "I am a dentist" naming a real dentist's
  deposit passed every step; and at finalize the clearing reserved only
  each give's own share, so a statement's floor was checked and never
  locked, and one deposit could be counted by any number of legs. Now
  step 6 refuses a deposit whose maker is neither the statement's
  subject nor its issuer (a practice backs what it attests about its
  dentists; a dentist backs an attestation about himself), counts only
  what the escrow has free (`Reads.escrow_free`, `escrow.free_units`;
  the solver, the clearing and the command line read it), and
  `reservations_for` reserves each relied-on statement's floor on its
  deposit for the relying party, with the leg's resolver, window and
  claim period, under `escrow.statement_slot` (the escrow keeps one
  reservation per offer and loop). `CounterpartyGate.floor` names what a
  leg reserves. No record format or contract changes: the on-chain
  verifier leaves a statement's deposit to the semantic half, as before.
- **A notice, a cure and a case record are kept under their writer's own
  key** (ontodag's review item 23, question 26, decided by Peter
  2026-10-10: one key per writer, a clean break):
  `notice/<loop>/<offer>/<writer>`, `cure/<loop>/<offer>/<writer>` and
  `case/<loop>/<offer>/<kind>/<to>/<writer>`. Under one key per loop and
  offer, anyone could write a record of their own under the key a party's
  used, and the fold, keeping the first-merged value of a key, kept the
  stranger's in every reader's fold when the stranger's address sorted
  first. The fold now admits such a record only under its writer's key in
  its writer's own book, as it admits contact cards; `notice`, `cure` and
  `case_record` take the writer, and `watch`, `cure`, `claim`, `answer` and
  `rule` ask for the party's key (the leg's wanter's notice, its giver's
  cure, the reservation's wanter's claim), so a stranger's record is
  stored and never read. Records under the old keys are not read: the
  fold rejects them with the reason.
- **`watch` reports a case record only from the reservation's party**
  (ontodag's review item 25, question 28, decided by Peter 2026-10-10: A).
  It reported every claim, answer and ruling sealed to me, whoever wrote
  it, so a stranger's forged ruling looked like the arbitrator's. Now it
  reads the escrow reservation each record names: a claim counts only from
  its wanter, an answer from its deposit's giver, a ruling from its
  resolver, as `answer` and `rule` already required; anyone else's is set
  aside, said once on stderr. Without an escrow none can be checked, so
  none is reported as a claim or a ruling, and stderr says how many wait.
- **The index files an older offer's bare cell under its current spelling
  when ontodag writes cells by their own name** (ontodag 0.31, its review
  question 14: in a role of geo a cell is `from(geo(u2e4x))` and a bare
  word a place). Such an offer keeps its spelling and id; ontodag 0.31
  refuses to file a bare cell as a new name, so without this the index,
  now the one engine, would leave the offer out and nothing would match
  it. New: `Ontology.is_geo_role`, `cell_term`, `current_spelling`;
  `bare` reads both spellings. Under ontodag 0.30 nothing is respelled.
  Ready on main so that ontodag 0.31's release gate, which runs this
  suite against the candidate, finds those offers.

- **One matching engine: ontodag's index** (the review's item 2, decided
  by Peter 2026-10-10, option A). `candidate_matches`, `aggregate_legs`,
  `parts_legs` and `composed_legs` no longer try every give against every
  want: each asks a `DimensionIndex` for the gives inside a want's cones
  (one ontodag `get` per wanted thing; for a composed want, per part) and
  runs the exact checks, with the reads, on those alone, whatever the size
  of the book — no threshold. They find exactly what the give × want
  product found, in the same order (the product yielded gives in `offers`
  order, then wants, and a caller keeping the first of equal edges keeps
  the same one); the product survives only as the oracle
  `tests/test_one_engine.py` proves that against over random books of
  every record version, with fills, escrow holdings and a counterparty
  gate (`tests/oracle.py`). Each search takes `index=` (a fresh index when
  none is given), and `SolverAgent` builds one per pass and hands it to all
  four. `DimensionIndex.candidates(want, thing=None)` names a part of a
  composed want; `.query(thing)` and `.cone(want, terms)` are the two
  halves of it. The composition search leaves out of a want's query any
  term an operator's output coordinate lies under (a place filed under a
  category as well as under its cell), since the move may answer it.
  `candidate_matches_indexed` is now the older name of `candidate_matches`.
  `candidate_matches` also takes a one-shot iterator of offers now: the
  product read `offers` twice and so found nothing in one. Measured with
  the engine wired (gate G3, `docs/plans/ontodag-coupling.md` §5, both
  orders, fresh interpreters): matching alone at 200 offers a side, 3,292
  against 305 ms on a 300-category tree and 3,285 against 400 ms on the
  core pack; building the index costs 96 ms on the core pack, so below
  about 40 offers a side there the product was faster (a whole step at 10
  a side: 21 against 105 ms).
- **The baseline solver is kept apart from the rest of loopmarket** (the
  review's item 2, decided by Peter 2026-10-10, with the engine). Nothing
  but the command line imports `loopmarket.solver` now, and a new boundary
  test, B3, holds it so: `import loopmarket` no longer loads the solver
  (`from loopmarket import SolverAgent` still works, loading it on first
  use), and no module of the clearing side imports it, even inside a
  function. `auction.baseline_proposals`, which the auction's module
  imported the solver for, is `loopmarket.solver.baseline_proposals`;
  `auction.outcome` takes the reserve bid from its caller as before
  (`baseline=`). The solver imports only names `loopmarket.__all__`
  exports or the reference manual documents, by absolute path, as an
  outside solver would; the manual now documents the four it used
  without them: `matching.independence_faults`, `selection.item_of`,
  `reads.NO_READS` and `reads.authorities` (with `Reads` and `reads_of`,
  in a new section), and `Thing.exhausted`.
- **Durations and relative times are ontodag's** (the review's item 11,
  decided by Peter 2026-10-10). `loop` reads a duration (`valid(...)`,
  the duration settings, `--until`, `extend-claim`, `notice --cure`,
  `age:` and `clean:` in the requirement settings) and the offset of a
  relative time (`+90min`, `-2h`) with ontodag's own duration arithmetic,
  in its units `s`, `min`, `h`, `d` and `wk`, and prints a duration as
  ontodag's renderer does, in the largest unit the value is whole in
  (`90min`, `36h`, `2wk`; a week printed as `7d` before, and minutes as
  `m`). Its own unit table is gone. A bare `m` or `w` is refused with the
  fix named (`90m is metres in ontodag; write 90min`; ontodag has no `w`,
  and `W` is watts) instead of being read as minutes or a week, and `set`
  refuses one in a duration setting when it is set; a setting written
  before as `90m` is refused at its next use with the same fix. No other
  quantity passes as a duration either: `5km` used to be read as 5000
  seconds.
- **Matching, clearing and a challenger refuse an offer pinned to another
  ontodag major** (the review's item 4, decided by Peter 2026-10-10).
  Offers were compared only with each other (catalogue roots equal,
  majors agreeing) and clearing checked only the catalogue root, so on the
  day of a new major an upgraded node would have matched and cleared old
  offers under rules neither was written under, and the beat, which pins
  the offers' own major, would have accepted it.
  `matching.version_fault(offer)` names an offer whose registry or
  contract major differs from the installed ontodag's
  (`ontodag.dimensions.REGISTRY_VERSION`, `ontodag.CONTRACT_VERSION`),
  with both majors and the advice to re-post: `check_match` and the other
  checks refuse such an offer, `BookClearing.submit` refuses it at step 0,
  and `verify_leg`, which a challenger re-derives each leg with, gives it
  as the leg's reason. The offer is not touched: it stays in its book and
  matches on that node once re-posted under its major. At a major the
  market therefore splits by major until makers re-post and nodes
  upgrade, so a major needs announcing. `matching.major(version)` is the
  one parser of a major (the beat's pins use it too), and
  `matching.installed_versions()` reads the installed pair.
- **Every reader's fold re-checks each loop of a clearing book** (the
  review's item 9, decided by Peter 2026-10-10). Anyone may announce a
  clearing book, and the fold admitted its loops and fills on its word:
  measured before deciding, one invented loop (amara's piano lesson
  filling bruno's bicycle-repair want, which `check_match` refuses) took
  every reader's open offers from six to four, at no cost to the
  announcer. `Aggregator(..., ontology=...)` now re-derives each loop
  against the maker books with the clearing checklist's own steps
  (`BookClearing.recheck`: every offer it names in a maker book, every leg
  through `verify_leg`, a circulation whose id is the record's,
  independence, `balance_fault`), at the loop record's own time, and
  requires its `fill/` and `option/` records to be exactly the ones
  clearing it writes. A loop that fails is rejected with its reason
  (`reject/<owner>/loop/<loop id>`), its fills, holds, exercises and item
  claims with it; a record naming a loop the book does not hold is
  rejected on its own; what is left must still be whole against the
  makers (U11). An aggregator given no catalogue admits no loop. Every
  `loop` session's fold re-checks under its catalogue and gate reads, and
  `loop fold` prints what it rejected and why on stderr. Measured on
  three-leg loops: 2.4–2.5 ms a loop from 100 to 800 loops (books of 600
  to 4,800 offers), linear in the loops checked; a fold of 600 maker books
  and one clearing book of 200 loops took 26.4 s against 25.9 s before,
  the rest being the fold's own cost. Left open, as decided: without a
  chain, two books each holding a valid loop over one offer still make
  the fold fail (`P1-federated-book.md` §3).
- **Where a clearing contract is set, only its finalized fills count**
  (item 9). `OfferRegistry(store, chain_fills=...)` makes what finalized
  beats recorded (`BeatClient.filled`) the fill authority: `taken`,
  `is_filled`, `available` and `offers()` read it, each offer asked once,
  and the book's `fill/` records hide nothing; the contract settles
  races, cancelling the beat that would overfill. With `beat` set, `loop`
  reads every fold that way: `offers`, `show`, `mine`, `matches` and
  `loops` show an offer a clearing book filled as open until a finalized
  beat records it. A clearing's own book keeps the book's fills, since it
  must refuse what it filled itself. `registry.taken_on_chain(offer,
  chain_fills)` is now the one reading of the chain's fills, for the
  book, the solver, the clearing and the challenger: a want is filled
  whole, so anything recorded against it takes all of it. Before, a
  chain-filled divisible want of more than one unit (the chain records
  1/1 against a want) still looked open to the solver's hunt and to the
  clearing's step 1.
- `BookClearing.balance_fault(loop)` is the checklist's step 3, and
  `clearing.option_holds(loop, loop_id)` the holds a loop's option legs
  write; `submit`, `hold_records` and the fold's re-check share them.
- **`MockClearing` is `BookClearing`** (the review's item 12, decided by
  Peter 2026-10-10). The class clears the book in process, with the same
  checklist the chain contract re-derives; it mocks nothing, and the old
  name had readers looking for the real one. `MockClearing` stays an alias
  of the same class for one release.
- **The command line is a package by area.** `cli.py` (4,837 lines)
  became `loopmarket.cli` with one module per area: `settings`, `stores`
  (the session), `spellings`, `render`, `grammar`, `guarantees`,
  `entry`, `drafts`, `options`, `book`, `clients`, `solving`, `beats`,
  `deposits`, `registers`, `claims`, `watch` and `shell`, none above 550
  lines. `from loopmarket import cli`, `loopmarket.cli.dispatch`,
  `Session`, `offer_from_line`, `line_for` and the other public pieces,
  `python -m loopmarket` and the `loop` script work as before, and
  `python -m loopmarket.cli` too. A test that replaces a client replaces
  it on the module that defines it, where every command looks it up:
  `cli.clients._beat_client`, `cli.clients._escrow_client`,
  `cli.clients._MEMORY_SEALED`, `cli.stores._open_book`.
- **`Reads`** (`loopmarket.reads`): what the exact checks, the solver and
  the clearing read beyond the offers, `available`, `held`, `gate`, the
  chain's fills and the escrow's holdings, is one object, passed as
  `reads=` to the matching functions, `MockClearing.verify_leg`,
  `SolverAgent`, `MockClearing`, `ChainClearing` and the auction's
  `outcome` and `baseline_proposals`. The keyword parameters it replaces
  keep working (`available=`, `held=` and `gate=` on the matching
  functions and `verify_leg`; `chain_fills=` and `escrow_held=` on the
  solver, the clearings and the auction), so outside solvers need no
  change. A read given both ways is a `TypeError`, and so is giving a
  solver or a clearing `available`, `held` or a gate, which each pass
  derives from its snapshot.
- **`LegRecord`** (`loopmarket.registry`): the one parser of a `loop/`
  record's legs: the want, the gives (`gives`, else the 2026-08 single
  `give`) and what was taken from each, parsed only when asked.
  `OfferRegistry.loop_legs(loop_id)` reads a loop's legs from a book. The
  U11 check, the beat's evidence, `notice.gives_of` and every command
  that reads a loop go through it. `reservations` read a leg by its
  `gives` alone, so a 2026-08 loop record stopped it with an error; it
  now reads one as every other reader does. The record format is
  untouched.
- **Catalogue setup through `Ontology.declare_*`:**
  `Ontology.declare_place(name, cell, address=, adopted=)` is the write
  `loop place` makes, beside the other `declare_*` methods: the place
  under its `geo` cell, the address on the node, and ontodag's prelude
  adopted first where `geo` is not yet a prefix head (the one adoption
  every `declare_*` method shares). Same catalogue, same root.

### Fixed

- **A fold no longer takes time quadratic in the number of books.** The
  aggregator merged each maker book into the growing union, and a merge
  with no common base costs about the size of both sides, so N books cost
  about N² record merges: 400 books took 10.8 s, the time per book
  doubling with N. It now merges in rounds of pairs, earlier books on the
  left, which keeps the root the one-at-a-time fold gave (the resolver
  keeps the first owner's value of a key): 400 books take 0.84 s, about
  2 ms a book, growing with log N. `tests/test_fold_scale.py` counts the
  records the merges touch (64 books: within 2 × records × log2 64, where
  the old fold touched 4,158 against a bound of 1,536) and checks the
  fold of clean books is the union of their records.
- **A sealed record that does not read no longer stops its reader.**
  Anyone may seal a notice, a cure or a case record to anyone. `watch`
  read such a record's fields outside its error handling, so one whose
  plaintext was not the record its kind names ended the pass, and a
  ruling whose `to_wanter` was not a number raised `TypeError` past the
  command line; the watch daemon stopped, and stopped again on every
  restart. `cure`, `answer` and `rule` let cryptography's `InvalidTag`
  escape for a record sealed to another key. Now `watch` reports such a
  record as unreadable, with the reason, and goes on; `cure` and `answer`
  refuse with the reason; `rule` rules citing no claim, as it does when
  the claim was made outside the book. An answer that does not open is no
  longer reported as one.
- **A notice, a cure or a claim counts only from the leg's party.** The
  fold admits a notice or a cure as its writer's speech, whoever the writer
  is, and `watch` reported a stranger's notice on my give as a notice, with
  `loop cure` to answer it. `answer` sealed the giver's answer, its
  evidence and its text, to whoever the claim's plaintext named as
  claimant. Now `watch` and `cure` take a notice only from the leg's
  wanter and `watch` a cure only from its giver, as the fold's loop record
  names them, setting anyone else's aside on stderr; `answer` takes a claim
  only from the escrow reservation's wanter and seals the answer to that
  wanter, and `rule` cites no claim from anyone else.
- **`watch` names what an operator's give gives.** Its fill line named the
  thing by its bare categories, as the price memory keys it, and a
  courier's `transport(...)` give has none, so the courier read `gives  to`
  and the name of the buyer. It now names such a give by its terms
  (`gives from(sp3) to(sp3) transport(small-item) to …`).

- **An operator term the catalogue cannot read matched.** U7 says unknown
  vocabulary never matches, and `satisfies` already refused a courier
  whose argument it cannot read (`give transport(unicorn)`) in a direct
  match. Two paths still let such a term through, because an argument the
  catalogue refuses reads as no constraint at all: a want of
  `transport(unicorn)` was met by a courier who takes anything (bare
  `transport`), and the unreadable courier accepted any thing into a
  composed leg (`Ontology.accepts`, the payload check of
  `check_composition`). Both now fail closed, on both sides. The ontodag
  index never gave such a want a candidate; the difference turned up while
  checking that the index finds what the give × want product finds (the
  review's item 2).
- **A thing that describes nothing composed into a leg.** A give at two
  places that share no point (`geo(sp3e) geo(sp3g)`) satisfies nothing,
  and ontodag refuses to file it; but moved by two couriers, each picking
  it up at one of the two places, it lost both, and `check_composition`
  passed the leg, because it checked only the moved thing. It now asks of
  the thing what every other check asks of a give:
  `Ontology.consistent(concepts)`, public now (it was the private
  `_consistent` behind `satisfies`).

### Removed

- **v1 and v2 offers are retired** (the review's item 12, decided by Peter
  2026-10-10, option A: circulator's benchmark and these tests moved to
  v4 offers first). `Offer`, `give` and `want` make no v1 or v2 offer:
  `service=`, `where=`, `v=1` and `v=2` raise `ValueError` naming the
  terms that say the same thing, `geo(...)` the finest cell containing
  the disc (what `loop` makes of `LAT,LON,R`) and `time(...)` the window's
  seconds; so does `dataclasses.replace` on an old offer. No check
  matches one: `check_match` and every check built on it refuse a v1/v2
  offer on either side, and the index files none and gives none
  candidates, so the solver proposes no loop through one and clearing
  re-derives none. Old records stay readable: `Offer.from_record` reads
  v1 and v2 as before and re-encodes them to the same bytes under the
  same ids (U2, pinned by the golden corpus); folds admit them, and the
  loops and fills that name them read as before. A v1/v2 offer matched
  only another v1/v2 offer, and the chain's verifier takes only v4 to v7.
  Gone with them: `GeoDisc.contains`, `GeoDisc.intersects`, `haversine_m`
  and the float tolerance in the disc gates, and the `service` and
  `where` parameters of `give` and `want`. `GeoDisc` stays, the type of
  an old record's `where`. And an option whose underlying is a retired
  offer is refused by the gate (`option_fault`): it would clear a hold
  that no exercise could ever take.
- **Dead code** (the review's §3.2). Nothing calls any of it: not
  loopmarket, its tests, examples or scripts, nor circulator, factbond,
  categorio or ontodag-fs. `TimeWindow.from_iso`; `Bond.payable` (`meets`
  computes the payable share itself, from what the escrow holds);
  `Ontology.assert_edge`, whose `bond` argument was never enforced (bonded
  assertions became coverage gives on 2026-09-25); `register.newest_reader`
  (the command line reads every register at its head);
  `EscrowClient.ladder_at` (the contract's `ladderAt` stays: `cancel` reads
  it); `SolverAgent.run`; and the two fallback copies of `canonical_bytes`
  in `schema` and `auction`. Those ran only if recordstore, a base
  dependency, failed to import, and differed from it: neither refused NaN,
  and the auction's escaped every non-ASCII character, so a bundle whose
  loop has a maker named `Čeh` would have been sealed as other bytes than
  the canonical ones.

### Documentation

- **P3 went ahead of its gates, and the gates are restated** (the review's
  item 17, decided by Peter 2026-10-10). The README, ROADMAP and
  ARCHITECTURE record that the guarantee fabric was built on Peter's
  decisions from 2026-09-19 (nine modules, 1,853 lines, contracts live on
  Gnosis) while neither gate had passed, and say what the gates guard now:
  the P2 record-format freeze gates a public launch, and factbond's scored
  Phase-0 run gates selling insurance from a pool. They also list what P1
  lacks before that launch: a second machine folding live books, and
  ontodag accepting coordinates and relative times. factbond's roadmap and
  `loopmarket-coupling.md` §5 say the same.

### Tests

- **A golden corpus pins the bytes of every record format** (the
  review's test suggestion 4, written before the change it guards, the
  retirement of v1/v2 offers). `tests/fixtures/golden_records.txt` holds
  105 records as loopmarket wrote them: offers of every version, v1 to
  v7, under their ids; loop records of each shape a book holds (the
  2026-08 loop record, whose legs name one `give`, and loop record v1
  and v2); and the fills written with them, of the loop alone and with
  quantities. `tests/test_golden_records.py` reads each back, recomputes
  its id and re-encodes it to the same bytes; loop record v1 and v2 are
  rebuilt through `proposal_from_record` and write the same fills, key
  for key. Round trips could not catch an encoding that changed on both
  sides at once; this does (a disc's radius written as a float, a v3
  quantity spelled exactly, a loop record without rates, each fails it).
  `tests/fixtures/make_golden.py` writes the file, and says it is never
  regenerated to make a test pass, only with a deliberate change of the
  format, the diff being the review. Each scenario was checked against
  the code of its time, from git: the constructors of 2026-07-29 give the
  same v1 ids, the clearing of 2026-09-07, 2026-09-14 and 2026-09-29
  writes the same offers, loop records and fills byte for byte, and every
  `schema.py` since 2026-07-29 re-encodes every record of the versions it
  reads to the same bytes. Not in it, because nothing has read them
  since: loop records of 2026-07-29 to 2026-08-21, whose legs named `ask`
  and `bid`, and v5 offers of 2026-09-18, whose requirement was replaced
  within v5 the next day.
- **The tests and the matching probe write v4 offers** (the review's item
  12, its first step). Eight test files made v2 offers, with a service
  window and a disc as fields. Where place and time are the point (the
  time and space gates, the index's recall book) they are now `geo` and
  `time` terms, under a catalogue that declares them handover heads;
  where they were incidental (every disc intersected every other) they
  are left out. A test that needs an old record reads it from the golden
  corpus (`golden`, a fixture in `tests/conftest.py`): the v1 re-encoding
  and the fuzzed reader's v2 seed. `scripts/perf_matching.py` finds the
  same matches as before (552, 8,312 and 35,541 at 100, 400 and 800
  offers a side) in about the same time. A federation test took its
  maker's first offer for her give; under v4 ids the first is her want,
  so it picks the give.
- **The retirement's guards** (`tests/test_v1_v2_retired.py`, written
  before the change and failing on the code before it, five of six): the
  constructors refuse v1/v2 and name the terms to write; old records read
  under their ids, pickled too, and a copy with a change is refused; a
  maker's book of v2 offers is still folded; the corpus's v1 and v2 demo
  triangles, which matched among themselves, match nothing, by the
  product or by the index, nor meet a current offer; and no loop through
  them is proposed or cleared. The golden corpus passed unchanged, and
  `tests/fixtures/make_golden.py`, which spells out the v1/v2 records now
  that no constructor makes them, writes the same file byte for byte.
  Tests that made the v2 field form or matched v2 offers among themselves
  now read the corpus or are covered by these; the index's mixed-version
  book mixes v3 and v4.
- **Hostile records that are well formed** (`tests/test_hostile_records.py`,
  the review's §7 suggestion 3): throwaway keys, valid signatures over the
  wrong content, and payloads sealed for another party. A maker's genuine
  signature replayed beside an offer forged in its name, a forgery signed
  by the forger, an own offer carrying its maker's signature over another
  offer, a contact card that is another key's card or a signature over an
  offer, a door response for another offer or another challenge, an issued
  statement re-keyed to another subject, a handoff sealed to someone else:
  each reader refuses or ignores each one, with its reason. They found
  four faults (two fixed below); two tests pin the rest as strict expected
  failures with the reason: `watch` reports a case record from anyone (a
  case's parties are the escrow reservation's, which `watch` does not
  read), and a stranger whose address sorts first displaces a party's
  notice, cure or case record in every reader's fold (the fold keeps the
  first-merged value of a key two books write, and merges in owner order).
- **`watch` end to end on composed and aggregated legs**
  (`tests/test_watch.py`, the review's §7 suggestion 9): makers who each
  sign with their own key and run their own client type their offers,
  `loop clearing` clears them, and the running daemon, which reopens the
  book between passes while another session clears, reports the fill to
  the courier of the delivery's composed leg and to the third of three
  lifters on one aggregated leg; every other party's pass reports its own
  fills with all its counterparties, and the handoffs are sealed and
  opened. A wanter's handoff goes to the leg's first give alone (the
  grocer, not the courier, gets the door): sealing to several givers is an
  open protocol question, and the tests pin today's behaviour.
- **The examples run with the suite, so in CI** (`tests/test_examples.py`,
  the review's §7 suggestion 9): `examples/demo_federation.py`, with
  ontodag's core pack, in memory, and `examples/delivery.loop` fed to
  `python -m loopmarket`, each in a subprocess from this checkout's source,
  with no Bee node or key in its environment, and their output checked
  for what each example claims: byte-identical manifests, the censoring
  aggregator convicted by two absence proofs, the forgery refused, one
  loop cleared and none on a second pass; the grocer's box and the
  courier's run cleared as one composed leg, at 104.08%.

## [0.14.5] — 2026-10-09

Found in the 2026-10-09 review of ontodag and loopmarket (ontodag's
`docs/plans/REVIEW_2026-10.md`; pointer in `docs/plans/review-2026-10.md`).

### Dependencies

- **`recordstore>=0.22.2`** (base and `swarm`): committing a large book
  is linear again (0.22.1 was quadratic beyond about 11,000 records).

### Fixed

- **One announced book could stop every reader's fold.** Anyone may
  announce a book, but a record that is not an object raised
  `AttributeError` inside the admission rules, and a "clearing" book with a
  loop and no fills raised `PartialLoopError` after the merge; either
  aborted `Aggregator.fold()` for everyone. Now an unreadable book is
  rejected whole (`reject/OWNER/*`, with the error's type), and a clearing
  book is admitted only if its loops are whole (U11) against the maker
  books alone. Each book is tested on its own, so which other books were
  announced, and how their owners sort, cannot decide whether it gets in.
  Two books that are each whole but claim one offer still fail U11
  loudly: choosing between them is the open problem of
  `P1-federated-book.md` §3, and settling it by owner name would let a
  chosen owner id win races.
- **A number in a record could stall or crash the reader.** `q`, which
  reads every quantity and amount, handed strings to `Fraction`, which
  computes `10**e` exactly: `"1e10000000"` took 12 s, and every further
  digit of the exponent costs at least ten times more. `"1/0"` raised
  `ZeroDivisionError`, which the fold's admission rules did not catch. An
  exponent beyond 4300 (Python's own limit on digits read from a string)
  and a zero denominator are now `ValueError`s, so such a record is
  rejected on its own and the rest of its book is folded. Found by
  fuzzing `Offer.from_record` (20,000 mutated records: none escapes now);
  the seeded mutator is now a test (3,000 records, under a second).
- **A statement that was not an object rejected its whole book.** The
  admission rule for `cred/` records caught `ValueError`, `KeyError` and
  `TypeError` but not the `AttributeError` such a statement raises, so
  the book's honest offers were dropped with it. It is now rejected on
  its own. Found by a fold test that puts garbage under every keyspace of
  a maker book (200 books, none rejected whole).
- **`loop help` listed about thirty flags that `loop` refused** (for
  example `loop --registry memory: status` was an argparse error). The
  global flags are now derived from the settings table, so every flag the
  help prints is accepted.
- **`watch` missed the second giver of a composed leg.** It matched a
  fill only against a leg's first give, so a second giver got no "filled"
  line, and the wanter's line named only the first giver. It now matches
  every give and names every giver.
- **The approval block rounded durations.** `cli.py` defined
  `_duration_text` twice, and the second, rounding definition replaced
  the exact one, so a 36-hour `claim_max` showed as `1.5d` and a
  100-second one as `1.67m`. The rounding one is now `_duration_approx`,
  used only by the option notes that estimate.

### Changed

- **Faster solver steps.** `Offer.offer_id` and `Offer.unit_price` are
  computed once and cached on the offer (outside the record, equality and
  the hash). The solver asked for them a few hundred thousand times per
  step. `SolverAgent.find_loops` over 100 offers a side: 26 s → 7.9 s.
  Most of the remaining time is `enumerate_cycles`; the bigger win is the
  indexed candidate generator (8–13× faster than the product, same
  matches), which the solver still does not use (review §6, §8).
- `Ontology.argument` uses ontodag's public `surface.elaborate` instead
  of the private `dag._canonical_name`.
- The B2 boundary test also checks that `import loopmarket` loads none of
  the Swarm path's clients since recordstore 0.22: `swarmfs`, `aiohttp`,
  `coincurve`.

## [0.14.4] — 2026-10-08

### Changed

- **Floor `ontodag>=0.30.6`.** ontodag now stores a graph-kind term with
  several constraints as its parts and drops a redundant constraint
  instead of refusing it, so a give spelled `transport(bicycle
  small-item)` is known and accepts bicycles (once bicycles are small
  items), where it used to be refused and matched nothing. The test that
  pinned the refusal now pins the new reading. The index's candidates are
  unchanged: two same-head terms on one give still mean one thing that
  meets both.

## [0.14.3] — 2026-10-08

### Changed

- **Floors: `ontodag>=0.30.5`, `recordstore>=0.22.1`** (and the `swarm`
  extra `recordstore[bee,feeds]>=0.22.1`). ontodag 0.30.1 fixed a store
  with a role head under `geo` answering `get geo(...)` with nothing after
  a native load, which is loopmarket's `from`/`to`; 0.30.5 is the current
  release. recordstore 0.22.1's `diff()` and `merge()` load ahead level by
  level, so the aggregator's `RecordStore.merge` folds read a maker's book
  in a few rounds per trie level instead of one per node. That matters for
  large books; the live federation test, whose books are small and whose
  time goes to feed lookups, took the same time (359 s, 350 s before).
  0.22 reaches Bee
  only through swarmfs, so the `swarm` extra pulls neither `requests` nor
  `swarm-bee`.

## [0.14.2] — 2026-10-08

### Changed

- **Signatures go through swarmfs's shared signer, not eth-keys.** Offer
  signatures, contact cards and door witnesses (`sigs.py`, `witness.py`)
  sign and recover with `swarmfs.signer` (0.14.0: libsecp256k1 through
  coincurve, the same signer that owns the maker's feed). The stored form
  is unchanged byte for byte: `tests/test_sigs.py` pins eth-keys' own
  outputs for three keys, and recovers them with and without coincurve
  (a reader needs no compiled library). Only that form is accepted now: a
  signature with v 27/28 was refused by eth-keys' parser and is refused by
  ours. The `sig` extra is `swarmfs[feeds]>=0.14.0`, `eth-hash`,
  `coincurve`, `cryptography`; eth-keys is gone from it.

## [0.14.1] — 2026-10-08

### Changed

- **The `swarm` extra needs recordstore 0.21.1**, whose `BeeBytesStore`
  (the book's blobs on Swarm, through `swarm_store`) keeps 32 reads in
  flight instead of 16. 16 was a guess; measured against a Bee 2.8.2 light
  node, reads of chunks the node must fetch scale about linearly to 32
  (60/s at 16, 85-108/s at 32), so a follower hydrating a book from the
  network reads about twice as fast. Nothing in loopmarket set the number,
  so nothing else changes. swarmfs 0.12 (released the same night) changes
  nothing here: the book does not use a local-first store.

## [0.14.0] — 2026-10-07

### Changed

- **ontodag 0.30 (prelude v4): the mass head is `mass`, not `weight`.**
  ontodag's prelude no longer declares `weight` (weight is a force) and
  pins `mass` to the mass family, so a catalogue's typed masses are spelled
  `mass(..8kg)`. A graph-kind term sorts its constraints, so the courier's
  term is now stored as `transport(mass(..8kg) small-item)`. Requires
  `ontodag>=0.30.0`. Tests, docstrings and docs follow.
- **The example catalogues carry prelude v4** (`examples/delivery.od`,
  `examples/triangle.od`): their inlined prelude was v3, so they refused
  `mass(...)`.
- **An unknown prelude term says how to get it**: `weight(...)` is told to
  spell `mass(...)`; a store whose prelude predates a head (`mass`, `in`,
  `about`, `shared-with`) is told to merge the current one, which moves the
  catalogue root.

- **The on-chain verifier compares version pins by major, as matching
  does** (`LoopVerifier._verifyOffer`, `beat.submission`). A beat pins the
  registry and contract majors (`"4"`, `"0"`), and every offer pinned
  within them verifies. It used to demand the beat's exact versions,
  taken from the first want, so offers written either side of an ontodag
  minor upgrade (registry 4.2 and 4.3) matched off-chain and reverted
  on-chain with "registry pin". Sound because ontodag's contract 0.4 (G7)
  promises a minor never takes an answer away on one catalogue root; a
  different major is still refused. `_LEGACY_BEATS` and the struct keep
  their field names, so encoding is unchanged. Redeployed on Gnosis the
  same day: BeatClearing `0x4A35ee6e86C266de94134BaD5523A8D7C8fA5cF4`
  (predecessor and retired: `0xC475…11d4`), SealedBeat
  `0xfC5519dD267c8C398Cd29Fa1B9748078A180B5cE`; a mixed 4.2/4.3 loop checked
  live verifies there and is refused by the retired contract.

### Fixed

- **A head pinned to a unit family is its own base** (`Ontology.base_head`,
  `head_kind`, `_kind_of`, the CLI's `_head_kind` and handover-base
  lookup). ontodag 0.30 files `mass ⊑ linear-dimension(mass)`; the family
  node is a kind node, never a head, and the base lookup had returned it,
  depending on set order.
- **`Ontology.load` takes typed parents**: a term the store makes on first
  use (`in(egg)`, `mass(3kg)`) or a family pin (`linear-dimension(mass)`),
  in any order. Core v12 and the packs now file parts that way.

## [0.13.0] — 2026-10-01

The v6 and v7 records and everything built on them since 0.12.0: the
counterparty gate, registers and their roots' sequence, options (holds)
and items, cover on the escrow with the deductible, assignment and
netting, the escrow's acts as verbs, arbitrators accepted by property,
the default arbitrator — one named key both sides accept, final — with
contact cards and the case channel, notices and cures, the title
register as a witness, and door requirements that clear on chain. Pins:
ontodag>=0.26.1, recordstore>=0.21.0.

### Deployed

- **The default arbitrator, live on Gnosis** (2026-10-01,
  `scripts/gate_arbitrator.py`): against the escrow `0xddDB…b5A9` with a
  throwaway key as arbitrator, through `loop` — contact cards, the
  wanter's claim of 0.0015 sealed to the arbitrator and the giver, the
  giver's answer, the arbitrator's `hold` and final ruling of 0.001 paid
  on chain, the reasons opened by the wanter's `watch`, and `loop
  arbitrators` reading the ruling from the escrow's log.
- **The escrow redeployed with assignment and netting** (2026-09-29 night,
  C5 stage 2): `LoopEscrow` at `0xddDB7276F705671673F0885aEf93B99b890Eb5A9`.
  Live, the taxi case: a cover claim refused until the insured assigned her
  claim on the driver, the insurer recovering the driver's deposit as the
  assignee, and a cover payout netting what the driver's deposit had
  already paid.
- **The escrow and the clearing contracts redeployed with the deductible**
  (2026-09-29 evening, C5): `LoopEscrow` at
  `0x3936E3B8A736814Ae8850Da3e75C02B476CdF3f2`; `BeatClearing` at
  `0xC47575b57E08b389c344AaBf415606Cd0B3011d4` (`LegVerifier`
  `0xf3c3cbC774641aea48Fa7aced4441C75F835468B`, `StatementVerifier`
  `0x9b961FF48d374066846b91AfbaeC6E57eBefD9c7`, `SealedBeat`
  `0x513731eC7ca8012F296E54e1b148044c5e9B0Bd9`), `0x8beD…72BC` retired to it.
  Live: a claim within the deductible refused, a certified claim paid less
  it, a v7 give cleared and verified; the E3 escrow gate rerun.
- **The clearing trio redeployed on Gnosis** (2026-09-29, C4 + I3 + R3b):
  `BeatClearing` at `0x8beD11c07aC7aCAa542dF5B0F8db94FC6C1F72BC`, `LegVerifier` at
  `0x1f6Da29dC92422Dfecec3D0cc0A7704C58aC5B13`, `StatementVerifier` at
  `0x2BC03bb1750464e3Ca45BA07Fb5063bA513f82CF`, `SealedBeat` in front at
  `0x107eA9Bd27115ea7Bfce64c275ff823eE9042d38`; `0xaF1BBE…691e` its
  predecessor, retired to it. The live gate (`scripts/gate_beat_v6.py`): an
  option beat and a credential beat verify from a fresh session, a forged
  beat pinning the register root after a revocation is convicted, and the
  older contracts' fills are the new one's floor; after the windows the
  hold and the item claim are the chain's, a non-holder's exercise is
  convicted, and the holder's clears, filling the flat once and using the
  hold up.
- **`LoopEscrow` redeployed on Gnosis at `0xA49Cc9F9dab95aAB7093F138A084027ef66dD936`** (2026-09-29, E3)
  with E1 and E2, its resolver factbond's `Assertions` redeployed the same
  day at `0x3c1B4C944398bcc30890d6A6c78f1F9AA2dFe270`. The live gate, `scripts/gate_escrow.py`, passed:
  a cover reservation refusing the countersign, the giver's own claim
  refused at `hold`, the wanter's claim holding it and, retracted,
  reopening it, a split settling on the second signature, the giver's
  `extendClaim`. The config's `escrow` and `resolver` name the new pair.

### Added

- **A personal view of arbitrators** (2026-10-01, step 4 of the default
  arbitrator; `reputation.py`, `loop arbitrators [--trust KEYS]`, the
  `trust` setting, `EscrowClient.events`): from the escrow's log, the
  arbitrators named where I or a maker I trust was a party, their rulings,
  and who among us lost a ruling under one and chose it again with an offer
  posted after the loss — a later fill of an offer posted before it is no
  new choice — with the accreditation each presents. Never read by a gate;
  nothing outside the circle counted.
- **A case before one named arbitrator** (2026-10-01, step 3 of the
  default arbitrator; `case.py`): the escrow already gave a key resolver
  its `hold` and final `resolve`; the book now carries the case between
  them — the wanter's claim, the giver's answer, the arbitrator's reasons —
  as sealed records in each writer's own book, each to one recipient, the
  fold admitting only the writer's speech to the recipient the key names.
  `loop claim`, `answer`, `hold`, `rule --reason`, `cases`; `watch` opens
  each. Each party sees the other's submission. A local-EVM test runs a
  claim through to a split ruling paid by the escrow (`tests/test_case.py`).
- **Contact cards** (2026-10-01, step 2 of the default arbitrator): `key/<address>`
  in a key's own book, a signature over a fixed message naming the
  address (`sigs.sign_contact_card`), so anyone may seal to a key that never
  signed an offer — an arbitrator receiving a claim. The fold admits a
  card only in its owner's book; sealing falls back to it where an offer
  carries no signature; `loop contact-card` writes mine.
- **The default arbitrator, said where it is decided** (2026-10-01,
  Peter: one named arbitrator both sides accept, final, is the default;
  factbond's bonded ladder an option). The approval block notes a bonded
  give that names no arbitrator (the clearing's own resolver would rule a
  claim on its deposit) and a want relying on a deposit that accepts
  whichever the give names; the `arbitrator` setting's help and the user
  guide describe the default.
- **The title register as the handover witness** (2026-09-29 night, I4):
  `registry-transfer(ID)` — a give naming an item is performed when the
  register ID shows it held by the wanter (`witness.transfer_faults`,
  `Register.transfer`/`holder` over `title/<h>`); clearing admits the type
  only on a give that names an item; `oracle registry-transfer(ID)`,
  `require_transfer`, `register transfer ITEM KEY`, `watch` reporting the
  transfer and `countersign` refusing before it.
- **Statements and registers at the command line** (2026-09-29 night,
  C7): `loop cred [SUBJECT]` and `cred present FILE`; `loop register
  issue|revoke|suspend|reinstate|accredit|heartbeat|status` running a
  register in the session's book; `set require_credentials` putting
  `requires.counterparty` entries on my wants. The dentist case runs from
  the command line end to end (`tests/test_notice.py`).
- **Inspector independence** (2026-09-29 night, E2): an inspection give
  (under the catalogue's `inspect`) is admissible only if its giver is no
  party to any leg of the loop naming an item the inspected thing names,
  its own leg included — `matching.independence_faults`, refused at
  clearing and never proposed by the baseline solver.
- **Notices at the command line and registers read by the CLI**
  (2026-09-29 night, R6): `loop notice OFFER --cure DURATION [--fact
  STATEMENT]` (the wanter's notice, sealed to the giver, the opening kept
  for a claim), `loop cure OFFER [--evidence REF]` (the giver's answer,
  sealed back); `watch` opens both and re-checks the statements a want's
  credential relied on against the registers' heads (`notice.lapsed`),
  reporting a revocation or suspension once. The `registers` setting
  (`ID=SPEC` pairs) and every book announced under the `register` role
  are read per command and handed to the solver (pinned), the clearing
  (re-read at the pins), `finalize` and `challenge`, with the resolvers'
  chain records; the CLI's gates read the handover window through the
  calendar. `notice.ref` is factbond's record reference. Live on Bee the
  same night (`tests/test_swarm_register.py`): a register on a Swarm feed
  read at its tip by spec, a proposal pinning the root before a
  revocation refused for what the newer root says.
- **The escrow's acts as verbs** (2026-09-29 night, C6): `loop
  reservations [--all]` (what the escrow holds behind my legs, read from
  the contract, the loops from the fold), `countersign`, `cancel`,
  `assign OFFER KEY`, `settle OFFER [SPLIT]` (quiet, or my signature of a
  split — `all`, `N%`, `NxDAI`, or an amount on my scale at my
  `default_asset` price), `extend-claim OFFER DURATION`, `collect
  [--check]`; a reservation named by its offer's prefix, `--loop` when
  the book knows several. Live the same night on the Gnosis escrow
  `0xddDB…b5A9` (`scripts/gate_verbs.py`): each verb as a command line,
  a 25% split signed by the giver and, in xDAI, by the heir the claim was
  assigned to, paying the heir.
- **Arbitrators accepted by property** (2026-09-29 night; Peter: "build
  acceptance of arbitrators by property"; `counterparty-gate.md` §7a;
  THREATS T20). `arbitrators.py`: an `Accept` admits a resolver whose every
  ruling key is accredited as an `arbitrator` under a named root (a
  statement in its own book, the gate's steps over pinned registers read
  at their newest roots), with at least `min_deposit` on the requirer's
  scale at stake on a reversed ruling, and no reversal within `clean_for`
  on a record at least that long — `chain_profile` reads factbond's
  `Assertions` (adjudicator, arbiter, rung deposit up to `depositWei`,
  `Reversed` events). Both sides accept: a give states an acceptance too,
  and the leg's resolver is the first candidate both admit, in the
  records' order (`resolver_of`, used by the gate and by
  `reservations_for` alike); a required leg's giver is admitted by
  accreditation for the leg's category. `named_registers` includes the
  acceptances' roots; `MockClearing`/`SolverAgent(resolver_profile=)`;
  `require_resolvers` takes `root:ID`, `min:AMOUNT`, `clean:DURATION` and
  applies to gives as well as wants; `arbitrator` seeded in `triangle.od`.
  No record change.
- **Possession is the door's default; the photo says what it costs**
  (2026-09-29, Peter; THREATS T19, biometric linkage at the door). `set
  require_door possession|photo` on my wants, `set oracle
  countersign|possession|photo-match` on my gives; a photo requirement or
  declaration notes in the approval block that it links a face to a key
  and its history. Recorded the same day: arbitrators as credentialed roles
  accepted by property (`counterparty-gate.md` §7a), identity beyond the
  deposit by an attester's escrowed disclosure, and a key per trade
  (`P4-privacy.md`).
- **Cover paid by the escrow, stage 1 (C5)** (2026-09-29). A cover
  reservation's window is the covered period — the `time(…)` inside the
  insured's `insure(…)` want, else the insurer's, else the leg's handover —
  with the claim period from its end; with the reservation cover-only, a
  claim asserted on factbond, disputed and ruled for the insured is paid out
  of the deposit (the limit) and the rest returns to the insurer
  (`tests/test_cover.py`, local EVM). Stage 2's assignment and netting
  follow (D-2, below); presentation (D-1, a ruling that states an amount)
  is factbond's decision and not built.
- **Cover stage 2: assignment and netting (D-2)** (2026-09-29, Peter's taxi
  case). A cover composed with a bonded thing records the reservation it
  covers; the insured's claim on the cover opens only once her claim on
  the covered reservation is assigned to the insurer (unless nothing is
  left there), and the cover's payout nets whatever that reservation
  already paid her. `tests/test_cover.py`: a taxi no-show paid once, the
  driver's deposit first — by assignment (the insurer recovers the
  driver's 0.05) or by netting (the cover pays 0.25 after her 0.05).
- **The deductible on the deposit, the v7 record** (2026-09-29, Peter).
  `Bond(asset, value, escrow, deductible)`: an amount of the deposit's own
  asset — money the wanter accepts, factbond's rule — for the give's whole
  quantity, a fill taking its share; only a deductible makes an offer v7
  (v4–v6 ids unchanged, three pinned in `tests/test_cover.py`). The escrow
  reserves the share with the fill, refuses a claim within it at `hold`,
  and a ruling pays the claim less it; a deposit counts against a wanter's
  neutral point only up to what it can pay, in `meets`, the gate and on
  chain (`LoopVerifier` reads v7). `set deductible AMOUNT` at the command
  line, on my scale like `bond`, held in the asset at the price my deposit
  states.
- **Options made easy to write** (2026-09-29, Peter: useful only if makers
  write them). `loop option ID` needs no numbers: the window is
  `option_window` of the lead (a quarter by default) and the premium
  `option_premium` — `suggest`ed from the book's demand for the thing, a
  flagged guess while there is none, a percentage or an amount otherwise —
  shown with their reasons for approval; `set options on` writes a give's
  option with it, in one approval block. And the demand signal: a want of
  an option on a thing like mine shows in `show` and `watch`, and `option
  ID --for WANT` answers it; `show` lists the options written on an offer.
- **Several options exercised together** (2026-09-29, Peter): `loop exercise
  O1 O2 … PRICE` wants every held offer as one composed want — a part per
  offer, one price, open until the first window closes — so a bundle's
  components can be held one by one as they are found and committed all
  or nothing at the end. In memory, from the command line, and on a local
  EVM (the composed leg verifies with each part counting only others'
  holds; finalize uses up every hold).
- **Holds, item claims and statements on chain (C4, I3, R3b)** (2026-09-29;
  local EVM, not yet deployed). `LoopVerifier` reads v6 records; an option
  leg carries its underlying's record and a beat commits the holds its
  option legs write, the item claims its gives write and its register pins,
  each give's fill naming its taker. A challenge checks them against the
  leg; `finalize` records holds and claims, consumes a holder's holds with
  its fill and cancels a beat whose hold or claim races what the chain has
  recorded since. The remainder a leg is checked against counts every
  active hold but the taker's own, so a non-holder's exercise is convicted.
  Statements go in each leg's commitment and a new `StatementVerifier`
  (split from `LegVerifier` at EIP-170) checks their `cred/` inclusion and
  their `revoked/`/`suspended/` absence under the issuer's pinned register
  root: a revoked statement is convicted by challenge. The leg ABI changed,
  so the clearing contracts are redeployed together; the verifier's record
  scanning is word-at-a-time (an option leg had cost ~11 M gas; now 4.2 M, a plain leg 2.4 M).
- **Register roots form a checked sequence (R5, option A)** (2026-09-29).
  Every register root names its predecessor and number (`chain`, written by
  `Register.commit`), and the counterparty gate refuses a root that drops a
  revocation its predecessor held — recordstore's new extension proofs, a
  root that cannot be checked failing closed. With the registers' feed tips
  read (`MockClearing(register_latest=)`, `register.newest_reader`), a
  newer root published by clearing's clock refuses a leg whose statement it
  revokes or suspends: a stale pin cannot hide what the register has said.
  Needs recordstore's extension proofs: the pin is now `recordstore>=0.21.0`.
- **CLI: `option`, `exercise`, `holds` (C7)** (2026-09-29). `loop option
  ID --until T --premium X` writes an option on my own open offer (v6);
  `loop exercise OPTION PRICE` wants its offer as the holder while the
  window is open, anyone else refused; `loop holds` (first spelled `options`) lists the holds in the
  fold. `examples/apartment.loop` waits for a way to name an offer in a
  script without its id.
- **Items: `item(h)` and the per-item rule, per maker (I1–I2)**
  (2026-09-29; `items-and-ownership.md` §1–§2). `items.py` derives h from
  a VIN, a land-register number or a maker and serial (the same identifier
  however spelled, the same h) or a tagger's record;
  `Ontology.declare_item_heads` puts `item` on the prefix kind until
  ontodag's identifier kind ships, and the matching gates refuse any item
  term that is not a whole id. Clearing writes `item/<h>/<maker>/<loop>`
  with the fill or the option's hold; a maker's second offer of an item it
  holds an open claim on is refused until the claim ends; two makers on one
  item both clear. `examples/triangle.od` seeds `item`.
- **Argument-only operators and `requires.legs` (D4)** (2026-09-29).
  `Ontology.declare_argument_operator` declares `insure` and `inspect` as
  operators by their argument alone (the `operator-argument` marker, no
  ends); `check_composition` lets such a give attach to the thing when its
  argument accepts it; `matching.legs_faults` checks a want's
  `requires.legs` — a give under each named category from a giver the
  entry admits, never a party to the leg — and the solver composes it. An
  inspection and cover composed with a car clear as one circulation of
  four makers. `escrow.cover_predicate` now recognises `insure(...)` terms;
  `examples/triangle.od` seeds both operators.
- **Options on plain offers, in memory (C1–C3)** (2026-09-29;
  `options-and-cover.md` §3). `Ontology.declare_graph_heads` makes
  `option(...)` a non-operator graph-kind head that matches by plain
  containment (the seed in `examples/triangle.od`). An option give names
  its `underlying` and `exercise`; the gate's `option_fault` checks the
  underlying; clearing writes `option/<P>/<loop>` with the option's fill
  and `exercise/` records when the holder takes it; `available(oid, now)`
  subtracts active holds, the holder's exercise adds its own back inside the
  window, and a hold expires with no write; the solver's packing capacity
  counts what holders may exercise; U11's fold check covers holds and
  exercises. Not built: holds on chain (C4), transfers.
- **R7: the door's witness types** (2026-09-29; `counterparty-gate.md`
  §7). `witness.py`: `possession` — a fresh challenge signed by the giver's
  key with the id it vouches for, spent by `DoorCheck` on its first
  response (a replay, another key or a foreign challenge fails) — and
  `photo-match` — possession plus the attester's salted photo commitment
  opened at the door and confirmed by the counterparty. A requirement's
  `oracles` may name a door level, a cumulative category
  (`door-at-least-possession`, `door-at-least-photo`; `accepted_types`);
  both types are in clearing's verifiable set; `countersign_ready` is the
  settlement check a wanter's client runs before countersigning. hansa's
  `binding` is now the device side over it. The roster rows are in
  factbond's evidence policy.
- **R6: notices before claims** (2026-09-29; `counterparty-gate.md` §6).
  `notice.py`: a claimant's `notice/<loop>/<offer>` sealed to the giver
  and the giver's `cure/<loop>/<offer>` sealed back, each beside a salted
  commitment to its plaintext (`sealed`, `read`, `opens`), in factbond's
  `Notice`/`Cure` shape (`notice_record`, `cure_record`);
  `OfferRegistry.send_notice`/`send_cure`/`notice`/`cure`; the fold admits
  each only as its writer's own speech. A cured matter leaves nothing
  readable in public (factbond THREATS T17); a claim discloses the opening
  and anyone checks it. `lapsed` is the watch's re-check for a relied-on
  statement revoked or suspended since clearing. The clocks are factbond's
  procedure; `loop watch` does not run the re-check yet.
- **R4: the counterparty gate** (2026-09-29; `counterparty-gate.md` §4).
  `gate.CounterpartyGate` checks each `requires.counterparty` credential
  against the statements the other side presented (`cred/`), under the
  pinned registers: category and kind; a path through `accredit/` to a
  named trust root, every register on it pinned; not revoked; each
  register fresh (`Register.heartbeat`, within `max_root_age`); valid
  through the handover window; a named deposit's free share after this
  fill's reservation covering `min_bond` at the requirer's price; not
  suspended. `faults` returns every failing step (plan E4) and clearing's
  refusal lists them. `meets`, `_gates`, the `check_*` functions and the
  candidate generators take `gate=`; `SolverAgent(registers=, span=)`
  builds it over its snapshot and pins every register;
  `MockClearing(register_at=, span=)` re-reads the pinned roots (U3).
  `rehearse` now also consults the clearing's `escrow_held`. The dentist
  case passes and clears in memory (`tests/test_gate.py`), and each
  failure is refused with its step named.
- **R3a: registers, separately rooted and pinned** (2026-09-29;
  `counterparty-gate.md` §3.3). `register.Register` over its own store:
  `status/`, `revoked/` (monotone; absence under a pinned root is a proof
  anyone verifies), `suspended/` (`reinstate` clears it), `accredit/`
  with `scheme`. The announcement channel carries a third role,
  `register` (uint8 2 on chain; the contract emits it unread), and the
  aggregator records a register's root in the announcement set without
  folding it. `LoopProposal.register_roots` pins every register a leg's
  requirement names (`named_registers`); the loop record carries them as
  its v2 (v1, without pins, is unchanged); `MockClearing` refuses a
  proposal missing one before any leg work, and the challenger's reader
  takes v2. The chain half (R3b) waits for the clearing-contract redeploy.
- **R2: the `cred/` sidecar** (2026-09-29; `counterparty-gate.md` §3.2).
  `OfferRegistry.present(statement, presentation)` writes
  `cred/<subject>/<statement id>` beside `sig/` and `handoff/`;
  `statements(subject)` reads them. The fold admits a presentation only in
  its subject's own maker book under the statement's own content address,
  and rejects every other with attributed provenance (U8): a statement
  about another key, a mis-addressed or unreadable record, a presentation
  outside a maker book. Whether a statement is true is R4's gate.
- **E2: the claim period and the resolver per leg** (2026-09-29, on the
  v6 record). `escrow.reservations_for` takes the leg's claim period —
  the want's `claim_period`, else `escrow_claim`, never beyond the give's
  `claim_max` — refuses a resolver who is a party to the leg (C4's
  formality) or outside the want's `resolvers`, and marks cover through
  `cover_predicate` (a give under the catalogue's `insure`). `meets`
  admits a `resolvers` acceptance by key (`matching.admits`; roots and
  floors fail closed until R3/R4). CLI settings `arbitrator`, `claim_max`,
  `require_claim`, `require_resolvers`, `claim_min_challenge`,
  `claim_min_ruling`; the render shows the v6 fields. `LoopEscrow.reserve`
  refuses a resolver who is the wanter or the depositor and `assign`
  refuses the resolver (source and artifact; not deployed).
- **The v6 record** (2026-09-29, R1; `docs/plans/counterparty-gate.md` §1–§2,
  `options-and-cover.md` §3.1, one bump as decided in D7). `Requires` gains
  `counterparty` (`Credential`: category, kinds, `min_bond`, trust
  `roots`, `max_root_age`), `legs` (`RequiredLeg`: category, `Accept`),
  `resolvers` (`Accept`: keys or accrediting roots, floors on deposit,
  look-back without reversal, issuance source; never a count) and
  `claim_period`, the want's ask in the matched claim period; an offer
  gains `claim_max` (a give's) and an option's `underlying` and
  `exercise`; `Statement` is the one statement shape (subject, category,
  issuer, kind, validity, evidence, path, `paid_by`, deposit, scheme,
  issuance), content addressed. Any v6 field selects v6; a v4/v5 corpus
  keeps the ids the previous code computed. Fail closed until the gates
  exist: a credential, a required leg or a resolver acceptance meets
  nothing (R4), an option clears nowhere (C2); a claim period is met by a
  give whose `claim_max` reaches it. `requires.claim_period` is the one
  field the decided list did not name: plan A1's "the want asks for at
  most that" needs a place, and a later bump for it would break "one v6
  bump".


- **Plans: credentials, cover and options** (2026-09-25). Five documents
  entered the plan corpus from the assurance drafts:
  `docs/plans/credentials-cover-and-options.md` (the cross-repository
  plan: ten decisions, a shared vocabulary, stated divergences from
  commercial practice, the fold-in map), `counterparty-gate.md`,
  `options-and-cover.md`, `items-and-ownership.md` and
  `commercial-practice-review.md`. Existing plans amended by dated edit:
  P3-guarantee-coupling §3 rule 1, §4a (the per-item NFT note overruled)
  and §4b items 2–3 (the v6 `credentials` field superseded by the `cred/`
  sidecar), P2-loop-selection §4a (open decisions (a) and (d) answered),
  P3-release-and-reclearing §8 (options and cover under the ladder and the
  escrow), P4-privacy §8, THREATS T15–T16 and a closed-items note, ROADMAP
  P3b, CLAUDE.md's planned extensions, and the README's disclaimer.
  ROADMAP's "factbond as the resolver" item marked done (live since
  2026-09-19).

### Changed

- **`default_asset` has no default price** (2026-09-29, Peter). A bare
  amount on my scale — `bond 5`, a `require_point` with no
  `require_accepts` — is converted at my own price for an asset, so it is
  refused until `set default_asset 'xdai xDAI PRICE'` states it; before, the
  CLI assumed xDAI at 1 per scale unit. Every amount stays on the maker's
  scale, converted once at posting at the maker's own price.
- **`recordstore>=0.21.0`** (2026-09-29): the release with extension proofs
  and a feed's verifiable sequence of roots, which a register's checked
  root sequence (R5) needs; the tests that skipped without it now run.
- **Docs** (2026-09-29): the user guide gains options (§7.3), items (§7.4)
  and credentials (§7.5), the current Gnosis addresses (§11.1) and the
  `chain`/`evm` extras; the reference gains the v6 record, `Statement`, the
  gate, registers, items, the door's witnesses and notices, the new
  keyspace and the escrow's E1 acts; the README's status and plan table and
  an ARCHITECTURE update note follow.


- **`LoopEscrow`: the parties' four acts and the claim read at `hold`**
  (2026-09-28, E1 of the development sequence of 2026-09-25; local EVM,
  not yet deployed). `reserve` takes a `Terms` tuple (window, claim
  seconds, `minChallenge`, `minRuling`, `claimOnly`); a `claimOnly`
  reservation (cover) refuses `countersign`; `assign(offer, loop, to)` by
  the wanter to any key, not while a claim is open; `settle(offer, loop,
  toWanter)` settles at a split once the wanter and the giver have each
  signed it, held and cover reservations included; `extendClaim` by the
  giver, only longer. With a contract resolver, `hold` reads the claim
  and opens only the wanter's own, naming the giver as `about`, a payout
  above 0 and within the reservation, windows no shorter than the
  reservation's, one at a time; a retraction reopens the reservation; a
  close after the parties settled moves nothing; a settlement payout the
  recipient refuses is credited to `owed` for `collect`. `EscrowClient`
  gains `assign`, `settle(to_wanter=)`, `extend_claim`, `collect`, `owed`
  and the terms in `reservation`; `reservations_for` takes `claim_only`,
  `min_challenge`, `min_ruling` (none set by the CLI yet: E2 reads them
  from v6). The shipped artifact is rebuilt; the other three are
  unchanged.

### Fixed

- **A door requirement clears on chain** (2026-10-01, Peter's decision 11).
  `require_door possession` wrote the level's name,
  `door-at-least-possession`, which the off-chain gate expands but the
  on-chain verifier compares by exact name, so an honest leg against a
  give declaring `possession` was refused and `ChainClearing` never posted
  it. The record now lists the types the level stands for
  (`photo-match`, `possession`; `photo` writes `photo-match`), the
  approval block still says "door at least possession", and
  `accepted_types` still reads a level's name. A want lists today's types
  and lapses with its validity; a new door type joins `DOOR_LEVELS`, and
  later wants list it. Pinned on a local EVM
  (`tests/test_loop_verifier.py`, beside `registry-transfer(ID)`).
- **A leg too large to verify in one call is never posted** (2026-09-29).
  The dry run now tells a revert without a reason — the verification
  running out of gas — from a node refusing the call: `OUT_OF_GAS`, which
  `ChainClearing` refuses before the bond and a challenger never counts as
  a conviction. Earlier the same day an empty revert had become "no
  verdict", which let such a leg through.
- **The escrow is the authority on aggregated and composed legs too**
  (2026-09-29). The held rule of 2026-09-19 (a deposit naming an escrow
  counts only up to what the contract holds) reached `check_match` and
  `check_parts` but not `check_aggregate`, the pool of `aggregate_legs`, or
  the operator gives of `check_composition`: there a declared, never-funded
  deposit still met a counterparty's point. Every share and operator is
  now gated with `held`.


- **The settings table named six settings twice** (2026-09-23). An older
  copy of `maker`, `terms`, `valid`, `bond`, `require_bond` and
  `require_cancel` sat below the current ones, and a Python dict keeps the
  last of two equal keys silently: `bond` and `require_cancel` showed their
  pre-v5 help ("in the bond's asset", "at most require_bond"), and the
  retired `require_bond` — read by nothing since the accepted v5 record —
  was still accepted. The stale copy is gone, `set require_bond` is refused
  as unknown, and a test fails if a setting is ever named twice.

### Security

- **THREATS T18: claim hijack at the escrow's consumer edge** (found
  2026-09-28 while building E1, confirmed on a local EVM). Anyone could
  void a reservation whose resolver is factbond's `Assertions` by
  asserting a claim on it and retracting it at once: the retraction's
  outcome 0 refunded the giver, bypassing the claim and the cancellation
  ladder, for the assertion fee. A claim above the reservation could never
  certify, and a recipient refusing payment could block any settlement,
  a ruling's included. Closed in the contract source above; the Gnosis
  pair (`0x299CE4…69Bf` with `0xfa6f…BF99`) keeps the hole until the E3
  redeploy.

### Documentation

- **The documentation checked against the code for the release**
  (2026-10-01). The User Guide's tutorial (§2–§7) runs as written again:
  the shared catalogue in its own file (`odag -f market.od …`, `loop set
  catalogue market.od`) so places stay private and publish as their cell,
  bare place and `time(…)` terms where the retired `where(…)`/`when(…)`
  heads stood, outputs recaptured from a scratch home, the Python
  snippets exact (`Fraction`s) and run in order; §7.2 on who rules (the
  default arbitrator, factbond's ladder as the option, the deductible as
  each resolver applies it), §8's federation through the `registry`
  setting, §9's seats with a step and a floor and published composed
  wants, §11's Swarm setup and TTL note. The Reference Manual gains the
  announcement channel, arbitrators, cases and the reputation view, the
  current signatures (`Offer`, `check_match`, `MockClearing`,
  `ChainClearing`, `SolverAgent`, `selection`, the registry's sidecars),
  the fold's admission table, the `key/`, `case/` and `auction/` keys, U9,
  and the CLI's step/floor grammar; README and ARCHITECTURE say what is
  built at 0.13.0. `loop announce --role register` is accepted.
- **factbond's documentation is factbond's** (2026-09-28): what was a
  second copy of factbond material now points to factbond. The
  cross-repository plan `docs/plans/credentials-cover-and-options.md`
  becomes an index (which decisions are carried out here, where) linking
  factbond's single full text; the threat register's factbond-primary
  entries (T4–T6, T9–T13) become stubs holding loopmarket's own part and
  a link, under a revised content-sync rule; `P3-guarantee-coupling.md`
  §4 keeps the oracle roster's table and its enforcement rules and links
  factbond's `evidence-policy.md` §3 for the rulings, and §8 points to
  factbond's `loopmarket-coupling.md` §5 for the coupling's sequencing;
  the User Guide (§7) and the Roadmap mention factbond's contested-claim
  procedure and changes briefly and link factbond's new User Guide and
  Roadmap. factbond's register does the reverse for this register's
  primaries, so every threat entry has one full copy.

## [0.12.0] — 2026-09-23

### Added

- **What a counterparty must be able to trust — the claims, ranked**
  (P3 §4b, Peter, 2026-09-19): performance, description (the roster's
  countersign split into *received* and *as described*, the item-not-as-
  described dispute as its own proposition), credentials for services
  (matches a registry; a future `credentials` field), the handover point's
  liveness (factbond's first domain, seen from the leg), maker track
  record (U12), catalogue edges. **Start with the automated boxes** (§4c):
  parcel lockers' existence, access hours and peer-handover model as the
  first bonded handover points — no person speaks for a box, and every
  handover through one reports back.
- **factbond as the resolver** (2026-09-19 evening): `LoopEscrow` gains
  the key-only `hold(bytes32)` / `resolve(bytes32, uint256)` — the
  `subject` a generic resolver names, keccak(offer, loop), derivable from
  the record — beside the (offer, loop) spellings; a `Reservation`
  remembers its offer; `EscrowClient.subject`. The CLI's `resolver`
  setting names who resolves the reservations `finalize` sends (factbond's
  `Assertions` once deployed; a give's declared `arbitrator` wins; empty:
  my key). `tests/test_escrow.py::test_factbond_as_the_resolver` compiles
  factbond's contract from the sibling checkout and runs a claim on a
  real reservation both ways — certified by timeout and paid, disputed
  and refuted with the giver refunded — skipping without `../factbond`.
  Live on Gnosis the same night: `LoopEscrow` redeployed at
  `0x299CE499fdDA61bCB006718E5Ac551B5006269Bf`, factbond's `Assertions` at
  `0xfa6f9367A283A8c53AA876C1416D4B49027bBF99`, and a claim on beat 2's
  reservation certified by timeout and paid through the escrow.

### Fixed

- **`loop matches` on Python 3.11** (2026-09-23): the rate, an exact
  `Fraction` since the v4 record, was formatted with `:.4g`, which
  `Fraction` supports only from 3.12 — CI's 3.11 job had failed on every
  push since. Formatted as a float, as every other rate in the CLI is. The
  README's test count is current again (216).

- **Offers cleared under an old clearing contract no longer clear again
  after a redeploy** (2026-09-23; `proof-fabric.md`'s open problem of
  2026-09-18). `BeatClearing` takes its `predecessors` at construction and
  answers `filled` as its own `recorded` fills plus theirs — the old
  contracts' fills are the floor. `retire(successor)` (the arbiter, once)
  stops new beats on a contract, and its still-open beats count the
  successor's fills at finalize. Leg verification moved into
  `LegVerifier.sol`, deployed once beside the clearing contract (the two no
  longer fit EIP-170 together: 10.2 kB + 16.8 kB). `beat.deploy` deploys
  both; `scripts/deploy_beat.py` takes `--predecessors`, `--verifier`,
  `--retire`; `BeatClient` gains `recorded`, `predecessors`, `successor`,
  `retire`. Redeployed on Gnosis the same evening: BeatClearing
  `0xaF1BBE184bb52981841919FBAc9BfF9f2a04691e`, LegVerifier
  `0x21fD83C2A3DEee6042a359E4ad3A4a4537F41803`, SealedBeat
  `0x6E8f425eb89d20cB3B85F26dE1EDC17E3218E40C`, the six earlier contracts
  with beats as predecessors; live, the loop cleared on the previous contract
  found no candidate from a book that never saw its fills, and posted straight
  to the new contract was convicted on challenge.

- **`BeatClearing.finalize` can no longer overfill an offer** (2026-09-23).
  `submit` took fills without their offers' quantities, so `finalize` added
  them blindly: two beats solved against one book, each sound at its root
  and open at once, recorded every fill twice unless someone challenged the
  second. Each committed fill now carries its offer's cap (a give's
  quantity, a want's 1/1); `finalize` checks all of a beat's fills against
  what the chain recorded since and, if any no longer fits, cancels the beat
  whole and refunds the bond. A false cap, a want committed as less than
  whole, or a give fill differing from its leg convicts on challenge (the
  last used to revert the challenge instead). `beat.submission` commits the
  caps; `BeatClient.verdict` reports the fill faults as the contract would
  (`fill_fault`, `cap_fault`); `pending_fills` returns the cap. The `Fill`
  ABI changes; redeployed on Gnosis the same day — BeatClearing
  `0x8997131ABD1a7A9a11A60cf828D82d6cEAA42913`, SealedBeat
  `0x2161FB768fDc5e9331dcF3aa04178ADDF1b44cba` (bond 0.01 xDAI, window 720
  blocks; period 240, commit 120). Live gate the same day: one loop posted
  twice, the first finalize recorded its four fills, the second cancelled the
  racing beat and returned its bond; the apples were filled once. `loop finalize` reports a beat the contract cancelled
  as cancelled (exit 1) and reserves nothing behind it; before, it printed
  "finalized" whatever happened and, with an escrow set, would have reserved
  deposits for a beat that recorded no fills.

## [0.11.0] — 2026-09-19

### Added

- **The crypto escrow — `LoopEscrow.sol` and `loopmarket.escrow`** (P3
  §5a, 2026-09-19). A smart contract as a maker: it signs by state
  (`registerOffer`) and takes no personal tokens, so its holding is a
  condition on the giver's give, not a leg. A giver's declared v5 `Bond`
  is deposited behind the offer id (`deposit` in the chain's native coin,
  `depositToken` for an ERC-20); the arbiter reserves a share per fill
  (bond × taken / quantity), pays the wanter on a ruling of failure
  (`release`, the excess of the reservation returning to the giver) and
  returns the reservation on the wanter's countersignature or after the
  window (`refund`); the giver withdraws only what no fill holds and only
  after a notice period. `EscrowClient` (the `chain` extra), `to_wei`
  refusing a quantity the asset cannot hold exactly (U9),
  `scripts/deploy_escrow.py`, the artifact shipped by
  `scripts/build_beat.py`. CLI: `set escrow chain:RPC@CONTRACT` (the
  record names the address only) and `loop deposit [ID] [--check]`,
  funding each of my gives' bonds in the gas token. **Rebuilt the same day
  as custody plus a resolver interface** (§5e, Peter: *a ruling or a
  timeout*): every undisputed case settles without a ruling — `settle`
  after a quiet claim period by anyone, the wanter's `countersign`, the
  giver's `cancel` at the ladder's amount for that lead (`ladderAt`) —
  and a contested claim is factbond's bonded assertion about (offer,
  loop), the resolver fixed at clearing making exactly two calls, `hold`
  and `resolve`, bounded to that fill. The clearing's key reserves with
  the leg's wanter, window, resolver, claim period and ladder. Seven tests
  on a local EVM. **And the chain is the authority on a deposit** (the
  same day): `matching.meets(held=)` counts a deposit naming an escrow
  only up to what the contract holds — threaded through every gate, the
  agent (`escrow_held`), the clearing (`MockClearing(escrow_held=)`) and
  the CLI whenever `escrow` is set — so a declared, unfunded bond meets
  nothing; and `loop finalize` reserves on the escrow the share of every
  bonded give the finalized loop relies on (`escrow.reservations_for`:
  the share in smallest units, the wanter's key, the give's arbitrator or
  my key as resolver, the want's time term as the window, `escrow_claim`
  as the claim period, the wanter's ladder converted at her price into
  the asset). **Deployed on Gnosis at
  `0x7bee68244f2Bc2d67F21E5ae2eE7696Afca9c55F`** and gated live the same
  day: no loop while the bond was unfunded, the loop after `deposit`,
  posted as a beat, and after the window `finalize` recorded the fills
  and reserved the share on the escrow, read back from a fresh client. Not yet: `BeatClearing` reserving from the contract
  itself, and factbond's contract as the resolver.
- **A bare `set bond N` is N on my scale** (2026-09-19): deposited as
  `default_asset` at my price for it (5 on my scale at 2 per xDAI is
  2.5 xDAI), as the design says — the value on the giver's scale,
  converted once at the giver's declared price.
- **`xdai` in the triangle catalogue** under `stablecoin cryptocurrency
  currency`, the names of ontodag's economics pack (v6 carries `dai`,
  `xdai`, `usdc`, `bzz`, `xbzz`), so the demo's makers can bond in the
  chain's gas token.

- **The `challenge` verb — the optimistic beat gets its challenger**
  (P2, 2026-09-18). The CLI keeps no copy of what `propose` posted: the
  book is the channel. `loop challenge BEAT [LEG] [--check] [--book SPEC]`
  reads the beat from the contract (pins, the committed leg and potential
  hashes, the window), finds the `loop/` record behind it — in the
  submitter's announced clearing book (the beat's `msg.sender` is the
  announcing key, U8), or `--book`, or my own — by rebuilding the
  submission from the record and the snapshot at the beat's book root and
  hashing to exactly the commitments (`beat.find_evidence`,
  `proposal_from_record`, `commitment`); re-derives every leg off chain
  with the checklist that cleared it (`MockClearing.verify_leg`, factored
  out of `submit`; `rehearse` runs the whole checklist without
  committing) against what the snapshot *and the chain* leave of each
  give; asks the contract's own verifier for its verdict on each leg for
  free (`BeatClient.verdict`: `verifyLegExternal` through `eth_call` sent
  as the contract itself, funded by a state override where the node has
  one); and sends the challenge only for a leg the contract would convict
  — the beat cancelled, the bond the challenger's. A fault only the
  off-chain check sees (a give that does not fit the want, an expired
  window, a withdrawn offer) is reported as the arbiter's, and no gas is
  spent on it; a beat with no record anywhere is reported as unverifiable
  (exit 2). `loop beats [--open]` lists the beats and their state.
  `tests/test_beat_client.py`: an honest beat verifies and nothing is
  sent; a structural forgery (105 kg of a 100 kg give) is convicted from
  the forger's own record and the bond paid; a semantic fault is reported
  and kept off chain; the CLI end to end on a local EVM.
- **The submitter asks the contract before paying the bond.**
  `ChainClearing.submit` runs every leg of the submission through the
  contract's verifier by the same free `eth_call` (`BeatClient.verdict_of`,
  under the submission's own pins) after the local checklist and before
  `submit`; a leg the contract would convict is a rejection naming the
  reason, and no beat is posted. Found live the same day (below): an
  honest beat from a Swarm-addressed clearing book was convictable.

- **The BMT verifier: books on Swarm prove on chain** (P2, 2026-09-18,
  the roadmap item the live gate below turned into a blocker).
  `contracts/SwarmAddress.sol` computes Swarm's content address on the EVM
  — keccak256 of the little-endian span and the binary Merkle root over the
  payload's 32-byte segments zero-padded to 4096 (the all-zero subtrees a
  constant per level, so a 400-byte record costs ~15 keccaks), and the
  chunk tree above one chunk (leaves of 4096, intermediates of up to 128
  references, a lone entry promoted) — mirroring swarmfs's splitter, which
  Bee's plain upload matches. `TrieProofVerifier` takes an `addressing`
  argument (0 sha256, 1 swarm) and hashes nodes and values under it;
  `LoopVerifier.Beat` pins it as a fifth field, so the beat commits to the
  scheme its root is in; `beat.submission` reads it from the proof
  envelope. Measured: 57 k gas to address a 400-byte blob, 277 k a full
  chunk, 321 k two chunks; a Swarm-addressed inclusion 1.0–1.2 M. Verified
  against swarmfs's `content_address` at every tree shape (empty, partial
  segment, one chunk, two leaves, a one-byte tail) and on a Swarm-addressed
  book's real proofs; a beat from such a book posts and verifies.
  **Redeployed on Gnosis at `0x1277B4906b6Aab4dF806dd85c5ED980135C12931`** (the pins ABI changed;
  bond 0.01 xDAI, window 720 blocks, arbiter the deployer's key). The
  artifact is rebuilt by `scripts/build_beat.py`. **Live the same evening:**
  a fresh Swarm clearing book announced on Gnosis posted the triangle as
  beat 1 on the new contract in one attempt (recordstore 0.20.3's probe
  retry behind it), and a fresh session's `loop challenge 1` found the
  record through the announcement, read it from Swarm, held every leg off
  chain and heard "leg verifies" from the contract on each — the beat
  stands, exit 0; finalized after its window (six fills, 384 k gas).

- **Composed wants on chain** (P2, 2026-09-18 evening). `LoopVerifier`
  reads a v4 `Parts` want — the `"parts":[...]` array, each part's
  quantity and unit from its own `{"concepts":...}` object — and verifies
  the composed leg's structural half: one give per part, the quantity
  taken from give i exactly part i's, in part i's unit, on top of the
  per-give step/floor/remainder and the potentials; parts on the give side
  refuse (U1). **The want-quantity rule** came with it for plain legs: the
  thing's give (give 0, or the aggregated gives together) hands over the
  want's quantity in the want's unit — a submitter taking two tickets for
  a want of one lesson, or a run for a lesson, is convicted structurally
  now; which give among operators is the thing stays the semantic half's.
  Measured: 6.3 M gas for a two-part composed leg, 3.7 M for a one-give leg
  under the new checks. `tests/test_loop_verifier.py` on the evening
  (two tickets and a transport, cleared by the Python clearing) with every
  new refusal; `tests/test_beat_client.py` posts it as a beat through
  `ChainClearing` and the challenger verifies it. **Redeployed on Gnosis at
  `0x6614D98e9659ED5f14DdD68c98C7e223a0CA47Bf`** (bond 0.01 xDAI, window 720 blocks, arbiter the
  deployer's key); `0x1277B4906b6Aab4dF806dd85c5ED980135C12931` keeps the morning's beat 1.
  Live at once: a fresh Swarm clearing book posted the triangle as beat 1
  on it in one attempt and a fresh session's `challenge 1` answered
  *verifies*; finalized after its window (six fills, 383 k gas).

- **The sealed-proposal beat** (P2, `docs/plans/P2-batch-auction.md`
  §2–§6, 2026-09-18 evening). `contracts/SealedBeat.sol` in front of
  `BeatClearing`: beats on a fixed cadence from deployment (`period`
  blocks, the first `commitBlocks` the commit phase, the rest the reveal
  phase); one commitment — keccak256(proposal || salt) — per solver per
  beat, never replaced; the reveal emits the proposal bytes, so the
  revealed set is the chain's and the same for every reader; `record`
  pins the outcome a submitter derived (the hash of the revealed set it
  read and of the winners), the first standing and a different later one
  a visible `Disputed`. `src/loopmarket/auction.py`: a proposal is a
  *bundle* of loop records pinning one root (`bundle_bytes`, `seal`,
  `unbundle`); the numeraire-free score is the exact product of (1 + gain)
  over the winning loops — Σ log surplus, invariant to any maker's unit
  (U14); the fairness filter (§5, CIP-67 generalized to cycles) gives every
  offer the best gain any candidate through it offers as its reference and
  drops a loop that gives a member less; the deterministic baseline's
  loops enter every beat as the reserve bid (§8), a revealed loop
  outranking the reserve's copy; selection (§6) is offer-disjoint packing
  maximising the score — exact over subsets up to twelve survivors, greedy
  by gain beyond — with ties by loop_id then bundle hash (U6 extended to
  the beat); `outcome` re-derives every revealed loop with the clearing
  checklist first (U3). Winners go to `BeatClearing` loop by loop through
  `ChainClearing` (offer-disjoint, so never conflicting) and the clearing
  book records `auction/<beat>`. `SealedBeatClient` and `MemorySealedBeat`
  (an in-process beat with a block counter) behind `open_sealed`. CLI: the
  `auction` setting (`chain:RPC@CONTRACT` or `memory:`), `commit` (solve on
  the fold, seal, keep the opening in `sealed/BEAT.json`), `reveal [BEAT]`,
  `outcome [BEAT] [--check]`, `sealed [BEAT]`. `tests/test_sealed_beat.py`:
  a ring that withholds the good loop loses to the reserve bid; the memory
  and chain beats keep their phases and refuse a second commitment, an
  early or wrong reveal; the outcome posts, verifies under `challenge`, and
  a divergent record is a dispute; the CLI end to end. Not built: Shutter
  threshold encryption (the plan's primary sealing, behind the same phases),
  solver bonds (factbond, §8), the LP/ILP packing over partial-fill
  capacity (`P2-loop-selection.md`), the endogenous spread leg (§7).
  **Deployed on Gnosis at `0xbE1Af10c55dc9969539f5a1de79eD663bdaDDCd5`** (240-block beats, 120 to commit,
  outcomes to `0x6614D98e9659ED5f14DdD68c98C7e223a0CA47Bf`).
  **Live the same evening, on its third beat:** a Swarm clearing book
  announced on Gnosis committed the triangle's fresh offers in the commit
  phase, revealed them in the reveal phase, and at the close derived the
  outcome — one candidate, the solver's own loop winning over the reserve
  bid — posted it as beat 2 on the clearing contract and recorded it on
  `SealedBeat`; a fresh session read the recorded outcome and `challenge 2`
  answered *verifies*; finalized after its window (six fills, 383 k gas). The two earlier live beats surfaced the two fixes
  above it: a fold computed under the book's addressing, and the chain's
  fills subtracted by the hunt and the checklist.

- **A fold is computed under the book's addressing** (2026-09-18 evening,
  found by the sealed beat's first live run): a proposal solved on the
  memory fold pinned a sha256 root while the Swarm clearing book held the
  same content under a BMT root, so the revealed loop was "solved against
  another root". `Session.fold` builds the fold in a store of the book's
  own addressing — a scratch directory under Swarm addressing for a
  Swarm-addressed book — so the fold's root is the root the book has once
  it absorbs the fold, and a pinned root is one the book and the chain
  resolve.
- **The chain's fills are subtracted everywhere the book's remainder is
  asked** (the second live run): a fold of twelve offers, six filled on
  chain by a finalized beat it had never seen, proposed a loop through a
  spent one — refused by the pre-bond dry run, but it should not have been
  proposed. `MockClearing` takes `chain_fills` (`BeatClearing.filled`),
  refuses an offer the chain has filled whole or down to dust and caps the
  rest; `ChainClearing` wires it by default; `SolverAgent.chain_fills`
  drops spent offers from the hunt; `auction.outcome` and the reserve bid
  take it; the CLI passes the clearing contract's `filled` to `loops`,
  `commit`, `propose` and `outcome` whenever `beat` is set.

- **Loop selection** (P2, `docs/plans/P2-loop-selection.md` §1–§4, §6,
  §8; 2026-09-18 evening). `src/loopmarket/selection.py`: a candidate loop
  is an `Item` — what it takes from each offer (a want whole, a give by
  the leg's quantity), its legs, its gain — and `pack` chooses the set
  worth most under the offers' capacities: an indivisible offer or a want
  once, a divisible give shared up to what is left of it (U11's oversold
  rule, seen from the front). Exact by depth-first branch and bound up to
  N\* = 24 candidates within a 200 000-node budget — a function of the
  instance, never the clock (U6) — and the deterministic greedy beyond;
  ties in §8's total order (score, fewer legs, sorted loop ids, canonical
  legs). The objective is §4's failure-aware expected surplus with the
  prior as one uninformative constant (gate G3 not yet open): at its
  default 0 plain log surplus compared as the exact product of (1 + gain);
  a positive prior is a length penalty evaluated in fixed-precision
  decimal, whose `ln` is correctly rounded by specification. **The
  recall-gap fix (§6, gate G1 — ruled required for the reserve bid):**
  `graph.enumerate_cycles` walks the whole match multigraph, every
  parallel match an edge, and judges every simple cycle up to `max_legs`
  on its own surplus and per-node feasibility, in a canonical order with a
  `complete` flag when its cap cut it; the loop the best-rate reduction
  lost and the loop the threshold masked are both found. The baseline
  (`SolverAgent.find_loops`) now enumerates candidates — cycles, and the
  circulation hunt's composed sets — and packs them under what is left of
  every offer, so two wants of one divisible give clear in one step and
  the better loop wins a tight give; Bellman–Ford's extraction tops up
  only when the enumeration was cut. The beat (`auction.select`) packs
  through the same function with capacities, and the fairness filter
  reads an offer's reference against displacement: a better loop through
  a divisible give with room for both is no alternative to the second.
  `tests/test_selection.py` (brute force over 150 random instances,
  determinism, size and budget fallbacks, the prior, both §6 cases, the
  shared give) and a beat test of the capacity rule. Not built: chains
  (§5), netting (§7), priors from data, cycle cancelling as a species.

- **Bonds and performance risk in the beat's objective — registered**
  (Peter's question, 2026-09-18 evening; `docs/plans/P2-loop-selection.md`
  §4a, cross-noted in the batch-auction plan §5, P3 §5, THREATS T7, the
  roadmap's P3 and factbond's coupling document). The corpus prices
  failure to *clear* in selection and failure to *perform* solver-side
  only (premium-weighted edges), while the offer's own `bond` is carried,
  not weighed — so winner determination, the fairness filter and the
  reserve bid score nominal surplus and a lemons leg at the best rate wins
  the beat against a bonded alternative. §4a lays out a member's expected
  benefit (π · the thing + (1 − π) · compensation, both moved by the
  bond), the numeraire wall (U14 admits only dimensionless factors), the
  three routes — admissibility by a maker's declared counterparty
  requirements (the first candidate: fail-closed, deterministic,
  F6-clean, a record field for the escrow bump), a risk-weighted
  objective from pinned sources only, or the status quo — the gaming
  mirror (bond-bought priority), and the decisions left to the escrow
  bump. `selection.weight(factor=)` is the hook: a dimensionless per-item
  factor in (0, 1] that weighs a candidate's expected benefit through the
  same order and fallbacks; nothing sets it yet. factbond is asked for the
  doctrine size per leg, a pinned adjudication-outcome record, and who
  receives a slashed bond.

- **Admissibility by declaration — the v5 record** (Peter's ruling on the
  question above, 2026-09-18 evening). `schema.Requires(bond, oracles)`:
  what a maker requires of any counterparty on a leg through its offer — a
  bond floor in the bond's own asset (no numeraire enters, U14) and the
  witness types it accepts (empty: any). It rides every v5 offer as
  `requires`, and the maker's own `bond` is an exact rational there (U9);
  passing `requires` to `give`/`want` selects v5 as `service`/`where`
  selected v2; v4 records re-encode byte for byte and refuse a `requires`
  key; a v5 record without one is refused. `matching._gates` refuses a leg
  unless each side's requirement is met by the other side's declaration,
  fail closed (U7), in every check — so no inadmissible leg is ever a
  candidate, the reserve bid honours requirements for free, and the
  clearing checklist refuses what a solver hand-builds. `LoopVerifier`
  accepts v4 and v5, reads the declared bond and the requirement, and
  convicts an unmet floor ("bond below the counterparty's requirement") or
  an unaccepted witness type structurally; a v4 counterparty declares no
  rational bond and fails any floor above zero. CLI: `set bond AMOUNT` and
  `set require_bond AMOUNT` (validated non-negative), shown in the render
  as `requires`. Until P3's escrow a bond is a declaration the gate
  compares; the escrow makes it true. `tests/test_v5_record.py`, the
  verifier's convictions, a v5 book through the beat, the CLI settings.
  Not built: an accepted-oracles setting in the CLI (the API has it), a
  history requirement (needs U12 statistics), the escrow. **Redeployed on
  Gnosis:** `BeatClearing` at `0x6699A442630356fcBB4E0DFbD67c2E6D5550F7Ea` (v4 and v5 legs;
  bond 0.01 xDAI, window 720) and `SealedBeat` at `0x2014e7D3A097a709c3d27Df67617dcF9879A2A2A`
  pointing at it (240-block beats, 120 to commit); the earlier addresses
  keep their beats as history. **Live at once:** three makers declared a
  bond of 1 and required 1 of every counterparty, a fourth offered the
  better-priced repair with no bond — it was never matched — and the
  bonded triangle posted as beat 3 from a fresh Swarm clearing book and
  *verifies* from a fresh session, v5 legs on chain. The same run showed
  what a redeploy is: a fresh fill authority — the two earlier rounds'
  offers, filled on the previous contracts, cleared again as beats 1 and
  2 on the new one; all three finalized after their windows. Migrating a
  fill set across a redeploy is registered as an open problem
  (`proof-fabric.md`).

- **Who receives a slashed bond — working doctrine** (Peter's examples,
  2026-09-18 late; `docs/plans/P3-guarantee-coupling.md` §3a). Cleared
  obligations stand and the failed leg is replaced by a payment; the
  wanter's required floor is liquidated damages, declared to cover its
  whole reliance — payments to the innocent counterparties of the same
  leg, the substitute, the inconvenience — so bonds on gives will be high
  and every give of an all-or-nothing leg covers the whole loss alone;
  adjudication comes off the top and the remainder returns to the
  defaulter; several defaulters split the one loss by their shares;
  repair is the wanter's choice, a replacement leg paid in the bond's
  asset from the payout; claims are staked. **Ruled the same evening and
  built:** a bond is **reserved per fill** — `Requires.met_by(taken=)`
  compares bond × taken / quantity in every matching check and
  `LoopVerifier` convicts "bond share below the counterparty's
  requirement"; the requirement carries a **`cancel` floor** (v5; `set
  require_cancel`) owed when the giver cancels the leg before its window
  — a late ride cancels and re-offers with the new time, so there are no
  degrees of default;
  and the repair protocol (P3 §3a rules 8–10): the solver fixes the
  circulation first from the reserved share, the wanter is told only when
  no quick fix exists, offered a pre-computed fix as an optional draft,
  and is under no obligation from the moment it is told. Open: the
  payout's timing, what "quickly" is. **Redeployed on
  Gnosis** for the share check: `BeatClearing` at `0xe5699BE764CE66209b29D25c22413feffD63433A`,
  `SealedBeat` at `0x79493a82F36B9EEABDE974044020F72055Bf4A32` (same parameters).

- **Release prices and re-clearing — direction** (Peter, 2026-09-18 late;
  `docs/plans/P3-release-and-reclearing.md`). The required floor is the
  maker's true neutral point, a self-assessed buyout price anyone may pay
  to cancel its side of a cleared leg (Harberger's device without the
  tax; admissibility is the discipline); hysteresis by choice; a buyout is
  a release, not a failure; re-clearing is cancel-and-replace in one
  transaction, re-balancing every affected maker; the Pareto re-match
  (everyone still served) owes nothing and is the first piece to build —
  superseding loop records, a superseding beat within the window; the
  payments are the entrant's bids in the bond's asset, never the loop's
  surplus (U14). Nothing built yet.

- **What a bond is held in — direction** (Peter, 2026-09-18 night;
  `P3-release-and-reclearing.md` §5–§5a, P3 §3a, factbond's coupling
  document). A personal unit cannot be a bond (internal, instantaneous,
  unescrowable); the protocol names no asset; the wanter names the
  durable, escrowable categories she accepts with her prices per unit on
  her own scale, beside her neutral and cancellation points; conversion
  happens once at clearing on private scales and "later" is a transfer of
  the reserved quantity; the loop is tried first as compensation (the
  switch cost, in kind). The escrow is a service; medium term only the
  smart-contract agent: a contract signs by state (its registered offer
  ids), takes no personal tokens, and its holding is a condition on the
  giver's give rather than a leg (U5 stays), with `deposit`/`release`/
  `refund` and a verdict hook on the clearing contract; physical escrow
  goes to the roadmap's end. The v5 `bond`/`requires` change is held until
  read.

- **The neutral point over lead time — a ladder** (Peter, 2026-09-19;
  `P3-release-and-reclearing.md` §5c). What a cancellation costs depends
  on when: a few `(lead, amount)` points on the maker's own scale,
  interpolated linearly, read at the cancellation's lead time; the CLI
  derives it from `require_cancel` and `require_bond` over a horizon that
  is a fraction of the lead at posting, in one of a few shapes (`set
  ladder linear|late|early|flat`), the record carrying only the points; the counterparty's bond covers the ladder's maximum, so the
  gate is unchanged; fixed at clearing; symmetric. Replaces the single
  `cancel` number in the held v5 change.

- **The v5 record in its accepted shape** (2026-09-19; `docs/plans/
  P3-release-and-reclearing.md` §5d, accepted by Peter). `Requires(point,
  ladder, accepts, oracles, escrows)`: the maker's neutral point on a
  no-show on its own scale; the cancellation ladder over lead time
  (ordered `(lead, amount)` points, linear between, read at the
  cancellation's lead before the leg's handover window — `Requires.at`);
  the durable, escrowable asset categories it accepts as compensation,
  each with its own price per unit (`Acceptance`); witness types; escrow
  kinds. `Bond(asset, value, escrow)` on a give: a deposit — a `Thing` —
  worth `value` on the giver's scale, held by an escrow contract, reserved
  per fill (`Bond.reserved`). `matching.meets` is the gate in every check:
  witness type and escrow kind accepted, the deposit under an accepted
  category through the catalogue in that entry's unit, the reserved share
  covering the point at the acceptance's price; two conversions each on
  one scale, one comparison in the asset's unit, no asset named by the
  protocol (U14), a point with no acceptance met by nothing (U7).
  `LoopVerifier` reads the deposit object and the acceptance table and
  checks the same structurally where an acceptance equals the deposit's
  category by name ("no deposit", "not in an escrow", "deposit share below
  the counterparty's neutral point"); subsumption stays the semantic
  half's. CLI: `set bond 'QTY[UNIT] CATEGORY... VALUE'`, `set escrow`,
  `set require_point`, `set require_cancel`, `set ladder linear|late|
  early|flat` (the ladder derived over the lead to the offer's time term),
  `set require_accepts 'CATEGORY... UNIT PRICE; ...'`, `set
  require_escrows`; the render shows the deposit and the requirement. The
  day-old `bond`/`requires` numbers are replaced within v5, not bumped.
  **The default asset is the chain's gas token** (Peter, 2026-09-19): a
  bare-number `set bond 5` deposits 5 xDAI worth 5, and a `require_point`
  with no `require_accepts` accepts xDAI at 1 — `default_asset`, `xdai
  xDAI 1` while Swarm settles on Gnosis, a CLI default the record spells
  out (the protocol names no asset); an asset category the catalogue
  lacks is refused at publish rather than matching nothing (U7).
  **Redeployed on Gnosis** for the verifier: `BeatClearing` at `0x75025e88749963B85c95f2EFB0143D76eA7169B8`,
  `SealedBeat` at `0xFB533254050087E384DEB98CAF2be4874Ba7c592` (same parameters; measured 6.4 M gas for a
  one-give v5 leg with a deposit and an acceptance table).

### Live gate, 2026-09-18

The challenger from a fresh session. Three makers' `rs:` books announced
on a file channel; the clearing session on a fresh Swarm feed announced
itself on the Gnosis registry as `clearing` (owner = the chain key) and
`loop propose` posted the triangle as **beat 2** from that Swarm book. A
session sharing nothing with it but the chain and the Bee node — an
empty book, its own copy of the pinned catalogue, the chain registry only,
no key — ran `loop challenge 2`: the announced set gave the submitter's
clearing book, the loop record was read from Swarm, rebuilt and hashed to
the beat's commitments, every leg re-derived off chain and held, and the
contract's verifier answered **"node hash mismatch"** on every leg: the
Swarm-addressed book proves under BMT roots the deployed sha256 verifier
cannot check (the roadmap's unbuilt BMT variant), so the honest beat was
convictable by anyone. Sent with a key, the challenge cancelled beat 2 on
chain and the bond went to the challenger (24 s end to end). Until the BMT
verifier exists, beats are posted from `rs:` (sha256) clearing books, and
the pre-bond dry run above refuses the rest. The gate also surfaced
recordstore's cold feed probe raising at one transient 500 (three
`propose` runs in a row failed in the first commit to a fresh feed);
fixed as recordstore 0.20.3 (the probe retries with backoff, like `get`).

## [0.10.0] — 2026-09-15

P2 clearing on chain: recordstore's trie proofs verified on the EVM, the
structural half of a leg verified from the anchored root and the record
bytes, and the optimistic beat — one outcome per beat with a bond, a
challenge window, fills recorded at finalization — deployed on Gnosis and
posted to from `loop propose`. Contracts, the Python client and the CLI
verbs; the semantic half stays optimistic with an arbiter hook. Needs
ontodag 0.26.1; the `evm` extra runs the contract tests.

### Added

- **The on-chain trie-proof verifier** (P2 clearing, step one; decided
  with Peter 2026-09-15: an optimistic beat with a structural verifier on
  chain, fills recorded by the contract). `contracts/TrieProofVerifier.sol`
  verifies recordstore's proofs (sha256 addressing) on the EVM with no
  JSON parser — sha256 per node, the child for the next key byte read
  after `"XX":"` — inclusion with the value blob, and absence.
  `tests/test_trie_verifier.py` compiles it with py-solc-x and runs it on
  eth-tester against real book proofs (new `evm` extra). Measured: 1.2–1.6 M
  gas per inclusion, 0.64 M per absence on three-node paths.
- **The on-chain loop verifier** (step two): `contracts/LoopVerifier.sol`
  verifies the structural half of one leg — the value envelope and the
  record's hash against its id, inclusion under the beat's root, v4 and
  the pins, sides and makers, each quantity taken within the give and on
  its step and floor and within what is unfilled, and the potentials
  balancing the leg by exact cross-multiplication — reading fields from
  the canonical bytes by pattern. Measured ~3.5 M gas per one-give leg.
  Composed wants are not on chain yet. `tests/test_loop_verifier.py` feeds
  it real proposals from the Python clearing.
- **The optimistic beat contract** (step three): `contracts/BeatClearing.sol`
  — one outcome per beat posted as commitments with a bond; a challenge
  re-verifies one leg on chain against its committed hash and, if it
  fails, cancels the beat and pays the challenger (an out-of-gas
  verification is a refusal, not a conviction); after the window anyone
  finalizes and the contract records the fills exactly — the chain as the
  authority on what is filled; an arbiter address may cancel for what the
  contract cannot compute. Measured: submit 0.57 M, challenge 3.7 M,
  finalize 0.28 M gas. `tests/test_beat_clearing.py`.
- **The beat from Python** (step four): `beat.submission(proposal,
  snapshot)` builds what the contract commits to — leg hashes over the ABI
  encoding, fills, potentials, pins — and `BeatClient` submits, challenges,
  finalizes and reads `filled`; `clearing.ChainClearing` runs
  `MockClearing`'s checklist and posts the beat, the book keeping the data
  and the chain the commitments; the CLI gains the `beat` setting,
  `propose` and `finalize BEAT`; the compiled ABI ships in
  `loopmarket/contracts/BeatClearing.json` (inside the package). `tests/test_beat_client.py`.
- **The beat contract is deployed** on Gnosis at `0xFD1022636c2f0Cd3bbE5f4e40E0ee33C39654D08` (bond 0.01
  xDAI, window 720 blocks); `loop propose` posted the triangle as beat 1
  the same day, six fills, in five seconds; `loop finalize 1` recorded
  them on chain after the window. The compiled artifact ships inside the
  package (`loopmarket/contracts/BeatClearing.json`) so an installed
  wheel talks to the contract; the README quotes CI's collected count.

## [0.9.0] — 2026-09-15

The v4 record put to work: the quantity token carries a give's floor and
step, a divisible give is filled in part and its remainder stays open, and
several gives of one thing add up to one want. Live Bee gates and the
whole suite green with the node up.

### Added

- **Aggregation by quantity** (`P2-loop-selection.md` §10, the six lifters).
  One want of one thing met by several gives of it: `Leg.quantities`
  carries the shares (and enters the leg's key), `check_aggregate` is the
  exact check, `aggregate_legs` the deterministic depth-first baseline
  search — largest shares first, smaller multiples of a step after — wired
  into the agent; clearing re-derives the split; the fill names every give
  with its share. `tests/test_aggregation.py`.
- **Partial fills of divisible gives.** A fill takes exactly the want's
  quantity and the remainder stays open for the next loop:
  `OfferRegistry.available`/`taken`/`loops_of`/`availability`, matching
  and the composition searches take `available=`, the solver passes the
  book's remainders, clearing re-derives against its own. A give taken in
  part is filled at `fill/<offer>/<loop>` (whole at `fill/<offer>` as
  before); U11 now also refuses a give filled whole and in part, or
  oversold. A remainder below the floor or one step is dust and exhausts
  the offer (`Thing.exhausted`). The stepped clearing regime is therefore
  the exact one: no rounding. `Loop.per_node_ok` is the circulation's
  rule (lot paid against unit price times quantity taken; it compared unit
  prices of two different things before). `show` prints what is left.
  `tests/test_partial_fills.py`.
- **The quantity token carries the floor and the step**: `[MIN..]QTY[UNIT][:STEP]`
  — `50kg..100kg:25 flour` is a hundred kilos in 25 kg sacks, fifty at
  least; `1000:1 apple` a thousand by the piece (cli.md §6). Rendered back
  the same way; a floor or ceiling alone names no quantity and is refused
  with the encodable spelling named; a want refuses a floor or a step,
  since the give's decide a fill.

## [0.8.0] — 2026-09-14

The v4 record — exact rationals (U9), `step` and `min` in place of
`divisible`, wants of `Parts`, fills with quantities — and the registry
contract deployed on Gnosis with the live read-path gate passed. Every
offer id changes, as any record bump does; v1–v3 records re-encode byte
for byte and the v3 form stays available with `v=3`.

### Added

- **The v4 record** (decided with Peter and built 2026-09-14; the plans'
  four items in one bump). Exact rationals on the clearing path — U9
  enters the invariants: `schema.q`/`rat`, `Fraction` rates, potentials
  and surplus, no epsilon in any gate, floats only in the `-log` search;
  a typed float is the decimal it prints as. `step` and `min` on a
  `Thing` in place of `divisible` (0 continuous, the whole quantity
  indivisible, 1 whole apples, 25 sacks; the floor is the chartered bus;
  `Thing.takes(qty)` the one rule, identical to the old one on old
  records). A want of `Parts` — several things, all or nothing, one price
  — publishes: `check_parts`, `parts_legs`, the CLI's `+` line and
  composed drafts now publish (the `not encodable until v4` refusal is
  gone), `show`/`offers` render parts, `line_for` round-trips with a
  trailing `valid(...)`. Fills name every give with the quantity taken
  (`LoopProposal.fills`; a want's fill lists `gives` with `qty`) and
  nothing else — no prices, per P4 §5 item 4, ruled conditional the same
  day (receipts arrive with sealed offers). The `loop/` record carries
  `"v": 1`, `taken` per give, exact numbers and the potentials (public
  for now, outside `loop_id`). v1–v3 records re-encode byte for byte;
  the 2026-08 fill shape still reads. Not yet: a CLI spelling for `step`
  and for the give floor (`10kg..` is still refused at publish), partial
  fills of divisible gives, and the stepped clearing regime.
  `tests/test_v4_record.py`.
- **The registry is deployed**: `LoopBookRegistry` at `0xD4379E494a488411D964BebDb210C0bf628d97af` on Gnosis
  (2026-09-14). `loop set registry chain:https://rpc.gnosischain.com@0xD4379E494a488411D964BebDb210C0bf628d97af`;
  `loop announce` from a `bee_signer` key sends the transaction as that
  key, and a session with only the registry setting reads the announced
  set back with `announced`; with the Bee node up, the same clean
  session read the maker's offer from the announced Swarm feed with
  `offers` and printed the fold's root with `fold` — the read-path gate,
  live, no peer configured anywhere. The contract header is a plain
  comment now (solc read `@OWNER` in the NatSpec text as a tag).

## [0.7.0] — 2026-09-14

The read path: a book becomes discoverable by one announcement on the
chain Swarm settles on, every reader folds the announced set under U8 as
each book's owner, and a manifest is a cache audited against that set.
GSOC and the aggregator-agreement check dropped; terms stored in the
catalogue's canonical spelling; two aliases kept "one release" removed.
Needs ontodag 0.26.1. The registry contract is written and tested against
a client with web3's face; deployment on chain follows.

### Added

- **The announcement channel, and the read path** (Peter, 2026-09-14:
  skip GSOC, go straight to the chain; the aggregator-agreement check
  goes with it). `announce.py`: a book becomes discoverable by one
  announcement — `Announcement(owner, book, role)`, latest per owner,
  retractions — on one of three backends chosen by spec:
  `chain:RPC_URL@CONTRACT` (the `LoopBookRegistry` contract,
  `contracts/LoopBookRegistry.sol`, its event log read with
  `eth_getLogs`, announcements sent as the maker's own transaction so
  `msg.sender` is the feed-signing owner; web3 behind the new `chain`
  extra, lazy), `file:PATH` (sessions on one machine), `memory:`; several
  comma-separated specs are one channel (`UnionAnnouncements`, per owner
  the last-listed wins, writes go to all) so a move to another EVM chain
  is a setting, not a change — nothing in contract or code names a chain;
  the deployment follows the chain Swarm settles postage on.
  `Aggregator.subscribe(channel, open_book)` folds exactly the announced
  set; `audit_manifest(expected=channel.announced())` reports a book
  announced and never folded as an omission with an absence proof, so
  completeness is one reader's computation and aggregators are no longer
  trusted by agreeing with each other. CLI: the `registry` setting and
  `announce [--role]`, `announced`, `fold`; with a registry set every
  fold is the announced set folded through `Aggregator` under U8 as each
  book's announced owner — the solver-self-fold as the default read
  path, manifests as caches. `scripts/deploy_registry.py` deploys the
  contract; not yet run against a deployed one. Plan: `P1-federated-book.md`
  §4 rewritten, T14 updated. Tests: `tests/test_announce.py`, the
  three-maker file-registry flow in `tests/test_cli.py`.

### Changed

- **Terms are stored in the catalogue's canonical spelling.** The CLI runs
  every known term through ontodag's `surface.elaborate` before it enters
  an offer — `weight(8000g)` → `weight(8kg)`, `time(2026-10)` → the
  month's full range (as a bare `2026-10` already was), `transport(weight(..8kg)
  small-item)` → `transport(small-item weight(..8kg))` — so one denotation
  is one offer id (U2). `schema.canonical_term`, the interim sort that
  only ordered an operator's constituents, is gone; `Thing` sorts
  concepts and nothing else.

### Removed

- `Ontology.declare_service_roles` (the 0.3.0 name, kept one release) and
  the `loopmarket.settlement` import alias (the pre-2026-09-07 name, kept
  one release). Both had outlived the release they were kept for.

## [0.6.0] — 2026-09-14

The operator's argument is its want: `transport(small-item weight(..8kg))`
on the courier's give is what the courier accepts, matched want-within-
give against the wanter's `transport(bicycle)`; the term is ontodag's graph
kind (0.26.1). Breaking: `declare_operator` takes the category and its two
ends. Needs ontodag 0.26.1.

### Added

- **An operator's argument is its want** (Peter, 2026-09-13 evening: *the
  parameter of the transport is a want from the transporter's side*).
  `give transport(small-item weight(..8kg)) from(barcelona) to(barcelona)`
  says what the courier accepts; `want transport(bicycle weight(5kg))
  from(flat) to(shop)` says what the wanter hands over; the argument is
  matched want-within-give, constraint by constraint (`bicycle ⊑
  small-item`; the 12 kg bicycle fails the 8 kg limit; a give constraint
  the want is silent on refuses), the operator category itself
  give-within-want. `transport(A B)` is the same term as `transport(A)
  transport(B)`; `schema.canonical_term` sorts the constituents so the
  spellings are one offer id (U2). The same argument is the payload check
  of a composed leg (`Ontology.accepts`): the small-item courier moves the
  box and not the piano — the gap 0.5.0's composition had. A direct
  transport want now matches the courier in `check_match`. New facade
  methods `operator_of`, `argument`, `ends`, `accepts`; the CLI rejoins a
  term's tokens while a parenthesis is open. The term is ontodag's
  **graph kind** (#19, asked and landed the same evening, ontodag
  0.26.1 — the pin moves): `declare_operator` puts the category under
  `graph-dimension` as well as `operator`, ontodag canonicalises the
  argument (sorted, deduplicated; a redundant constraint such as
  `transport(bicycle small-item)` refused, an unknown one failing closed)
  and orders two such terms by the graph, and a give whose argument the
  catalogue refuses matches nothing rather than "anything". Tests in
  `test_ontology.py`,
  `test_circulation.py`, `test_schema.py`, `test_cli.py`; the index recall
  book carries operator terms; `examples/delivery.loop`'s courier says
  `transport(small-item)`.

### Changed

- **`declare_operator` takes the category and its two ends** —
  `{"transport": ("from", "to")}` puts `transport` under the new `operator`
  marker and the roles under `operator-input`/`operator-output`; 0.5.0's
  `{base: (in, out)}` shape raises. `Ontology.operators()` is gone: a
  give's moves are read off the ends it names (`ends`), and an operator
  give is recognised by its operator term, not by carrying two role terms.
  The seeds (`triangle.od`, `delivery.od`, the demos) declare
  `graph-dimension dimension`, `transport graph-dimension operator`
  and `storage graph-dimension operator`. Pin `ontodag>=0.26.1`.

- **Composition search: only where needed, and up to two hops** (Peter's
  follow-up questions, 2026-09-13). `composed_legs` no longer composes an
  operator onto a give that already reaches the want (a lesson at the door
  already serves a want anywhere in the city), and chains up to two
  distinct operator gives for one thing — two couriers of the same packet,
  shop to hub, hub to door — proposing a chain only where a shorter one
  does not reach. `check_composition` always applied operators in
  sequence; clearing verifies chains of any length. Tests: two deliveries
  in one ring, two couriers of one packet (`tests/test_circulation.py`).

## [0.5.0] — 2026-09-13

The day after 0.4.0, from one worked example (a vegetable box, a shop, a
courier, a door): no `where`/`when` heads, handover coordinates matching
when one side contains the other, and a baseline solver that finds
circulations — a want met by several gives at once, cleared as one leg.
Needs ontodag 0.25.0.

### Added

- **The baseline solver finds circulations** (Peter, 2026-09-13: "the
  whole point of a solver is to find circulations"). A want may be met by
  several gives at once: `matching.Leg`, `check_composition(want, gives)`
  — the thing's give moved by an operator give the catalogue declares
  (`Ontology.declare_operator({"geo": ("from", "to"), "time": ("depart",
  "arrive")})`; the operator's input must be comparable with the thing's
  coordinate, its output replaces it) — and `composed_legs`, the cubic
  one-hop search. `graph.Circulation` is a set of legs in which every
  maker both gives and receives; feasibility is the existence of node
  potentials (a Bellman–Ford-shaped fixpoint; for a simple cycle exactly
  product > 1), `surplus` compounds the largest uniform per-leg gain and
  equals `Loop.surplus` on a cycle, `loop_id` agrees with `Loop` there.
  `find_circulations` is a deterministic depth-first hunt the agent runs
  after Bellman–Ford's simple cycles. Clearing re-derives composed legs
  with `check_composition` and checks the potentials; the `loop/` record's
  legs carry `gives` and a composed set its `potentials`; U11 reads them.
  `examples/delivery.loop` clears the grocer's box at the shop plus the
  courier's run to the door as one composed leg (with the ring closed by
  two lessons); the seeds declare the operators.

### Changed

- **No `where`/`when` heads; handover coordinates match either way**
  (Peter, 2026-09-13, from the vegetable-box example). Where an offer
  holds is a bare geo term in its conjunction — `give vegetable-box shop`,
  a cell, a region, a place node — and when it holds a bare time term; a
  head stays only for the two ends of a route or transport
  (`from`/`to`, `depart`/`arrive`) and for descriptive geo/time terms
  (`made_in`, `made`). A handover coordinate on a give answers the want's
  when it fits within it *or contains it*: the seller delivering anywhere
  in the city serves the want at the door, the shop serves the buyer who
  collects anywhere; partial overlap is not a match; categories and
  descriptive terms stay one-way. The seed marks the dimensions:
  `declare_handover(["geo", "time"])` (roles under them inherit),
  `declare_descriptive(["made_in"])`. `DimensionIndex.candidates` queries
  the one-way terms only and leaves place and time to `check_match`. The
  seeds, demos, `triangle.loop` (`give piano-lesson amara_flat 100`) and
  the CLI (`set terms home`, a bare `LAT,LON,R` or `today..+7d`) follow;
  `examples/delivery.loop` and `tests/test_handover.py` carry the example,
  including the leg the P0 solver cannot yet compose (the shop's box plus
  the courier's `from(barcelona) to(barcelona)` — P2's operator form).

## [0.4.0] — 2026-09-13

Needs ontodag 0.25.0 (role parameters naming nodes, `items_only`, the
dimension cache; released the same day). The night's design thread: one
relation, containment, for every term — the overlap rule of 0.3.0 was a
modelling error (Peter: a want is the wider cone, a give the narrower).

### Changed

- **One relation: containment, for every term** (Peter, 2026-09-12 night:
  "an overlap of everything with A is just A"; "a want is a wider cone and
  a give is a narrower cone" — the toothbrush wanted within five metres of
  the reception desk within thirty minutes is a narrow want, and the give
  that fits within it matches). Where and when a thing changes hands are
  terms like its categories: `Ontology.satisfies` is `is_below` term by
  term, a want's place and window are query terms, and a give must fit
  within them. The 0.3.0 overlap relation for "service roles" — heads
  under a `service-role` marker matched by "a handover point exists" — is
  gone with the marker: `declare_roles({head: base})` declares a role of a
  dimension (one edge, `odag put from geo`; `declare_service_roles` stays
  one release as an alias), and `is_service_role`/`split_roles`/`meet`
  left the facade. A give that says nothing about where it hands over does
  not satisfy a want that says where; a want that says nothing does not
  care. The example catalogues and `triangle.od` drop the marker.
- **`DimensionIndex.candidates` is one `get` of the want's own conjunction**
  (`get([line marker, *want.concepts], items_only=True)`): place and time
  prune like categories because they are terms like categories. No
  overlap queries, no set arithmetic on the answer, nothing filed but what
  a give says (the v1/v2 window and disc are fields the exact check gates).
  The day's detours — three queries intersected in Python, ontodag #14's
  `overlapping=` planner argument, a whole-space value for silence — are
  withdrawn with ontodag's overlap query mode. Suite 54 s → 11 s.

### Added

- **Names stand in role terms** (ontodag #15, 2026-09-12). A role head
  takes the base dimension's nodes as parameters, so a catalogue name in
  a role term is published as spelled — `where(rome)` (a region above
  cells), `where(my_home_4th)` (a floor under a building), `from(my_home)`
  — and ontodag orders it by the graph. The CLI substitutes a value only
  for a *private* place (a name only the personal store holds, which the
  pinned root cannot carry): it publishes as its cell and the name stays
  private; a private region or floor is refused. A name outside the
  dimension is refused in ontodag's words, never read as a literal cell.
### Removed

- **The `idx/{c,t,g}` recordstore index** (`index_offers`,
  `OfferRegistry.ids_by_index`, `spacetime.cell_for`/`cell_chain`/
  `day_buckets`/`bucket_chain`, the `service-cell` index head): read by
  nothing since 2026-08-21, retired as decided 2026-09-07 now that the
  one-query generator exists. **`Manifest.index_root` is gone with it**
  (three roots: book, provenance, announcement); cone summaries get a
  root of their own if they ever come (`P1-federated-book.md` §2).

### Changed

- Live-checked 0.3.0 on the Bee 2.8.2 light node right after release:
  `loop -f swarm:TOPIC --catalogue examples/triangle.od < examples/triangle.loop`
  published six v3 offers, found and cleared the triangle (`loop_id`
  `2eab00cd3c84c475…`, the same id the in-memory G1 test produces — a
  fixed `now` makes the live book byte-reproducible) in 1m51s; a fresh
  session read the book root and six filled offers back in 11s.
- The federation demo live on the same node with ontodag's core pack, 4m25s:
  three per-maker feeds and a Swarm catalogue with v3 offers, two aggregators
  folding to byte-identical manifests, the censoring aggregator convicted by
  two absence proofs verified without a store, the forgery refused, the
  tombstone honoured, the triangle cleared at 12.22% on a book re-based on
  the fold, and a follower reading the loop and six fills from the manifest.

## [0.3.0] — 2026-09-12

The day's design thread, `docs/plans/P1-spacetime-terms.md`: place and
time leave the offer's fields for its conjunction (the v3 record), the
catalogue declares which heads match by overlap, cells are the geo truth,
and the address reaches the courier through the book.
The record that will carry composed-want parts, per-fill quantities and
D9 rationals — called "v3" in 0.2.0's notes — is now **v4**.

### Added

- **Sealed handoffs and `watch`** (`docs/plans/P1-spacetime-terms.md` §4,
  decided with Peter 2026-09-12): the address is settlement text on the
  place node (`loop place NAME LAT,LON,R [ADDRESS...]`), never vocabulary
  or record. After a loop clears, `loop watch` reports the maker's fills
  (the fill record is the notification), seals each remembered text to the
  leg counterparty's public key — recovered from the signature on their
  own offer, no registry — and writes it as `handoff/<loop>/<offer>` beside
  the maker's filled offer in their own book; the counterparty's `watch`
  opens it with `bee_signer`. `loop handoff ID TEXT` sets the text for one
  offer, `loop handoffs` lists what was sealed to you, the `interval`
  setting paces `watch`. New module `loopmarket.handoff` (ECIES over the
  makers' secp256k1 keys; the `sig` extra gains coincurve and
  cryptography), `sigs.recover_public_key`, registry
  `attach_handoff`/`handoff`/`handoffs`/`loop_of`, and fold admission of a
  maker's own handoffs only.
- **The v3 offer record** (`docs/plans/P1-spacetime-terms.md` step 5,
  decided with Peter 2026-09-12): no `service` window, no `where` disc —
  where and when a thing changes hands are role terms in the conjunction
  (`when(a..b)`, `where(cell)`, `from`/`to`, `depart`/`arrive`), matched by
  overlap through the catalogue; cells and region nodes are the exact geo
  truth, and no record holds a disc. `valid` may be open-ended (`[start,
  null]`: the offer stands until withdrawn). v1/v2 records still read and
  match among themselves, and the field form of `give`/`want` still
  yields a v2 record; `check_match` refuses pairs across the v2/v3 line.
  `spacetime.cell_for_coords` is the v3 spelling of `LAT,LON,R`: the
  finest cell containing that radius. The triangle clears in v3 form
  (`tests/test_v3_record.py`, both demos, `examples/triangle.loop`
  unchanged).
- **Service roles in the catalogue** (`docs/plans/P1-spacetime-terms.md`,
  decided with Peter 2026-09-12): `Ontology.satisfies` now walks one
  conjunction with two relations — containment for what a thing is,
  overlap for where and when it changes hands — and the *head* decides
  which, declared in the catalogue under the marker node `service-role`.
  The marker is the only name the core knows: which heads are roles
  (`from`/`to` over `geo`, `depart`/`arrive` over `time`) is seed
  vocabulary, written with `odag put from geo service-role` or
  `Ontology.declare_service_roles({...})`. A give from anywhere in `u2e`
  now serves a want at
  `u2e4x` and vice versa; `made_in(u2e4x)` still only satisfies
  `made_in(u2e)` one way. Absent role = unconstrained; same-head terms are
  their meet; an uninterpretable role term fails closed on either side.
  No record change: the `service`/`where` field gates still run beside it,
  and a catalogue that declares no roles behaves exactly as before. The
  fields leave at the v3 bump, the package's step 5.
- **Role terms in candidate generation** (step 4 of the same package):
  `DimensionIndex` files a give under its service-role terms and
  `candidates` asks overlap per role head the want names, plus the gives
  silent on that head — place prunes through cells for the first time.
  Recall-exact against the baseline over randomized books carrying
  `from`/`to`/`depart`/`made_in` terms. `Ontology.split_roles` and
  `Ontology.meet` are public. The example seeds (`triangle.od`, both
  demos) declare `from`/`to` over `geo` and `depart`/`arrive` over `time`
  under `service-role`; `triangle.od` carries ontodag's prelude for it.
- **Drafts and composed wants at the command line** (`docs/plans/cli.md`
  §13, `P2-loop-selection.md` §10 "Declared parts", decided with Peter
  2026-09-12): a theatre ticket with transport is one want with two parts,
  cleared together or not at all. `draft [NAME] want|give ...` stages a
  resolved offer or part (a price optional; a local file, never the book),
  `draft [NAME] A + B` composes drafts with the same `+` the one-line want
  uses, `drafts` lists them in canonical spelling with the typed spelling
  as notes, `offer NAME [PRICE]` turns a draft into an offer, `discard`
  drops them; `want PART + PART ... PRICE` is the one-line form. Simple
  drafts publish today; a composed want renders its full block and then
  **refuses** until the v3 record lets `wants` carry parts. Composition is
  want-side only: the give side gets a minimum fill (the chartered bus,
  the cow), never parts.
- **`clearing`** is the clearing-house command; `clear` (delete, on every
  terminal) stays a silent alias for one release.
- **The offer line as Python's literal**: `cli.offer_from_line` and
  `cli.line_for` round-trip an `Offer` and its canonical line.
- `where(LAT,LON,R)` as a literal place, the spelling `place` takes, so a
  canonical draft line re-parses to the same disc.
- Live-checked on a Bee 2.8.2 light node after the changes: both gated
  Swarm suites pass (5m38s), and the triangle script on a Swarm feed
  clears in 58s to the same `loop_id` and book root as before.

### Fixed

- A place name in a role term now takes its *most specific* cell: a place
  hangs under its own cell and, by computed containment, under every
  coarser one, and the first ancestor in set order was sometimes the
  coarse one.

### Changed

- **`loop` speaks only catalogue terms.** `when(...)` and `where(...)` pass
  through as role terms (the seed declares them; `triangle.od` carries
  ontodag's prelude for it); the one interpreted head is `valid(...)`,
  now accepting `valid(A..)`; `time(...)` terms are accepted; a
  `LAT,LON,R` parameter of any geo-kind head becomes the containing cell;
  the approval block shows terms and validity only; `place` writes the
  node under its cell and no disc metadata. The `where`/`when` settings
  and `--where`/`--when` flags are replaced by one `terms` setting
  (`--terms`): terms added to every offer whose line does not name that
  head; unset, an offer is anywhere, any time (Peter's ruling: optional).

## [0.2.0] — 2026-09-12

### Added

- **The command line, `loop`** (`src/loopmarket/cli.py`, `python -m
  loopmarket`; design record `docs/plans/cli.md`). Ontodag's grammar plus
  two conventions — a bare number first is the quantity, last is the price
  — every name a catalogue node (places via `loop place NAME LAT,LON,R`, a
  dated bridge), an omitted price the maker's last unit price for the same
  thing, the fully resolved offer shown and approved before anything is
  published, and `show ID` printing that same block later. Commands for
  the maker (`give`, `want`, `withdraw`, `mine`, `place`), the reader
  (`offers`, `show`, `matches`, `status`), the solver (`loops`) and the
  clearing house (`clear`), plus `set`, `export`, `import`. Settings share
  odag's format and precedence rule and inherit its Bee configuration; a
  bare `loop` at a terminal is a prompt, a pipe is a batch. Live-checked
  with the book on a Swarm feed the same day.
- **Role terms match.** `Ontology.known` accepts a parametric term of a
  declared dimension head (it asks the DAG to order the term against
  itself), so `from(u24m)` in an offer fits within `from(u2)` by ontodag's
  computed containment. At the command line a catalogue *name* in a term's
  parameter takes its public value (`from(home)` → `from(u24m)`), printed
  as a note; the published offer holds public vocabulary only.
- `examples/triangle.loop` + `examples/triangle.od`: the triangle demo as
  a fifteen-line script; `tests/test_cli.py` (gates G1–G6 and the rules
  around them).

### Changed

- The user guide is a command-line tutorial with the API alongside; the
  README leads with `loop`; the reference manual gains §17 (grammar,
  commands, settings) and the `LOOP_*` environment.
- Dependency floor: `ontodag>=0.23.0` (the CLI uses its store backends,
  prelude and surface layer).

### Rulings recorded (Peter, 2026-09-12)

- The binary is `loop`; `loopmarket` is the long alias.
- In a batch under `confirm auto`, a line whose price was *reused* refuses
  rather than publishing a number nobody saw.
- Ontodag interprets the *name* in `from(my_home)`; the CLI carries its
  value into the term.

### Known

- Quantity and time terms (`weight(...)`, `time(...)`) are accepted by the
  grammar and refused at publish until quantities and spacetime become
  catalogue terms (`ontodag-coupling.md` §2–3). `peers` is a trusted
  union; U8 admission arrives with the `fold` command. The schema has no
  numeric normalization (`1` ≠ `1.0` as records) — the CLI keeps the typed
  form; the fix is D9's in the v3 bump.

## [0.1.0] — 2026-09-11

First release on PyPI (the tag workflow succeeded on its third run, after
the `[sig]` extra gained its hashing backend).

A universal combinatorial marketplace: uniform offers over an OntoDAG
catalogue, a versioned offer book on recordstore/Swarm, and solver agents
hunting profitable loops.

### The model, as settled so far

- **The primitive is a circulation; the loop is its smallest case.** `loop`
  keeps its name and widens its meaning, with `cycle` reserved for where the
  reasoning goes round — settled by two vocabulary audits.
- **Composition: one want, many gives** — the buyer pays once.
- **Clearing is not settlement.** The commit fixes obligations; delivery
  settles them. Cleared loops count; delivery never adds credit (U12).
  `settlement` was renamed to `clearing` throughout, and
  `P2-settlement-pricing` became `P2-clearing-pricing`.
- **Who commits is not the solver.** Smarter solver species live outside this
  repo; the public repo names no particular solver.
- **Hyper-legs and hypergraphs**: the pallet as one hyper-leg, with the
  hypergraph defined where hyper-legs are used.

### Added

- **One intersection engine** — no set arithmetic in loopmarket itself, and
  `idx/` retires.
- Candidate generation issues one query rather than three.
- Plans: one clearing commit per beat, and publication of the anchored root.
- A live federation demo recorded on Bee, with commits retrying transient 5xx.

### Open before v3

- The integer granularity of a give in loop selection is a decision still
  outstanding.
