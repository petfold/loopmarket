"""Input spellings, and the line's conventions beside ontodag's grammar.

Times: relative spellings elaborate to fixed UTC at entry (cli.md §2),
through the registry's own calendar grammar, so the CLI never grows a
second date parser. Durations, and the offsets of relative times, are
ontodag's (review item 11, decided by Peter 2026-10-10): read by its
duration arithmetic in its units (`90min`, `2h`, `30d`, `1wk`), with no
unit table here, so a spelling means in `loop` what it means in `odag`.
Radii, coordinates and typed numbers are read exactly too (U9). The
line's conventions: `+`, the part separator of a composed want, and
`valid`, the one head the CLI interprets onto a field."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from fractions import Fraction

from ontodag import dimensions as _dims
from ontodag import surface as _surface

from ..schema import TimeWindow, sig


_TERM_RE = re.compile(r"^time\((.*)\)$")
_RATIONAL_RE = re.compile(r"^(-?\d+)(?:/(\d+))?([A-Za-z][A-Za-z0-9]*)$")
# A number with a unit after it: what `--until` reads as a duration rather
# than an instant (an ISO date has a dash after its digits, unix seconds no
# unit), so a refused duration says why instead of failing as a bad date.
_QUANTITY_RE = re.compile(r"^\d+(?:\.\d+)?(?:/\d+)?[A-Za-z]")
# The two spellings `loop` read differently from ontodag until review item
# 11: `m` (minutes here, metres there) and `w` (a week here, no unit there).
_OLD_SPELLING_RE = re.compile(r"^(\d+(?:\.\d+)?(?:/\d+)?)([mw])$")


def _iso(ts: int) -> str:
    """A time as UTC. One no calendar holds (a record may name any second
    up to 2**63) is printed as its seconds, `@N`: a stranger's far date
    must not be what keeps `show` from printing my own offer."""
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, ValueError, OSError):
        return f"@{ts}"


def _local(ts: int) -> str:
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().strftime(
            "%Y-%m-%d %H:%M %Z")
    except (OverflowError, ValueError, OSError):
        return f"@{ts}"


def _parse_ts(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
               .replace(tzinfo=timezone.utc).timestamp())


def _calendar_span(text: str) -> tuple[int, int]:
    """[lo, hi) of an absolute ontodag time literal — a year, month, date,
    timestamp or range — via the registry's own calendar grammar, so the
    CLI never grows a second date parser."""
    canonical = _dims.canonicalize(f"time({text})", _dims.KIND_CALENDAR)
    param = _TERM_RE.match(canonical).group(1)
    if ".." in param:
        lo, hi = param.split("..", 1)
        if not lo or not hi:
            raise ValueError(f"time({text}): a window needs both ends")
        return _parse_ts(lo), _parse_ts(hi) + 1   # inclusive end → half-open
    ts = _parse_ts(param)
    return ts, ts


def _side_span(text: str, now: int) -> tuple[int, int]:
    """[lo, hi) of one side of a window expression: a relative time as
    ontodag reads it (`now`, `today`, `tomorrow`, `+90d`, `-2h`; its
    question 31) or any absolute ontodag time literal. A point has
    lo == hi."""
    text = text.strip()
    absolute = _surface.relative_calendar(text, now)   # its own error for a bad offset
    try:
        return _calendar_span(absolute)
    except ValueError as exc:
        raise ValueError(
            f"{text!r} is not a time: use now, today, tomorrow, +90d, -2h, "
            f"or an ISO-8601 date / timestamp / range") from exc


def window(text: str, now: int) -> TimeWindow:
    """A service or validity window from `A..B`, `..B`, `A..` or a single
    period (`today`, `2026-10`). Relative spellings are input vocabulary:
    the stored window is absolute UTC."""
    text = text.strip()
    if ".." in text:
        lo_text, hi_text = text.split("..", 1)
        lo = _side_span(lo_text, now)[0] if lo_text else now
        if not hi_text:
            return TimeWindow(lo, None)        # open-ended: until withdrawn
        hi_span = _side_span(hi_text, now)
        hi = hi_span[1] if hi_span[0] != hi_span[1] else hi_span[0]
        return TimeWindow(lo, hi)
    lo, hi = _side_span(text, now)
    if lo == hi:
        raise ValueError(
            f"{text}: an instant is not a window — give two ends (A..B)")
    return TimeWindow(lo, hi)


def duration_s(text: str) -> int:
    """Whole seconds from an ontodag duration spelling: `30d`, `2h`,
    `90min`, `1wk`, `1/2d` (review item 11)."""
    return int(_seconds(text.strip()))


def _seconds(text: str, *, shown: str | None = None) -> Fraction:
    """`text` as one ontodag duration, in seconds, exact: ontodag's own
    canonical form of `duration(TEXT)`, accepted only when its unit family
    is duration. `shown` is the spelling the person typed, for the error
    (`+90m` for a relative time's offset). A bare `m` or `w` is refused with
    the fix named, never read as minutes or a week: ontodag reads `90m` as
    90 metres and has no `w` (`W` is watts)."""
    shown = text if shown is None else shown
    old = _OLD_SPELLING_RE.match(text)
    if old:
        sign = shown[: len(shown) - len(text)]
        number, unit = old.groups()
        if unit == "m":
            raise ValueError(f"{shown} is metres in ontodag; write {sign}{number}min")
        raise ValueError(f"{shown}: ontodag has no unit w (W is watts); a week is wk — "
                         f"write {sign}{number}wk")
    if ".." in text:
        raise ValueError(f"{shown}: a duration is one length of time, not a range")
    try:
        canonical = _dims.canonicalize(f"duration({text})", _dims.KIND_LINEAR)
        family = _dims.family_of(canonical, _dims.KIND_LINEAR)
    except ValueError as exc:
        raise ValueError(f"{shown!r} is not a duration: ontodag's units are s, min, h, d "
                         f"and wk (30d, 2h, 90min, 1wk)") from exc
    if family == "count":
        raise ValueError(f"{shown} is a bare number; a duration needs its unit, as ontodag "
                         f"spells it: {text}s, {text}min, {text}h, {text}d or {text}wk")
    if family != "duration":
        raise ValueError(f"{shown} is {family} in ontodag, not a duration: its units are s, "
                         f"min, h, d and wk")
    return _rational(_dims.split_term(canonical)[1])


def _seconds_or_zero(text: str | None) -> int:
    """A duration setting that may be unset: empty or 0 is no bound."""
    return duration_s(text) if text and text.strip() not in ("0", "0s") else 0


def _rational(text: str) -> Fraction:
    """`7200s`, `1/2kg`, `5000m` → the number (unit suffix dropped)."""
    m = _RATIONAL_RE.match(text)
    if not m:
        raise ValueError(f"not a canonical scalar: {text!r}")
    return Fraction(int(m.group(1)), int(m.group(2) or 1))


def validity(text: str, now: int) -> TimeWindow:
    """`valid(30d)` stands from now; `valid(A..B)` is absolute; `valid(A..)`
    stands until withdrawn (Peter, 2026-09-12; a v3 form)."""
    if ".." in text:
        return window(text, now)
    return TimeWindow(now, now + duration_s(text))


def standing_validity(text: str, now: int) -> TimeWindow:
    """`validity`, refused when it has ended: an offer made under it was
    published expired, exit 0, and could meet nothing."""
    valid = validity(text, now)
    if valid.end is not None and valid.end <= now:
        raise ValueError(f"valid({text}) ended {_iso(valid.end)}: an offer made now would be expired")
    return valid


#: A coordinate literal (cli.md §11.1) is ontodag's `geo` parameter typed
#: bare: a position, `41.90,12.50`, the rectangle its written precision
#: covers; a square SIZE either way around it, `41.90,12.50±5km` (`+-` in
#: plain ASCII); or bounds, `41.85..41.95,12.4..12.6`.
_COORDS_RE = re.compile(r"^[-+\d.]+,[-+\d.]+(?:(?:±|\+-)\S+)?$")
#: The spelling loopmarket took before ontodag read coordinates, a radius
#: after a second comma; refused with the fix, never read.
_OLD_COORDS_RE = re.compile(r"^([-+\d.]+),([-+\d.]+),(\d[\d./]*[A-Za-z]*)$")


def looks_like_coords(text: str) -> bool:
    """Is `text` a coordinate literal (or the old `LAT,LON,RADIUS`, which
    `coords` refuses with the fix)?"""
    return bool(_COORDS_RE.match(text) or _OLD_COORDS_RE.match(text))


def coords(text: str) -> str:
    """A coordinate literal, checked: the spelling `place` takes, and a
    place typed bare or in a role of geo (`from(41.90,12.50±5km)`).
    ontodag reads it, turns a size into bounds and refuses what cannot be
    (a latitude past 90); what is said here is only the fix for the old
    spelling, whose radius is the size either way of the square that holds
    its circle."""
    text = text.strip()
    old = _OLD_COORDS_RE.match(text)
    if old:
        size = old[3] if re.search(r"[A-Za-z]", old[3]) else f"{old[3]}m"
        raise ValueError(
            f"{text!r}: a place is LAT,LON+-SIZE, the square SIZE either way, as "
            f"ontodag writes geo — `{old[1]},{old[2]}+-{size}` (or ±)")
    if not _COORDS_RE.match(text):
        raise ValueError(
            f"{text!r}: coordinates are LAT,LON (41.90,12.50), LAT,LON+-SIZE "
            f"(41.90,12.50+-5km) or bounds (41.85..41.95,12.4..12.6)")
    term = _dims.canonicalize(f"{_dims.GEO_HEAD}({text})", _dims.KIND_RECT)   # ontodag's reason
    if _dims.rect_too_wide(term):
        # ontodag reads a longitude range as the arc east from its first
        # bound, so `12.6..12.4` is the long way round, 359.8° wide: all the
        # world but the strip that was meant. It files no rectangle of half
        # the circle or more, so such a give was published, never matched
        # by the index, and matched by the exact check on the far side of
        # the world (the 2026-11 review's R5a F2).
        latitude, _, longitude = text.partition(",")
        meant = ""
        if ".." in longitude and "±" not in longitude and "+-" not in longitude:
            west, east = longitude.split("..", 1)
            meant = f"; the short way round is `{latitude},{east}..{west}`"
        raise ValueError(
            f"{text!r}: a longitude range runs east from its first bound, and this one is "
            f"{sig(_dims.rect_bounds(term)[3])}° wide. A place spans less than half the circle{meant}")
    return text


def parse_now(text: str) -> int:
    text = text.strip()
    if re.match(r"^\d{9,}$", text):
        return int(text)
    lo, hi = _calendar_span(text)
    return lo


# The one head the CLI still interprets onto a field: `valid` is a property
# of the record (while the offer stands), read by the book against the
# clock, never by the catalogue against another offer. Where and when are
# ordinary catalogue terms: a bare geo or time term, or a place node.
_INTERPRETED_HEADS = ("valid",)


def _number(text: str):
    """A typed number, exact (U9): a whole number an int, a decimal the
    rational it spells (`10.5` → 21/2), so `give apple 100` and
    `give(..., 100)` — or `10.5` and `give(..., 10.5)` — produce the same
    v4 record bytes (gate G1, U2). `N/D` is the rational it spells, as the
    approval block prints a price no decimal holds."""
    if "/" in text:
        try:
            number = Fraction(text)
        except ZeroDivisionError:
            raise ValueError(f"{text}: a number is never over zero") from None
        return number.numerator if number.denominator == 1 else number
    return int(text) if "." not in text else Fraction(text)


#: The part separator of a composed want (cli.md §13, confirmed by Peter
#: 2026-09-12): the third loopmarket-only convention, want side only. A
#: token, not a word — no category is shadowed, and `+2h` inside a time
#: spelling is a different token.
PART_SEP = "+"


def _looks_like_time(token: str) -> bool:
    return ".." in token or token in ("now", "today", "tomorrow") \
        or bool(re.match(r"^\d{4}-\d{2}(-\d{2})?(T|$)", token))


def _until(text: str, now: int) -> int:
    """`--until`: a duration from now (`3d`, `12h`) or an instant (ISO-8601,
    unix seconds). A number with a unit is a duration, so `90m` is refused
    as one, with its fix, rather than as a malformed instant."""
    if _QUANTITY_RE.match(text.strip()):
        return now + duration_s(text)
    return parse_now(text)
