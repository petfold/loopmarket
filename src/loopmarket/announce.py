"""The announcement channel: how a book becomes discoverable.

A book is a Swarm feed named by (owner, topic), and knowing that pair is
the whole of discovery. Until 2026-09-14 the plan carried two channels —
GSOC, a Swarm-native single-owner chunk mined into an aggregator's
neighbourhood, and a registry event on the EVM chain Swarm settles on as
its permanent fallback. Peter dropped GSOC: an announcement is per *book*, not per
offer (a maker says "my book is here" a handful of times, ever), so there
is no volume to optimise; the chain is what a censored announcement would
be detected against, so the chain is the channel; and GSOC's receivers
needed a full Bee node each, with fan-out growing with the number of
aggregators — the wrong shape for "several aggregators minimum". A
sub-cent transaction that anyone can read forever is strictly better on
every property the design cares about (`P1-federated-book.md` §4).

The channel is a log of `Announcement`s, latest per owner, with
retractions. Three backends behind one protocol, chosen by spec the way
books are (`rs:` / `swarm:`):

- `chain:RPC_URL@CONTRACT` — the `LoopBookRegistry` contract
  (`contracts/LoopBookRegistry.sol`) on an EVM chain, read with
  `eth_getLogs`, written by the maker's own transaction so `msg.sender`
  is the owner. Needs the `chain` extra (web3); imported lazily inside
  this path, never at module import (boundary B2). Nothing here names a
  chain: the contract is two events of plain Solidity, the ordering is
  block number and log index, and the chain id comes from the node. The
  deployment follows Swarm's own settlement chain (Gnosis today), so a
  maker holds one wallet — the gas token they already buy postage with.
  Should that chain change, the registry is redeployed and a setting
  moves; the union below carries the cutover.
- `file:PATH` — a JSON-lines log on disk: several sessions on one
  machine discover each other's `rs:` books without a chain, the dev
  stand-in `rs:` is for Swarm.
- `memory:[NAME]` — in-process, for tests and demos.

Several specs, comma-separated, are one channel (`UnionAnnouncements`):
the announced set is the union, and an owner announced on more than one
is read from the *last-listed* channel that has them — so a newer chain
is listed last, makers announce on both for a while (`announce` writes to
every member), and readers watching both see no cutover.

An announcement names a *book spec without its owner* (`swarm:TOPIC`,
or `rs:PATH` on the file backend); a reader opens it as `swarm:TOPIC@OWNER`
— the owner comes from the channel, never from the book, which is what
makes U8's admission by feed owner real: the aggregator folds each book
as *that* owner's and refuses speech the owner may not make.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from typing import Iterable, Protocol

from ._extras import MissingExtra

MAKER = "maker"
CLEARING = "clearing"
REGISTER = "register"   # R3a, 2026-09-29: a register's own book, separately rooted (register.py)
_ROLES = (MAKER, CLEARING, REGISTER)
_CHAIN_ROLE = {MAKER: 0, CLEARING: 1, REGISTER: 2}   # LoopBookRegistry emits the uint8 unread


@dataclass(frozen=True, slots=True)
class Announcement:
    """`owner`'s book is `book` (a spec without its owner), in `role`;
    `seq` orders announcements (block number and log index on chain, a
    counter elsewhere) so the latest per owner is well defined."""

    owner: str
    book: str
    role: str = MAKER
    seq: int = 0

    def spec(self) -> str:
        """The spec a reader opens: the owner appended for a Swarm feed,
        the path as it is for a local book."""
        return f"{self.book}@{self.owner}" if self.book.startswith("swarm:") \
            else self.book


class Announcements(Protocol):
    def announced(self) -> list[Announcement]:
        """The standing announcements, latest per owner, retractions
        applied, sorted by owner."""

    def announce(self, book: str, role: str = MAKER, *,
                 owner: str | None = None) -> Announcement: ...

    def retract(self, *, owner: str | None = None) -> None: ...


def _latest(events: Iterable[tuple[int, str, Announcement | None]]) -> list[Announcement]:
    """Fold a (seq, owner, announcement-or-None) log into the standing set."""
    standing: dict[str, Announcement | None] = {}
    for _seq, owner, ann in sorted(events, key=lambda e: e[0]):
        standing[owner] = ann
    return [ann for _owner, ann in sorted(standing.items()) if ann is not None]


class MemoryAnnouncements:
    """An in-process log; with `path`, a JSON-lines file shared by every
    session that names it (the `file:` backend)."""

    def __init__(self, path: str | None = None):
        self._path = path
        self._events: list[tuple[int, str, Announcement | None]] = []
        self._lock = threading.Lock()
        if path and os.path.exists(path):
            self._load()

    def _load(self) -> None:
        self._events = []
        with open(self._path, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                rec = json.loads(line)
                ann = None if rec.get("retract") else Announcement(
                    rec["owner"], rec["book"], rec.get("role", MAKER), rec["seq"])
                self._events.append((rec["seq"], rec["owner"], ann))

    def _append(self, rec: dict) -> None:
        if self._path:
            with open(self._path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")

    def announced(self) -> list[Announcement]:
        with self._lock:
            if self._path and os.path.exists(self._path):
                self._load()
            return _latest(self._events)

    def announce(self, book: str, role: str = MAKER, *,
                 owner: str | None = None) -> Announcement:
        if role not in _ROLES:
            raise ValueError(f"unknown book role: {role!r}")
        if not owner:
            raise ValueError("an announcement needs its owner")
        with self._lock:
            if self._path and os.path.exists(self._path):
                self._load()
            seq = len(self._events)
            ann = Announcement(owner, book, role, seq)
            self._events.append((seq, owner, ann))
            self._append({"seq": seq, "owner": owner, "book": book, "role": role})
            return ann

    def retract(self, *, owner: str | None = None) -> None:
        if not owner:
            raise ValueError("a retraction needs its owner")
        with self._lock:
            if self._path and os.path.exists(self._path):
                self._load()
            seq = len(self._events)
            self._events.append((seq, owner, None))
            self._append({"seq": seq, "owner": owner, "retract": True})


#: The contract's ABI — the two events readers decode and the two calls a
#: maker sends. Kept beside the Solidity source so a reader needs no
#: compiler; `scripts/deploy_registry.py` compiles and deploys.
ABI = [
    {"type": "event", "name": "Announce", "anonymous": False, "inputs": [
        {"name": "owner", "type": "address", "indexed": True},
        {"name": "book", "type": "string", "indexed": False},
        {"name": "role", "type": "uint8", "indexed": False}]},
    {"type": "event", "name": "Retract", "anonymous": False, "inputs": [
        {"name": "owner", "type": "address", "indexed": True}]},
    {"type": "function", "name": "announce", "stateMutability": "nonpayable",
     "inputs": [{"name": "book", "type": "string"}, {"name": "role", "type": "uint8"}],
     "outputs": []},
    {"type": "function", "name": "retract", "stateMutability": "nonpayable",
     "inputs": [], "outputs": []},
]


#: keccak256 of the two event signatures, `Announce(address,string,uint8)`
#: and `Retract(address)`: the first topic of each log (checked against
#: web3's own hash in `tests/test_announce.py` where web3 is installed).
ANNOUNCE_TOPIC = "899fcf807242f752af720e4112cf7a62b8be842e78bd588dabef2bc932832d58"
RETRACT_TOPIC = "c0392ea641d53ededb112fabe207edbaa320c43593559f179114094ae4b17799"

#: Shown in place of bytes that are no text and of control characters.
_UNREADABLE = "\ufffd"


def _octets(value) -> bytes:
    """A log's topic or data as bytes, from web3's `HexBytes` or an RPC's
    `0x…` string."""
    if isinstance(value, str):
        return bytes.fromhex(value[2:] if value[:2] in ("0x", "0X") else value)
    return bytes(value)


def _number(value) -> int:
    return int(value, 16) if isinstance(value, str) else int(value)


def _announce_args(data: bytes) -> tuple[str, int]:
    """`(book, role)` from an Announce log's data, the ABI encoding of
    `(string, uint8)`. Whatever cannot be read as that is an announcement
    of a book no reader can open, never an error: the log is anyone's to
    write."""
    try:
        offset, role = int.from_bytes(data[0:32], "big"), int.from_bytes(data[32:64], "big")
        if len(data) < 96 or offset > len(data) - 32:
            return _UNREADABLE, 0
        length = int.from_bytes(data[offset:offset + 32], "big")
        raw = data[offset + 32:offset + 32 + length]
        if len(raw) != length:
            return _UNREADABLE, role
    except (ValueError, OverflowError):
        return _UNREADABLE, 0
    book = raw.decode("utf-8", errors="replace")
    return "".join(_UNREADABLE if (ord(c) < 32 or 127 <= ord(c) < 160 or c in "\u2028\u2029") else c
                   for c in book), role


class ChainAnnouncements:
    """`LoopBookRegistry` on an EVM chain: the announced set is the event
    log, `msg.sender` is the owner, a transaction is the speech act.

    `web3` (the `chain` extra) is imported lazily inside each call, so the
    core stays offline-clean (B1/B2). `key` is the maker's secp256k1 key —
    the one that signs their Swarm feed — needed only to announce or
    retract; reading needs nothing but an RPC endpoint. `client` may be
    given directly (anything with web3's `eth` face) for tests and for
    embedders that already hold one.
    """

    def __init__(self, rpc_url: str, contract: str, *, key: str | None = None,
                 from_block: int = 0, client=None):
        self.rpc_url, self.contract_address = rpc_url, contract
        self._key, self._from_block, self._client = key, from_block, client

    def _web3(self):
        if self._client is None:
            try:
                from web3 import Web3
            except ImportError as exc:
                raise MissingExtra(
                    "the chain announcement channel needs web3: "
                    "pip install 'loopmarket[chain]'") from exc
            self._client = Web3(Web3.HTTPProvider(self.rpc_url))
        return self._client

    def _contract(self):
        return self._web3().eth.contract(address=self.contract_address, abi=ABI)

    @staticmethod
    def _seq(log) -> int:
        return _number(log["blockNumber"]) * 1_000_000 + _number(log["logIndex"])

    def announced(self) -> list[Announcement]:
        """The standing set, from the contract's raw logs, decoded here.

        Not through web3's event decoder: `announce(string, uint8)` emits
        whatever bytes it is given, the decoder is strict about UTF-8, and
        it decodes every log of the call at once, so one announcement whose
        `book` was the two bytes ff fe ended every `loop` reader of the
        registry for good (the event stays in the log; the 2026-11
        review's BR-5). Read as the market page reads it: a book that is
        not text is still that owner's latest announcement, of a book no
        reader can open, shown with the replacement character where bytes
        or control characters stood."""
        w3 = self._web3()
        events = []
        for log in w3.eth.get_logs({"address": self.contract_address, "fromBlock": self._from_block,
                                    "topics": [["0x" + ANNOUNCE_TOPIC, "0x" + RETRACT_TOPIC]]}):
            topics = [_octets(t) for t in log["topics"]]
            if len(topics) != 2 or len(topics[1]) != 32:
                continue                        # not an event of this contract's two
            owner = w3.to_checksum_address("0x" + topics[1][12:].hex())
            if topics[0].hex() == RETRACT_TOPIC:
                events.append((self._seq(log), owner, None))
            elif topics[0].hex() == ANNOUNCE_TOPIC:
                book, role = _announce_args(_octets(log["data"]))
                events.append((self._seq(log), owner,
                               Announcement(owner, book, {1: CLEARING, 2: REGISTER}.get(role, MAKER),
                                            self._seq(log))))
        return _latest(events)

    def _send(self, fn):
        w3 = self._web3()
        account = w3.eth.account.from_key(self._key)
        tx = fn.build_transaction({
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
        })
        signed = account.sign_transaction(tx)
        receipt = w3.eth.wait_for_transaction_receipt(
            w3.eth.send_raw_transaction(signed.raw_transaction))
        return account.address, receipt

    def announce(self, book: str, role: str = MAKER, *,
                 owner: str | None = None) -> Announcement:
        if role not in _ROLES:
            raise ValueError(f"unknown book role: {role!r}")
        if not self._key:
            raise ValueError("announcing needs the maker's key (bee_signer)")
        address, receipt = self._send(
            self._contract().functions.announce(book, _CHAIN_ROLE[role]))
        return Announcement(address, book, role, receipt["blockNumber"] * 1_000_000)

    def retract(self, *, owner: str | None = None) -> None:
        if not self._key:
            raise ValueError("retracting needs the maker's key (bee_signer)")
        self._send(self._contract().functions.retract())


class UnionAnnouncements:
    """Several channels read as one: per owner, the announcement from the
    last-listed member that has one (list the newer chain last); writes go
    to every member, so a maker moving chains announces on both with one
    command and retracts from both with one."""

    def __init__(self, members: list):
        if not members:
            raise ValueError("a union of channels needs at least one")
        self.members = list(members)

    def announced(self) -> list[Announcement]:
        standing: dict[str, Announcement] = {}
        for member in self.members:
            for ann in member.announced():
                standing[ann.owner] = ann
        return [ann for _owner, ann in sorted(standing.items())]

    def announce(self, book: str, role: str = MAKER, *,
                 owner: str | None = None) -> Announcement:
        last = None
        for member in self.members:
            last = member.announce(book, role, owner=owner)
        return last

    def retract(self, *, owner: str | None = None) -> None:
        for member in self.members:
            member.retract(owner=owner)


_MEMORY: dict[str, MemoryAnnouncements] = {}


def open_announcements(spec: str, *, key: str | None = None) -> Announcements:
    """`chain:RPC_URL@CONTRACT`, `file:PATH`, or `memory:[NAME]` (one shared
    log per name in this process); several, comma-separated, are a
    `UnionAnnouncements` (the newer chain last)."""
    specs = [s.strip() for s in spec.split(",") if s.strip()]
    if len(specs) > 1:
        return UnionAnnouncements([open_announcements(s, key=key) for s in specs])
    if spec.startswith("chain:"):
        rpc, _, contract = spec[6:].rpartition("@")
        if not rpc or not contract:
            raise ValueError(f"{spec}: a chain registry is chain:RPC_URL@CONTRACT")
        return ChainAnnouncements(rpc, contract, key=key)
    if spec.startswith("file:"):
        return MemoryAnnouncements(os.path.abspath(os.path.expanduser(spec[5:])))
    if spec.startswith("memory:"):
        return _MEMORY.setdefault(spec[7:], MemoryAnnouncements())
    raise ValueError(
        f"{spec}: a registry is chain:RPC_URL@CONTRACT, file:PATH or memory:[NAME]")
