"""The counterparty gate, the dentist case in memory (R4, 2026-09-29;
`docs/plans/counterparty-gate.md` §4, plan D7). A patient's want requires a
licensed dentist: a statement of `dentist-licensed`, attested, reaching the
chamber as trust root, its registers no older than a day, valid through the
appointment, backed by a deposit whose free share covers her floor; and a
resolver she accepts. The dentist presents an attested statement in his own
book (R2), the attester's and the chamber's registers are pinned (R3a).
The licensed case solves and clears; revoked, suspended, expired before the
appointment, unaccredited, a silent or stale register, a floor not free, an
unpinned register on the path and an unaccepted resolver are each refused,
the failing steps listed (plan E4).

Here the dentist is his own maker (the solo form; a practice attesting for
its dentists is the same statement with the practice as subject, the
person at the door bound by R7's witness)."""

import pytest
from ontodag import OntoDAG
from recordstore import MemoryBytesStore, RecordStore

from loopmarket import (
    Accept, Acceptance, Bond, Credential, BookClearing, OfferRegistry, Ontology, Requires, SolverAgent,
    Statement, Thing, TimeWindow, give, want,
)
from loopmarket.clearing import LoopProposal
from loopmarket.gate import CounterpartyGate
from loopmarket.graph import Loop
from loopmarket.matching import Match, check_match
from loopmarket.register import Register

NOW = 1_790_000_000
T = "2026-10-01T10:00:00Z..2026-10-01T11:00:00Z"
WINDOW = (1_790_848_800, 1_790_852_400)
SPANS = {T: WINDOW}
D, P = "0x" + "d0" * 20, "0x" + "a0" * 20           # the dentist, the patient
ATTESTER, CHAMBER, JUDGE = "0x" + "a7" * 20, "0x" + "c4" * 20, "0x" + "77" * 20
EUR = Acceptance(("stablecoin-eur",), "EUR", 1)
V = dict(valid=TimeWindow(NOW - 10, NOW + 30 * 86_400))


def _cat():
    cat = Ontology(OntoDAG())
    cat.declare_handover(["geo", "time"])
    cat.load({"dentistry": [], "lesson": [], "licence": [], "dentist-licensed": ["licence"],
              "stablecoin-eur": []})
    return cat


class World:
    """The dentist's book, the two registers, and the offers of the loop."""

    def __init__(self, *, until=WINDOW[1] + 86_400, accredit=True, heartbeat=NOW - 100, arbitrator=JUDGE,
                 pins=None):
        V = dict(valid=TimeWindow(NOW - 10, NOW + 30 * 86_400), **(pins or {}))
        self.blobs = MemoryBytesStore()
        self.book = OfferRegistry(RecordStore(self.blobs))
        # ten visits, a 500 EUR deposit: this fill reserves 50, the rest backs the statement
        self.dentist = give(D, Thing(("dentistry", f"time({T})"), 10, "visit", step=1), 300, **V, nonce=1,
                            bond=Bond(Thing(("stablecoin-eur",), 500, "EUR"), 500, "0xE"), arbitrator=arbitrator)
        self.patient = want(P, Thing(("dentistry", f"time({T})"), 1, "visit"), 40, **V, nonce=2,
                            requires=Requires(accepts=(EUR,), resolvers=Accept(keys=(JUDGE,)),
                                              counterparty=(Credential("dentist-licensed", ("attested", "self-bonded"),
                                                                       min_bond=20, roots=(CHAMBER,),
                                                                       max_root_age=86_400),)))
        self.lesson = give(P, Thing(("lesson",), 1, "hour"), 10, **V, nonce=3)
        self.wants_lesson = want(D, Thing(("lesson",), 1, "hour"), 35, **V, nonce=4)   # worth more than a visit to him
        self.book.publish_many([self.dentist, self.patient, self.lesson, self.wants_lesson])
        self.statement = Statement(subject=D, category="dentist-licensed", issuer=ATTESTER, kind="attested",
                                   as_of=NOW - 1_000, until=until, evidence="ee" * 32, path=(ATTESTER, CHAMBER),
                                   paid_by="subject", deposit=(self.dentist.offer_id, "0xE"))
        self.book.present(self.statement)
        self.book.commit()
        self.attester = Register(RecordStore(self.blobs))
        self.attester.issue(self.statement.statement_id, NOW - 1_000)
        self.chamber = Register(RecordStore(self.blobs))
        if accredit:
            self.chamber.accredit(ATTESTER, "licence", by=CHAMBER, since=NOW - 86_400 * 365,
                                  until=NOW + 86_400 * 365, scheme="5c" * 32)
        for reg in (self.attester, self.chamber):
            if heartbeat is not None:
                reg.heartbeat(heartbeat)
            reg.commit()

    @property
    def registers(self):
        return {ATTESTER: self.attester, CHAMBER: self.chamber}

    @property
    def newest(self):
        """The reader of each register's newest root, as a feed gives it."""
        return self.registers.get

    def gate(self, registers=None, held=None, free=None, escrow=None):
        registers = self.registers if registers is None else registers
        return CounterpartyGate.over(self.book, registers, now=NOW, span=SPANS.get, held=held, free=free,
                                     escrow=escrow, latest=registers.get)

    def faults(self, **kw):
        return self.gate(**kw).faults(self.patient, self.dentist, _cat(), window=WINDOW, taken=1, whole=10)

    def clearing(self, held=None, reads=None):
        return BookClearing(self.book, _cat(), clock=lambda: NOW, span=SPANS.get, escrow_held=held, reads=reads,
                            register_at=lambda rid, root: Register(RecordStore.at(root, self.blobs)),
                            register_latest=self.newest)

    def proposal(self, roots=None):
        loop = Loop((Match(give=self.dentist, want=self.patient), Match(give=self.lesson, want=self.wants_lesson)))
        pins = tuple(sorted((r, reg.root) for r, reg in self.registers.items())) if roots is None else roots
        return LoopProposal(loop, self.book.store.root, "", "t", NOW, pins)


def test_a_licensed_dentist_passes_the_gate_and_the_loop_clears():
    w = World()
    assert w.faults() == []
    assert check_match(w.dentist, w.patient, _cat(), now=NOW, gate=w.gate()) is not None
    assert check_match(w.dentist, w.patient, _cat(), now=NOW) is None             # no gate, no pass (U7)
    clearing = w.clearing()
    agent = SolverAgent(w.book, _cat(), clearing=clearing, solver_id="t", registers=w.registers, span=SPANS.get,
                        register_latest=w.newest)
    receipts = agent.step(now=NOW)
    assert [r.accepted for r in receipts] == [True]
    rec = w.book.store.get(f"loop/{receipts[0].loop_id}")
    assert rec["v"] == 3 and rec["register_roots"] == {ATTESTER: w.attester.root, CHAMBER: w.chamber.root}


def test_each_failure_is_refused_with_its_step_named():
    # revoked, and suspended, under the attester's pinned root
    w = World()
    w.attester.revoke(w.statement.statement_id, NOW - 10)
    w.attester.commit()
    assert any(f.startswith("dentist-licensed: ") and "3 revoked" in f for f in w.faults())
    w = World()
    w.attester.suspend(w.statement.statement_id, NOW - 10)
    w.attester.commit()
    assert "7 suspended" in w.faults()[0]
    # expired before the appointment
    assert "5 valid" in World(until=WINDOW[0] - 1).faults()[0]
    # the attester not accredited by the chamber
    assert "2 " + ATTESTER + " is not accredited by " + CHAMBER in World(accredit=False).faults()[0]
    # a silent register, and one whose root is older than the requirer's bound
    assert "4 register" in World(heartbeat=None).faults()[0] and "silent" in World(heartbeat=None).faults()[0]
    assert "more than 86400s" in World(heartbeat=NOW - 2 * 86_400).faults()[0]
    # the floor not free: the escrow holds 60 of the 500; this fill reserves 50, leaving 10 of the 20 needed
    w = World()
    assert "6 " in w.faults(held={w.dentist.offer_id: 60})[0]
    assert w.faults(held={w.dentist.offer_id: 70}) == []
    # a register on the path the proposal did not pin
    assert "2 register " + ATTESTER + " on the path is not pinned" in w.faults(registers={CHAMBER: w.chamber})[0]
    # an unaccepted resolver: the dentist names someone the patient does not accept
    w = World(arbitrator="0x" + "78" * 20)
    assert w.faults() == [] and check_match(w.dentist, w.patient, _cat(), now=NOW, gate=w.gate()) is None


def test_clearing_lists_every_failing_step_in_one_refusal():
    """Plan E4: the refusal enumerates every discrepancy, so one
    re-presentation cures them all."""
    w = World(until=WINDOW[0] - 1, heartbeat=NOW - 2 * 86_400)
    receipt = w.clearing().rehearse(w.proposal())
    assert not receipt.accepted and "the counterparty gate:" in receipt.reason
    assert "4 register" in receipt.reason and "5 valid" in receipt.reason
    # a proposal pinning none of the registers is refused before any leg work
    assert w.clearing().rehearse(w.proposal(roots=())).reason == f"unpinned register: {CHAMBER}"
    # the licensed world rehearses clean, and a self-bonded dentist needs no register
    assert World().clearing().rehearse(World().proposal()).accepted


def test_a_self_bonded_statement_is_backed_by_its_deposit_alone():
    """The degenerate case: the dentist's own declaration, backed by his
    deposit, meets an entry that names no trust root."""
    cat = _cat()
    blobs = MemoryBytesStore()
    book = OfferRegistry(RecordStore(blobs))
    dentist = give(D, Thing(("dentistry",), 10, "visit", step=1), 300, **V, nonce=1,
                   bond=Bond(Thing(("stablecoin-eur",), 500, "EUR"), 500, "0xE"))
    patient = want(P, Thing(("dentistry",), 1, "visit"), 40, **V, nonce=2,
                   requires=Requires(accepts=(EUR,), counterparty=(
                       Credential("dentist-licensed", ("self-bonded",), min_bond=20),)))
    book.publish_many([dentist, patient])
    book.present(Statement(subject=D, category="dentist-licensed", issuer=D, kind="self-bonded", as_of=NOW - 10,
                           until=NOW + 86_400, evidence="ee" * 32, path=(D,), paid_by="subject",
                           deposit=(dentist.offer_id, "0xE")))
    book.commit()
    gate = CounterpartyGate.over(book, {}, now=NOW)
    assert check_match(dentist, patient, cat, now=NOW, gate=gate) is not None
    assert check_match(dentist, patient, cat, now=NOW,
                       gate=CounterpartyGate.over(book, {}, now=NOW, held={dentist.offer_id: 60})) is None



def test_a_stale_pin_cannot_hide_a_revocation_and_a_root_cannot_drop_one():
    """R5 (option A, 2026-09-29). The proposal pins the attester's root from
    before the revocation: with the register's feed read (`latest`), the
    newer root published by the clearing's clock refuses the leg; one
    published after it does not count; without a reader, the pinned root
    cannot be shown to be the register's own (question 67) and the leg is
    refused. A register root that un-revokes anything is refused whoever
    pins it."""
    w = World()
    pinned = {r: Register(RecordStore.at(reg.root, w.blobs)) for r, reg in w.registers.items()}
    w.attester.revoke(w.statement.statement_id, NOW - 60)
    w.attester.heartbeat(NOW - 50)
    w.attester.commit()

    def faults(latest):
        gate = CounterpartyGate.over(w.book, pinned, now=NOW, span=SPANS.get, latest=latest)
        return gate.faults(w.patient, w.dentist, _cat(), window=WINDOW, taken=1, whole=10)

    newest = {ATTESTER: w.attester, CHAMBER: pinned[CHAMBER]}.get
    assert all("newest root is not read here" in f for f in faults(None)) and faults(None)
    assert any("3 revoked under " + ATTESTER + "'s newest root" in f for f in faults(newest))
    later = World()
    later_pinned = {r: Register(RecordStore.at(reg.root, later.blobs)) for r, reg in later.registers.items()}
    later.attester.revoke(later.statement.statement_id, NOW + 5)
    later.attester.heartbeat(NOW + 10)                  # after the clearing's clock: not yet said
    later.attester.commit()
    gate = CounterpartyGate.over(later.book, later_pinned, now=NOW, span=SPANS.get,
                                 latest=later.registers.get)
    assert gate.faults(later.patient, later.dentist, _cat(), window=WINDOW, taken=1, whole=10) == []
    # clearing reads the feed too: the stale proposal is refused (U3)
    clearing = BookClearing(w.book, _cat(), clock=lambda: NOW, span=SPANS.get,
                            register_at=lambda rid, root: Register(RecordStore.at(root, w.blobs)),
                            register_latest=newest)
    receipt = clearing.rehearse(w.proposal(roots=tuple(sorted((r, reg.root) for r, reg in pinned.items()))))
    assert not receipt.accepted and "newest root" in receipt.reason
    # a root that drops another statement's revocation is refused at its own pin
    w = World()
    w.attester.revoke("5e" * 32, NOW - 70)
    w.attester.commit()
    w.attester.store.delete("revoked/" + "5e" * 32)
    w.attester.heartbeat(NOW - 40)
    w.attester.commit()
    assert any("drops a revocation its predecessor held" in f for f in w.faults())


def test_a_register_of_one_node_at_many_places_fails_its_statement(one_node_book):
    """Question 55's neighbour. The fold rejects a book that holds one trie
    node at two places, where five small blobs read as 65,536 records; a
    register is anyone's book too, and it is read by the gate, not folded.
    The gate lists an issuer's accreditations in the register above it, so
    a register whose `accredit/<issuer>/` is such a trie made every pass
    that weighed the statement read them all. The listing now walks the
    nodes first: the statement fails with its step named, at once."""
    import time
    evil, mid, mallory = "0x" + "e1" * 20, "0x" + "e2" * 20, "0x" + "ee" * 20
    w = World()
    offer = give(mallory, Thing(("dentistry", f"time({T})"), 10, "visit", step=1), 300,
                 valid=TimeWindow(NOW - 10, NOW + 30 * 86_400), nonce=11)
    st = Statement(subject=mallory, category="dentist-licensed", issuer=evil, kind="attested", as_of=NOW - 1_000,
                   until=WINDOW[1] + 86_400, evidence="ee" * 32, path=(evil, mid, CHAMBER), paid_by="subject")
    w.book.publish(offer)
    w.book.present(st)
    w.book.commit()
    registers = dict(w.registers)
    issuer = RecordStore(w.blobs)
    issuer.put("status/" + st.statement_id, {"state": "issued", "at": NOW - 1_000})
    issuer.put("heartbeat", {"at": NOW - 100})
    issuer.commit()
    registers[evil] = Register(issuer)
    hostile = Register(RecordStore.at(one_node_book(w.blobs, head=f"accredit/{evil}/".encode()), w.blobs))
    registers[mid] = hostile
    started = time.perf_counter()
    faults = w.gate(registers).statement_faults(w.patient.requires.counterparty[0], st, w.patient, offer, _cat(),
                                                window=WINDOW)
    assert time.perf_counter() - started < 1
    assert faults and any("does not read" in fault for fault in faults)
    assert w.faults() == []                                       # the honest dentist beside it is untouched
    with pytest.raises(ValueError):
        list(hostile.accreditations(evil))
    assert list(w.chamber.accreditations(ATTESTER))               # and an honest register lists as before


def test_a_register_this_node_does_not_read_is_not_pinned():
    """The 2026-11 review's R2-01. A clearing reads each pinned register
    itself, and its reader may answer None for one it does not read (the
    command line's does). Held as None, the register counted as pinned and
    every check of it was skipped, so a statement resting only on registers
    nobody here could open passed with nothing read: a proposal, or an
    announced clearing book's loop record, had only to pin them at any
    string. A register that was not read is not pinned, and the statement
    fails (U7): in the clearing, in the fold's re-check and in the gate."""
    w = World()
    read = lambda rid, root: Register(RecordStore.at(root, w.blobs))  # noqa: E731

    def clearing(register_at, book=None):
        return BookClearing(book or w.book, _cat(), clock=lambda: NOW, span=SPANS.get, register_at=register_at,
                            register_latest=w.newest)

    anywhere = ((ATTESTER, "whatever"), (CHAMBER, "whatever"))
    receipt = clearing(lambda rid, root: None).rehearse(w.proposal(anywhere))
    assert not receipt.accepted and "not pinned" in receipt.reason
    half = clearing(lambda rid, root: read(rid, root) if rid == ATTESTER else None)
    receipt = half.rehearse(w.proposal(((ATTESTER, w.attester.root), (CHAMBER, "whatever"))))
    assert not receipt.accepted and f"register {CHAMBER} on the path is not pinned" in receipt.reason
    assert any(f"register {CHAMBER} on the path is not pinned" in fault
               for fault in w.faults(registers={ATTESTER: w.attester, CHAMBER: None}))
    assert w.gate({ATTESTER: w.attester, CHAMBER: None}).roots == ((ATTESTER, w.attester.root),)
    # the same loop, honestly cleared, and its record read by folds with each kind of reader
    makers = OfferRegistry(RecordStore(w.blobs))
    makers.publish_many([w.dentist, w.patient, w.lesson, w.wants_lesson])
    makers.present(w.statement)
    makers.commit()
    cleared = clearing(read).submit(w.proposal())
    assert cleared.accepted
    record = w.book.store.get(f"loop/{cleared.loop_id}")
    assert clearing(read, makers).recheck(record) is None
    assert "not pinned" in clearing(lambda rid, root: None, makers).recheck(record)
    assert "not pinned" in clearing(lambda rid, root: None, makers).recheck(
        dict(record, register_roots={ATTESTER: "whatever", CHAMBER: "whatever"}))


def test_a_register_whose_records_do_not_read_fails_its_statement_and_stops_no_solver():
    """A register is anyone's book, read at a pinned root. Mallory offers
    dentistry too and presents a statement resting on registers of her own
    whose heartbeat, chain link or accreditation is not a record of that
    kind. The statement fails, with the step named (U7); raised out of the
    gate, it ended the solver pass of every reader who weighed her offer,
    and the honest dentist's loop with it."""
    evil, mid, mallory = "0x" + "e1" * 20, "0x" + "e2" * 20, "0x" + "ee" * 20

    def world(path, heartbeat=None, chain=None, accredit=None):
        w = World()
        offer = give(mallory, Thing(("dentistry", f"time({T})"), 10, "visit", step=1), 300,
                     valid=TimeWindow(NOW - 10, NOW + 30 * 86_400), nonce=11)
        st = Statement(subject=mallory, category="dentist-licensed", issuer=path[0], kind="attested",
                       as_of=NOW - 1_000, until=WINDOW[1] + 86_400, evidence="ee" * 32, path=path, paid_by="subject")
        w.book.publish(offer)
        w.book.present(st)
        w.book.commit()
        registers = dict(w.registers)
        for rid in path[:-1]:
            store = RecordStore(w.blobs)
            store.put("status/" + st.statement_id, {"state": "issued", "at": NOW - 1_000})
            store.put("heartbeat", {"at": NOW - 100} if heartbeat is None else heartbeat)
            store.put("chain", {"prev": None, "seq": 0} if chain is None else chain)
            if accredit is not None and rid == path[1]:
                store.put(f"accredit/{path[0]}/licence", accredit)
            store.commit()
            registers[rid] = Register(store)
        return w, offer, st, registers

    cases = [dict(heartbeat="x"), dict(heartbeat={"at": "yesterday"}), dict(heartbeat={}), dict(chain="x"),
             dict(chain={}), dict(accredit="x", path=(evil, mid, CHAMBER)),
             dict(accredit={}, path=(evil, mid, CHAMBER)),
             dict(accredit={"since": "x", "until": "y"}, path=(evil, mid, CHAMBER))]
    for case in cases:
        w, offer, st, registers = world(case.pop("path", (evil, CHAMBER)), **case)
        gate = w.gate(registers)
        faults = gate.statement_faults(w.patient.requires.counterparty[0], st, w.patient, offer, _cat(), window=WINDOW)
        assert any("does not read" in f for f in faults), (case, faults)
        agent = SolverAgent(w.book, _cat(), clearing=None, solver_id="reader", registers=registers, span=SPANS.get,
                            register_latest=registers.get)
        _root, loops = agent.find_loops(now=NOW)                    # the pass runs, and the honest loop is found
        assert len(loops) == 1 and all(mallory not in loop.nodes for loop in loops), case


def _impostor(w):
    """Mallory offers dentistry and presents a statement that names the
    chamber itself as its issuer. The chamber has never heard of her: the
    'register' behind the statement is a store she wrote, with the status
    record and a fresh heartbeat. Returns her loop and that store's root."""
    mallory = "0x" + "ee" * 20
    offer = give(mallory, Thing(("dentistry", f"time({T})"), 10, "visit", step=1), 300, **V, nonce=11,
                 bond=Bond(Thing(("stablecoin-eur",), 500, "EUR"), 500, "0xE"), arbitrator=JUDGE)
    wants_lesson = want(mallory, Thing(("lesson",), 1, "hour"), 35, **V, nonce=12)
    st = Statement(subject=mallory, category="dentist-licensed", issuer=CHAMBER, kind="attested",
                   as_of=NOW - 1_000, until=WINDOW[1] + 86_400, evidence="ee" * 32, path=(CHAMBER,),
                   paid_by="subject", deposit=(offer.offer_id, "0xE"))
    w.book.publish_many([offer, wants_lesson])
    w.book.present(st)
    w.book.commit()
    forged = RecordStore(w.blobs)
    forged.put("status/" + st.statement_id, {"state": "issued", "at": NOW - 1_000})
    forged.put("heartbeat", {"at": NOW - 100})
    forged.commit()
    loop = Loop((Match(give=offer, want=w.patient), Match(give=w.lesson, want=wants_lesson)))
    return loop, forged.root, (offer, wants_lesson, st)


def test_a_pinned_root_must_be_on_the_registers_own_chain():
    """Question 67 (Peter, 2026-12-04; the 2026-11 review's R2-02). A
    proposal pins each register at a root, and the clearing opens that root
    wherever its blobs are. Nothing said the root was ever the register's:
    a store the impostor wrote herself, pinned as the chamber's, cleared
    her loop with the chamber's real register readable beside it, and every
    fold admitted the record. The pinned root must be the register's newest
    root, as the checker reads it, or one that root says it superseded."""
    w = World()
    loop, forged, (offer, wants_lesson, st) = _impostor(w)
    makers = OfferRegistry(RecordStore(w.blobs))
    makers.publish_many([w.dentist, w.patient, w.lesson, w.wants_lesson, offer, wants_lesson])
    makers.present(w.statement)
    makers.present(st)
    makers.commit()
    proposal = LoopProposal(loop, w.book.store.root, "", "t", NOW, ((CHAMBER, forged),))
    refusal = f"the root pinned for register {CHAMBER} is not on the register's own chain"
    receipt = w.clearing().rehearse(proposal)
    assert not receipt.accepted and refusal in receipt.reason
    # a clearing book that takes her store for the chamber's newest root clears the loop;
    # every other reader's fold asks the chamber it follows, and rejects the record
    read = lambda rid, root: Register(RecordStore.at(root, w.blobs))  # noqa: E731
    fooled = BookClearing(w.book, _cat(), clock=lambda: NOW, span=SPANS.get, register_at=read,
                          register_latest={CHAMBER: Register(RecordStore.at(forged, w.blobs))}.get)
    cleared = fooled.submit(proposal)
    assert cleared.accepted
    record = w.book.store.get(f"loop/{cleared.loop_id}")
    reader = BookClearing(makers, _cat(), clock=lambda: NOW, span=SPANS.get, register_at=read,
                          register_latest=w.newest)
    fault = reader.recheck(record)
    assert fault is not None and refusal in fault
    # and a reader who follows no feed of the chamber's cannot be shown the pin is its own (U7)
    blind = BookClearing(makers, _cat(), clock=lambda: NOW, span=SPANS.get, register_at=read)
    assert "newest root is not read here" in blind.recheck(record)


def test_an_older_root_of_a_register_is_its_own_by_one_read(monkeypatch):
    """The honest half of question 67. A fold re-checks a loop long after
    it cleared, from the register's root of that day: one link per
    heartbeat since. So a register files each root it supersedes under
    `past/`, and whether a pinned root was ever its own is one read at the
    newest root, however many came between."""
    w = World()
    old = {r: reg.root for r, reg in w.registers.items()}
    pinned = {r: Register(RecordStore.at(root, w.blobs)) for r, root in old.items()}
    for n in range(40):                                   # forty heartbeats since the pin
        for reg in w.registers.values():
            reg.heartbeat(NOW - 90 + n)
            reg.commit()
    gate = CounterpartyGate.over(w.book, pinned, now=NOW, span=SPANS.get, latest=w.newest)
    assert gate.faults(w.patient, w.dentist, _cat(), window=WINDOW, taken=1, whole=10) == []
    tip = Register(RecordStore.at(w.attester.root, w.blobs))
    assert tip.store.get("chain")["walk"] is None and len(list(tip.store.keys("past/"))) == 40
    opened = []
    at = RecordStore.at
    monkeypatch.setattr(RecordStore, "at", staticmethod(lambda root, blobs: opened.append(root) or at(root, blobs)))
    assert tip.holds_root(old[ATTESTER]) is True and tip.holds_root(tip.root) is True
    assert tip.holds_root("ab" * 32) is False and tip.holds_root("") is False
    assert opened == []                                   # no root between was opened


def test_a_register_begun_before_its_index_is_walked_link_by_link():
    """A register whose roots were committed before it kept `past/` names
    only each root's predecessor. Those roots are found by the links, once;
    from its next commit the index holds every new root, and `walk` says
    where the older ones begin, so the walk never grows. A link out of
    reach shows nothing, which a gate reads as failing (U7)."""
    blobs = MemoryBytesStore()
    store = RecordStore(blobs)
    roots = []
    for n in range(3):
        store.put("heartbeat", {"at": NOW - 300 + n})
        store.put("chain", {"prev": store.root or None, "seq": n})
        roots.append(store.commit())
    before = Register(RecordStore.at(roots[-1], blobs))
    assert [before.holds_root(r) for r in roots] == [True] * 3 and before.holds_root("ab" * 32) is False
    reg = Register(store)
    reg.heartbeat(NOW - 100)
    reg.commit()
    assert reg.store.get("chain") == {"prev": roots[2], "seq": 3, "walk": roots[1]}
    assert reg.store.get("past/" + roots[2]) == {"seq": 2}
    assert [reg.holds_root(r) for r in roots] == [True] * 3 and reg.holds_root("ab" * 32) is False
    reg.heartbeat(NOW - 90)
    reg.commit()
    assert reg.store.get("chain")["walk"] == roots[1] and reg.holds_root(roots[0]) is True
    lost = RecordStore(blobs)
    lost.put("heartbeat", {"at": NOW - 100})
    lost.put("chain", {"prev": "cd" * 32, "seq": 7})
    lost.commit()
    assert Register(lost).holds_root(roots[0]) is None
    w = World()
    gate = CounterpartyGate.over(w.book, w.registers, now=NOW, span=SPANS.get,
                                 latest={ATTESTER: w.attester, CHAMBER: Register(lost)}.get)
    faults = gate.faults(w.patient, w.dentist, _cat(), window=WINDOW, taken=1, whole=10)
    assert len(faults) == 1 and f"4 register {CHAMBER}'s chain cannot be read back to the pinned root" in faults[0]
