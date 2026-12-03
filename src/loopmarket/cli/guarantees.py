"""The guarantee settings as offer fields (v5 to v7): the deposit (`bond`,
`escrow`, `deductible`), what every counterparty must meet (`require_*`),
the cancellation ladder, the claim period and the arbitrator. The assets
a requirement names must be catalogue vocabulary, checked at publish.

Each setting has one reader, and `set` runs it too (`check_guarantee`):
a value `set` takes is one every later give or want can use, and a value
that arrives by a flag or the environment is read by the same rule."""

from __future__ import annotations

import dataclasses
import shlex

from ..schema import GIVE, WANT, q
from .grammar import _unknown_hint, parse_offer_tokens
from .settings import _configured, _contract
from .spellings import _calendar_span, _seconds_or_zero, duration_s

_DOOR_LEVEL = {"possession": "door-at-least-possession", "photo": "door-at-least-photo"}


def _amount(key: str, text: str, *, positive: bool = False):
    """A setting that is an amount on my scale."""
    try:
        amount = q(text)
    except ValueError as exc:
        raise ValueError(f"{key} is an amount: {exc}") from None
    if amount < 0 or (positive and not amount):
        raise ValueError(f"{key} is a {'positive' if positive else 'non-negative'} amount")
    return amount


def _oracle(text: str) -> str:
    """The witness a give settles against, as the record names it."""
    oracle = (text or "countersign").strip()
    if oracle not in ("countersign", "possession", "photo-match"):
        from ..witness import transfer_register
        if not transfer_register(oracle):
            raise ValueError("oracle is countersign, possession, photo-match or registry-transfer(REGISTER)")
    return oracle


def _door(text: str) -> tuple:
    """The witness types a door level stands for, not the level's name:
    the chain checks a give's witness type against the want's list by exact
    name (LoopVerifier), so a level name would refuse an honest leg on
    chain. A want lists today's types and lapses with its validity; a new
    door type joins DOOR_LEVELS and later wants list it."""
    door = (text or "").strip()
    if not door:
        return ()
    if door not in _DOOR_LEVEL:
        raise ValueError("require_door is possession or photo")
    from ..witness import DOOR_LEVELS
    return tuple(DOOR_LEVELS[_DOOR_LEVEL[door]])


def _priced_asset(key: str, text: str) -> tuple:
    """`CATEGORY... UNIT PRICE`: an asset with my price per unit, which is
    positive (U5; a price of zero was a division by zero at the first
    deposit counted in it)."""
    toks = shlex.split(text)
    if len(toks) < 3:
        raise ValueError(f"{key} is `CATEGORY... UNIT PRICE`" if key == "default_asset"
                         else f"{key} entry {text!r} is `CATEGORY... UNIT PRICE`")
    return tuple(toks[:-2]), toks[-2], _amount(f"{key}'s price", toks[-1], positive=True)


def _default_asset(text: str) -> tuple:
    return _priced_asset("default_asset", text)


def _accepts(text: str) -> list:
    """`require_accepts`: `;`-separated entries, each an asset I accept as
    compensation with my price per unit."""
    from ..schema import Acceptance
    return [Acceptance(*_priced_asset("require_accepts", entry))
            for entry in (e.strip() for e in (text or "").split(";") if e.strip())]


def _deposit(text: str) -> tuple:
    """`bond` as (the amount on my scale, None) when it is a bare amount of
    the default asset, else (None, the deposit read by the offer grammar)."""
    toks = shlex.split(text)
    if len(toks) == 1:
        return _amount("bond", toks[0], positive=True), None
    parsed = parse_offer_tokens(toks) if toks else None
    if parsed is None or parsed.qty is None or parsed.price is None or not parsed.concepts:
        raise ValueError("bond is an amount of the default asset, or `QTY[UNIT] CATEGORY... VALUE`: "
                         "the deposit by the grammar, its worth to me last")
    return None, parsed


def _ladder_ends(cancel: str, point: str) -> tuple:
    """(the far amount, the neutral point) of a ladder: a cancellation
    never costs more than a no-show."""
    far, top = _amount("require_cancel", cancel), _amount("require_point", point)
    if far > top:
        raise ValueError(f"require_cancel ({cancel}) is more than require_point ({point}): "
                         f"a ladder rises from the first to the second")
    return far, top


def check_guarantee(key: str, value: str) -> None:
    """`set KEY VALUE` for a guarantee setting: the value is read as
    publishing reads it, and refused here when it would be refused there."""
    reader = _READERS.get(key)
    if reader is not None and value:
        reader(value)
    if key in ("require_point", "require_cancel") and value:
        # against the other one as it is in force: either may be set first
        cancel = value if key == "require_cancel" else _configured("require_cancel")
        point = value if key == "require_point" else _configured("require_point")
        if cancel and point:
            _ladder_ends(cancel, point)


def _guarantees(now: int, concepts=(), side: str = GIVE) -> dict:
    """The guarantee settings as offer fields (v5, `P3-release-and-reclearing.md`
    §5d): `bond`/`escrow` as a `Bond` deposit — its asset by the offer
    grammar, its worth to me last — and `require_point`, `require_cancel`,
    `ladder`, `require_accepts`, `require_escrows` as a `Requires`. A
    deposit and its deductible are a give's, and what asks a deposit is a
    want's (question 59): the clearing reserves a give's deposit for its
    wanter, and nothing stands behind a want. The
    ladder is derived over the lead from `now` to the offer's handover time
    term (the first `time(...)` among `concepts`); an offer with no time term
    gets no ladder — a cancellation costs the point. Nothing set: v4.
    v6 (E2, 2026-09-29): a give's `claim_max`; a want's `require_claim` and
    `require_resolvers` in its `Requires`; `arbitrator` on a give (a field
    every version carries)."""
    from ..schema import Acceptance, Bond, Requires, Thing
    out: dict = {}
    if side == GIVE:
        if _configured("arbitrator"):
            out["arbitrator"] = _configured("arbitrator")
        oracle = _oracle(_configured("oracle"))
        if oracle != "countersign":
            out["oracle"] = oracle
        if _seconds_or_zero(_configured("claim_max")):
            out["claim_max"] = _seconds_or_zero(_configured("claim_max"))
    claim_period = _seconds_or_zero(_configured("require_claim")) if side == WANT else 0
    resolvers = _resolver_acceptance(_configured("require_resolvers") or "")
    credentials = _credential_requirements(_configured("require_credentials") or "") if side == WANT else ()
    def default_asset():
        """My price for the asset a bare amount means — stated, never assumed."""
        spec = _configured("default_asset")
        if not spec:
            raise ValueError("a bare amount on my scale needs my price for an asset: "
                             "`set default_asset 'xdai xDAI PRICE'` (my price per xDAI on my scale), "
                             "or state the deposit by the grammar (`QTY[UNIT] CATEGORY... VALUE`) "
                             "and what I accept by `require_accepts`")
        return _default_asset(spec)
    dep = _configured("bond") if side == GIVE else ""
    if dep:
        value, parsed = _deposit(dep)
        if parsed is None:                         # a bare amount: on MY scale, deposited as the default
            d_cat, d_unit, d_price = default_asset()   # asset at my price for it (value / price units)
            out["bond"] = Bond(Thing(d_cat, value / d_price, d_unit), value, _escrow_address())
        else:
            out["bond"] = Bond(Thing(tuple(parsed.concepts), parsed.qty, parsed.unit or "unit"),
                               parsed.price, _escrow_address())
        if _configured("deductible"):
            # C5 (v7): typed on my scale, as every amount I type is, and held in
            # the deposit's asset at the price my deposit states (its worth per
            # unit) — one conversion, at posting, on my own scale (U14)
            bond = out["bond"]
            if not bond.value:
                raise ValueError("a deductible on my scale needs the deposit's worth to me, to convert it")
            out["bond"] = dataclasses.replace(
                bond, deductible=_amount("deductible", _configured("deductible")) * q(bond.asset.qty) / bond.value)
    asks = side == WANT                            # a deposit is asked of the one who gives to me
    point = _amount("require_point", _configured("require_point")) \
        if asks and _configured("require_point") else None
    accepts = _accepts(_configured("require_accepts"))
    if not asks and not (resolvers is not None and resolvers.min_deposit):
        accepts = []                               # on a give an acceptance prices the resolver's floor alone
    if point and not accepts:                      # a point with nothing named accepts the default asset
        accepts.append(Acceptance(*default_asset()))
    escrows = _escrows(_configured("require_escrows")) if asks else ()
    oracles = _door(_configured("require_door")) if side == WANT else ()
    if side == WANT:
        oracles += tuple(f"registry-transfer({r})" for r in (_configured("require_transfer") or "").split())
    if ((resolvers is not None and resolvers.min_deposit) or any(c.min_bond for c in credentials)) \
            and not accepts:
        accepts.append(Acceptance(*default_asset()))   # a deposit floor on my scale is priced by an acceptance
    if point is not None or accepts or escrows or claim_period or resolvers is not None or oracles \
            or credentials:
        ladder = ()
        if point is not None and _configured("require_cancel"):
            far, _point = _ladder_ends(_configured("require_cancel"), _configured("require_point"))
            lead = _handover_lead(concepts, now)
            if lead and lead > 0:
                ladder = _ladder(_configured("ladder") or "linear", lead, far, point)
        out["requires"] = Requires(point=point or 0, ladder=ladder, accepts=tuple(accepts), escrows=escrows,
                                   oracles=oracles, claim_period=claim_period,
                                   resolvers=resolvers, counterparty=credentials)
    if "bond" in out and out["bond"].deductible:
        out["v"] = 7                               # a deposit's deductible (C5); v7 carries v6's fields
    elif out.get("claim_max") or claim_period or resolvers is not None or credentials:
        out["v"] = 6
    elif "requires" in out or "bond" in out:
        out["v"] = 5
    return out


def unapplied(now: int, concepts=(), side: str = GIVE) -> list[str]:
    """The guarantee settings in force that an offer of these concepts
    does not carry, a line each for its approval block: left out without
    a word, the block showed an offer without them and did not say why."""
    notes = []
    if side == GIVE:
        if _configured("deductible") and not _configured("bond"):
            notes.append(f"deductible {_configured('deductible')} not applied: it is what a claim leaves "
                         f"of a bond, and no bond is set")
        asked = [f"{key} {_configured(key)}" for key in ("require_point", "require_cancel", "require_escrows")
                 if _configured(key)]
        if asked:
            notes.append(f"{', '.join(asked)} not applied to a give: they ask a deposit of whoever "
                         f"gives to me, and no deposit stands behind a want")
        return notes
    cancel, point = _configured("require_cancel"), _configured("require_point")
    if cancel and not point:
        notes.append(f"require_cancel {cancel} not applied: a ladder rises to require_point, which is not set")
    elif cancel:
        lead = _handover_lead(concepts, now)
        if lead is None or lead <= 0:
            why = "names no time with a start" if lead is None else "is for a time that has begun"
            notes.append(f"require_cancel {cancel} not applied: the offer {why}, so a cancellation "
                         f"costs the point ({point}) whenever it comes")
    return notes


def _resolver_acceptance(text: str):
    """`require_resolvers` as an `Accept` (§7a), or None: bare tokens are
    keys; `root:ID` a trust root the resolver's rungs are accredited under;
    `min:AMOUNT` the least at stake on a reversed ruling, on my scale;
    `clean:DURATION` the look-back with no reversal."""
    from ..schema import Accept
    keys, roots, floor, clean = [], [], 0, 0
    for tok in text.split():
        head, sep, value = tok.partition(":")
        if not sep:
            keys.append(tok)
        elif head == "root" and value:
            roots.append(value)
        elif head == "min" and value:
            floor = _amount("require_resolvers' min", value)
        elif head == "clean" and value:
            clean = duration_s(value)
        else:
            raise ValueError(f"require_resolvers token {tok!r}: a key, root:ID, min:AMOUNT or clean:DURATION")
    if not (keys or roots or floor or clean):
        return None
    return Accept(keys=tuple(keys), roots=tuple(roots), min_deposit=floor, clean_for=clean)


def _credential_requirements(text: str) -> tuple:
    """`require_credentials` as `Credential` entries (R4): `;`-separated,
    each `CATEGORY KIND[,KIND...] [root:ID]... [age:DURATION] [min:AMOUNT]`."""
    from ..schema import Credential
    out = []
    for entry in (e.strip() for e in text.split(";") if e.strip()):
        toks = entry.split()
        if len(toks) < 2:
            raise ValueError(f"require_credentials entry {entry!r} is `CATEGORY KIND[,KIND...] "
                             f"[root:ID]... [age:DURATION] [min:AMOUNT]`")
        roots, age, floor = [], 0, 0
        for tok in toks[2:]:
            head, sep, value = tok.partition(":")
            if head == "root" and value:
                roots.append(value)
            elif head == "age" and value:
                age = duration_s(value)
            elif head == "min" and value:
                floor = _amount("require_credentials' min", value)
            else:
                raise ValueError(f"require_credentials token {tok!r}: root:ID, age:DURATION or min:AMOUNT")
        out.append(Credential(toks[0], tuple(toks[1].split(",")), min_bond=floor, roots=tuple(roots),
                              max_root_age=age))
    return tuple(out)


#: The reader of each guarantee setting whose spelling `set` can check.
_READERS = {
    "oracle": _oracle,
    "require_door": _door,
    "default_asset": _default_asset,
    "bond": _deposit,
    "require_accepts": _accepts,
    "require_escrows": lambda text: _escrows(text),
    "require_resolvers": _resolver_acceptance,
    "require_credentials": _credential_requirements,
    "require_point": lambda text: _amount("require_point", text),
    "require_cancel": lambda text: _amount("require_cancel", text),
    "deductible": lambda text: _amount("deductible", text),
}


def _escrows(text: str | None) -> tuple[str, ...]:
    """`require_escrows` as the record's list: each escrow by its address,
    `mine` standing for the one the `escrow` setting names. Anything else
    is refused here: the record would carry it, and an entry that is no
    address names no escrow, so the want would sit unmatched without a
    word (as `contract` did, which was once documented as a kind)."""
    from ..escrow import is_address
    out = []
    for word in (text or "").split():
        if word == "mine":
            mine = _escrow_address()
            if not mine:
                raise ValueError("require_escrows mine: no escrow is set — `set escrow chain:RPC@CONTRACT` "
                                 "first, or name the escrow by its address")
            if not is_address(mine):
                raise ValueError(f"require_escrows mine: the escrow set is {mine}, which is no address "
                                 f"(0x… and 40 hex digits), so no deposit could be compared with it")
            out.append(mine)
        elif is_address(word):
            out.append(word)
        else:
            raise ValueError(f"require_escrows {word}: an escrow is accepted by its address (0x… and 40 hex "
                             f"digits), or `mine` for the one `escrow` names"
                             + (" — a kind is not compared with anything" if word == "contract" else ""))
    return tuple(out)


def _escrow_address() -> str:
    """The address the record names: the protocol names no RPC, and the id
    must not change with one."""
    named = _contract("escrow")
    return named[1] if named else ""


def _check_asset_categories(offer, ontology) -> None:
    """The deposit's, the acceptances' and the required credentials'
    categories must be the catalogue's: unknown, they would match nothing
    (U7) and the offer would sit unmatched without a word — so refuse at
    publish with the name to add."""
    names = []
    if offer.v >= 5 and offer.bond is not None:
        names += list(offer.bond.asset.concepts)
    if offer.requires is not None:
        for acc in offer.requires.accepts:
            names += list(acc.concepts)
    for name in names:
        if name not in ontology.dag.nodes:
            raise ValueError(f"asset category {name!r} is not in the catalogue, so no acceptance could "
                             f"meet it: name the asset by a category that is there, in default_asset, "
                             f"bond or require_accepts; {_unknown_hint(name, ontology.dag)}")
    for entry in (offer.requires.counterparty if offer.requires is not None else ()):
        # a statement answers it by a category below this one: none is below a word the catalogue lacks
        if entry.category not in ontology.dag.nodes:
            raise ValueError(f"credential category {entry.category!r} is not in the catalogue, so no "
                             f"statement could answer it: change require_credentials; "
                             f"{_unknown_hint(entry.category, ontology.dag)}")


def unknown_categories(key: str, value: str, ontology) -> list[str]:
    """The categories a guarantee setting names that the catalogue lacks:
    an asset's, a required credential's. `set` takes the value, since the
    catalogue in force at the next offer may be another, and says it: an
    offer that takes the setting is refused until the word is there."""
    if not value:
        return []
    if key == "default_asset":
        named = list(_default_asset(value)[0])
    elif key == "require_accepts":
        named = [c for acc in _accepts(value) for c in acc.concepts]
    elif key == "bond":
        named = list(_deposit(value)[1].concepts) if _deposit(value)[1] is not None else []
    elif key == "require_credentials":
        named = [entry.category for entry in _credential_requirements(value)]
    else:
        return []
    return [name for name in dict.fromkeys(named) if name not in ontology.dag.nodes]


def _handover_lead(concepts, now: int) -> int | None:
    """Seconds from `now` to the start of the offer's handover time term."""
    for term in concepts:
        if isinstance(term, str) and term.startswith("time(") and term.endswith(")"):
            try:
                start, _end = _calendar_span(term[5:-1])
            except Exception:                   # noqa: BLE001 — not a span this reader knows
                continue
            return start - now
    return None


def _ladder(shape: str, lead: int, far, point) -> tuple:
    """The cancellation ladder over the lead at posting, in one of a few
    shapes (Peter, 2026-09-19): the points only, on the maker's scale."""
    far, point = q(far), q(point)
    if shape == "linear":
        return ((lead, far), (0, point))
    if shape == "late":                            # flat, then rising over the last quarter
        return ((lead, far), (lead // 4, far), (0, point))
    if shape == "early":                           # rising over the first quarter, then flat
        return ((lead, far), (lead - lead // 4, point), (0, point))
    if shape == "flat":                            # the far amount until the window
        return ((lead, far), (1, far), (0, point))
    raise ValueError("ladder is linear, late, early or flat")
