"""The session: the book, the catalogue, the personal names layer, the
clock and the identity a command works with.

`Session` opens everything lazily (odag's rule: `help` and `set` must work
with the node down). `_open_book` is the one place a book spec becomes a
book; a test replaces it here (`cli.stores._open_book`), and the other
modules call it through this module, by `_read_book` for a book they only
read."""

from __future__ import annotations

import os
import time as _time

from ontodag import OntoDAG

from ..ontology import Ontology
from ..registry import OfferRegistry
from .settings import (_OVERRIDES, _book_spec, _configured, _err, _on_chain, _peer_specs, _redact, _registry,
                       _registry_is_default)
from .spellings import _INTERPRETED_HEADS, parse_now


def _open_catalogue(spec: str | None):
    """An odag `Session` for a store spec (`.od` file, `rs:PATH`,
    `swarm:NAME`); `None` opens odag's active store.

    Through ontodag's public layer (0.31, its issue #13): `ontodag.open`
    opens a store exactly as `odag` does, so the two tools share one store
    layout, and the Bee settings loopmarket got as flags go into ontodag's
    flag layer (`ontodag.settings.OVERRIDES`) so the same node is used."""
    import ontodag
    from ontodag import settings as odag_settings

    for key in ("bee_api", "bee_batch", "bee_signer"):
        if _OVERRIDES.get(key):
            odag_settings.OVERRIDES[key] = _OVERRIDES[key]
    return ontodag.open(spec)


def _open_book(spec: str) -> OfferRegistry:
    """`rs:PATH` (odag's on-disk layout: blobs/ + root) or `swarm:TOPIC`
    (mine, signed with bee_signer) / `swarm:TOPIC@OWNER` (someone else's,
    read-only). Swarm imports stay inside this path (boundary B2)."""
    if spec.startswith("rs:"):
        from recordstore import DirBytesStore, FilePointer, RecordStore

        path = os.path.abspath(os.path.expanduser(spec[3:]))
        os.makedirs(path, exist_ok=True)
        return OfferRegistry(RecordStore(
            DirBytesStore(os.path.join(path, "blobs")),
            pointer=FilePointer(os.path.join(path, "root"))))
    if spec.startswith("swarm:"):
        from ..registry import swarm_offer_book

        topic, _, owner = spec[6:].partition("@")
        kw = dict(api_url=_configured("bee_api"))
        if _configured("bee_batch"):
            kw["stamp"] = _configured("bee_batch")
        if owner:
            return swarm_offer_book(topic, owner=owner, **kw)
        signer = _configured("bee_signer")
        if not signer:
            raise ValueError(
                f"{spec}: a swarm: book needs bee_signer to publish, or "
                f"swarm:TOPIC@OWNER to follow someone else's")
        return swarm_offer_book(topic, signer=signer, **kw)
    raise ValueError(f"{spec}: a book is rs:PATH or swarm:TOPIC[@OWNER]")


def _read_book(spec: str) -> OfferRegistry:
    """A book this session only reads: a peer's, an announced one, a
    register's, the one `challenge --book` names. An `rs:` path that is no
    directory is refused. Opened as my own book is, it was created empty
    and read without a word, so a mistyped path looked like a book with
    nothing in it, and left a directory behind."""
    if spec.startswith("rs:"):
        path = os.path.abspath(os.path.expanduser(spec[3:]))
        if not os.path.isdir(path):
            raise ValueError(f"{spec}: no book there (no such directory)")
    return _open_book(spec)


def _addressing_of(registry: OfferRegistry) -> str:
    """The scheme the book's roots are in — `sha256` for a directory or
    memory store, `swarm` for a book on Swarm or a Swarm-addressed mirror.
    recordstore names it privately for proof envelopes; the same answer is
    what a fold must be built under (a public accessor is asked upstream)."""
    try:
        from recordstore.recordstore import _addressing_name
        return _addressing_name(registry.store.blobs)
    except Exception:                       # noqa: BLE001 — an unknown store: sha256, the default
        return "sha256"


def _fold_blobs(book: OfferRegistry):
    """The bytes store a fold is computed in: the *book's* addressing, so the
    fold's root is the root the book has once it absorbs the fold — equal
    content, equal reference — and a proposal solved on the fold pins a
    root the clearing book and the chain resolve. A memory store is sha256
    only, so a Swarm-addressed book folds in a scratch directory under
    Swarm addressing (found live 2026-09-18: a sealed proposal pinning the
    memory fold's sha256 root was "solved against another root" beside the
    Swarm clearing book's BMT root of the same content)."""
    from recordstore import DirBytesStore, MemoryBytesStore
    if _addressing_of(book) == "swarm":
        import tempfile
        return DirBytesStore(tempfile.mkdtemp(prefix="loop-fold-"), addressing="swarm")
    return MemoryBytesStore()


class Session:
    """Everything a command may need, opened lazily (odag's rule: `help`
    and `set` must work with the node down)."""

    def __init__(self):
        self._book = None
        self._personal = None
        self._catalogue = None
        #: (owner, key, reason) for everything the last fold rejected
        self.rejections: list[tuple[str, str, str]] = []
        #: the `rival/` records of the last fold under a chain (question 25)
        self.rivals: list[dict] = []
        #: standard input is this session's commands (a batch or the prompt),
        #: so no command may read its data from there
        self.reading_commands = False

    # -- the book ---------------------------------------------------------------

    @property
    def book(self) -> OfferRegistry:
        if self._book is None:
            self._book = _open_book(_book_spec())
        return self._book

    def fold(self) -> OfferRegistry:
        """My book plus every announced book plus every peer, as one
        read-only registry — the read path (P1 §2, T14).

        The announced books come from the `registry` channel with their
        owners, so they fold through `Aggregator` under the U8 admission
        rules: each book is read as *its announced owner's*, and speech the
        owner may not make is refused with an attributed rejection. This
        is the solver-self-fold: no aggregator's manifest is trusted, the
        fold is recomputed from the announced set and the makers' own
        books. Every loop of an announced clearing book is re-checked
        against the maker books under this session's catalogue and gate,
        as clearing checks it, and admitted only if it holds (review item
        9); what the fold rejected, and why, is kept in `rejections`
        (`loop fold` prints it). My own book, when it is announced, is
        folded with the others as well as taken whole: a clearing book's
        loops are re-checked against the maker books, and a loop over my
        offers holds only where mine is among them. An announced book that
        cannot be read is a rejection, never the end of the fold: anyone
        may announce one. `peers` are books you trust by spec,
        without an owner: a plain OR-set union (`absorb`) — the shared
        dev/demo shape. Then the U11 check.

        Where a clearing contract is set (`beat`), the registry returned
        counts an offer filled only by what its finalized beats recorded
        (`OfferRegistry(chain_fills=...)`, review item 9): book fills hide
        nothing there. And two announced clearing books that each hold a
        valid loop over one offer are rivals there, kept in `rivals`, where
        without a chain they fail U11 (question 25): the chain decides."""
        specs, registry = _peer_specs(), _registry()
        self.rejections, self.rivals = [], []
        contested = set()
        if not specs and not registry:
            return self._read_by_chain(self.book)
        from recordstore import MemoryBytesStore, RecordStore

        folded = OfferRegistry(RecordStore(_fold_blobs(self.book)))
        folded.absorb(self.book)
        if registry:
            from ..federation import CLEARING, NODE_TWICE, Aggregator, node_met_twice
            blobs = MemoryBytesStore()
            announced = self.standing()
            # the catalogue is opened only when there are loops to re-check
            clearing = any(ann.role == CLEARING for ann in announced)
            agg = Aggregator(lambda: RecordStore(blobs), aggregator_id="loop-cli",
                             ontology=self.catalogue if clearing else None,
                             chain=_on_chain("beat"),
                             **(self._gate_reads() if clearing else {}))
            unread, unreadable = [], []
            for ann in announced:
                # mine when the announcement is mine: another maker may keep a
                # book under the same topic name
                mine = ann.spec() == _book_spec() or (
                    ann.book == _book_spec() and ann.owner.lower() == (_announcer() or "").lower())
                try:
                    peer = self.book if mine else _read_book(ann.spec())
                except Exception as exc:                # the maker's postage, not our omission
                    if not _registry_is_default():
                        print(f"loop: {ann.owner}: {_redact(exc)}", file=_err())
                    unread.append(exc)
                    continue
                try:
                    # asked of the book as announced, before it is copied:
                    # the copy below is written afresh and repeats no node
                    if not mine and node_met_twice(peer.store):
                        unreadable.append((ann.owner, "*", NODE_TWICE))
                        continue
                    staged = OfferRegistry(RecordStore(blobs))
                    staged.absorb(peer)
                    staged.commit()
                except Exception as exc:                # noqa: BLE001 — hostile input fails closed
                    if mine:
                        raise                           # my own book not reading is mine to hear of
                    unreadable.append((ann.owner, "*", f"unreadable book ({type(exc).__name__})"))
                    continue
                agg.announce(ann.owner, staged.store, role=ann.role)
            if unread and _registry_is_default():
                print(f"loop: {len(unread)} of the {len(announced)} books announced on Gnosis "
                      f"are not read ({_redact(unread[0])})", file=_err())
            manifest = agg.fold()
            if manifest.book_root:
                folded.absorb(OfferRegistry(RecordStore.at(manifest.book_root, blobs)))
            if manifest.provenance_root:
                from ..federation import rival_claims
                provenance = RecordStore.at(manifest.provenance_root, blobs)
                self.rejections = [(rec.get("owner", ""), key[len("reject/"):].partition("/")[2],
                                    rec.get("reason", ""))
                                   for key, rec in provenance.items("reject/")]
                self.rivals = [rec for _key, rec in provenance.items("rival/")]
                contested = rival_claims(provenance)
            self.rejections += unreadable
        for spec in specs:
            folded.absorb(_read_book(spec))
        # the commit checks U11 with the rivals excused: asked without them
        # first, two rival clearing books under a chain ended every reader's
        # fold where they were to be recorded (the 2026-11 review's R5b-2)
        folded.commit(rivals=contested)
        return self._read_by_chain(folded)

    def _read_by_chain(self, registry: OfferRegistry) -> OfferRegistry:
        """`registry` read with the clearing contract's fills as the fill
        authority when one is set (review item 9), else as it is. A view to
        read: writes go to `book`, whose clearing must keep refusing what
        it has filled itself."""
        from . import clients
        fills = clients._chain_fills(self)
        return registry if fills is None else OfferRegistry(registry.store, chain_fills=fills)

    def _gate_reads(self) -> dict:
        """The counterparty gate's reads for the fold's re-check, as a
        clearing takes them (`clients._clearing_reads`), each opened only
        when a loop asks for it: most folds re-check no credential."""
        from . import clients
        from .spellings import _calendar_span
        return {"register_at": lambda rid, root: clients._register_at(self)(rid, root),
                "register_latest": lambda rid: clients._registers(self).get(rid),
                "resolver_profile": clients._resolver_profiles(self), "span": _calendar_span}

    @property
    def announcements(self):
        """The announcement channel named by `registry` (announce.py)."""
        from ..announce import open_announcements
        spec = _registry()
        if not spec:
            raise ValueError(
                "no registry: `registry` is none — `loop set registry "
                "chain:RPC_URL@CONTRACT` (or file:PATH for sessions on one "
                "machine), or unset it for the registry on Gnosis")
        return open_announcements(spec, key=_configured("bee_signer") or None)

    def standing(self) -> list:
        """The standing announcements every read folds in. A registry that
        was set and cannot be read is an error; the built-in one, a note
        (once a session) and no announcements, so a fresh install works
        with no `chain` extra, no network and no Bee node."""
        if not _registry():
            return []
        try:
            return list(self.announcements.announced())
        except Exception as exc:                        # noqa: BLE001
            if not _registry_is_default():
                raise
            if not getattr(self, "_noted_registry", False):
                self._noted_registry = True
                print(f"loop: the registry on Gnosis is not read ({_redact(exc)}); "
                      f"my book alone — `loop set registry none` says so for good",
                      file=_err())
            return []

    # -- the catalogue and the names layer ---------------------------------------

    def _open(self) -> None:
        self._personal = _open_catalogue(None)
        spec = _configured("catalogue")
        if spec:
            from ontodag.settings import normalize_spec
            if normalize_spec(spec) != self._personal.spec:
                self._catalogue = _open_catalogue(spec)
                return
        self._catalogue = self._personal

    @property
    def catalogue_session(self):
        if self._catalogue is None:
            self._open()
        return self._catalogue

    @property
    def personal_session(self):
        if self._personal is None:
            self._open()
        return self._personal

    @property
    def catalogue(self) -> Ontology:
        """The pinned ground offers match under (the primary store, never
        the composed view: matching must see exactly what the root names)."""
        ontology = Ontology(self.catalogue_session.dag)
        self._check_heads(ontology.dag)
        return ontology

    def view(self) -> OntoDAG:
        """The resolution view: catalogue + personal layer + odag overlays.
        Read-only, in memory; nothing ever writes the union."""
        if self.catalogue_session is self.personal_session:
            return self.personal_session.view()
        composed = OntoDAG()
        composed.merge(self.catalogue_session.dag)
        composed.merge(self.personal_session.view())
        return composed

    @staticmethod
    def _check_heads(dag: OntoDAG) -> None:
        """Gate G5's tripwire: the head this CLI interprets onto a field
        (`valid`) must not be a dimension head the loaded catalogue
        declares — it would silently be shadowed."""
        if "dimension" not in dag.nodes:
            return
        for head in _INTERPRETED_HEADS:
            if head in dag.nodes and dag.is_below(head, "dimension"):
                raise ValueError(
                    f"the catalogue declares `{head}` as a dimension, but "
                    f"`loop` interprets {head}(...) onto the offer's validity "
                    f"field (docs/plans/P1-spacetime-terms.md §2); refusing "
                    f"rather than shadowing it")

    # -- clock and identity --------------------------------------------------------

    @property
    def now(self) -> int:
        value = _configured("now")
        return parse_now(value) if value else int(_time.time())

    @property
    def maker(self) -> str:
        maker = _configured("maker")
        if maker:
            return maker
        signer = _configured("bee_signer")
        if signer:
            try:
                from ..sigs import maker_address
                return maker_address(signer)
            except Exception:  # noqa: BLE001 — the sig extra is optional
                pass
        raise ValueError(
            "no maker identity: `loop set maker NAME` (or set bee_signer with "
            "the sig extra installed, and the key's address is your name)")


def _announcer() -> str | None:
    """Whose announcements are mine: on chain the transaction's sender,
    i.e. bee_signer's address; on the file and memory channels the
    configured maker. None with neither."""
    key = _configured("bee_signer")
    if key:
        try:
            from ..sigs import maker_address
            return maker_address(key)
        except Exception:  # noqa: BLE001 — the sig extra is optional
            pass
    return _configured("maker") or None


def _resolve_id(session: Session, prefix: str, *, mine_only: bool) -> str:
    """The whole id of the one offer `prefix` names: one of mine in my book
    (`mine_only`), else any in the fold. An empty prefix names none:
    every id starts with it, and a script's unset variable must not
    withdraw the one offer I have."""
    if not prefix:
        raise ValueError("an empty offer id names no offer")
    book = session.book if mine_only else session.fold()
    matches = sorted({o.offer_id for o in book.offers(include_filled=True)
                      if o.offer_id.startswith(prefix)
                      and (not mine_only or o.maker == session.maker)})
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ValueError(f"{prefix}: no such offer"
                         + (" of yours" if mine_only else ""))
    raise ValueError(f"{prefix}: ambiguous — "
                     + ", ".join(m[:16] for m in matches))
