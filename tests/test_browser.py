"""loopmarket.browser, the page's Python, driven through a fake of the
page's JavaScript blob store (docs/plans/BROWSER.md). The real page runs
it under Pyodide; browser/check.py runs that against a Bee node."""

import json

import pytest
from recordstore import MemoryBytesStore, RecordStore

from loopmarket import OfferRegistry, Thing, TimeWindow, give, want
from loopmarket.browser import MarketPage

NOW = 1_700_000_000
W = dict(valid=TimeWindow(NOW - 1, NOW + 30 * 86_400))


@pytest.fixture(autouse=True)
def nobodys_home(tmp_path, monkeypatch):
    """The page has no configuration of its own. `MakerBook.prepare` makes
    an offer with loop's own code, which reads the settings: read from the
    developer's `~/.loopmarket/config`, a default bond or validity there
    decided whether these tests pass."""
    monkeypatch.setenv("LOOP_HOME", str(tmp_path / "loop-home"))
    monkeypatch.setenv("ONTODAG_HOME", str(tmp_path / "odag-home"))


class Promise:
    def __init__(self, value):
        self.value = value


def bridge(promise):
    assert isinstance(promise, Promise), "not through the async boundary"
    return promise.value


class PageBlobs:
    """The page's BlobStore (browser/swarm.js): download, downloadMany; a
    blob it cannot produce is a rejection."""

    def __init__(self, blobs):
        self.blobs = blobs

    def download(self, ref):
        if ref not in self.blobs.blobs:
            raise RuntimeError(f"chunk {ref} is not retrievable")
        return Promise(self.blobs.blobs[ref])

    def downloadMany(self, refs):
        return Promise([self.download(r).value for r in refs])


def book(blobs, offers):
    reg = OfferRegistry(RecordStore(blobs))
    reg.publish_many(offers)
    return reg.commit()


def market():
    blobs = MemoryBytesStore()
    roots = {
        "amara": book(blobs, [give("amara", Thing(("piano-lesson",), unit="course"), 100, nonce=1, **W),
                              want("amara", Thing(("vegetable-box",), unit="course"), 104, nonce=2, **W)]),
        "bruno": book(blobs, [give("bruno", Thing(("vegetable-box",), unit="course"), 50, nonce=3, **W)]),
        # a forged offer: "amara" sells cheap, says mallory, with no signature
        "mallory": book(blobs, [give("amara", Thing(("piano-lesson",), unit="course"), 1, nonce=666, **W),
                                give("mallory", Thing(("bicycle",), unit="course"), 9, nonce=7, **W)]),
    }
    books = [{"owner": o, "book": f"swarm:{o}-book", "role": "maker", "root": r} for o, r in roots.items()]
    books.append({"owner": "clara", "book": "swarm:clearing", "role": "clearing", "root": roots["bruno"]})
    books.append({"owner": "dora", "book": "swarm:dora-book", "role": "maker", "root": None,
                  "why": "its feed has no update"})
    return MarketPage(PageBlobs(blobs), bridge=bridge), books


def test_the_page_folds_the_maker_books_and_lists_their_offers():
    page, books = market()
    folded = json.loads(page.fold(json.dumps(books)))
    by_owner = {b["owner"]: b for b in folded["books"]}
    assert [o for o, b in by_owner.items() if b["folded"]] == ["amara", "bruno", "mallory"]
    assert by_owner["amara"]["offers"] == 2
    assert "clearing book" in by_owner["clara"]["why"]
    assert by_owner["dora"]["why"] == "its feed has no update"
    rows = json.loads(page.offers(now=NOW))["rows"]
    assert sorted((r[1], r[2], r[4]) for r in rows) == [
        ("give", "amara", "piano-lesson"), ("give", "bruno", "vegetable-box"),
        ("give", "mallory", "bicycle"), ("want", "amara", "vegetable-box")]


def test_a_forged_offer_is_rejected_and_named():
    page, books = market()
    folded = json.loads(page.fold(json.dumps(books)))
    assert [(r["owner"], r["reason"]) for r in folded["rejections"]] == [
        ("mallory", "foreign maker without valid signature")]
    rows = json.loads(page.offers(now=NOW))["rows"]
    assert not any(r[2] == "amara" and r[5] == "1" for r in rows)


def test_a_book_that_holds_one_node_at_many_places_is_left_out(one_node_book):
    """Question 55: the page asks the same of a book before copying it, and
    says why it left one out."""
    page, books = market()
    books.append({"owner": "mallet", "book": "swarm:mallet-book", "role": "maker",
                  "root": one_node_book(page._source._js.blobs)})
    folded = json.loads(page.fold(json.dumps(books)))
    by_owner = {b["owner"]: b for b in folded["books"]}
    assert not by_owner["mallet"]["folded"] and by_owner["mallet"]["why"] == "holds one trie node at two places"
    assert [o for o, b in by_owner.items() if b["folded"]] == ["amara", "bruno", "mallory"]
    assert len(json.loads(page.offers(now=NOW))["rows"]) == 4


def test_one_book_that_does_not_read_is_left_out_and_the_rest_folded():
    """The 2026-11 review's BR-1 and BR-2. The page copied each announced
    book before the aggregator saw it, with no guard, and counted its
    offers by parsing them: one book whose root is not on Swarm (anyone
    can announce one; a maker's postage runs out), one blob that is no
    book, or one record the schema refuses raised out of the fold, and the
    page showed no market to anyone. Such a book is listed as not folded,
    with why; a refused record is one rejection; the rest is folded."""
    page, books = market()
    blobs = page._source._js.blobs
    gone = {"owner": "gone", "book": "swarm:gone-book", "role": "maker", "root": "ee" * 32}
    junk = {"owner": "junk", "book": "swarm:junk-book", "role": "maker", "root": blobs.put(b"\xff\xfe no book")}
    refused = OfferRegistry(RecordStore(blobs))
    refused.publish(give("zed", Thing(("bicycle",), unit="course"), 9, nonce=8, **W))
    refused.store.put("offer/" + "00" * 32, {"v": 99})
    zed = {"owner": "zed", "book": "swarm:zed-book", "role": "maker", "root": refused.commit()}
    folded = json.loads(page.fold(json.dumps(books + [gone, junk, zed])))
    by_owner = {b["owner"]: b for b in folded["books"]}
    assert [o for o, b in by_owner.items() if b["folded"]] == ["amara", "bruno", "mallory", "zed"]
    assert "could not be read" in by_owner["gone"]["why"] and "could not be read" in by_owner["junk"]["why"]
    assert by_owner["zed"]["offers"] == 2                                 # two records under offer/
    assert ("zed", "unreadable offer record") in {(r["owner"], r["reason"]) for r in folded["rejections"]}
    rows = json.loads(page.offers(now=NOW))["rows"]
    assert len(rows) == 5 and ("give", "zed", "bicycle") in {(r[1], r[2], r[4]) for r in rows}


def test_offers_filter_by_text():
    page, books = market()
    page.fold(json.dumps(books))
    rows = json.loads(page.offers("vegetable", now=NOW))["rows"]
    assert {(r[1], r[2]) for r in rows} == {("give", "bruno"), ("want", "amara")}
    assert json.loads(page.offers(now=NOW))["columns"][:3] == ["id", "side", "maker"]


def test_an_unreachable_book_is_an_error_not_an_empty_book():
    page, books = market()
    page._source._js.blobs = MemoryBytesStore()            # every blob gone
    try:
        page.fold(json.dumps(books))
    except Exception as e:                                   # noqa: BLE001
        assert not isinstance(e, KeyError)
    else:
        raise AssertionError("a fold over unreachable books answered")


# Saved searches (BROWSER.md §5b): the person's own, in a local file.

_CATALOGUE = []


def searching_market():
    """The market, folded, with the default catalogue built once per run."""
    page, books = market()
    page.fold(json.dumps(books))
    if not _CATALOGUE:
        _CATALOGUE.append(page.catalogue())
    page._catalogue = _CATALOGUE[0]
    return page


def test_the_page_builds_the_catalogue_loop_setup_stores(tmp_path):
    import ontodag
    from ontodag import native

    from loopmarket.cli.setup import build_catalogue
    page = searching_market()
    spec = f"rs:{tmp_path / 'cat'}"
    build_catalogue(spec)
    assert native.dumps(page.catalogue().dag) == native.dumps(ontodag.open(spec).dag)


def test_a_search_is_loop_offers_with_categories():
    page = searching_market()
    rows = json.loads(page.search("lesson", now=NOW))["rows"]
    assert [(r[1], r[2], r[4]) for r in rows] == [("give", "amara", "piano-lesson")]
    assert json.loads(page.search("vehicle", now=NOW))["rows"][0][4] == "bicycle"


def test_a_category_the_catalogue_does_not_know_is_an_error():
    page = searching_market()
    assert "not in the catalogue: durian-pastry" in json.loads(
        page.search("lesson durian-pastry", now=NOW))["error"]
    assert "error" in json.loads(page.search("  ", now=NOW))


def test_saved_searches_mark_what_is_new_until_seen():
    from loopmarket.browser import SavedSearches
    page = searching_market()
    saved = SavedSearches(name="mine.json")
    saved.add("lessons", "lesson")
    saved.add("rides", "vehicle")
    saved.add("nonsense", "durian-pastry")
    results = {r["name"]: r for r in json.loads(saved.run(page, now=NOW))["results"]}
    assert len(results["lessons"]["new"]) == 1
    assert len(results["rides"]["new"]) == 1           # mallory's bicycle
    assert "not in the catalogue" in results["nonsense"]["error"]
    saved.mark_seen("rides", json.dumps(results["rides"]["new"]))
    again = {r["name"]: r for r in json.loads(saved.run(page, now=NOW))["results"]}
    assert again["rides"]["new"] == [] and len(again["rides"]["rows"]) == 1
    assert len(again["lessons"]["new"]) == 1
    saved.add("rides", "vehicle geo(41.8..42,12.4..12.6)")   # changed: seen again from scratch
    assert saved.searches[1]["seen"] == []


def test_saved_searches_round_trip_their_file_and_refuse_another():
    import pytest

    from loopmarket.browser import SavedSearches
    saved = SavedSearches()
    saved.add("lessons", "lesson")
    saved.mark_seen("lessons", json.dumps(["abc123"]))
    assert json.loads(saved.summary())["changed"]
    text = saved.text()
    assert not json.loads(saved.saved("mine.json"))["changed"]
    again = SavedSearches.from_text(text, "mine.json")
    assert again.searches == saved.searches and again.text() == text
    with pytest.raises(ValueError, match="not a file of saved searches"):
        SavedSearches.from_text('{"format": "something else"}', "other.json")
    saved.remove("lessons")
    assert json.loads(saved.summary())["searches"] == []


# Retry mode (ontodag BROWSER.md §15): where Python cannot wait on Swarm
# (Pyodide on iOS), the page fetches what a fold needed and folds again.

class RetryBlobs:
    """The page's BlobStore in retry mode: `cached` answers from what was
    fetched, `fetch` is the page's await between runs."""

    def __init__(self, blobs):
        self.blobs = blobs.blobs
        self.held = {}

    def cached(self, ref):
        return self.held.get(str(ref))

    def fetch(self, refs):
        for r in refs:
            self.held[r] = self.blobs[r]


def test_a_file_that_is_no_list_of_saved_searches_says_so():
    # Any file a person picks: each of these raised KeyError or TypeError
    # past the page's `except ValueError`, so Open did nothing and said
    # nothing (the review's BR-12).
    from loopmarket.browser import SavedSearches
    fmt = SavedSearches.FORMAT
    for searches in ([{}], "abc", [5], [{"name": "a"}], [{"name": 1, "categories": "x"}],
                     [{"name": "a", "categories": "x", "seen": 5}],
                     [{"name": "a", "categories": "x", "seen": [1]}]):
        with pytest.raises(ValueError):
            SavedSearches.from_text(json.dumps({"format": fmt, "searches": searches}), "mine.json")
    for text in ("", "{", "[]", "5", json.dumps({"format": "another"})):
        with pytest.raises(ValueError, match="mine.json is not a file of saved searches"):
            SavedSearches.from_text(text, "mine.json")
    kept = SavedSearches.from_text(json.dumps({"format": fmt, "searches": [
        {"name": "a", "categories": "lesson"}, {"name": "b", "categories": "apple", "seen": ["ab12"]}]}))
    assert [(s["name"], s["seen"]) for s in kept.searches] == [("a", []), ("b", ["ab12"])]


def test_a_fold_by_retrying_equals_the_waiting_fold():
    from ontodag.browser import RETRY, NeedBlobs
    waiting, books = market()
    want = json.loads(waiting.fold(json.dumps(books)))
    js = RetryBlobs(waiting._source._js.blobs)
    page = MarketPage(js, bridge=RETRY)
    for runs in range(1, len(js.blobs) + 2):
        try:
            got = json.loads(page.fold(json.dumps(books)))
            break
        except NeedBlobs as need:
            js.fetch(need.refs)
    else:
        raise AssertionError("the fold kept needing blobs")
    assert got == want
    assert json.loads(page.offers(now=NOW)) == json.loads(waiting.offers(now=NOW))
    assert runs <= len(js.held) + 1


def test_the_pages_catalogue_pins_the_root_loop_setup_stores(tmp_path):
    # Equal knowledge, equal root: the page's catalogue, committed over a
    # memory store, pins what `loop setup`'s rs: catalogue pins, so offers
    # made in the page match offers made with `loop`.
    import ontodag

    from loopmarket.cli.setup import build_catalogue
    from loopmarket.ontology import Ontology
    page = searching_market()
    spec = f"rs:{tmp_path / 'cat'}"
    root = build_catalogue(spec)
    assert page.catalogue().root == root == Ontology(ontodag.open(spec).dag).root


# The maker's book (BROWSER.md §3, §5b): offers made from lines as `loop give`
# and `loop want` make them, signed with the maker's key, published at once.

_MAKER_KEY = "11" * 32


def maker_book(catalogue=None):
    pytest.importorskip("coincurve")
    from loopmarket.browser import MakerBook
    from loopmarket.ontology import Ontology
    from loopmarket.sigs import maker_address
    from tests.test_cli import CATALOGUE
    catalogue = catalogue or Ontology().load(dict(CATALOGUE))
    return MakerBook(maker_address(_MAKER_KEY), catalogue, now=NOW)


def signed_publish(book, line, feed_root, blobs):
    """Prepare, sign, publish, and the feed reads the new root back."""
    from loopmarket.sigs import sign_offer
    prepared = json.loads(book.prepare(line))
    assert "error" not in prepared, prepared
    offer = book._pending[prepared["id"]]
    answer = json.loads(book.publish(prepared["id"], sign_offer(offer, _MAKER_KEY), feed_root, blobs))
    assert "error" not in json.loads(book.confirm(answer["root"]))
    return prepared, answer


def test_an_offer_is_made_signed_and_published_into_the_book():
    from loopmarket.sigs import verify_offer_sig
    book, blobs = maker_book(), MemoryBytesStore()
    prepared, answer = signed_publish(book, "give piano-lesson 30", None, blobs)
    assert "give     piano-lesson" in prepared["block"]
    assert answer["id"] == prepared["id"]
    published = OfferRegistry(RecordStore.at(answer["root"], blobs))
    offer = published.get(answer["id"])
    assert offer.maker == book.maker
    assert verify_offer_sig(offer, published.signature(answer["id"]))
    assert [r[0] for r in answer["mine"]["rows"]] == [answer["id"][:12]]


def test_a_publish_keeps_what_another_device_published():
    book, blobs = maker_book(), MemoryBytesStore()
    _p, first = signed_publish(book, "give piano-lesson 30", None, blobs)
    elsewhere = maker_book()          # the same key on another device, not told
    _p, second = signed_publish(elsewhere, "want apple 9", first["root"], blobs)
    _p, third = signed_publish(book, "give bicycle-repair 40", second["root"], blobs)
    kinds = sorted(r[4] for r in third["mine"]["rows"])
    assert kinds == ["apple", "bicycle-repair", "piano-lesson"]


def test_withdrawing_is_a_published_record_and_once():
    book, blobs = maker_book(), MemoryBytesStore()
    prepared, answer = signed_publish(book, "give piano-lesson 30", None, blobs)
    gone = json.loads(book.withdraw(prepared["id"], answer["root"], blobs))
    assert gone["withdrawn"] == prepared["id"] and gone["mine"]["rows"] == []
    assert OfferRegistry(RecordStore.at(gone["root"], blobs)).is_withdrawn(prepared["id"])
    assert "already withdrawn" in json.loads(book.withdraw(prepared["id"], gone["root"], blobs))["error"]


def test_a_change_is_the_makers_book_only_once_its_feed_reads_back():
    # The page uploads what `publish` staged and then moves the feed, and
    # either can fail (blobs not retrievable yet, a prompt declined). Until
    # the feed reads back the root nothing is taken: the prepared offer can
    # be published again, and the next line's price memory reads the book
    # the feed holds, not an offer nobody can see (the review's BR-6).
    from loopmarket.sigs import sign_offer
    book, blobs = maker_book(), MemoryBytesStore()
    prepared = json.loads(book.prepare("give piano-lesson 30"))
    signature = sign_offer(book._pending[prepared["id"]], _MAKER_KEY)
    first = json.loads(book.publish(prepared["id"], signature, None, blobs))
    # ... and the upload fails: the feed is where it was
    assert list(book.book.offers(include_filled=True)) == []
    assert "error" in json.loads(book.prepare("give piano-lesson"))       # no price of its own to reuse
    again = json.loads(book.publish(prepared["id"], signature, None, blobs))
    assert again["root"] == first["root"] and again["id"] == prepared["id"]
    assert "no change is waiting" in json.loads(book.confirm("ab" * 32))["error"]
    taken = json.loads(book.confirm(again["root"]))
    assert [r[0] for r in taken["mine"]["rows"]] == [prepared["id"][:12]]
    assert book.book.get(prepared["id"]).maker == book.maker
    assert "not prepared" in json.loads(book.publish(prepared["id"], signature, again["root"], blobs))["error"]
    assert "no change is waiting" in json.loads(book.confirm(again["root"]))["error"]     # once
    assert "error" not in json.loads(book.prepare("give piano-lesson"))   # the published price, now
    # a withdrawal the same way
    gone = json.loads(book.withdraw(prepared["id"], again["root"], blobs))
    assert not book.book.is_withdrawn(prepared["id"])
    assert "error" not in json.loads(book.confirm(gone["root"]))
    assert book.book.is_withdrawn(prepared["id"])


def test_the_block_to_approve_carries_the_notes_loop_prints():
    # `loop give` prints a reused price as a note and refuses it in a batch
    # nobody watches; the page showed the block without it, so a person
    # approved a price they never typed, unmarked (the review's BR-11).
    book, blobs = maker_book(), MemoryBytesStore()
    first, answer = signed_publish(book, "give piano-lesson 30", None, blobs)
    assert first["notes"] == [] and "note" not in first["block"]
    again = json.loads(book.prepare("give piano-lesson"))
    assert len(again["notes"]) == 1 and "price 30 reused" in again["notes"][0], again
    assert again["block"].splitlines()[-1] == f"  note     {again['notes'][0]}"
    assert answer["id"][:12] in again["notes"][0]


def test_a_signature_is_checked_by_whoever_recovers_it():
    # In the page loop's signer does not install; the page's JavaScript
    # recovers the address, and a signature that is not the maker's is
    # still refused before anything is stored.
    from loopmarket.browser import MakerBook
    from loopmarket.ontology import Ontology
    from tests.test_cli import CATALOGUE
    maker = "0x" + "33" * 20
    for recovered, published in ((maker, True), ("0x" + "44" * 20, False)):
        book = MakerBook(maker, Ontology().load(dict(CATALOGUE)), now=NOW, recover=lambda oid, sig: recovered)
        prepared = json.loads(book.prepare("give piano-lesson 30"))
        answer = json.loads(book.publish(prepared["id"], "0x" + "00" * 65, None, MemoryBytesStore()))
        assert ("root" in answer) == published, answer
        if not published:
            assert "does not recover to the offer's maker" in answer["error"]


def test_what_cannot_be_published_says_why():
    book, blobs = maker_book(), MemoryBytesStore()
    assert "unknown category" in json.loads(book.prepare("give nonsense-thing 5"))["error"]
    assert "not prepared" in json.loads(book.publish("ab" * 32, "0x00", None, blobs))["error"]
    stranger_book = MemoryBytesStore()
    reg = OfferRegistry(RecordStore(stranger_book))
    oid = reg.publish(give("0x" + "22" * 20, Thing(("piano-lesson",)), 10, nonce=1, **W))
    root = reg.commit()
    assert "not yours" in json.loads(book.withdraw(oid, root, stranger_book))["error"]


def test_an_offer_made_in_the_page_meets_one_made_with_loop():
    # Under the default catalogue both pin one root; matching refuses mixed
    # or different pins, so this is what lets page and laptop trade.
    from loopmarket.matching import check_match
    page = searching_market()
    catalogue = page.catalogue()
    book, blobs = maker_book(catalogue), MemoryBytesStore()
    prepared, _answer = signed_publish(book, "give piano-lesson 30", None, blobs)
    made_here = book.book.get(prepared["id"])
    assert made_here.ontology_root == catalogue.root != ""
    theirs = want("0x" + "22" * 20, Thing(("lesson",)), 35, nonce=2,
                  valid=TimeWindow(NOW - 1, NOW + 30 * 86_400), **catalogue.pins)
    assert check_match(made_here, theirs, catalogue, now=NOW) is not None
