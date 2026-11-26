"""The announcement channel (announce.py, 2026-09-14): a book becomes
discoverable by one announcement, latest per owner, with retractions; the
aggregator folds exactly the announced set; a reader audits any manifest
against the same set alone — a never-folded book is an omission with a
proof, like a dropped record. GSOC was dropped the same day: the chain is
what a censored announcement would be detected against, so the chain is
the channel."""


import importlib

import pytest
from recordstore import MemoryBytesStore, RecordStore, verify_proof

from loopmarket import OfferRegistry, Thing, TimeWindow, give, want
from loopmarket.announce import (
    ANNOUNCE_TOPIC, CLEARING, MAKER, RETRACT_TOPIC, ChainAnnouncements, MemoryAnnouncements,
    open_announcements,
)
from loopmarket.federation import Aggregator, audit_manifest

NOW = 5_000
V = dict(valid=TimeWindow(0, 1_000_000))


def _books(blobs):
    books = {}
    for owner, offers in {
        "amara": [give("amara", Thing(("g1",)), 100, **V), want("amara", Thing(("g3",)), 104, **V)],
        "bruno": [give("bruno", Thing(("g2",)), 50, **V), want("bruno", Thing(("g1",)), 52, **V)],
        "chen": [give("chen", Thing(("g3",)), 80, **V), want("chen", Thing(("g2",)), 83, **V)],
    }.items():
        reg = OfferRegistry(RecordStore(blobs))
        reg.publish_many(offers); reg.commit()
        books[owner] = reg
    return books


def test_latest_per_owner_and_retractions(tmp_path):
    for channel in (MemoryAnnouncements(), MemoryAnnouncements(str(tmp_path / "log"))):
        channel.announce("swarm:book-a", owner="0xA")
        channel.announce("rs:/b", owner="B")
        channel.announce("swarm:book-a2", owner="0xA")          # replaces
        channel.retract(owner="B")
        standing = channel.announced()
        assert [(a.owner, a.book, a.role) for a in standing] == [("0xA", "swarm:book-a2", MAKER)]
        assert standing[0].spec() == "swarm:book-a2@0xA"       # the owner comes from the channel
        channel.announce("rs:/b", CLEARING, owner="B")
        assert [a.spec() for a in channel.announced()] == ["swarm:book-a2@0xA", "rs:/b"]
        with pytest.raises(ValueError):
            channel.announce("rs:/c", "auditor", owner="C")
        with pytest.raises(ValueError):
            channel.announce("rs:/c")
    # the file channel is shared by every session that names it
    second = open_announcements(f"file:{tmp_path / 'log'}")
    assert [a.owner for a in second.announced()] == ["0xA", "B"]
    assert open_announcements("memory:x") is open_announcements("memory:x")
    with pytest.raises(ValueError):
        open_announcements("gsoc:whatever")


def test_the_aggregator_folds_exactly_the_announced_set():
    blobs = MemoryBytesStore()
    books = _books(blobs)
    channel = MemoryAnnouncements()
    for owner in ("amara", "bruno", "chen"):
        channel.announce(f"book:{owner}", owner=owner)
    agg = Aggregator(lambda: RecordStore(blobs), aggregator_id="a")
    opened = agg.subscribe(channel, lambda spec: books[spec[5:]].store)
    assert [a.owner for a in opened] == ["amara", "bruno", "chen"]
    first = agg.fold()
    assert set(OfferRegistry(RecordStore.at(first.book_root, blobs)).offers()) and \
        len(list(OfferRegistry(RecordStore.at(first.book_root, blobs)).offers())) == 6
    # a retraction drops the book at the next subscribe; an unreachable one is skipped
    channel.retract(owner="chen")
    channel.announce("book:nowhere", owner="dora")
    opened = agg.subscribe(channel, lambda spec: books[spec[5:]].store)
    assert [a.owner for a in opened] == ["amara", "bruno"]
    second = agg.fold()
    assert len(list(OfferRegistry(RecordStore.at(second.book_root, blobs)).offers())) == 4
    # any other subscriber to the same channel lands on the same root
    other = Aggregator(lambda: RecordStore(blobs), aggregator_id="b")
    other.subscribe(channel, lambda spec: books[spec[5:]].store)
    assert other.fold().book_root == second.book_root


def test_a_never_folded_book_is_an_omission_with_a_proof():
    """The check that replaces comparing aggregators with each other: the
    channel's standing set against one manifest's announcement set."""
    blobs = MemoryBytesStore()
    books = _books(blobs)
    channel = MemoryAnnouncements()
    for owner in ("amara", "bruno", "chen"):
        channel.announce(f"book:{owner}", owner=owner)
    censor = Aggregator(lambda: RecordStore(blobs), aggregator_id="censor")
    censor.announce("amara", books["amara"].store)
    censor.announce("bruno", books["bruno"].store)     # chen left out entirely
    manifest = censor.fold()
    omissions = audit_manifest(manifest, blobs, expected=channel.announced())
    assert [(o.owner, o.key) for o in omissions] == [("chen", "announce/chen")]
    assert verify_proof(omissions[0].proof, manifest.announcement_root)
    honest = Aggregator(lambda: RecordStore(blobs), aggregator_id="honest")
    honest.subscribe(channel, lambda spec: books[spec[5:]].store)
    assert audit_manifest(honest.fold(), blobs, expected=channel.announced()) == []


def _word(n: int) -> bytes:
    return n.to_bytes(32, "big")


def _announce_log(owner: bytes, book: bytes, role: int, block: int, index: int, *, hexed=False) -> dict:
    """An Announce log as a node returns it: the event's topic, the owner
    in the second topic, and `(string book, uint8 role)` ABI-encoded as the
    data. `book` is bytes because the contract emits whatever it is given.
    `hexed`: as a plain JSON-RPC client hands it over, in `0x` strings."""
    data = _word(64) + _word(role) + _word(len(book)) + book + b"\x00" * (-len(book) % 32)
    topics = [bytes.fromhex(ANNOUNCE_TOPIC), bytes(12) + owner]
    if hexed:
        return {"topics": ["0x" + t.hex() for t in topics], "data": "0x" + data.hex(),
                "blockNumber": hex(block), "logIndex": hex(index)}
    return {"topics": topics, "data": data, "blockNumber": block, "logIndex": index}


def _retract_log(owner: bytes, block: int, index: int) -> dict:
    return {"topics": [bytes.fromhex(RETRACT_TOPIC), bytes(12) + owner], "data": b"",
            "blockNumber": block, "logIndex": index}


class _FakeEth:
    def __init__(self, logs):
        self._logs = logs

    def get_logs(self, query):
        assert query["address"] == "0xC0"
        assert query["topics"] == [["0x" + ANNOUNCE_TOPIC, "0x" + RETRACT_TOPIC]]
        number = lambda v: int(v, 16) if isinstance(v, str) else v  # noqa: E731
        return [l for l in self._logs if number(l["blockNumber"]) >= query["fromBlock"]]


class _FakeWeb3:
    """web3's face as far as reading goes: raw logs, and an address in the
    one spelling the rest of the code compares (here, as given)."""

    def __init__(self, logs):
        self.eth = _FakeEth(logs)

    @staticmethod
    def to_checksum_address(text):
        return text


A, B, C = (bytes([n]) * 20 for n in (0xAA, 0xBB, 0xCC))
OWNER = {key: "0x" + key.hex() for key in (A, B, C)}


def test_chain_logs_decode_to_the_standing_set():
    """The chain backend against a client with web3's face: block number and
    log index order the events, `msg.sender` is the owner, role 1 is a
    clearing book, a retraction ends an announcement. Logs in `0x` strings,
    as a bare JSON-RPC client returns them, read the same."""
    logs = [_announce_log(A, b"swarm:a1", 0, 10, 0), _announce_log(B, b"swarm:b", 1, 10, 1),
            _announce_log(A, b"swarm:a2", 0, 12, 0, hexed=True), _retract_log(A, 11, 0)]
    chain = ChainAnnouncements("http://rpc", "0xC0", client=_FakeWeb3(logs))
    standing = chain.announced()
    assert [(a.owner, a.book, a.role) for a in standing] == \
        [(OWNER[A], "swarm:a2", MAKER), (OWNER[B], "swarm:b", CLEARING)]
    assert standing[0].spec() == f"swarm:a2@{OWNER[A]}"
    assert [a.owner for a in ChainAnnouncements("http://rpc", "0xC0", from_block=11,
                                                client=_FakeWeb3(logs)).announced()] == [OWNER[A]]
    with pytest.raises(ValueError):
        chain.announce("swarm:x")                          # no key
    # without web3 installed the real client fails closed with the pip hint
    bare = ChainAnnouncements("http://rpc", "0xC0")
    try:
        importlib.import_module("web3")
    except ImportError:
        with pytest.raises(RuntimeError, match=r"loopmarket\[chain\]"):
            bare.announced()
    spec = open_announcements("chain:http://rpc:8545@0xC0")
    assert isinstance(spec, ChainAnnouncements) and spec.rpc_url == "http://rpc:8545" \
        and spec.contract_address == "0xC0"


def test_an_announcement_that_is_no_text_stops_no_reader():
    """The 2026-11 review's BR-5. `announce(string, uint8)` emits whatever
    bytes it is given, and web3's decoder, strict about UTF-8, decoded
    every log of the call at once: one announcement whose book was the two
    bytes ff fe raised out of `announced()` for every reader of the
    registry, and the event stays in the log. Decoded here, as the market
    page decodes it: that owner's latest announcement is of a book nobody
    can open, the others stand, and neither bytes that are no text, nor a
    control character, nor data that is not the encoding at all reaches
    the listing."""
    logs = [_announce_log(A, b"swarm:loop-aaaaaaaa", 0, 100, 0), _announce_log(B, b"swarm:loop-bbbbbbbb", 0, 101, 0),
            _announce_log(C, b"\xff\xfe", 0, 102, 0)]
    standing = ChainAnnouncements("http://rpc", "0xC0", client=_FakeWeb3(logs)).announced()
    assert [(a.owner, a.book) for a in standing] == [
        (OWNER[A], "swarm:loop-aaaaaaaa"), (OWNER[B], "swarm:loop-bbbbbbbb"), (OWNER[C], "\ufffd\ufffd")]
    # the same owner's later announcements: a line of its own for the listing, and no encoding at all
    forged = b"swarm:x\n0xAAAA swarm:loop-aaaaaaaa maker\x1b[2K"
    truncated = dict(_announce_log(B, b"swarm:b2", 0, 104, 0), data=_word(64) + _word(0) + _word(500) + b"swarm")
    empty = dict(_announce_log(C, b"", 0, 105, 0), data=b"")
    odd = {"topics": [bytes.fromhex(ANNOUNCE_TOPIC)], "data": b"", "blockNumber": 106, "logIndex": 0}
    later = logs + [_announce_log(A, forged, 0, 103, 0), truncated, empty, odd]
    standing = ChainAnnouncements("http://rpc", "0xC0", client=_FakeWeb3(later)).announced()
    books = {a.owner: a.book for a in standing}
    assert books[OWNER[A]] == "swarm:x\ufffd0xAAAA swarm:loop-aaaaaaaa maker\ufffd[2K"
    assert books[OWNER[B]] == "\ufffd" and books[OWNER[C]] == "\ufffd"
    assert all("\n" not in book and "\x1b" not in book for book in books.values())


def test_the_event_topics_and_the_decoding_are_web3s():
    """Where web3 is installed (the `chain` extra): the two topics are the
    hashes of the event signatures, and a log encoded by eth_abi reads back
    to what was announced, through a real `Web3` object asked for raw
    logs."""
    web3 = pytest.importorskip("web3")
    eth_abi = pytest.importorskip("eth_abi")
    from web3 import Web3
    assert Web3.keccak(text="Announce(address,string,uint8)").hex().removeprefix("0x") == ANNOUNCE_TOPIC
    assert Web3.keccak(text="Retract(address)").hex().removeprefix("0x") == RETRACT_TOPIC
    contract = "0xD4379E494a488411D964BebDb210C0bf628d97af"
    owner = bytes.fromhex("e2bfb7579ed1be00c2a471f35a39003c997fea8f")
    w3 = Web3()                                            # no provider is ever asked

    def get_logs(query):
        assert query["address"] == contract
        return [web3.datastructures.AttributeDict({
            "topics": [Web3.to_bytes(hexstr=ANNOUNCE_TOPIC), bytes(12) + owner],
            "data": eth_abi.encode(["string", "uint8"], ["swarm:loop-e2bfb757", 0]),
            "blockNumber": 7, "logIndex": 3})]
    w3.eth.get_logs = get_logs
    (ann,) = ChainAnnouncements("", contract, client=w3).announced()
    assert (ann.owner, ann.book, ann.role) == (Web3.to_checksum_address("0x" + owner.hex()), "swarm:loop-e2bfb757", MAKER)
    assert ann.owner == "0xE2bFB7579ed1Be00c2A471f35a39003c997FeA8f"


def test_several_channels_read_as_one_the_newer_listed_last():
    """A chain move is a setting: makers announce on both channels with one
    command, readers watching both see one set, and where an owner stands
    on both the last-listed channel wins."""
    from loopmarket.announce import UnionAnnouncements
    old, new = MemoryAnnouncements(), MemoryAnnouncements()
    old.announce("swarm:a-old", owner="0xA")
    old.announce("swarm:b", owner="0xB")
    new.announce("swarm:a-new", owner="0xA")
    union = UnionAnnouncements([old, new])
    assert [(a.owner, a.book) for a in union.announced()] == [("0xA", "swarm:a-new"), ("0xB", "swarm:b")]
    union.announce("swarm:c", owner="0xC")                 # written to both
    assert [a.owner for a in old.announced()] == ["0xA", "0xB", "0xC"]
    assert [a.owner for a in new.announced()] == ["0xA", "0xC"]
    union.retract(owner="0xA")                             # from both
    assert [a.owner for a in union.announced()] == ["0xB", "0xC"]
    both = open_announcements("memory:u1, memory:u2")
    assert isinstance(both, UnionAnnouncements) and len(both.members) == 2
    with pytest.raises(ValueError):
        UnionAnnouncements([])
