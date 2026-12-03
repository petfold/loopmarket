"""The single, uniform offer form.

Every economic intention in the marketplace is one `Offer`: an exchange of a
*thing* (a conjunction of OntoDAG categories — since the v3 record including
the terms that say where and when it changes hands — with quantity) against
an amount of the maker's *personal token*. Exactly one side of every offer is the maker's own token — this is
enforced, not conventional. Two flavours follow:

- GIVE — gives a thing, wants scale-units ("I perform X, priced N on my scale")
- WANT — gives scale-units, wants a thing ("I want X, priced N on my scale")

(Order-book readers: a give is the ask, a want is the bid; `ask`/`bid`
remain as synonyms. The plain words won — in everyday English "ask" reads
as requesting, the exact opposite of its trading sense.)

Offers are immutable values. `canonical_bytes()` is deterministic (sorted
keys, minimal separators — recordstore's canonical JSON), and `offer_id` is
the SHA-256 of those bytes: the offer's logical content address. When the
record is stored on Swarm the storage layer assigns its own (BMT) reference;
the logical id stays the key at the application layer.

Time and place. The v3 record (2026-09-12, decided in
`docs/plans/P1-spacetime-terms.md`) carries them *in the conjunction*:
bare geo and time terms (`geo(41.85..41.95,12.4..12.6)`, a place or region
node, `time(a..b)`), and role heads only for two coordinates of one kind (a
route's `from`/`to`, a transport's `depart`/`arrive`), matched when one
side contains the other; rectangles and region nodes are the exact truth. The
v1/v2 records carried them as fields, a `service` window and a `where`
disc (`GeoDisc`). Those offers are retired (the 2026-10 review's item 12,
decided 2026-10-10): `Offer.from_record` reads their records, so their
ids and history stand (U2), but no constructor makes one and no check
matches one. Only `valid` — a property of the record, not of the thing —
stays a window, and since v3 it may be open-ended: the offer stands until
withdrawn.
"""

from __future__ import annotations

import hashlib
import math
import re
import time as _time
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from fractions import Fraction
from typing import Any

from recordstore import canonical_bytes as _canonical_bytes


# ------------------------------------------------------------------- numbers

def q(x) -> Fraction:
    """The exact value of a quantity, amount or rate (invariant U9, since
    the v4 record): an int or a `Fraction` as it is, a
    string as the decimal or `n/d` it spells (`"10.5"`, `"21/2"` — the v4
    record's spelling), and a float as the shortest decimal that prints it
    (`99.99` is 9999/100, what the person meant, not the binary neighbour
    the machine stored; `float(q(x)) == x` still holds). Everything
    clearing re-verifies goes through this; the solver's search may still
    use floats, since a search is a heuristic and clearing is the truth."""
    if isinstance(x, Fraction):
        return x
    if isinstance(x, bool):
        raise TypeError("a boolean is not a quantity")
    if isinstance(x, float):
        return Fraction(repr(x))
    if isinstance(x, str):
        # A record is untrusted input, and `Fraction` computes `10**e`
        # exactly: `"1e10000000"` took 12 s, and every further digit of the
        # exponent costs at least ten times more, enough to stall a fold.
        # Python itself refuses to read an int of more than 4300 digits
        # from a string; an exponent beyond that is refused here for the
        # same reason. And `"1/0"` raised ZeroDivisionError, which no
        # caller catches (both found 2026-10-09).
        # `Fraction` reads digit groups (`1e4_000_000`), so the guard does too:
        # read as an exponent of 4 it let 10**4000000 be computed.
        exponent = _EXPONENT.search(x)
        if exponent and abs(int(exponent.group(1).replace("_", ""))) > _MAX_DIGITS:
            raise ValueError(f"not a number of at most {_MAX_DIGITS} digits: {x[:40]!r}")
        try:
            return Fraction(x)
        except ZeroDivisionError:
            raise ValueError(f"zero denominator: {x!r}") from None
    if isinstance(x, int):
        return Fraction(x)
    raise TypeError(f"not a number: {x!r}")


_EXPONENT = re.compile(r"[eE]\s*([+-]?\d[\d_]*)")
_MAX_DIGITS = 4300      # sys.int_info.default_max_str_digits
_SPELLED = re.compile(r"-?[0-9]{1,4300}(?:/[0-9]{1,4300})?")


def exact(text) -> Fraction:
    """A number as a v4 record spells it, read strictly: `n` or `n/d` in
    ASCII digits, the one spelling `rat` writes (U9). `q` is for what a
    person types and reads a decimal, an exponent, spaces, a sign and digit
    groups; a record is a stranger's bytes, so none of that is read here,
    which keeps the cost of a hostile number to its length (`q` computed
    the power of ten an exponent names before anything could refuse it)."""
    if not isinstance(text, str) or not _SPELLED.fullmatch(text):
        raise ValueError(f"not a record's number (n or n/d): {str(text)[:40]!r}")
    try:
        return Fraction(text)
    except ZeroDivisionError:
        raise ValueError(f"zero denominator: {text!r}") from None


def sig(x, digits: int = 4) -> str:
    """`x` to `digits` significant digits, for a person to read: what
    `%.4g` prints, reckoned in integers. A rate or a surplus is exact and
    may be far beyond what a float holds (a price of 400 digits is a
    record's to state), and `float()` of one raised `OverflowError` in the
    solver's log line and in every listing that showed it (U9; the 2026-11
    review's R2-10)."""
    f = q(x)
    if f == 0:
        return "0"
    sign, f = ("-" if f < 0 else ""), abs(f)
    e = (f.numerator.bit_length() - f.denominator.bit_length()) * 30103 // 100000   # about log10
    while f >= Fraction(10) ** (e + 1):
        e += 1
    while f < Fraction(10) ** e:
        e -= 1
    m = round(f / Fraction(10) ** (e - digits + 1))
    if m >= 10 ** digits:                       # rounded up into the next decade
        m, e = m // 10, e + 1
    if -5 < e < digits:
        places = digits - 1 - e
        whole, part = divmod(m, 10 ** places)
        text = f"{whole}.{part:0{places}d}".rstrip("0").rstrip(".") if places else str(m)
    else:
        mantissa = str(m)
        text = (mantissa[0] + "." + mantissa[1:]).rstrip("0").rstrip(".") + f"e{'+' if e >= 0 else '-'}{abs(e):02d}"
    return sign + text


def fixed(x, places: int = 2) -> str:
    """`x` rounded to `places` decimals, as `%.2f` prints it, in integers;
    a number of sixteen digits or more as `sig` shows it."""
    f = q(x)
    if abs(f) >= 10 ** 15:
        return sig(f, places + 4)
    scaled = round(f * 10 ** places)
    whole, part = divmod(abs(scaled), 10 ** places)
    return f"{'-' if scaled < 0 else ''}{whole}" + (f".{part:0{places}d}" if places else "")


# ------------------------------------------------------------------ field types

#: What no name in a record holds: the C0 and C1 control characters (a tab
#: and a newline in a concept wrote a row of their own into a piped listing,
#: an escape recolours a terminal) and Unicode's two line separators.
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_INT64 = 2 ** 63


def _text(value, what: str, *, empty: bool = True) -> str:
    """`value` if it is a record's text: a string, without a control
    character, not empty unless `empty`. A record is a stranger's bytes
    and JSON holds any type in any field, so every field read as text is
    asked here once, when the offer is built: a number or a list in its
    place read and re-encoded to the same bytes, and raised in whatever
    used it first (a listing, a matching pass) for every reader."""
    if not isinstance(value, str):
        raise ValueError(f"{what} is text, not {type(value).__name__}")
    if not value and not empty:
        raise ValueError(f"{what} is empty")
    if _CONTROL.search(value):
        raise ValueError(f"{what} holds a control character")
    return value


#: The most characters one description may hold: the concepts of one
#: thing in total, and likewise an acceptance's categories, a credential's
#: or a required leg's category and a statement's (question 63). The
#: catalogue compares the constraints of a description with each other, so
#: a matching pass costs far more than in proportion to a description's
#: length, and one well-formed record of a few kilobytes cost every
#: reader's every pass a quarter of a minute. Within the bound the
#: costliest thing found costs a pass 0.4 s; the longest the grammar
#: makes is about 350 characters. Every reader refuses a record over it,
#: so it is a protocol number: raised only by a release.
MAX_DESCRIPTION = 512


def _bounded(names, what: str) -> None:
    """Refuse a description over `MAX_DESCRIPTION` characters in all."""
    total = sum(len(name) for name in names)
    if total > MAX_DESCRIPTION:
        raise ValueError(f"{what}: {total} characters, and a description is at most {MAX_DESCRIPTION}")


def _whole(value, what: str) -> int:
    """`value` if it is a whole number a 64-bit field holds (a unix
    second, a nonce): an `int`, never a bool, a float or its spelling."""
    if isinstance(value, bool) or not isinstance(value, int) or not -_INT64 <= value < _INT64:
        raise ValueError(f"{what} is a whole number within 64 bits, not {str(value)[:40]!r}")
    return value


def rat(x) -> str:
    """The v4 record's one spelling of an exact number: the reduced
    fraction `n/d`, or `n` alone when the denominator is 1 (`Fraction`
    reduces; `str` renders exactly so). What `q` reads back."""
    f = q(x)
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}"


# --------------------------------------------------------------------------- time

@dataclass(frozen=True, slots=True)
class TimeWindow:
    """A half-open interval [start, end) in unix seconds (UTC).

    `end=None` is open-ended: the window stands until something else closes
    it — an offer's `valid` until its tombstone (Peter, 2026-09-12; a v3
    form, since it is record-visible). v1/v2 windows are always finite.
    """

    start: int
    end: int | None = None

    def __post_init__(self) -> None:
        _whole(self.start, "a window's start")
        if self.end is not None and _whole(self.end, "a window's end") <= self.start:
            raise ValueError("TimeWindow end must be after start")

    @property
    def open_ended(self) -> bool:
        return self.end is None

    def _hi(self) -> float:
        return math.inf if self.end is None else self.end

    def contains(self, other: "TimeWindow") -> bool:
        """fits-within for time: `other` lies entirely inside `self`."""
        return self.start <= other.start and other._hi() <= self._hi()

    def overlaps(self, other: "TimeWindow") -> bool:
        return self.start < other._hi() and other.start < self._hi()

    def intersection(self, other: "TimeWindow") -> "TimeWindow | None":
        s, e = max(self.start, other.start), min(self._hi(), other._hi())
        if e == math.inf:
            return TimeWindow(s, None)
        return TimeWindow(s, int(e)) if s < e else None

    def is_open_at(self, t: int) -> bool:
        return self.start <= t < self._hi()

    def to_record(self) -> list[int | None]:
        return [self.start, self.end]


# ---------------------------------------------------------------------------- geo

@dataclass(frozen=True, slots=True)
class GeoDisc:
    """A disc on the sphere: radius (meters) around a lat/lon centre — the
    `where` of a v1/v2 record, kept so that those records read back to
    their bytes. No offer is made with one and nothing matches on one:
    since the v3 record a place is a rectangle or region term in the
    conjunction, and `geo(LAT,LON±RADIUS)` is the square that holds a disc.
    """

    lat: float
    lon: float
    radius_m: float

    def __post_init__(self) -> None:
        for value in (self.lat, self.lon, self.radius_m):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("a GeoDisc is three numbers")
        if not (-90.0 <= self.lat <= 90.0 and -180.0 <= self.lon <= 180.0):
            raise ValueError("GeoDisc centre out of range")
        if self.radius_m < 0:
            raise ValueError("GeoDisc radius must be non-negative")

    def to_record(self) -> list[float]:
        return [self.lat, self.lon, self.radius_m]


# -------------------------------------------------------------------------- sides

@dataclass(frozen=True, slots=True)
class Thing:
    """A conjunction of OntoDAG category names, with quantity.

    `concepts` is the *most specific* description the maker asserts; matching
    asks the ontology whether these concepts cover a counterparty's wanted
    categories (see `matching.py`). `divisible` marks whether the quantity can
    be partially filled. The loop arithmetic asks per-node surplus of every
    loop, divisible or not, while fills take the wants' own quantities (see
    ARCHITECTURE.md, "The arithmetic of loops").
    """

    concepts: tuple[str, ...]
    qty: float | int | Fraction = 1.0
    unit: str = "unit"
    #: `divisible` is the v1–v3 field and the constructor's shorthand:
    #: True is `step == 0`, False is `step == qty`. The v4 record carries
    #: `step` (decided 2026-09-14, `P2-loop-selection.md`): the granularity
    #: a fill must be a multiple of — 0 continuous, the whole quantity
    #: indivisible, 1 whole apples out of a thousand, 25 kg sacks. One
    #: field says all three; `divisible` is derived from it.
    divisible: bool | None = None
    step: float | int | Fraction | None = None
    #: The give-side floor (v4): the least quantity one fill may take —
    #: the chartered bus that runs only if thirty seats sell, a minimum
    #: order. 0 is no floor. A flow lower bound, never parts on a give.
    min: float | int | Fraction = 0

    def __post_init__(self) -> None:
        if isinstance(self.concepts, (str, bytes)):
            raise ValueError("a thing's concepts are a sequence of names, not one string")
        try:
            concepts = tuple(self.concepts)
        except TypeError:
            raise ValueError("a thing's concepts are a sequence of names") from None
        if not concepts:
            raise ValueError("Thing needs at least one concept")
        for concept in concepts:
            _text(concept, "a concept", empty=False)
        _text(self.unit, "a unit")
        for name in ("qty", "step", "min"):        # a spelled number is its value
            if isinstance(getattr(self, name), str):
                object.__setattr__(self, name, q(getattr(self, name)))
        if q(self.qty) <= 0:
            raise ValueError("Thing qty must be positive")
        object.__setattr__(self, "concepts", tuple(sorted(set(concepts))))
        _bounded(self.concepts, "a thing's concepts")
        if self.step is None:
            object.__setattr__(self, "step", 0 if self.divisible else self.qty)
        elif self.divisible is not None and self.divisible != (q(self.step) != q(self.qty)):
            raise ValueError("divisible and step disagree: give one of them")
        object.__setattr__(self, "divisible", q(self.step) != q(self.qty))
        if q(self.step) < 0 or q(self.step) > q(self.qty):
            raise ValueError("step must lie between 0 (continuous) and qty (indivisible)")
        if q(self.min) < 0 or q(self.min) > q(self.qty):
            raise ValueError("min must lie between 0 (no floor) and qty")
        if self.min and q(self.step) and q(self.min) % q(self.step):
            raise ValueError("min must be a multiple of step")

    def takes(self, qty, available=None) -> bool:
        """May one fill take `qty` of this thing? Within what is left of
        the quantity (`available`, the whole quantity when None — partial
        fills of a divisible give leave a remainder, 2026-09-14), not below
        the floor, and a positive multiple of the step (any positive amount
        when the step is 0). For a v3 thing this is exactly the old rule:
        all of it, or any part of a divisible one."""
        w, g, s, m = q(qty), q(self.qty), q(self.step), q(self.min)
        if available is not None:
            g = min(g, q(available))
        if w <= 0 or w > g or w < m:
            return False
        return s == 0 or w % s == 0

    def exhausted(self, available) -> bool:
        """Is what is left too little for any fill — nothing, less than the
        floor, or less than one step? (The remainder is dust: it stays
        unfilled, the U13 rule.)"""
        a = q(available)
        return a <= 0 or a < q(self.min) or (q(self.step) > 0 and a < q(self.step))

    def to_record(self, v: int = 4) -> dict[str, Any]:
        if v < 4:
            return {
                "concepts": list(self.concepts),
                "qty": self.qty,
                "unit": self.unit,
                "divisible": self.divisible,
            }
        return {
            "concepts": list(self.concepts),
            "qty": rat(self.qty),
            "unit": self.unit,
            "step": rat(self.step),
            "min": rat(self.min),
        }


@dataclass(frozen=True, slots=True)
class Parts:
    """A composed want: several things wanted together, all or nothing,
    one price for the lot (`P2-loop-selection.md` §10, `cli.md` §13; the
    v4 record, 2026-09-14). The theatre ticket and the transport to the
    theatre. Want side only — a give of several things is one give of one
    thing, the kit is a category. Each part is satisfied by its own give,
    and the fill names which give served which part."""

    parts: tuple[Thing, ...]

    def __post_init__(self) -> None:
        if len(self.parts) < 2:
            raise ValueError("a composed want has at least two parts; one part is a Thing")
        object.__setattr__(self, "parts", tuple(self.parts))

    def to_record(self, v: int = 4) -> dict[str, Any]:
        if v < 4:
            raise ValueError("parts are a v4 form")
        return {"parts": [p.to_record(v) for p in self.parts]}


@dataclass(frozen=True, slots=True)
class Tokens:
    """An amount on the maker's personal scale (a personal numeraire).

    Pure bookkeeping, not money: "token" survives as the record encoding's
    name, but nothing is ever held or transferred — the amounts exist to
    cancel inside the loop that passes through the maker (owner
    clarification 2026-08-21). One scale per maker turns n×m pairwise
    rates into n+m prices and makes the maker's quotes transitive by
    construction.
    """

    issuer: str
    amount: float | int | Fraction

    def __post_init__(self) -> None:
        _text(self.issuer, "a token's issuer", empty=False)
        if isinstance(self.amount, str):           # a spelled number is its value
            object.__setattr__(self, "amount", q(self.amount))
        if q(self.amount) <= 0:
            raise ValueError("Token amount must be positive")

    def to_record(self, v: int = 4) -> dict[str, Any]:
        return {"issuer": self.issuer,
                "amount": self.amount if v < 4 else rat(self.amount)}


GIVE = "give"
WANT = "want"
ASK = GIVE     # order-book synonyms, kept for familiarity
BID = WANT


# --------------------------------------------------------------- requirements

@dataclass(frozen=True, slots=True)
class Acceptance:
    """One asset a maker takes as compensation (`P3-release-and-reclearing.md`
    §5, §5d): a durable, escrowable category the maker names, its unit, and
    the maker's own price per unit on its scale — the one conversion the
    protocol ever makes, inside one maker's scale, once, at clearing."""

    concepts: tuple[str, ...]
    unit: str
    price: Fraction                     # per unit, on the accepting maker's scale

    def __post_init__(self) -> None:
        object.__setattr__(self, "concepts", _names(self.concepts, "an accepted asset's category"))
        _bounded(self.concepts, "an accepted asset's categories")
        _text(self.unit, "an accepted asset's unit")
        object.__setattr__(self, "price", q(self.price))
        if not self.concepts or self.price <= 0:
            raise ValueError("an acceptance names a category and a positive price per unit")

    def to_record(self) -> list:
        return [list(self.concepts), self.unit, rat(self.price)]

    @classmethod
    def from_record(cls, rec) -> "Acceptance":
        return cls(tuple(rec[0]), rec[1], exact(rec[2]))


@dataclass(frozen=True, slots=True)
class Bond:
    """A give's deposit against its performance (§5a, §5d): a thing — the
    asset's category, quantity and unit — held by an escrow contract, worth
    `value` to the giver on its own scale ("the bond in the giver's unit").
    Marked as backing: never a give a solver could clear. A single deposit
    backs every fill of the give and is *reserved per fill* in proportion to
    the quantity taken (Peter, 2026-09-18).

    v7 (C5, Peter 2026-09-29): a **deductible**, an amount of the deposit's
    own asset — money the wanter accepts, as her acceptance table says
    (factbond's rule: whoever accepts a payment names what it is paid in),
    never a catalogue term — that a ruled payout leaves with the giver: a
    claim pays what it is, at most the reservation, less the deductible.
    Like the deposit it is for the give's whole quantity, and a fill takes
    its share. A deposit counts against a wanter's neutral point only up to
    what a claim on the fill can pay: its share less the deductible's."""

    asset: Thing
    value: Fraction = Fraction(0)
    escrow: str = ""                    # the escrow contract holding it; "" until deposited
    deductible: Fraction = Fraction(0)  # v7: what a ruled payout leaves with the giver, in the asset

    def __post_init__(self) -> None:
        if not isinstance(self.asset, Thing):
            raise ValueError("a deposit's asset is a Thing")
        _text(self.escrow, "a deposit's escrow")
        object.__setattr__(self, "value", q(self.value))
        object.__setattr__(self, "deductible", q(self.deductible))
        if self.value < 0:
            raise ValueError("a bond's value is non-negative")
        if not 0 <= self.deductible < q(self.asset.qty):
            raise ValueError("a deductible is non-negative and below the deposit: at or above it, "
                             "no claim could ever be paid")

    def reserved(self, taken, whole) -> Fraction:
        """The deposit's share for a fill taking `taken` of a give of `whole`."""
        whole = q(whole)
        return q(self.asset.qty) if whole <= 0 else q(self.asset.qty) * q(taken) / whole

    def deductible_share(self, taken, whole) -> Fraction:
        """The deductible's share for a fill, in proportion as the deposit's."""
        whole = q(whole)
        return self.deductible if whole <= 0 else self.deductible * q(taken) / whole

    def to_record(self, v: int = 5) -> dict[str, Any]:
        rec = {"asset": self.asset.to_record(v), "value": rat(self.value), "escrow": self.escrow}
        if v >= 7:
            rec["deductible"] = rat(self.deductible)
        elif self.deductible:
            raise ValueError("a deductible is a v7 form")
        return rec

    @classmethod
    def from_record(cls, rec: dict[str, Any], v: int = 5) -> "Bond":
        if (v >= 7) != ("deductible" in rec):
            raise ValueError("a v7 deposit carries its deductible, an earlier one none")
        a = rec["asset"]
        return cls(Thing(tuple(a["concepts"]), exact(a["qty"]), a["unit"], step=exact(a["step"]),
                         min=exact(a["min"])),
                   exact(rec["value"]), rec.get("escrow", ""), exact(rec.get("deductible", "0")))


# v6 (2026-09-29, R1 of the development sequence; `docs/plans/counterparty-gate.md`
# §1–§2, decided 2026-09-25 as D7 of `credentials-cover-and-options.md`):
# what a maker may require of the other side of a leg beyond a deposit — a
# credential, a composed leg, an acceptable resolver — and the one shape of
# the statement that answers a credential. The record fixes the shapes; the
# checks are R4's gate (`gate.py`), `arbitrators.resolver_of` and
# `matching.legs_faults`, and a requirement none of them checks meets
# nothing (U7).

STATEMENT_KINDS = ("attested", "self-bonded", "signed")   # "insured" after pooled cover (D4, D9)
PAID_BY = ("relier", "subject")                           # who paid the attester (G5)


def _hex64(text, what: str) -> None:
    if not (isinstance(text, str) and len(text) == 64 and all(c in "0123456789abcdef" for c in text)):
        raise ValueError(f"{what} is a 64-hex digest")


def _names(values, what: str = "a name") -> tuple[str, ...]:
    """`values` as a record keeps a set of names: each one text, sorted,
    once."""
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{what}s are a sequence, not one string")
    try:
        values = tuple(values)
    except TypeError:
        raise ValueError(f"{what}s are a sequence") from None
    return tuple(sorted({_text(v, what, empty=False) for v in values}))


@dataclass(frozen=True, slots=True)
class Accept:
    """How a requirement admits a third party: the resolver of the leg's
    reservation, or the giver of a required leg (D7, C4, E2). *Who*: a key
    in `keys`, or a key accredited under one of `roots` — alternatives, and
    neither named admits anyone the floors admit. *Floors*, all of them: a
    deposit of at least `min_deposit` on the requirer's own scale (like
    `point`, converted at the requirer's acceptance price for the deposit's
    asset), no reversal of its rulings within the last `clean_for` seconds,
    and an issuance source among `issuance` (D8). Why no count of rulings
    or inspections: puppet cases manufacture counts for the price of a fee,
    stake and accreditation they cannot (THREATS T16). An acceptance naming
    nothing is refused, so "no requirement" has one spelling: none."""

    keys: tuple[str, ...] = ()
    roots: tuple[str, ...] = ()
    min_deposit: Fraction = Fraction(0)
    clean_for: int = 0                  # seconds of look-back with no reversal
    issuance: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name, what in (("keys", "a resolver's key"), ("roots", "a trust root"),
                           ("issuance", "an issuance source")):
            object.__setattr__(self, name, _names(getattr(self, name), what))
        object.__setattr__(self, "min_deposit", q(self.min_deposit))
        object.__setattr__(self, "clean_for", int(self.clean_for))
        if self.min_deposit < 0 or self.clean_for < 0:
            raise ValueError("an acceptance's floors are non-negative")
        if not (self.keys or self.roots or self.min_deposit or self.clean_for or self.issuance):
            raise ValueError("an acceptance names a key, a root or a floor")

    def to_record(self) -> dict[str, Any]:
        return {"keys": list(self.keys), "roots": list(self.roots), "min_deposit": rat(self.min_deposit),
                "clean_for": self.clean_for, "issuance": list(self.issuance)}

    @classmethod
    def from_record(cls, rec: dict[str, Any]) -> "Accept":
        return cls(tuple(rec["keys"]), tuple(rec["roots"]), exact(rec["min_deposit"]), int(rec["clean_for"]),
                   tuple(rec["issuance"]))


@dataclass(frozen=True, slots=True)
class Credential:
    """One entry of `requires.counterparty` (counterparty-gate.md §1): the
    other side of the leg — whichever side the requirer is on — must present
    a statement of a category below `category` (the catalogue decides,
    one-way), of one of `kinds`, reaching one of the trust `roots` through
    registers pinned no older than `max_root_age` seconds; whenever that
    statement names a deposit, what is free of it after this fill's
    reservation is at least `min_bond` on the requirer's scale. Entries are
    conjunctive; the one disjunction is `kinds` with `min_bond` ("licensed
    or self-bonded ≥ B" is one entry)."""

    category: str
    kinds: tuple[str, ...]
    min_bond: Fraction = Fraction(0)
    roots: tuple[str, ...] = ()
    max_root_age: int = 0               # seconds

    def __post_init__(self) -> None:
        _text(self.category, "a credential's category")
        _bounded((self.category,), "a credential's category")
        object.__setattr__(self, "kinds", _names(self.kinds, "a statement kind"))
        object.__setattr__(self, "roots", _names(self.roots, "a trust root"))
        object.__setattr__(self, "min_bond", q(self.min_bond))
        object.__setattr__(self, "max_root_age", int(self.max_root_age))
        if not self.category or not self.kinds:
            raise ValueError("a credential requirement names a category and the kinds that answer it")
        if any(k not in STATEMENT_KINDS for k in self.kinds):
            raise ValueError(f"a statement kind is one of {STATEMENT_KINDS}")
        if self.min_bond < 0 or self.max_root_age < 0:
            raise ValueError("a credential requirement's floor and age are non-negative")
        if self.roots and not self.max_root_age:
            raise ValueError("a trust root is read under a maximum root age")

    def to_record(self) -> dict[str, Any]:
        return {"category": self.category, "kinds": list(self.kinds), "min_bond": rat(self.min_bond),
                "roots": list(self.roots), "max_root_age": self.max_root_age}

    @classmethod
    def from_record(cls, rec: dict[str, Any]) -> "Credential":
        return cls(rec["category"], tuple(rec["kinds"]), exact(rec["min_bond"]), tuple(rec["roots"]),
                   int(rec["max_root_age"]))


@dataclass(frozen=True, slots=True)
class RequiredLeg:
    """One entry of `requires.legs` (D4): the loop must also contain a give
    of `category` — cover, an inspection — whose argument accepts the
    wanted thing, composed by the solver as `transport` is, from a giver
    `accept` admits."""

    category: str
    accept: Accept

    def __post_init__(self) -> None:
        _text(self.category, "a required leg's category")
        _bounded((self.category,), "a required leg's category")
        if not self.category or not isinstance(self.accept, Accept):
            raise ValueError("a required leg names a category and an acceptance of its giver")

    def to_record(self) -> dict[str, Any]:
        return {"category": self.category, "accept": self.accept.to_record()}

    @classmethod
    def from_record(cls, rec: dict[str, Any]) -> "RequiredLeg":
        return cls(rec["category"], Accept.from_record(rec["accept"]))


@dataclass(frozen=True, slots=True)
class Requires:
    """What a maker requires of any counterparty on a leg through this
    offer — admissibility by declaration (decided by Peter 2026-09-18,
    `docs/plans/P2-loop-selection.md` §4a; the record accepted 2026-09-19,
    `P3-release-and-reclearing.md` §5d). `point` is the maker's *neutral
    point* on a no-show — its whole reliance, on its own scale; `ladder`
    the cancellation cost over lead time, ordered `(lead seconds, amount)`
    pairs read linearly at the cancellation's lead before the leg's
    handover window, the last at lead 0; `accepts` the durable, escrowable
    asset categories it takes as compensation, each with its own price per
    unit; `oracles` the witness types accepted (empty: any); `escrows` the
    escrows accepted, each by its address (empty: any, and a deposit that
    names none; question 68). An entry that is no address, as the kind
    `contract` in records of before, names no escrow: the record reads and
    nothing meets it. Matching refuses a leg that does
    not meet the requirement, fail-closed like vocabulary (U7). A deposit
    naming an escrow counts only up to what that contract holds
    (`meets(held=)`); one naming none is its declaration."""

    point: Fraction = Fraction(0)
    ladder: tuple = ()                  # ((lead_seconds, amount), ...), leads descending to 0
    accepts: tuple = ()                 # Acceptance, ...
    oracles: tuple[str, ...] = ()
    escrows: tuple[str, ...] = ()
    # v6 (2026-09-29): `counterparty` credentials, `legs` the loop must also
    # contain, the `resolvers` acceptable for this leg's reservation, and
    # the `claim_period` a want asks of the giver's deposit (seconds; the
    # giver's `claim_max` must reach it — plan A1's matched term).
    counterparty: tuple = ()            # Credential, ...
    legs: tuple = ()                    # RequiredLeg, ...
    resolvers: "Accept | None" = None
    claim_period: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "point", q(self.point))
        if self.point < 0:
            raise ValueError("a neutral point is non-negative")
        ladder = tuple((int(lead), q(amount)) for lead, amount in self.ladder)
        if ladder:
            leads = [lead for lead, _ in ladder]
            if leads != sorted(leads, reverse=True) or len(set(leads)) != len(leads) or leads[-1] != 0:
                raise ValueError("a ladder is ordered by lead, descending to 0")
            if any(a < 0 or a > self.point for _, a in ladder):
                raise ValueError("a ladder's amounts lie between 0 and the neutral point")
        object.__setattr__(self, "ladder", ladder)
        object.__setattr__(self, "accepts", tuple(a if isinstance(a, Acceptance) else Acceptance(*a)
                                                   for a in self.accepts))
        object.__setattr__(self, "oracles", _names(self.oracles, "a witness type"))
        object.__setattr__(self, "escrows", _names(self.escrows, "an escrow"))
        object.__setattr__(self, "counterparty", tuple(
            sorted((c if isinstance(c, Credential) else Credential(*c) for c in self.counterparty),
                   key=lambda c: _canonical_bytes(c.to_record()))))
        object.__setattr__(self, "legs", tuple(
            sorted((l if isinstance(l, RequiredLeg) else RequiredLeg(*l) for l in self.legs),
                   key=lambda l: _canonical_bytes(l.to_record()))))
        if self.resolvers is not None and not isinstance(self.resolvers, Accept):
            raise ValueError("resolvers is an Accept")
        object.__setattr__(self, "claim_period", int(self.claim_period))
        if self.claim_period < 0:
            raise ValueError("a claim period is non-negative")

    @property
    def v6(self) -> bool:
        """Whether this requirement uses a v6 field."""
        return bool(self.counterparty or self.legs or self.resolvers is not None or self.claim_period)

    @property
    def empty(self) -> bool:
        return self.point == 0 and not self.ladder and not self.accepts \
            and not self.oracles and not self.escrows and not self.v6

    def at(self, lead_seconds) -> Fraction:
        """The cancellation cost at `lead_seconds` before the window: the
        ladder read linearly; the neutral point when there is no ladder or
        the lead is past its far end... beyond the far end the far amount."""
        if not self.ladder:
            return self.point
        lead = q(lead_seconds)
        if lead >= self.ladder[0][0]:
            return self.ladder[0][1]
        for (l1, a1), (l2, a2) in zip(self.ladder, self.ladder[1:]):
            if l2 <= lead <= l1:
                if l1 == l2:
                    return a2
                return a2 + (a1 - a2) * (lead - l2) / (l1 - l2)
        return self.ladder[-1][1]

    def needed(self, acceptance: Acceptance) -> Fraction:
        """The quantity of `acceptance`'s asset that covers the neutral point."""
        return self.point / acceptance.price

    def to_record(self, v: int = 5) -> dict[str, Any]:
        rec: dict[str, Any] = {"point": rat(self.point), "oracles": list(self.oracles),
                               "accepts": [a.to_record() for a in self.accepts]}
        if self.ladder:
            rec["ladder"] = [[str(lead), rat(amount)] for lead, amount in self.ladder]
        if self.escrows:
            rec["escrows"] = list(self.escrows)
        if self.v6:
            if v < 6:
                raise ValueError("a credential, a required leg, a resolver or a claim period is a v6 form")
            if self.counterparty:
                rec["counterparty"] = [c.to_record() for c in self.counterparty]
            if self.legs:
                rec["legs"] = [l.to_record() for l in self.legs]
            if self.resolvers is not None:
                rec["resolvers"] = self.resolvers.to_record()
            if self.claim_period:
                rec["claim_period"] = self.claim_period
        return rec

    @classmethod
    def from_record(cls, rec: dict[str, Any], v: int = 5) -> "Requires":
        if v < 6 and any(k in rec for k in _REQUIRES_V6):
            raise ValueError("a credential, a required leg, a resolver or a claim period is a v6 form")
        return cls(exact(rec["point"]),
                   tuple((int(l), exact(a)) for l, a in rec.get("ladder", [])),
                   tuple(Acceptance.from_record(a) for a in rec.get("accepts", [])),
                   tuple(rec.get("oracles", [])), tuple(rec.get("escrows", [])),
                   tuple(Credential.from_record(c) for c in rec.get("counterparty", [])),
                   tuple(RequiredLeg.from_record(l) for l in rec.get("legs", [])),
                   Accept.from_record(rec["resolvers"]) if "resolvers" in rec else None,
                   int(rec.get("claim_period", 0)))


_REQUIRES_V6 = ("counterparty", "legs", "resolvers", "claim_period")
_OFFER_V6 = ("claim_max", "underlying", "exercise")


@dataclass(frozen=True, slots=True)
class Statement:
    """The one statement shape the counterparty gate reads, whatever its
    source (counterparty-gate.md §2; produced outside loopmarket, by
    hansa's adapters): `issuer` says `subject`'s key holds `category`, of
    `kind`, valid from `as_of` to `until` (unix seconds; validity through
    the leg's handover window is the gate's check, and short lifetimes are
    the rule, G2), on `evidence` (a digest of what was presented), reaching
    a trust root along `path` (issuer first). `deposit` — (offer id, escrow)
    — names the deposit backing it when one does (D1; it may be another
    maker's, a practice's for its dentists); `paid_by` who paid the
    attester (G5); `scheme` the digest of the check procedure applied (E3);
    `issuance` the source that bound the key to the person (D8). Content
    addressed like an offer; presented in the subject's book under
    `cred/` (R2), its status read from the issuer's register (R3)."""

    subject: str
    category: str
    issuer: str
    kind: str
    as_of: int
    until: int
    evidence: str
    path: tuple[str, ...]
    paid_by: str
    deposit: tuple[str, str] | None = None
    scheme: str = ""
    issuance: str = ""
    v: int = 1

    def __post_init__(self) -> None:
        if type(self.v) is not int or self.v != 1:
            raise ValueError(f"unknown statement record version: {self.v!r}")
        for name in ("subject", "category", "issuer", "kind", "paid_by", "evidence", "scheme", "issuance"):
            _text(getattr(self, name), f"a statement's {name}")
        _bounded((self.category,), "a statement's category")
        if isinstance(self.path, (str, bytes)):
            raise ValueError("a statement's path is a sequence of keys")
        try:
            object.__setattr__(self, "path", tuple(_text(p, "a key on a statement's path", empty=False)
                                                   for p in self.path))
            object.__setattr__(self, "as_of", int(self.as_of))
            object.__setattr__(self, "until", int(self.until))
        except TypeError:
            raise ValueError("a statement's path is a sequence of keys and its times whole seconds") from None
        _whole(self.as_of, "a statement's as_of")
        _whole(self.until, "a statement's until")
        if not (self.subject and self.category and self.issuer):
            raise ValueError("a statement names its subject, category and issuer")
        if self.kind not in STATEMENT_KINDS:
            raise ValueError(f"a statement kind is one of {STATEMENT_KINDS}")
        if self.paid_by not in PAID_BY:
            raise ValueError(f"paid_by is one of {PAID_BY}")
        if not self.as_of < self.until:
            raise ValueError("a statement is valid from as_of until a later until")
        _hex64(self.evidence, "a statement's evidence")
        if self.scheme:
            _hex64(self.scheme, "a statement's scheme")
        if not self.path or self.path[0] != self.issuer:
            raise ValueError("a statement's path starts at its issuer")
        if self.deposit is not None:
            if isinstance(self.deposit, (str, bytes)):
                raise ValueError("a statement's deposit is (offer id, escrow)")
            object.__setattr__(self, "deposit", tuple(self.deposit))
            if len(self.deposit) != 2 or not self.deposit[1]:
                raise ValueError("a statement's deposit is (offer id, escrow)")
            _hex64(self.deposit[0], "a statement's deposit offer")
            _text(self.deposit[1], "a statement's deposit escrow")
        if self.kind == "self-bonded" and (self.issuer != self.subject or self.deposit is None):
            raise ValueError("a self-bonded statement is its subject's own, backed by a deposit")

    def to_record(self) -> dict[str, Any]:
        return {"v": self.v, "subject": self.subject, "category": self.category, "issuer": self.issuer,
                "kind": self.kind, "as_of": self.as_of, "until": self.until, "evidence": self.evidence,
                "path": list(self.path), "paid_by": self.paid_by,
                "deposit": {"offer": self.deposit[0], "escrow": self.deposit[1]} if self.deposit else None,
                "scheme": self.scheme, "issuance": self.issuance}

    @classmethod
    def from_record(cls, rec: dict[str, Any]) -> "Statement":
        """The statement a record is, or `ValueError`: as for an offer, a
        record is read only if it is the canonical bytes of what it reads
        as, every field of its type. A time spelled as a string or an extra
        key was admitted under the id of the canonical statement, which the
        stored bytes do not hash to."""
        try:
            if type(rec.get("v")) is not int or rec["v"] != 1:
                raise ValueError(f"unknown statement record version: {rec.get('v')!r}")
            d = rec["deposit"]
            statement = cls(rec["subject"], rec["category"], rec["issuer"], rec["kind"], rec["as_of"],
                            rec["until"], rec["evidence"], tuple(rec["path"]), rec["paid_by"],
                            (d["offer"], d["escrow"]) if d is not None else None, rec["scheme"], rec["issuance"])
            same = statement.canonical_bytes() == _canonical_bytes(rec)
        except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
            raise ValueError(f"unreadable statement record ({type(exc).__name__}: {str(exc)[:80]})") from exc
        if not same:
            raise ValueError("not the canonical record of the statement it reads as")
        return statement

    def canonical_bytes(self) -> bytes:
        return _canonical_bytes(self.to_record())

    @property
    def statement_id(self) -> str:
        return hashlib.sha256(self.canonical_bytes()).hexdigest()


# -------------------------------------------------------------------------- offer

@dataclass(frozen=True, slots=True)
class Offer:
    """One uniform offer. Exactly one side is the maker's personal token.

    Fields `bond`, `oracle` and `arbitrator` are part of the offer's
    identity, and clearing acts on them: deposits through `matching.meets`,
    witness types through `BookClearing.VERIFIABLE_ORACLES`, the arbitrator
    as the leg's resolver.
    """

    maker: str                    # key/address; also the personal-token issuer
    gives: Thing | Tokens
    wants: Thing | Parts | Tokens
    valid: TimeWindow             # while the offer itself stands (v3: may be open)
    # v1/v2 only, filled by `from_record` from an old record — when and
    # where the thing changes hands. v3 carries both as bare geo/time terms
    # in the conjunction (`geo(...)`, `time(...)`, a place).
    service: TimeWindow | None = None
    where: GeoDisc | None = None
    ontology_root: str = ""       # pinned catalogue version (recordstore root)
    bond: Any = 0.0               # v1–v4: a float never acted on; v5: a `Bond` deposit, or None
    oracle: str = "countersign"   # witness type the leg will settle against
    arbitrator: str = ""          # named in advance, like a jurisdiction clause
    # v5 (2026-09-18): what the maker requires of a counterparty — a bond
    # floor and the witness types it accepts; None on every earlier record.
    requires: Requires | None = None
    nonce: int = field(default_factory=lambda: int(_time.time() * 1000))
    # v2 widens the pins (planned U10): the dimension registry participates
    # in canonical reduction, so an ontology root without its REGISTRY_VERSION
    # is an incomplete pointer, and CONTRACT_VERSION names the guarantee set
    # the writer assumed (docs/plans/proof-fabric.md §3). Splat
    # `**ontology.pins` into give/want to fill all three at once.
    registry_version: str = ""    # ontodag dimension-registry version
    contract_version: str = ""    # ontodag contract version (G1-G6 guarantees)
    # v6 (2026-09-29): `claim_max` — the longest claim period, in seconds,
    # a give's deposit carries after the handover window (plan A1; 0: none
    # declared) — and an option's `underlying` (the id of the plain offer
    # it holds) and `exercise` window (options-and-cover.md §3.1, D6).
    claim_max: int = 0
    underlying: str = ""
    exercise: TimeWindow | None = None
    # v3 (2026-09-12): `service`/`where` leave the record — spacetime lives
    # in the conjunction as bare geo/time terms — and `valid` may be open-ended.
    # v4 (2026-09-14): exact numbers as `n/d` strings (U9), `step` and
    # `min` on a thing in place of `divisible`, and a want may be `Parts`.
    # v5 (2026-09-18/19): `requires` — admissibility by declaration — and
    # `bond` as a deposit (`Bond`: asset, value, escrow). A v4 offer
    # re-encodes as v4. v6 (2026-09-29): the counterparty gate's
    # requirements, `claim_max` and the option's two fields; a v5 offer
    # re-encodes as v5.
    v: int = 4                    # record version; identity includes it
    # Caches of two values an offer computes from its immutable fields,
    # filled on first use; outside the record, equality and the hash. The
    # solver asked each a few hundred thousand times per step, rebuilding
    # the canonical bytes or a Fraction every time (2026-10-09 review).
    _id: str = field(default="", init=False, repr=False, compare=False)
    _unit_price: Any = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        thing_sides = [s for s in (self.gives, self.wants) if isinstance(s, (Thing, Parts))]
        token_sides = [s for s in (self.gives, self.wants) if isinstance(s, Tokens)]
        if len(thing_sides) != 1 or len(token_sides) != 1:
            raise ValueError(
                "uniform offer form: exactly one side is a Thing, one is Tokens"
            )
        if token_sides[0].issuer != self.maker:
            raise ValueError(
                "uniform offer form: the token side must be the maker's own token"
            )
        if type(self.v) is not int or self.v not in (1, 2, 3, 4, 5, 6, 7):
            raise ValueError(f"unknown offer record version: {self.v!r}")
        # every field a record carries as it is, of the type the code reads
        # it as (the 2026-11 review's R1-1): text for the names, whole
        # numbers for the nonce and the times
        _text(self.maker, "a maker", empty=False)
        for name in ("ontology_root", "oracle", "arbitrator", "registry_version", "contract_version",
                     "underlying"):
            _text(getattr(self, name), name)
        _whole(self.nonce, "a nonce")
        for name in ("valid", "service", "exercise"):
            window = getattr(self, name)
            if not isinstance(window, TimeWindow) and not (window is None and name != "valid"):
                raise ValueError(f"{name} is a TimeWindow")
        if self.where is not None and not isinstance(self.where, GeoDisc):
            raise ValueError("where is a GeoDisc")
        if self.requires is not None and not isinstance(self.requires, Requires):
            raise ValueError("requires is a Requires")
        if self.v < 3 and not _READING.get():
            raise ValueError(_retired(self.service, self.where))
        if self.v < 7 and isinstance(self.bond, Bond) and self.bond.deductible:
            raise ValueError("a deductible is a v7 form")
        if self.v < 6:
            if self.claim_max or self.underlying or self.exercise is not None \
                    or (self.requires is not None and self.requires.v6):
                raise ValueError("claim_max, an option and the counterparty gate's requirements are v6 forms")
        else:
            self._check_v6()
        if self.v < 5:
            if self.requires is not None:
                raise ValueError("a counterparty requirement is a v5 form")
            if isinstance(self.bond, Bond):
                raise ValueError("a deposit is a v5 form")
            if q(self.bond) < 0:
                raise ValueError("bond must be non-negative")
        else:
            if self.bond in (0, 0.0, None):
                object.__setattr__(self, "bond", None)
            elif not isinstance(self.bond, Bond):
                raise ValueError("a v5 bond is a deposit: Bond(asset, value, escrow)")
            if self.requires is None:
                object.__setattr__(self, "requires", Requires())
        if self.v < 2 and (self.registry_version or self.contract_version):
            raise ValueError("registry/contract pins are v2 fields")
        if isinstance(self.gives, Parts):
            raise ValueError("a give of several things is one give of one thing: parts are a want's")
        if self.v < 4:
            if isinstance(self.wants, Parts):
                raise ValueError("a composed want is a v4 form")
            for side in thing_sides:
                if q(side.min):
                    raise ValueError("a minimum fill is a v4 form")
                if q(side.step) not in (0, q(side.qty)):
                    raise ValueError("a step other than 0 or the whole quantity is a v4 form")
        if self.v >= 3:
            if self.service is not None or self.where is not None:
                raise ValueError(_retired(self.service, self.where))
        else:
            if self.service is None or self.where is None:
                raise ValueError("v1/v2 offers require service and where")
            if self.valid.open_ended or self.service.open_ended:
                raise ValueError("an open-ended window is a v3 form")

    def _check_v6(self) -> None:
        is_give = isinstance(self.gives, Thing)
        object.__setattr__(self, "claim_max", int(self.claim_max))
        if self.claim_max < 0:
            raise ValueError("claim_max is non-negative")
        if self.claim_max and not is_give:
            raise ValueError("claim_max is a give's: the longest claim period its deposit carries")
        if bool(self.underlying) != (self.exercise is not None):
            raise ValueError("an option names its underlying and its exercise window together")
        if self.underlying:
            _hex64(self.underlying, "an option's underlying")
            if not is_give:
                raise ValueError("an option is its writer's give")
            if self.exercise.open_ended:
                raise ValueError("an option's exercise window ends: an unending hold is an unpriced lock")
        if self.requires is not None and self.requires.claim_period and is_give:
            raise ValueError("a claim period is asked of a giver, by a want")

    # -- derived ------------------------------------------------------------

    @property
    def kind(self) -> str:
        return GIVE if isinstance(self.gives, Thing) else WANT

    @property
    def composed(self) -> bool:
        """A want of several parts (v4)."""
        return isinstance(self.wants, Parts)

    @property
    def parts(self) -> tuple[Thing, ...]:
        """The things this offer is about: one for a give or a simple want,
        several for a composed want."""
        side = self.gives if isinstance(self.gives, Thing) else self.wants
        return side.parts if isinstance(side, Parts) else (side,)

    @property
    def thing(self) -> Thing:
        """The one thing — a composed want has `parts` instead."""
        side = self.gives if isinstance(self.gives, Thing) else self.wants
        if isinstance(side, Parts):
            raise ValueError("a composed want has parts, not one thing")
        return side

    @property
    def tokens(self) -> Tokens:
        side = self.gives if isinstance(self.gives, Tokens) else self.wants
        assert isinstance(side, Tokens)
        return side

    @property
    def amount(self) -> Fraction:
        """The price of the lot, exact."""
        return q(self.tokens.amount)

    @property
    def unit_price(self) -> Fraction:
        """Maker-tokens per unit of the thing, exact (U9). A composed want
        has a price for the lot, not per unit: use `amount`."""
        if self._unit_price is None:
            object.__setattr__(self, "_unit_price",
                               q(self.tokens.amount) / q(self.thing.qty))
        return self._unit_price

    # -- encoding -----------------------------------------------------------

    def to_record(self) -> dict[str, Any]:
        """The record in its *native* version: a v1 offer re-encodes as v1.

        Version is identity — the record's bytes are what `offer_id` hashes,
        so an offer read back from an old book must reproduce its original
        id exactly (invariant U2), never silently re-encode as the current
        version.
        """
        def side(s: Thing | Parts | Tokens) -> dict[str, Any]:
            rec = s.to_record(self.v)
            rec["type"] = "thing" if isinstance(s, Thing) else \
                "parts" if isinstance(s, Parts) else "tokens"
            return rec

        rec = {
            "v": self.v,
            "maker": self.maker,
            "gives": side(self.gives),
            "wants": side(self.wants),
            "valid": self.valid.to_record(),
            "ontology_root": self.ontology_root,
            "bond": (self.bond.to_record(self.v) if self.bond is not None else None)
                    if self.v >= 5 else self.bond,
            "oracle": self.oracle,
            "arbitrator": self.arbitrator,
            "nonce": self.nonce,
        }
        if self.v >= 5:
            rec["requires"] = self.requires.to_record(self.v)
        if self.v >= 6:
            rec["claim_max"] = self.claim_max
            rec["underlying"] = self.underlying
            rec["exercise"] = self.exercise.to_record() if self.exercise is not None else None
        if self.v < 3:
            rec["service"] = self.service.to_record()
            rec["where"] = self.where.to_record()
        if self.v >= 2:
            rec["registry_version"] = self.registry_version
            rec["contract_version"] = self.contract_version
        return rec

    @classmethod
    def from_record(cls, rec: dict[str, Any]) -> "Offer":
        """Read any known record version; *raise* on unknown ones (U2).

        Fail closed, never best-effort: a future version may carry fields
        this code cannot interpret, and matching an offer while ignoring
        part of its meaning is exactly the silent drift U7 forbids for
        vocabulary. The one way a v1 or v2 offer is made: from its record.
        """
        token = _READING.set(True)
        try:
            offer = cls._read(rec)
            data = offer.canonical_bytes()
            same = data == _canonical_bytes(rec)
        except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
            # a missing field, or a field of a type nothing here reads: one
            # kind of error for whoever reads records (the fold, `import`)
            raise ValueError(f"unreadable offer record ({type(exc).__name__}: {str(exc)[:80]})") from exc
        finally:
            _READING.reset(token)
        if not same:
            # The record must be the canonical bytes of the offer it reads
            # as, since those bytes are what the offer's id hashes and what
            # the chain's verifier is shown: a number spelled another way, a
            # key this version does not define, a field left out for its
            # default or a list out of order would otherwise be admitted
            # under an id its own bytes do not hash to (the review's R1-9).
            raise ValueError("not the canonical record of the offer it reads as "
                             "(a field left out, an unknown field, or a value spelled another way)")
        object.__setattr__(offer, "_id", hashlib.sha256(data).hexdigest())
        return offer

    @classmethod
    def _read(cls, rec: dict[str, Any]) -> "Offer":
        """`from_record`'s reading, done while `_READING` is set."""
        v = rec.get("v")
        if type(v) is not int or v not in (1, 2, 3, 4, 5, 6, 7):
            raise ValueError(f"unknown offer record version: {v!r}")
        if v < 6 and any(k in rec for k in _OFFER_V6):
            raise ValueError("claim_max and an option are v6 forms")
        if v >= 6 and not all(k in rec for k in _OFFER_V6):
            raise ValueError("a v6 offer record carries claim_max, underlying and exercise")
        if v < 5 and "requires" in rec:
            raise ValueError("a counterparty requirement is a v5 form")
        if v >= 5 and "requires" not in rec:
            raise ValueError("a v5 offer record carries requires")
        if v >= 3 and ("service" in rec or "where" in rec):
            # a field this version does not define is meaning we cannot
            # read: refuse, as for an unknown version — never drop it
            raise ValueError("a v3 offer record carries no service/where")

        def plain(x):
            # a v1-v3 number is JSON's own; a spelled one would re-encode
            # as a Fraction, which no record holds
            if isinstance(x, bool) or not isinstance(x, (int, float)):
                raise ValueError(f"a number in a v{v} record is a JSON number, not {str(x)[:40]!r}")
            return x

        def thing(r: dict[str, Any]) -> Thing:
            if v < 4:
                if not isinstance(r["divisible"], bool):
                    raise ValueError("divisible is true or false")
                return Thing(tuple(r["concepts"]), plain(r["qty"]), r["unit"], r["divisible"])
            if "divisible" in r or "step" not in r or "min" not in r:
                raise ValueError("a v4 thing carries step and min, not divisible")
            return Thing(tuple(r["concepts"]), exact(r["qty"]), r["unit"],
                         step=exact(r["step"]), min=exact(r["min"]))

        def side(r: dict[str, Any]) -> Thing | Parts | Tokens:
            if r["type"] == "thing":
                return thing(r)
            if r["type"] == "parts":
                if v < 4:
                    raise ValueError("parts are a v4 form")
                return Parts(tuple(thing(p) for p in r["parts"]))
            if r["type"] != "tokens":
                raise ValueError(f"unknown offer side: {r['type']!r}")
            return Tokens(r["issuer"], exact(r["amount"]) if v >= 4 else plain(r["amount"]))

        return cls(
            maker=rec["maker"],
            gives=side(rec["gives"]),
            wants=side(rec["wants"]),
            valid=TimeWindow(*rec["valid"]),
            service=TimeWindow(*rec["service"]) if v < 3 else None,
            where=GeoDisc(*rec["where"]) if v < 3 else None,
            ontology_root=rec.get("ontology_root", ""),
            bond=(Bond.from_record(rec["bond"], v) if rec.get("bond") is not None else None)
                 if v >= 5 else plain(rec.get("bond", 0.0)),
            oracle=rec.get("oracle", "countersign"),
            arbitrator=rec.get("arbitrator", ""),
            requires=Requires.from_record(rec["requires"], v) if v >= 5 else None,
            nonce=rec["nonce"],
            registry_version=rec.get("registry_version", ""),
            contract_version=rec.get("contract_version", ""),
            claim_max=int(rec["claim_max"]) if v >= 6 else 0,
            underlying=rec["underlying"] if v >= 6 else "",
            exercise=TimeWindow(*rec["exercise"]) if v >= 6 and rec["exercise"] is not None else None,
            v=v,
        )

    def canonical_bytes(self) -> bytes:
        return _canonical_bytes(self.to_record())

    @property
    def offer_id(self) -> str:
        """Logical content address: SHA-256 of the canonical encoding."""
        if not self._id:
            object.__setattr__(self, "_id",
                               hashlib.sha256(self.canonical_bytes()).hexdigest())
        return self._id


#: True while `Offer.from_record` builds an offer: the one path on which a
#: v1 or v2 offer is still made, from a record a book already holds (U2).
#: A context variable rather than a parameter, so that the constructor's
#: signature, and `dataclasses.replace` on any offer, stay as they are.
_READING: ContextVar[bool] = ContextVar("loopmarket_offer_from_record", default=False)


def _iso(t: int) -> str:
    return datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _retired(service=None, where=None) -> str:
    """The error a v1/v2 offer gets, naming the terms that say the same in
    the current record: the square that holds the disc, in ontodag's
    canonical bounds (what `loop` makes of `LAT,LON±RADIUS`), and the
    window's seconds as a `time` term."""
    terms = []
    if isinstance(where, GeoDisc):
        from ontodag import dimensions as _dims
        r = where.radius_m
        size = f"{int(r) if r == int(r) else r}m"
        terms.append(_dims.canonicalize(f"geo({where.lat},{where.lon}±{size})", _dims.KIND_RECT))
    if isinstance(service, TimeWindow) and service.end is not None:
        terms.append(f"time({_iso(service.start)}..{_iso(service.end - 1)})")
    shown = ", ".join(repr(t) for t in terms or ("geo(41.85..41.95,12.4..12.6)",
                                                 "time(2026-10-10..2026-10-12)"))
    return ("v1 and v2 offers are retired: their records are read, but no new one is made. "
            f"Say where and when as terms of the thing, Thing((..., {shown})), and leave "
            "out service=, where= and v=1 or v=2.")


# ---------------------------------------------------------------- convenience

def _field_form(kw: dict[str, Any]) -> dict[str, Any]:
    """The record the fields given need: v4, or the version a field asks
    for, unless `v` says otherwise. The v1/v2 fields, `service` and
    `where`, are refused, with the terms that say the same thing."""
    if kw.get("service") is not None or kw.get("where") is not None or kw.get("v") in (1, 2):
        raise ValueError(_retired(kw.get("service"), kw.get("where")))
    if "v" not in kw:
        req = kw.get("requires")
        bond = kw.get("bond")
        if isinstance(bond, Bond) and bond.deductible:
            kw = dict(kw, v=7)          # a deposit's deductible (C5); v7 carries every v6 field
        elif kw.get("claim_max") or kw.get("underlying") or kw.get("exercise") is not None \
                or (req is not None and req.v6):
            kw = dict(kw, v=6)          # the counterparty gate's fields, claim_max, an option
        elif req is not None or isinstance(kw.get("bond"), Bond):
            kw = dict(kw, v=5)          # a requirement or a deposit is a v5 form
    return kw


def give(maker: str, thing: Thing, amount, *, valid: TimeWindow, **kw: Any) -> Offer:
    """I give `thing`, priced `amount` on my own scale."""
    return Offer(maker=maker, gives=thing, wants=Tokens(maker, amount),
                 valid=valid, **_field_form(kw))


def want(maker: str, thing: Thing | Parts, amount, *, valid: TimeWindow, **kw: Any) -> Offer:
    """I want `thing` — or several things together, `Parts` — priced
    `amount` on my own scale for the lot."""
    return Offer(maker=maker, gives=Tokens(maker, amount), wants=thing,
                 valid=valid, **_field_form(kw))


ask = give     # order-book synonyms, kept for familiarity
bid = want
