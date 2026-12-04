"""Reading the book and the fold, and the announcement channel: `offers`,
`show`, `mine`, `status`, `announce`, `retract`, `announced`, `fold`, and
the record streams `export` and `import`."""

from __future__ import annotations

import json
import sys

from ..escrow import is_address
from ..matching import catalogue_fault
from ..registry import PartialLoopError
from ..schema import Offer
from .deposits import _unreserved
from .options import _option_demand, _options_on
from .render import _concepts, _num, _print_table, _row, _state, render_offer
from .settings import _book_spec, _configured, _err, _peer_specs, _shown
from .spellings import _iso
from .stores import _announcer, _resolve_id


def _fold_or_mine(session):
    """The book my offers' states are read from: the fold, and where the
    books do not fold, my own book, with a line that says so."""
    try:
        return session.fold()                         # where a chain is set, its fills decide
    except PartialLoopError as exc:
        print(f"loop: the books do not fold ({exc}); read from my own book alone", file=_err())
        return session._read_by_chain(session.book)


def cmd_mine(args, session, out):
    """My offers, all states, read from the fold: the fill of a cleared
    offer is in the clearing's book or on the chain, never in mine, so my
    own book alone said `open` of a give `show` called filled. Where the
    books do not fold, my own book answers and a line says so."""
    now = session.now
    book = _fold_or_mine(session)
    root = session.catalogue.root
    rows = [_row(o, now, book, root)
            for o in session.book.offers(include_filled=True)
            if o.maker == session.maker]
    rows.sort(key=lambda r: r[0])
    _print_table(rows, args, out)
    return 0


def cmd_offers(args, session, out):
    now = session.now
    fold = session.fold()
    rows = []
    ontology = session.catalogue if args.categories else None
    root = session.catalogue.root
    for o in fold.offers(now=now):
        if ontology is not None and \
                not any(ontology.satisfies(p.concepts, args.categories) for p in o.parts):
            continue
        rows.append(_row(o, now, fold, root))
    rows.sort(key=lambda r: r[0])
    _print_table(rows, args, out)
    return 0


def cmd_show(args, session, out):
    oid = _resolve_id(session, args.id, mine_only=False)
    fold = session.fold()
    offer = fold.get(oid)
    now = session.now
    print(render_offer(offer), file=out)
    print(f"  state    {_state(fold, offer, now)}", file=out)
    fault = catalogue_fault(offer, session.catalogue)
    if fault and _state(fold, offer, now).startswith("open"):
        # what the fault says after the offer's id: the two roots, and that it needs re-posting
        print(f"  note     {fault.partition(' ')[2].partition(' ')[2]}", file=out)
    named = offer.requires.escrows if offer.v >= 5 and offer.requires is not None else ()
    if named and not any(is_address(e) for e in named) and _state(fold, offer, now).startswith("open"):
        print(f"  note     it accepts a deposit only in the escrow `{' '.join(named)}`, which is no address "
              f"and so names none: no give's deposit meets it, and nothing is matched with it until it "
              f"is re-posted naming the escrow by its address (`set require_escrows mine`)", file=out)
    if offer.maker == session.maker:
        # a fill of my want with nothing reserved behind it (question 64)
        try:
            missing = _unreserved(session, fold, offer)
        except Exception as exc:  # noqa: BLE001 — the escrow unreachable is a note, the offer is still shown
            missing = []
            print(f"loop: the escrow cannot be read now ({exc.__class__.__name__}): whether a reservation "
                  f"stands behind this want's fill is not known", file=_err())
        for loop, g in missing:
            print(f"  note     filled in loop {loop[:16]}…, and the escrow holds no reservation behind "
                  f"{g[:12]} for it: the deposit this want asks was declared, and nothing is reserved for "
                  f"me (`loop reservations` lists one once it is made)", file=out)
    # options (2026-09-29): what may be held of it, and who would pay to hold it
    for o in _options_on(fold, offer, now):
        print(f"  option   {o.offer_id[:12]}: holdable until {_iso(o.exercise.end)} "
              f"for {_num(o.tokens.amount)} (on {o.maker}'s scale)", file=out)
    if offer.maker == session.maker:
        for w in _option_demand(session, fold, offer, now):
            print(f"  demand   {w.maker} wants to hold a thing like this ({_concepts(w)}, bids "
                  f"{_num(w.tokens.amount)} on their scale): loop option {oid[:12]} --for {w.offer_id[:12]}",
                  file=out)
    return 0


def _owner_for_announcing(session) -> str:
    """Who announces: on chain the transaction's sender, i.e. bee_signer's
    address; on the file and memory channels the configured maker."""
    owner = _announcer()
    if not owner:
        raise ValueError("announcing needs an identity: set bee_signer (or maker)")
    return owner


def cmd_announce(args, session, out):
    """Say "my book is here" on the announcement channel: the book spec
    without its owner (`swarm:TOPIC`, or `rs:PATH` on a file channel), so
    every reader of the channel folds it as mine."""
    spec = _book_spec()
    if spec.startswith("swarm:") and "@" in spec:
        raise ValueError(f"{spec}: announce a book you write, not one you follow")
    role = args.role or "maker"
    ann = session.announcements.announce(spec, role, owner=_owner_for_announcing(session))
    print(f"announced {ann.owner} {ann.book} ({ann.role})", file=out)
    return 0


def cmd_retract(args, session, out):
    """Take my standing announcement back: readers of the channel stop
    folding my book. The book itself stays where it is, and a reader who
    names it among their peers still reads it. Nothing standing is refused
    here, so no transaction is sent for nothing."""
    channel = session.announcements
    owner = _owner_for_announcing(session)
    mine = [a for a in channel.announced() if a.owner.lower() == owner.lower()]
    if not mine:
        raise ValueError(f"nothing to retract: {owner} has no standing announcement")
    channel.retract(owner=mine[0].owner)
    print(f"retracted {mine[0].owner} {mine[0].book} ({mine[0].role})", file=out)
    return 0


def cmd_announced(args, session, out):
    """The standing announcements: owner, book, role."""
    for ann in session.announcements.announced():
        print(f"{ann.owner} {ann.book} {ann.role}", file=out)
    return 0


def cmd_fold(args, session, out):
    """Fold the announced books and my peers myself and print the root —
    the number any aggregator's manifest must agree with (T14) — and, on
    stderr, what the fold rejected and why: a record outside its writer's
    authority, a loop of a clearing book that fails the re-check (review
    item 9), a book it could not read; and, under a chain, the loops of two
    clearing books that claim one offer, which the chain decides between
    (question 25)."""
    fold = session.fold()
    every = list(fold.offers(include_filled=True))
    print(f"book root {fold.store.root or '(empty)'}", file=out)
    print(f"offers {len(every)}", file=_err())
    for owner, key, reason in session.rejections:
        print(f"rejected {owner} {key}: {reason}", file=_err())
    for rec in session.rivals:
        print(f"rival    {rec['owner']} loop {rec['loop'][:16]}… and {rec['rival_owner']} loop "
              f"{rec['rival'][:16]}… claim {', '.join(o[:12] for o in rec['offers'])}: the chain decides",
              file=_err())
    return 0


def cmd_status(args, session, out):
    print(f"book = {_book_spec()}", file=out)
    book = session.book
    print(f"book root = {book.store.root or '(empty)'}", file=out)
    every = list(book.offers(include_filled=True))
    print(f"offers = {len(every)} "
          f"(filled {sum(book.is_filled(o.offer_id) for o in every)}, "
          f"withdrawn {sum(book.is_withdrawn(o.offer_id) for o in every)})",
          file=out)
    print(f"catalogue = {session.catalogue_session.describe()}", file=out)
    ontology = session.catalogue
    print(f"catalogue root = {ontology.root or '(unpinned)'}", file=out)
    # as `categories` counts them: the root is the catalogue, not a category
    print(f"categories = {len(ontology.dag.nodes) - 1}", file=out)
    print(f"registry = {_shown(_configured('registry') or '') or '(none)'}", file=out)
    print(f"peers = {', '.join(_peer_specs()) or '(none)'}", file=out)
    try:                                       # the identity in force, as an offer would take it
        maker = session.maker + ("" if _configured("maker") else " (bee_signer's address)")
    except ValueError:
        maker = "(unset)"
    print(f"maker = {maker}", file=out)
    for key in ("terms", "valid", "confirm"):
        print(f"{key} = {_configured(key) or '(unset)'}", file=out)
    print(f"now = {_iso(session.now)}"
          + ("" if _configured("now") else " (wall clock)"), file=out)
    return 0


def cmd_export(args, session, out):
    """My offers that are neither withdrawn nor filled, a canonical record
    a line (question 60): what `import` may publish into another book
    without reopening anything. A withdrawal and a fill do not travel with
    a record, so a closed offer is left out; so is another maker's, which
    no fold admits from my book without its maker's signature. States are
    the fold's, as `mine` reads them. Not carried: the fills of a give
    taken in part, which are known only where they are recorded."""
    book = _fold_or_mine(session)
    for o in session.book.offers(include_filled=True):
        if o.maker != session.maker or book.is_filled(o.offer_id) or book.is_withdrawn(o.offer_id):
            continue
        print(json.dumps(o.to_record(), sort_keys=True,
                         separators=(",", ":")), file=out)
    return 0


def cmd_import(args, session, out):
    """Publish the offer records of FILE (or of standard input), one JSON
    line each. Every line is read before any is published: a file with one
    line that does not read imports nothing."""
    if not args.file and session.reading_commands:
        # in a batch or at the prompt, standard input is the commands: read
        # as records, the lines after `import` would be swallowed
        raise ValueError("import needs FILE here: standard input is where the commands come from")
    stream = open(args.file, encoding="utf-8") if args.file else sys.stdin
    try:
        offers = []
        for n, line in enumerate(stream, 1):
            line = line.strip()
            if not line:
                continue
            try:
                offers.append(Offer.from_record(json.loads(line)))
            except ValueError as exc:
                raise ValueError(f"line {n} is not an offer record ({exc}); nothing was imported") from exc
    finally:
        if args.file:
            stream.close()
    for offer in offers:
        session.book.publish(offer)
    if offers:
        session.book.commit()
    print(len(offers), file=_err())
    others = sorted({offer.maker for offer in offers if offer.maker != session.maker})
    if others:
        count = sum(offer.maker != session.maker for offer in offers)
        print(f"loop: {count} of them {'is' if count == 1 else 'are'} another maker's "
              f"({', '.join(others)}): a fold admits such an offer from my book only with its "
              f"maker's signature, which a file does not carry", file=_err())
    return 0
