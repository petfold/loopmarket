"""Settlement: handoffs and `watch` (P1-spacetime-terms.md §4).

The address reaches the courier through the book: after a loop clears,
the place-owner's client seals the text to the leg counterparty's public
key (recovered from the signature on their offer) and writes it beside
its own filled offer; the counterparty's `watch` reads the fold it already
follows and opens it with bee_signer. No side channel. `watch` is also
how anyone learns they cleared: the fill record is the notification. Each
pass also reports the demand for options on my gives, the statements a
leg relied on that have lapsed since, notices and cures, a title
register's transfers and the case records sealed to me."""

from __future__ import annotations

import os
import time as _time
from fractions import Fraction

from ..registry import LegRecord, OfferRegistry
from ..schema import GIVE, WANT
from .clients import _finalized_beats, _recording_beat, _registers
from .deposits import _unreserved
from .entry import _handoffs_path, _remember_handoff
from .options import _option_demand
from .registers import _transfer_faults
from .render import _bare_key, _num
from .settings import _configured, _err, _home_dir, _on_chain, _read_json, _write_json
from .spellings import _iso, duration_s
from .stores import Session, _resolve_id


def _seen_path() -> str:
    return os.path.join(_home_dir(), "seen")


def _legs_of(fold: OfferRegistry, offer_id: str, rivals=()) -> list:
    """(loop_id, leg, my side) for every loop that took from an offer, in
    loop order; the leg a `LegRecord`. A composed or aggregated leg has
    several gives, any of them the give side. Every loop, not the first: a
    divisible give is filled by as many loops as take a part of it, each
    with a counterparty of its own, and read by its first loop alone the
    others were never told of the fill, never sent the handoff, and never
    read (the 2026-11 review's R5b-6). `rivals`: the fold's `rival/`
    records under a chain, whose loops over this offer are read too, since
    the chain may record one of them in the place of the loop the book's
    fill names (question 25)."""
    loops = list(fold.loops_of(offer_id))
    for rec in rivals:
        if rec.get("loop") in loops and offer_id in rec.get("offers", ()) and rec.get("rival") not in loops:
            loops.append(rec["rival"])
    out = []
    for loop_id in loops:
        key = f"loop/{loop_id}"
        if not fold.store.contains(key):
            continue
        for leg in LegRecord.of_loop(fold.store.get(key)):
            if offer_id in leg.gives:
                out.append((loop_id, leg, "give"))
            elif offer_id == leg.want:
                out.append((loop_id, leg, "want"))
    return out


def _leg_of(fold: OfferRegistry, offer_id: str):
    """The first of `_legs_of`, or None: for an offer one loop filled."""
    legs = _legs_of(fold, offer_id)
    return legs[0] if legs else None


def _gives_of(leg: dict) -> list:
    """Every give of a raw `loop/` leg, read as `LegRecord` reads it."""
    return list(LegRecord.from_record(leg).gives)


def cmd_handoff(args, session, out):
    """`handoff ID TEXT...`: what the cleared counterparty of my offer ID
    may read — a door, a gate code, "ring twice". Kept locally; sealed and
    published by `watch` once the offer is filled (now, if it already is).
    Replaces the place's address text for this offer. A handoff already
    sealed stays as it is, and the command says so: the new text is for the
    loops still to come, and where the offer is filled and none can come,
    the exit code is 1."""
    text = " ".join(args.text).strip()
    if not text:
        raise ValueError("handoff ID TEXT — the text the cleared counterparty may read")
    oid = _resolve_id(session, args.id, mine_only=True)
    _remember_handoff(oid, text)
    fold = session.fold()
    kept = {loop_id: record.get("to", "") for book in (fold, session.book)
            for loop_id, offer_id, record in book.handoffs() if offer_id == oid}
    for loop_id, to in sorted(kept.items()):
        # not sealed again in its place: the reader's `watch` shows a loop's
        # handoff once, and would never show the second
        print(f"handoff  {oid[:12]} is already sealed to {to} for loop {loop_id[:16]}…: "
              f"they keep the text sealed then", file=_err())
    filled = fold.is_filled(oid)
    sealed = filled and _seal_pending(session, fold, out, only={oid})
    return 1 if kept and filled and not sealed else 0


def _finalized_leg(session: Session, fold: OfferRegistry, oid: str, found, beats):
    """Under a chain: (loop id, leg, my side) for the loop a finalized beat
    recorded taking `oid` — the book's loop for it or one of its rivals
    (question 25) — else None (`clients._recording_beat` says which loop
    is a beat's)."""
    candidates = [found[0]] + sorted(rec["rival"] for rec in session.rivals
                                     if rec.get("loop") == found[0] and oid in rec.get("offers", ()))
    for lid in candidates:
        key = f"loop/{lid}"
        if not fold.store.contains(key):
            continue
        rec = fold.store.get(key)
        if _recording_beat(rec, beats) is None:
            continue
        for leg in LegRecord.of_loop(rec):
            if oid in leg.gives:
                return lid, leg, "give"
            if oid == leg.want:
                return lid, leg, "want"
    return None


def _seal_pending(session: Session, fold: OfferRegistry, out, *, only=None) -> bool:
    """Seal every remembered text whose offer has cleared and whose
    counterparty left a public key; returns whether anything was sealed.
    Where a chain decides what is filled, an offer has cleared only when a
    finalized beat recorded its loop (question 25, decided by Peter
    2026-10-10): a fill in the book is a pending beat's, or a rival's that
    the chain may never record, and a door code is not handed over on it."""
    from ..handoff import seal
    from ..sigs import recover_public_key

    pending = _read_json(_handoffs_path(), {})
    me = session.maker
    sealed = False
    beats = None
    for oid, text in sorted(pending.items()):
        if only is not None and oid not in only:
            continue
        legs = _legs_of(fold, oid)
        if fold.chain_fills is not None and legs:
            if beats is None:
                beats = _finalized_beats(session)
            finalized = [leg for leg in (_finalized_leg(session, fold, oid, found, beats) for found in legs)
                         if leg is not None]
            if not finalized:
                print(f"handoff  {oid[:12]} waits for a finalized beat to record its loop", file=_err())
            legs = list({found[0]: found for found in finalized}.values())
        for loop_id, leg, side in legs:              # each loop's counterparty its own sealed copy
            if session.book.handoff(loop_id, oid) is not None \
                    or fold.handoff(loop_id, oid) is not None:
                continue
            other = fold.get(leg.want if side == "give" else leg.gives[0])
            sig = fold.signature(other.offer_id)
            if sig is None:
                print(f"handoff  {oid[:12]} waits: no public key for {other.maker} "
                      f"(their offer carries no signature)", file=_err())
                continue
            record = dict(seal(text, recover_public_key(other.offer_id, sig)),
                          **{"from": me, "to": other.maker})
            session.book.attach_handoff(loop_id, oid, record, fold=fold)
            session.book.commit()
            print(f"handoff  {oid[:12]} sealed to {other.maker} for loop "
                  f"{loop_id[:16]}…", file=out)
            sealed = True
    return sealed


def _incoming(session: Session, fold: OfferRegistry):
    """(key, loop_id, other maker, sealed record) for every handoff a
    counterparty sealed to me on a loop that filled one of my offers."""
    me = session.maker
    for offer in fold.offers(include_filled=True):
        if offer.maker != me:
            continue
        for loop_id, leg, side in _legs_of(fold, offer.offer_id, session.rivals):
            other_id = leg.want if side == "give" else leg.gives[0]
            record = fold.handoff(loop_id, other_id)
            if record is not None and record.get("to") == me:
                yield f"{loop_id}/{other_id}", loop_id, fold.get(other_id).maker, record


def _open_incoming(session: Session, fold: OfferRegistry, out, seen) -> bool:
    from ..handoff import open_

    signer = _configured("bee_signer")
    news = False
    for key, loop_id, other, record in _incoming(session, fold):
        if key in seen:
            continue
        if not signer:
            print(f"handoff  from {other} for loop {loop_id[:16]}…: sealed to me, "
                  f"but bee_signer is unset — cannot open", file=_err())
            continue
        try:
            text = open_(record, signer)
        except Exception as exc:  # noqa: BLE001 — a bad key or a tampered record
            print(f"handoff  from {other} for loop {loop_id[:16]}…: cannot open "
                  f"({exc.__class__.__name__})", file=_err())
            continue
        print(f"handoff  from {other} for loop {loop_id[:16]}…: {text}", file=out)
        seen.append(key)
        news = True
    return news


def _watch_pass(session: Session, out) -> bool:
    """One pass: report my new fills, seal what is pending, open what
    arrived. Returns whether anything new was reported."""
    fold = session.fold()
    me = session.maker
    try:
        seen = _read_json(_seen_path(), {"fills": [], "handoffs": []})
        seen["fills"], seen["handoffs"] = list(seen["fills"]), list(seen["handoffs"])
    except (ValueError, KeyError, TypeError):
        # a file cut short or edited by hand: what was seen is unknown, so
        # everything is reported once more; it used to stop `watch` until
        # the file was removed
        print(f"loop: {_seen_path()} does not read: reporting every fill and handoff again", file=_err())
        seen = {"fills": [], "handoffs": []}
    news = False
    beats = None
    pending = seen.setdefault("pending", [])
    for offer in fold.offers(include_filled=True):
        oid = offer.offer_id
        if offer.maker != me:
            continue
        for found in _legs_of(fold, oid):
            # a fill is told once per loop; a `seen` file from before
            # 2026-11-27 names the offer alone, which was its first loop
            if f"{oid}/{found[0]}" in seen["fills"] or (oid in seen["fills"] and found[0] == fold.loop_of(oid)):
                continue
            if fold.chain_fills is not None:
                # Where a chain decides what is filled, a fill in a book is
                # a pending beat's or a rival's: `mine` shows the offer
                # open, and this said "filled", once, whatever the chain
                # then recorded (the 2026-11 review's R5b-7). Told as
                # pending until a finalized beat has recorded the loop.
                if beats is None:
                    beats = _finalized_beats(session)
                recorded = _finalized_leg(session, fold, oid, found, beats)
                if recorded is None:
                    if f"{oid}/{found[0]}" not in pending:
                        print(f"pending  {oid[:12]} in loop {found[0][:16]}…: cleared in a book; "
                              f"no finalized beat has recorded it", file=out)
                        pending.append(f"{oid}/{found[0]}")
                        news = True
                    continue
                found = recorded
                if f"{oid}/{found[0]}" in seen["fills"]:
                    continue
            loop_id, leg, side = found
            other = fold.get(leg.want if side == "give" else leg.gives[0])
            concepts = tuple(c for p in (offer if side == "give" else other).parts for c in p.concepts)
            # the bare categories, as the price memory keys them; an operator's give
            # (a courier's transport(...) and its ends) has none, and is named by its terms
            thing = " ".join(_bare_key(concepts) or concepts)
            verb = f"gives {thing} to" if side == "give" else f"receives {thing} from"
            counterparties = other.maker if side == "give" else ", ".join(
                sorted({fold.get(g).maker for g in leg.gives}))
            print(f"filled   {oid[:12]} in loop {loop_id[:16]}…: {me} {verb} "
                  f"{counterparties}", file=out)
            seen["fills"].append(f"{oid}/{loop_id}")
            news = True
    # the demand signal (2026-09-29): someone would pay to hold what I give
    seen.setdefault("demand", [])
    now = session.now
    for offer in fold.offers(now=now):
        if offer.maker != me or offer.kind != GIVE:
            continue
        for w in _option_demand(session, fold, offer, now):
            key = f"{offer.offer_id}/{w.offer_id}"
            if key in seen["demand"]:
                continue
            print(f"hold?    {w.maker} wants to hold a thing like your {offer.offer_id[:12]} "
                  f"(bids {_num(w.tokens.amount)} on their scale): "
                  f"loop option {offer.offer_id[:12]} --for {w.offer_id[:12]}", file=out)
            seen["demand"].append(key)
            news = True
    news = _seal_pending(session, fold, out) or news
    news = _open_incoming(session, fold, out, seen["handoffs"]) or news
    news = _check_lapsed(session, fold, out, seen.setdefault("lapsed", [])) or news
    news = _notices_in(session, fold, out, seen.setdefault("notices", [])) or news
    news = _transfers_shown(session, fold, out, seen.setdefault("transfers", [])) or news
    news = _unreserved_shown(session, fold, out, seen.setdefault("unbacked", [])) or news
    news = _cases_in(session, fold, out, seen.setdefault("cases", []), seen) or news
    _write_json(_seen_path(), seen)
    return news


def _transfers_shown(session, fold, out, seen: list) -> bool:
    """A leg I receive on whose give declared `registry-transfer(ID)` (I4):
    reported once when the register shows the item held by me — the moment
    to countersign."""
    from ..witness import transfer_register
    news = False
    for loop, leg, want_ in _my_legs(session, fold, "want"):
        for g in leg.gives:
            rid = transfer_register(fold.get(g).oracle)
            key = f"{loop}/{g}"
            if not rid or key in seen or _transfer_faults(session, g, loop, want_.maker):
                continue
            seen.append(key)
            news = True
            print(f"transfer {g[:12]} in loop {loop[:16]}…: the register {rid} shows it held by me — "
                  f"`loop countersign {g[:12]}` returns the giver's reservation", file=out)
    return news


def _unreserved_shown(session, fold, out, seen: list) -> bool:
    """A fill of a want of mine that asks a deposit of its giver, with no
    reservation behind it in the escrow I have set (question 64): told
    once per loop and give. Without an escrow set nothing can be read and
    nothing is said."""
    if not _on_chain("escrow"):
        return False
    news, beats = False, None
    for want_ in fold.offers(include_filled=True):
        if want_.maker != session.maker or want_.kind != WANT:
            continue
        try:
            if beats is None and _on_chain("beat"):
                beats = _finalized_beats(session)
            missing = _unreserved(session, fold, want_, beats)
        except Exception as exc:  # noqa: BLE001 — the chain unreachable: asked again next pass
            print(f"unbacked {want_.offer_id[:12]}: the escrow cannot be read now "
                  f"({exc.__class__.__name__})", file=_err())
            continue
        for loop, g in missing:
            key = f"{loop}/{g}"
            if key in seen:
                continue
            seen.append(key)
            news = True
            print(f"unbacked {want_.offer_id[:12]} in loop {loop[:16]}…: my want asks a deposit of its giver, "
                  f"and the escrow holds no reservation behind {g[:12]} for this loop — nothing stands "
                  f"behind this fill (`loop reservations` lists one once it is made)", file=out)
    return news


# ---------------------------------------------------------------- R6: notices before claims

def _my_legs(session, fold, side: str):
    """(loop id, leg record, my offer) for every leg of a loop in the fold
    where my offer is the want (`side` "want") or one of the gives."""
    me = session.maker
    for o in fold.offers(include_filled=True):
        if o.maker != me or (o.kind == WANT) != (side == "want"):
            continue
        for loop in fold.loops_of(o.offer_id):
            for leg in fold.loop_legs(loop):
                if (side == "want" and leg.want == o.offer_id) or \
                        (side != "want" and o.offer_id in leg.gives):
                    yield loop, leg, o


def _check_lapsed(session, fold, out, seen: list) -> bool:
    """The watch's re-check (R6, §6): a statement a leg I receive on relied
    on — the giver's, of a category my want's credential requirement names
    — that its issuer's register now marks revoked or suspended, read at
    the heads of the registers I read. Reported once, with the notice to
    send: the moment a notice is due is before the window."""
    from ..notice import lapsed
    regs = _registers(session)
    if not regs:
        return False
    ontology, news = session.catalogue, False
    for loop, leg, want_ in _my_legs(session, fold, "want"):
        req = want_.requires if want_.v >= 6 else None
        cats = [c.category for c in req.counterparty] if req is not None else []
        if not cats:
            continue
        gives = [(g, fold.get(g).maker) for g in leg.gives]
        statements = lambda m: [st for st, _ in fold.statements(m)]
        for oid, st, change in lapsed(gives, statements, regs):
            if not any(ontology.satisfies((st.category,), (c,)) for c in cats):
                continue
            key = f"{loop}/{oid}/{st.statement_id}/{change}"
            if key in seen:
                continue
            seen.append(key)
            news = True
            print(f"lapsed   {st.category} of {st.subject} ({st.statement_id[:12]}), relied on in loop "
                  f"{loop[:16]}…: {change} — `loop notice {oid[:12]} --loop {loop[:12]} --fact "
                  f"{st.statement_id[:12]} --cure DURATION` tells the giver", file=out)
    return news


def _notices_in(session, fold, out, seen: list) -> bool:
    """Notices sealed to me on my gives, and cures sealed to me on my
    notices, opened with bee_signer and reported once. A notice counts only
    from the leg's wanter, a cure only from its giver (R6), so only their
    keys are read: anyone else's record is stored in its writer's book and
    never read. One that does not open with my key, or whose plaintext is
    not the record its kind names, is reported as unreadable and the pass
    goes on; one whose `from` is not the key's writer (a raw write into a
    shared book) is set aside, said once on stderr."""
    from ..notice import read
    signer, me, news = _configured("bee_signer"), session.maker, False
    rows = []
    for loop, leg, give_ in _my_legs(session, fold, "give"):
        wanter = _maker_of(fold, leg.want)
        side = fold.notice(loop, give_.offer_id, wanter) if wanter else None
        if side is not None and side.get("to") == me:
            rows.append(("notice", loop, give_.offer_id, side, "wanter", wanter))
    for loop, leg, _want in _my_legs(session, fold, "want"):
        for g in leg.gives:
            giver = _maker_of(fold, g)
            side = fold.cure(loop, g, giver) if giver else None
            if side is not None and side.get("to") == me:
                rows.append(("cure", loop, g, side, "giver", giver))
    for kind, loop, oid, side, role, party in rows:
        key = f"{kind}/{loop}/{oid}/{side['commitment']}"
        if key in seen:
            continue
        seen.append(key)
        if side.get("from") != party:
            print(f"{kind:8} from {side.get('from')} on {oid[:12]} in loop {loop[:16]}…: set aside, "
                  f"not this leg's {role} ({party})", file=_err())
            continue
        news = True
        hint = f" — `loop cure {oid[:12]} --loop {loop[:12]}` answers it" if kind == "notice" else ""
        if not signer:
            text = "(sealed; set bee_signer to open)"
        else:
            try:
                text = _sealed_text(kind, read(side, signer))
            except Exception as exc:  # noqa: BLE001 — sealed to another key, or not a record of its kind
                text, hint = f"cannot be read ({exc.__class__.__name__})", ""
        who = f"notice   from {side['from']}" if kind == "notice" else f"cured    by {side['from']}"
        print(f"{who} on {oid[:12]} in loop {loop[:16]}…: {text}{hint}", file=out)
    return news


def _maker_of(fold, offer_id: str) -> str | None:
    """The maker of an offer in the fold, or None when the fold lacks it."""
    try:
        return fold.get(offer_id).maker
    except KeyError:
        return None


def _sealed_text(kind: str, rec: dict) -> str:
    """What an opened notice or cure says; raises when its plaintext is not
    the record its kind names."""
    if kind == "notice":
        return f"cure by {_iso(rec['cure_deadline'])}, fact {rec['referred_fact'][:16]}"
    evidence = f", evidence {rec['evidence_ref'][:16]}" if rec["evidence_ref"] else ""
    return f"at {_iso(rec['time'])}{evidence}"


_ROLES = {"claim": "wanter", "answer": "deposit's giver", "ruling": "resolver"}


def _case_parties(client, offer_id: str, loop_id: str) -> dict | None:
    """Who may write each kind of case record on the reservation (offer,
    loop), as the escrow names them — its wanter claims, its deposit's
    giver answers, its resolver rules — or None when the escrow holds no
    such reservation."""
    r = client.reservation(offer_id, loop_id)
    if not r.get("wanter") or int(r["wanter"], 16) == 0:
        return None
    return {"claim": r["wanter"], "answer": client.deposit_of(offer_id)["giver"], "ruling": r["resolver"]}


def _cases_in(session, fold, out, seen: list, notes: dict) -> bool:
    """Claims, answers and rulings sealed to me, checked against the escrow
    reservation each names and reported once (question 28, decided by Peter
    2026-10-10: A): the reservation names a case's parties, so a claim
    counts only from its wanter, an answer from its deposit's giver, a
    ruling from its resolver — what `answer` and `rule` accept — and anyone
    else's is set aside, said once on stderr. Without an escrow nothing can
    be checked, so nothing is reported as a claim or a ruling, and stderr
    says how many records wait (once until the number changes). One that
    does not open with my key, or whose plaintext is not the record its
    kind names, is reported as unreadable and the pass goes on."""
    from ..case import read
    from . import clients
    signer, me, news = _configured("bee_signer"), session.maker, False
    client, parties, waiting = False, {}, 0
    for loop, oid, kind, rec in fold.cases():
        if str(rec.get("to", "")).lower() != me.lower():
            continue
        k = f"{kind}/{loop}/{oid}/{rec['commitment']}"
        if k in seen:
            continue
        if client is False:
            try:
                client = clients._escrow_client(session)
            except ValueError:               # no escrow set: no case can be checked
                client = None
        if client is None:
            waiting += 1
            continue
        frm, where = str(rec.get("from", "")), f"on {oid[:12]} in loop {loop[:16]}…"
        if (oid, loop) not in parties:
            try:
                parties[(oid, loop)] = _case_parties(client, oid, loop)
            except Exception as exc:  # noqa: BLE001 — the chain unreachable: asked again next pass
                print(f"case     {frm} {kind} {where}: the escrow cannot be read now "
                      f"({exc.__class__.__name__})", file=_err())
                continue
        named = parties[(oid, loop)]
        seen.append(k)
        if named is None:
            print(f"case     {frm} {kind} {where}: set aside, no such reservation on the escrow", file=_err())
            continue
        if frm.lower() != named[kind].lower():
            print(f"case     {frm} {kind} {where}: set aside, not the reservation's {_ROLES[kind]} "
                  f"({named[kind]})", file=_err())
            continue
        news = True
        try:
            what, hint = _case_text(kind, read(rec, signer) if signer else None)
        except Exception as exc:  # noqa: BLE001 — sealed to another key, or not a record of its kind
            print(f"case     {frm} {kind} {where}: cannot be read ({exc.__class__.__name__})", file=out)
            continue
        print(f"case     {frm} {what} {where}{hint}", file=out)
    if waiting != notes.get("cases_unchecked", 0):
        notes["cases_unchecked"] = waiting
        if waiting:
            print(f"case     {waiting} case record{'' if waiting == 1 else 's'} sealed to me not checked: no "
                  f"escrow set, and only the escrow names a case's parties (`loop set escrow "
                  f"chain:RPC_URL@CONTRACT`)", file=_err())
    return news


def _case_text(kind: str, body: dict | None) -> tuple[str, str]:
    """What a case record says, and the hint after it; `body` is None when
    no key is set to open it. Raises when the plaintext is not the record
    its kind names."""
    if kind == "claim":
        what = f"claims {_num(Fraction(body['amount'], 10 ** 18))}" if body is not None \
            else "claims (sealed; set bee_signer)"
        return what, " — `loop answer` if I am the giver, `loop hold`/`loop rule` if I am the arbitrator"
    if kind == "answer":
        return "answers the claim", ""
    what = (f"rules {_num(Fraction(body['to_wanter'], 10 ** 18))} to the wanter: {body['reason']}"
            if body is not None else "rules (sealed; set bee_signer)")
    return what, ""


def cmd_watch(args, session, out):
    """`watch [--once]`: poll the fold every `interval`; report my fills,
    seal pending handoffs, open incoming ones. `--once` is one pass and a
    predicate: exit 0 when something new was reported."""
    interval = duration_s(_configured("interval"))
    while True:
        news = _watch_pass(session, out)
        if args.once:
            return 0 if news else 1
        out.flush()
        session._book = None          # re-open: another writer may have committed
        session._registers = None     # and a register may have published a newer root
        _time.sleep(interval)


def cmd_handoffs(args, session, out):
    """Every handoff sealed to me, opened with bee_signer. Exit 1 if none."""
    from ..handoff import open_

    fold = session.fold()
    signer = _configured("bee_signer")
    rows = list(_incoming(session, fold))
    for _key, loop_id, other, record in rows:
        try:
            text = open_(record, signer) if signer else "(sealed; set bee_signer to open)"
        except Exception as exc:  # noqa: BLE001
            text = f"(cannot open: {exc.__class__.__name__})"
        print(f"{loop_id[:16]}…  from {other}: {text}", file=out)
    return 0 if rows else 1
