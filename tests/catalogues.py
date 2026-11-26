"""Catalogues for tests whose offers carry pins. An offer is matched and
cleared only under the catalogue root it pins (question 57, decided by
Peter 2026-11-27), so a test that pins its offers builds a catalogue with a
committed root and pins them to that."""

from recordstore import MemoryBytesStore, RecordStore

from loopmarket import Ontology


def pinned(edges: dict) -> Ontology:
    """`edges` (category -> its parents) as a catalogue with a committed
    root: equal edges, equal root, whichever test builds it."""
    cat = Ontology.persistent(RecordStore(MemoryBytesStore()))
    cat.load(edges)
    assert cat.commit()
    return cat
