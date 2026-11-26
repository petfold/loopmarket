"""Reading the book and the fold, and the announcement channel: `offers`,
`show`, `matches`, `mine`, `status`, `announce`, `retract`, `announced`, `fold`, and
the record streams `export` and `import`."""

from __future__ import annotations

import json
import sys

from ..matching import candidate_matches, catalogue_fault
from ..registry import PartialLoopError
from ..schema import Offer, sig
from .options import _option_demand, _options_on
from .render import _concepts, _num, _print_table, _row, _state, render_offer
from .settings import _book_spec, _configured, _err, _peer_specs, _shown
from .spellings import _iso
from .stores import Session, _announcer, _resolve_id


def cmd_mine(args, session, out):
    """My offers, all states, read from the fold: the fill of a cleared
    offer is in the clearing's book or on the chain, never in mine, so my
    own book alone said `open` of a give `show` called filled. Where the
    books do not fold, my own book answers and a line says so."""
    now = session.now
    try:
        book = session.fold()                         # where a chain is set, its fills decide
    except PartialLoopError as exc:
        print(f"loop: the books do not fold ({exc}); read from my own book alone", file=_err())
        book = session._read_by_chain(session.book)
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


def _matches(session: Session):
    now = session.now
    fold = session.fold()
    return list(candidate_matches(list(fold.offers(now=now)),
                                  session.catalogue, now=now))


def cmd_matches(args, session, out):
    rows = [f"{m.giver} gives {' '.join(m.give.thing.concepts)} to "
            f"{m.receiver} (wants {' '.join(m.want.thing.concepts)}) "
            f"rate {sig(m.rate)}  {m.give.offer_id[:12]}>{m.want.offer_id[:12]}"
            for m in _matches(session)]
    rows.sort()
    for r in rows:
        print(r, file=out)
    return 0 if rows else 1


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
    print(f"categories = {len(ontology.dag.nodes)}", file=out)
    print(f"registry = {_shown(_configured('registry') or '') or '(none)'}", file=out)
    print(f"peers = {', '.join(_peer_specs()) or '(none)'}", file=out)
    for key in ("maker", "terms", "valid", "confirm"):
        print(f"{key} = {_configured(key) or '(unset)'}", file=out)
    print(f"now = {_iso(session.now)}"
          + ("" if _configured("now") else " (wall clock)"), file=out)
    return 0


def cmd_export(args, session, out):
    for o in session.book.offers(include_filled=True):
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
    return 0
