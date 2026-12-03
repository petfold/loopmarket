"""The exchange graph and the hunt for profitable loops.

Nodes are personal tokens (equivalently: makers). Every `Match` is a
directed edge giver -> receiver carrying an exchange rate r = B/A (the
wanting side's quoted price over the giving side's quoted price). A loop
p1 -> p2 -> ... -> pk -> p1 is *profitable* iff the product of rates around
it exceeds 1: with divisible quantities the slack is real surplus that
clearing prices can distribute (see ARCHITECTURE.md, "The arithmetic of
loops").

Take weights w = -log(r) and "product > 1" becomes "sum < 0": profitable
loops are negative cycles, found by Bellman-Ford in O(V*E) — the seventy-
year-old workhorse, chosen here for exactness and auditability. Solver
agents are free to bring anything smarter (this module is the baseline
species, not the ceiling); clearing only ever re-verifies the loop, never
the search.

The per-node condition: the product condition alone assumes quantities
can scale until each maker's balance cancels. Fills take the wants' own
quantities and never scale, so every loop must also pass per-node surplus
(`per_node_ok`: the lot a maker receives, at the price it put on wanting
it, covers what it hands over at the price it put on giving it), divisible
legs or not. Without it a typed price is no limit: a maker would hand over
what it priced at 100 for what it priced at 45 (question 56, decided by
Peter 2026-11-27). It goes when clearing scales quantities
(`docs/plans/P2-clearing-pricing.md` §6).

Circulations (2026-09-13, `docs/plans/P2-loop-selection.md` §10/§11): the
cleared object is a set of legs, some of them composed — one want met by
the give of a thing plus the operator gives that move it (the box at the
shop plus the courier's run). Every maker in the set gives once and wants
once; conservation is of value on each maker's own scale. Feasibility is
the existence of node potentials e > 0 with, for every leg, the buyer's
price times its potential covering the sum of the givers' prices times
theirs — the dual of §11, and for a simple cycle exactly "product of rates
> 1". `Circulation.potentials` finds the least such potentials by the
Bellman–Ford-shaped fixpoint on the hypergraph (Knuth's superior functions:
each head's potential is raised to what its tails demand, n rounds, and a
set that keeps growing has no potentials). `find_circulations` is the
baseline hunt: a deterministic depth-first search for a connected set of
legs in which every maker is head of one leg and tail of one.
"""

from __future__ import annotations

import hashlib
from fractions import Fraction
import math
from dataclasses import dataclass, field
from typing import Iterable

from .schema import q
from .matching import Leg, Match


@dataclass(frozen=True, slots=True)
class Loop:
    """An ordered cycle of matches: matches[i].receiver == matches[i+1].giver."""

    matches: tuple[Match, ...]

    def __post_init__(self) -> None:
        k = len(self.matches)
        if k < 2:
            raise ValueError("a loop needs at least two legs")
        for i, m in enumerate(self.matches):
            if m.receiver != self.matches[(i + 1) % k].giver:
                raise ValueError("matches do not chain into a cycle")

    @property
    def nodes(self) -> tuple[str, ...]:
        return tuple(m.giver for m in self.matches)

    @property
    def product(self) -> Fraction:
        """The product of rates around the cycle, exact (U9)."""
        p = Fraction(1)
        for m in self.matches:
            p *= m.rate
        return p

    @property
    def surplus(self) -> Fraction:
        """Fractional surplus around the loop (1/25 == 4%), exact."""
        return self.product - 1

    @property
    def per_node_ok(self) -> bool:
        """Each node's lot received covers what it gives: the want's price
        against the give's unit price times the quantity taken — the same
        rule as `Circulation.per_node_ok` (until 2026-09-14 this compared
        unit prices of two different things, which only agreed when both
        quantities were 1)."""
        return Circulation.from_loop(self).per_node_ok

    @property
    def all_divisible(self) -> bool:
        return all(m.give.thing.divisible and m.want.thing.divisible
                   for m in self.matches)

    @property
    def offer_ids(self) -> tuple[str, ...]:
        ids: list[str] = []
        for m in self.matches:
            ids.extend((m.give.offer_id, m.want.offer_id))
        return tuple(ids)

    @property
    def loop_id(self) -> str:
        """Content address of the clearing decision: the cycle of legs.

        Hashes the leg sequence (give>want pairs, cycle order) under its
        lexicographically minimal rotation — invariant to where the search
        entered the cycle, sensitive to how the offers are paired. Hashing
        the sorted offer *set* (the pre-2026-08-20 encoding) would collide
        two different pairings of the same offers onto one `loop/` key,
        silently conflating distinct clearings (ARCHITECTURE.md §2).
        """
        legs = [f"{m.give.offer_id}>{m.want.offer_id}" for m in self.matches]
        start = min(range(len(legs)), key=lambda i: legs[i:] + legs[:i])
        return hashlib.sha256(
            "|".join(legs[start:] + legs[:start]).encode()
        ).hexdigest()


@dataclass
class ExchangeGraph:
    """Best-rate multigraph reduction: one surviving edge per (giver, receiver)."""

    edges: dict[tuple[str, str], Match] = field(default_factory=dict)

    @classmethod
    def from_matches(cls, matches: Iterable[Match]) -> "ExchangeGraph":
        g = cls()
        for m in matches:
            key = (m.giver, m.receiver)
            if key not in g.edges or m.rate > g.edges[key].rate:
                g.edges[key] = m
        return g

    @property
    def nodes(self) -> list[str]:
        ns = {u for u, _ in self.edges} | {v for _, v in self.edges}
        return sorted(ns)

    # -- negative-cycle detection ------------------------------------------------

    def find_profitable_loop(self, *, min_surplus: float = 0.0) -> Loop | None:
        """Bellman-Ford over w = -log(rate); returns one profitable Loop or None.

        Deterministic: nodes and edges are iterated in sorted order, so the
        same book yields the same loop on every replica — clearing and
        audit can reproduce the search exactly.
        """
        nodes = self.nodes
        if not nodes:
            return None
        # min_surplus folds into the weights: demand product > 1 + min_surplus
        # by taxing every edge with the k-th root is order-dependent; instead
        # tax uniformly per edge using the loop-length-free trick of testing
        # the final product after extraction.
        dist = {n: 0.0 for n in nodes}          # virtual source at 0 to all
        pred: dict[str, tuple[str, Match] | None] = {n: None for n in nodes}
        edge_list = sorted(self.edges.items())  # deterministic relaxation order

        cycle_entry: str | None = None
        for i in range(len(nodes)):
            changed = False
            for (u, v), m in edge_list:
                # the log of an exact rate, without a float of it: a rate
                # beyond 1.8e308 is a record's to state
                w = math.log(m.rate.denominator) - math.log(m.rate.numerator)
                if dist[u] + w < dist[v] - 1e-15:
                    dist[v] = dist[u] + w
                    pred[v] = (u, m)
                    changed = True
                    if i == len(nodes) - 1:
                        cycle_entry = v
            if not changed:
                return None
        if cycle_entry is None:
            return None

        # Walk predecessors n times to guarantee we are inside the cycle.
        x = cycle_entry
        for _ in range(len(nodes)):
            x = pred[x][0]  # type: ignore[index]

        # Collect the cycle's matches.
        cycle: list[Match] = []
        v = x
        while True:
            u, m = pred[v]  # type: ignore[misc]
            cycle.append(m)
            v = u
            if v == x:
                break
        cycle.reverse()
        loop = Loop(tuple(cycle))
        if loop.surplus < q(min_surplus):       # the decimal typed, not its binary neighbour (U9)
            return None
        return loop

    def find_profitable_loops(self, *, min_surplus: float = 0.0,
                              limit: int = 10) -> list[Loop]:
        """Greedily extract disjoint profitable loops (offers used once)."""
        loops: list[Loop] = []
        g = ExchangeGraph(dict(self.edges))
        used: set[str] = set()
        while len(loops) < limit:
            loop = g.find_profitable_loop(min_surplus=min_surplus)
            if loop is None:
                return loops
            loops.append(loop)
            used.update(loop.offer_ids)
            g = ExchangeGraph({
                k: m for k, m in g.edges.items()
                if m.give.offer_id not in used and m.want.offer_id not in used
            })
        return loops


# --------------------------------------------------------------------------- #
# Every simple cycle, over the whole match multigraph (the recall-gap fix)
# --------------------------------------------------------------------------- #

def enumerate_cycles(matches: Iterable[Match], *, max_legs: int = 5, limit: int = 2000,
                     min_surplus=0, budget: int = 300_000) -> tuple[list[Loop], bool]:
    """Every simple cycle of makers through `matches` up to `max_legs`
    legs, as `Loop`s, in a canonical order — the candidates a packer
    chooses among (`selection.py`). Returns (loops, complete): `complete`
    is False when `limit` cycles were reached before the enumeration
    ended, the deterministic signal that the search was cut.

    Why not Bellman–Ford: `ExchangeGraph` keeps one edge per (giver,
    receiver) — the best rate — and a discarded parallel edge can pair a
    different give and want of the same makers whose lots pass the
    per-node feasibility the best-rate pairing fails; and the threshold
    test on the one cycle Bellman–Ford certifies masks a qualifying cycle
    elsewhere (`P2-loop-selection.md` §6, gate G1 — the fix the reserve
    bid's promotion was ruled to require). Here every parallel match is
    an edge, every cycle is judged on its own product, and a cycle is a
    candidate when its surplus reaches `min_surplus` and it is feasible
    to clear — potentials exist, and every maker's want covers its give
    on its own scale (`per_node_ok`), the gate clearing applies (U3).

    Each cycle is emitted once, rooted at its lexicographically smallest
    maker, walking only larger makers; edges out of a maker are visited in
    sorted order (receiver, give id, want id), so the same book yields the
    same list on every replica (U6). Exponential in the worst case and
    bounded by `max_legs`, by `limit` and by `budget`, the number of edges
    the walk may follow, like `find_circulations`: `limit` counts the
    cycles admitted, and a book where many makers trade one category and
    no cycle qualifies made the walk follow every simple path, a minute
    for thirty makers and hours for a hundred (the 2026-11 review's R2-07).
    Out of budget, the enumeration is cut and says so (`complete` False),
    after the same edges on every replica."""
    out: dict[str, list[Match]] = {}
    for m in matches:
        if m.giver == m.receiver:
            continue
        out.setdefault(m.giver, []).append(m)
    for edges in out.values():
        edges.sort(key=lambda m: (m.receiver, m.give.offer_id, m.want.offer_id))
    makers = sorted(out)
    found: list[Loop] = []
    complete = True
    left = [budget]
    min_surplus = q(min_surplus)                # the decimal typed, not its binary neighbour (U9)

    def admit(path: list[Match]) -> None:
        loop = Loop(tuple(path))
        if loop.surplus < min_surplus:
            return
        circ = Circulation.from_loop(loop)
        if not circ.feasible or not loop.per_node_ok:
            return
        found.append(loop)

    def dfs(start: str, at: str, path: list[Match], seen: set[str]) -> bool:
        for m in out.get(at, []):
            left[0] -= 1
            if len(found) >= limit or left[0] < 0:
                return False
            if m.receiver == start:
                admit(path + [m])
            elif m.receiver > start and m.receiver not in seen and len(path) + 1 < max_legs:
                if not dfs(start, m.receiver, path + [m], seen | {m.receiver}):
                    return False
        return True

    for start in makers:
        if not dfs(start, start, [], {start}):
            complete = False
            break
    return found, complete


# --------------------------------------------------------------------------- #
# Circulations: legs, some composed, balanced at every maker
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class Circulation:
    """A set of legs in which every maker both gives and receives.

    Each offer is used once; a maker may take part through several offers
    (the buyer who pays for the box and its delivery with two lessons). A
    simple cycle is the case where every leg has one give and every maker
    one offer each way; `from_loop` lifts a `Loop`, and `loop_id`/`surplus`
    agree with it there, so a circulation of simple legs clears under the
    same id and arithmetic the P0 solver always produced.
    """

    legs: tuple[Leg, ...]

    def __post_init__(self) -> None:
        if len(self.legs) < 2:
            raise ValueError("a circulation needs at least two legs")
        ids = [oid for leg in self.legs for oid in leg.offer_ids]
        if len(set(ids)) != len(ids):
            raise ValueError("an offer is used once in a circulation")
        heads = {leg.head for leg in self.legs}
        tails = {m for leg in self.legs for m in leg.tails}
        if heads != tails:
            raise ValueError("legs do not balance: some maker gives without "
                             "receiving, or receives without giving")

    @classmethod
    def from_loop(cls, loop: Loop) -> "Circulation":
        return cls(tuple(Leg.from_match(m) for m in loop.matches))

    @property
    def nodes(self) -> tuple[str, ...]:
        return tuple(sorted(leg.head for leg in self.legs))

    @property
    def offer_ids(self) -> tuple[str, ...]:
        ids: list[str] = []
        for leg in self.legs:
            ids.extend(leg.offer_ids)
        return tuple(ids)

    @property
    def simple(self) -> bool:
        return all(leg.simple for leg in self.legs)

    def as_loop(self) -> Loop | None:
        """The `Loop` this is, when every leg is simple, every maker takes
        part once each way, and the legs chain."""
        if not self.simple:
            return None
        if len({leg.gives[0].maker for leg in self.legs}) != len(self.legs) \
                or len({leg.head for leg in self.legs}) != len(self.legs):
            return None
        by_giver = {leg.gives[0].maker: leg for leg in self.legs}
        order = [self.legs[0]]
        while len(order) < len(self.legs):
            nxt = by_giver.get(order[-1].head)
            if nxt is None or nxt in order:
                return None
            order.append(nxt)
        if order[-1].head != order[0].gives[0].maker:
            return None
        return Loop(tuple(Match(give=leg.gives[0], want=leg.want) for leg in order))

    def _owed(self, gain) -> list[tuple[str, tuple[tuple[str, Fraction], ...]]]:
        """Each leg as (its head, what it owes each giver for one unit of
        that giver's potential, in units of the head's): `gain` times the
        value given over the lot paid. Legs in sorted order (U6)."""
        gain = q(gain)
        return [(leg.head, tuple((g.maker, gain * leg.value_given(i) / leg.want.amount)
                                 for i, g in enumerate(leg.gives)))
                for leg in sorted(self.legs, key=lambda leg: leg.key)]

    def potentials(self, gain=1) -> dict[str, Fraction] | None:
        """The least node potentials e >= 1 with, for every leg, the lot
        the buyer pays times its potential covering `gain` times the sum
        of what each giver is owed (unit price times quantity taken) times
        theirs; None when no potentials exist (the set cannot clear at that
        gain). Exact rationals (U9); legs visited in sorted order (U6).

        Raising whoever is short, round after round, reaches them within
        one round per maker where every leg has one give. A leg that sums
        its gives can feed a maker's potential back to it through another's,
        and the rounds then approach the least potentials for ever. So
        where a maker is still short after two rounds, every maker is held
        to the leg that raised it last, the limit of that is solved for
        (`_limit`), and a round from there says whether anybody is short
        still. No limit means no potentials. What a set can bear is
        therefore the same in whatever unit a maker counts (question 70):
        the rounds alone start every maker at 1, as if all units were at
        par, and whether they arrive depends on that guess."""
        rows = self._owed(gain)
        e = {m: Fraction(1) for m in self.nodes}
        held: dict[str, int] = {}
        for _ in range(2):
            if not _raise(rows, e, held):
                return e
        # Every limit is of another choice of legs and lies above the last,
        # so no choice comes twice and this ends; the bound is for a set
        # built to make it long (with one leg per head each limit takes
        # another maker off 1), and a set that passes it is refused, never
        # cleared. Two rounds first and one between limits: the least
        # potentials are the same whenever the limit is taken, and rounds
        # that climb cost more than a limit, their numbers growing longer
        # with each (a set of 48 makers took three times as long with a
        # round per maker first).
        for _ in range(2 * (len(rows) + len(e)) + 1):
            e = _limit(rows, e, held)
            if e is None or not _raise(rows, e, held):
                return e
        return None

    def potentials_by_rounds(self, gain=1) -> dict[str, Fraction] | None:
        """The potentials as loop records of versions 1 and 2 were cleared:
        one round per maker and one more, and a set still rising then has
        none. It is what such a record states and so what re-derives it
        (`BookClearing.recheck`); where it finds potentials they are
        `potentials`' own."""
        rows = self._owed(gain)
        e = {m: Fraction(1) for m in self.nodes}
        for _ in range(len(e) + 1):
            if not _raise(rows, e, {}):
                return e
        return None

    @property
    def feasible(self) -> bool:
        return self.potentials() is not None

    @property
    def surplus(self) -> Fraction:
        """The uniform per-leg gain the set can bear, compounded over its
        legs: (1 + t)^k - 1 for the largest t with potentials — which for a
        simple cycle is exactly the product of rates minus one, the P0
        figure. Exact for a cycle; for a general set the largest gain is in
        general no rational, and it is found by bisection in exact
        arithmetic to 2^-40 of the gain, so every replica lands on the
        same rational (U6), in whatever units the makers count. -1 when
        infeasible."""
        return self._surplus(self.potentials)

    @property
    def surplus_by_rounds(self) -> Fraction:
        """The surplus as loop records of versions 1 and 2 state it: the
        largest gain at which the rounds settle (`potentials_by_rounds`),
        which for a set with a summed leg can be below what it bears."""
        return self._surplus(self.potentials_by_rounds)

    def _surplus(self, potentials) -> Fraction:
        loop = self.as_loop()
        if loop is not None:
            return loop.surplus
        if potentials() is None:
            return Fraction(-1)
        lo, hi = Fraction(0), Fraction(1)
        while potentials(1 + hi) is not None and hi < 10 ** 6:
            hi *= 2
        for _ in range(40):
            mid = (lo + hi) / 2
            if potentials(1 + mid) is not None:
                lo = mid
            else:
                hi = mid
        return (1 + lo) ** len(self.legs) - 1

    @property
    def per_node_ok(self) -> bool:
        """Each maker's wants, priced on its own scale, cover its gives —
        `Loop.per_node_ok` over any shape (one want and one give each in a
        simple cycle): the lots paid against the values owed."""
        wants: dict[str, Fraction] = {}
        gives: dict[str, Fraction] = {}
        for leg in self.legs:
            wants[leg.head] = wants.get(leg.head, Fraction(0)) + leg.want.amount
            for i, g in enumerate(leg.gives):
                gives[g.maker] = gives.get(g.maker, Fraction(0)) + leg.value_given(i)
        return all(wants.get(m, Fraction(0)) >= gives[m] for m in gives)

    @property
    def all_divisible(self) -> bool:
        return all(all(p.divisible for p in leg.want.parts)
                   and all(g.thing.divisible for g in leg.gives)
                   for leg in self.legs)

    @property
    def loop_id(self) -> str:
        """Content address of the clearing decision. A simple cycle keeps
        `Loop.loop_id` (rotation-invariant, pairing-sensitive); a composed
        set hashes its legs — give ids joined by `+`, `>` the want — in
        sorted order, which is invariant to the search order and sensitive
        to how offers are grouped into legs."""
        loop = self.as_loop()
        if loop is not None:
            return loop.loop_id
        return hashlib.sha256(
            "|".join(sorted(leg.key for leg in self.legs)).encode()).hexdigest()


def _raise(rows, e: dict, held: dict) -> bool:
    """One round: every head short of what its leg owes is raised to it,
    in place, and `held` notes the leg that did it. False when nobody was
    short."""
    changed = False
    for k, (head, owed) in enumerate(rows):
        need = sum((c * e[m] for m, c in owed), Fraction(0))
        if need > e[head]:
            e[head], held[head], changed = need, k, True
    return changed


def _limit(rows, e: dict, held: dict) -> dict | None:
    """Where the potentials come to rest with every maker in `held` kept
    to the leg that raised it last and every other at 1: the solution of
    x = A x + b over the held makers, by elimination in exact arithmetic.
    None when there is none to rest at.

    Each held maker stands at or below what its leg asks (it was set to
    exactly that, and the others have only risen since), so the solution
    lies at or above where they stand whenever I - A can be eliminated
    with every pivot positive (its inverse is then non-negative). A pivot
    that is not means the legs held feed back at least what they take in,
    and then nothing balances them, these legs or the whole set: a
    balancing set of potentials would have to sit still under legs that,
    as they stand here, ask one of their makers for more."""
    names = sorted(held)
    at = {m: i for i, m in enumerate(names)}
    n = len(names)
    system = []                             # (I - A | b), a row per held maker, in whole numbers
    for m in names:
        row = [Fraction(0)] * (n + 1)
        row[at[m]] = Fraction(1)
        for giver, c in rows[held[m]][1]:
            if giver in at:
                row[at[giver]] -= c
            else:
                row[n] += c                 # a maker at 1
        times = math.lcm(*(a.denominator for a in row))
        system.append([int(a * times) for a in row])
    # Fraction-free elimination (Bareiss): every division is exact, and the
    # entry on the diagonal is the leading minor up to there, whose sign a
    # row times a positive number did not move. Fractions here cost a
    # greatest common divisor at every step, on numbers that grow.
    before = 1
    for i in range(n):
        pivot = system[i][i]
        if pivot <= 0:
            return None
        for j in range(i + 1, n):
            row, lead = system[j], system[j][i]
            for k in range(i + 1, n + 1):
                row[k] = (row[k] * pivot - lead * system[i][k]) // before
            row[i] = 0
        before = pivot
    x = [Fraction(0)] * n
    for i in reversed(range(n)):
        rest = sum((system[i][j] * x[j] for j in range(i + 1, n)), Fraction(0))
        x[i] = (system[i][n] - rest) / system[i][i]
    return {**e, **{m: x[at[m]] for m in names}}


def find_circulations(legs: Iterable[Leg], *, min_surplus: float = 0.0,
                      limit: int = 10, max_legs: int = 6,
                      budget: int = 50_000) -> list[Circulation]:
    """The baseline hunt for circulations among `legs` (simple and
    composed): depth-first from each leg in sorted order, always extending
    at the smallest unbalanced maker — one that has given and not received
    takes a leg it heads, one that has received and not given takes a leg
    it tails — so the set stays connected and every maker gives once and
    wants once. The first balanced set with surplus >= `min_surplus`
    whose makers each get what covers their gives (`per_node_ok`, as
    clearing asks) is taken, its offers retired, and the search repeats up
    to `limit` times. Exponential in the worst case and bounded by `max_legs` and a
    node `budget`; deterministic throughout (U6). Simple cycles are found
    first by Bellman-Ford in the agent; this is the hunt for what has a
    composed leg in it. The recall benchmark for composing species, not
    the ceiling."""
    legs = sorted(legs, key=lambda leg: leg.key)
    min_surplus = q(min_surplus)                # the decimal typed, not its binary neighbour (U9)
    found: list[Circulation] = []
    used: set[str] = set()
    while len(found) < limit:
        pool = [leg for leg in legs if not (set(leg.offer_ids) & used)]
        circ = _search(pool, min_surplus, max_legs, [budget])
        if circ is None:
            break
        found.append(circ)
        used.update(circ.offer_ids)
    return found


def _search(pool: list[Leg], min_surplus: float, max_legs: int,
            budget: list[int]) -> Circulation | None:
    by_head: dict[str, list[Leg]] = {}
    by_tail: dict[str, list[Leg]] = {}
    for leg in pool:
        by_head.setdefault(leg.head, []).append(leg)
        for m in leg.tails:
            by_tail.setdefault(m, []).append(leg)

    def compatible(leg: Leg, offers: set[str]) -> bool:
        # each offer once; a maker may return through another offer
        return leg.head not in leg.tails and not (set(leg.offer_ids) & offers)

    def dfs(chosen: list[Leg], heads: set[str], tails: set[str],
            offers: set[str]) -> Circulation | None:
        budget[0] -= 1
        if budget[0] < 0:
            return None
        if heads == tails:
            circ = Circulation(tuple(chosen))
            # not one clearing refuses: taken, it would retire its offers
            # and hide a set behind it that clears
            return circ if circ.surplus >= min_surplus and circ.per_node_ok else None
        if len(chosen) >= max_legs:
            return None
        gave_not_received = sorted(tails - heads)
        if gave_not_received:
            candidates = by_head.get(gave_not_received[0], [])
        else:
            candidates = by_tail.get(sorted(heads - tails)[0], [])
        for leg in candidates:
            if not compatible(leg, offers):
                continue
            found = dfs(chosen + [leg], heads | {leg.head}, tails | set(leg.tails),
                        offers | set(leg.offer_ids))
            if found is not None:
                return found
        return None

    for start in pool:
        if start.head in start.tails:
            continue
        found = dfs([start], {start.head}, set(start.tails), set(start.offer_ids))
        if found is not None:
            return found
    return None
