"""`loop setup`, the first start (docs/plans/cli.md §16; questions 34 and 35,
decided by Peter 2026-10-11). The Bee node is faked here: nothing is spent,
and the node's key is a throwaway keystore made in the test."""

import io
import json
import os
import re

import pytest

from loopmarket.cli import setup

from test_cli import Runner

KEY_ADDRESS_ENOUGH = setup.ENOUGH_WEI * 10


@pytest.fixture
def fresh(env, monkeypatch):
    """env's homes, without the settings env gives through the environment,
    so what setup writes to the config file is what loop reads."""
    for var in ("LOOP_CATALOGUE", "LOOP_BOOK", "LOOP_MAKER"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("USER", "peter")
    return env


def answers(*items):
    it = iter(items)
    return lambda prompt: next(it)


def fake_node(**over):
    node = {"api": "http://node:1633", "mode": "light", "address": "0x" + "ab" * 20,
            "xdai_wei": 10 ** 17, "bzz_plur": 4 * 10 ** 16,
            "batches": [{"batchID": "cd" * 32, "usable": True, "batchTTL": 40 * 86400}]}
    node.update(over)
    return node


def small_store(tmp_path):
    from ontodag import OntoDAG, native, prelude
    d = OntoDAG()
    prelude.apply(d)
    d.put("apple", [])
    path = tmp_path / "small.od"
    native.save(d, str(path))
    return str(path)


def test_without_a_node_the_defaults_make_a_demo_ready_for_offers(fresh, monkeypatch):
    monkeypatch.setattr(setup, "node_status", lambda api: None)
    out = io.StringIO()
    chosen = setup.run_setup(out, defaults=True)
    assert chosen["identity"] == "name" and chosen["book"].startswith("rs:")
    assert chosen["packs"] == ["core"] and len(chosen["catalogue_root"]) == 64
    assert "a demo" in out.getvalue() and "loop give apple 5" in out.getvalue()
    assert setup.setup_done() and not setup.first_start()
    run = Runner()
    assert "give     apple" in run.ok("give", "apple", "5")      # ready for offers
    assert "give     piano-lesson" in run.ok("give", "piano-lesson", "100")


def test_the_documents_name_no_place_with_a_word_of_the_default_catalogue(fresh, monkeypatch):
    """Question 58 (Peter, 2026-12-03): `place` refuses a word the
    catalogue holds, and the default catalogue holds most everyday words
    for a place (`home`, `shop`, `farm`, `venue`). So what the review's
    newcomer typed from the README is refused with the name to type, and
    every `loop place NAME` the README, the guide and the reference show
    is one a person can type after `loop setup`."""
    from pathlib import Path

    monkeypatch.setattr(setup, "node_status", lambda api: None)
    setup.run_setup(io.StringIO(), defaults=True)
    run = Runner()
    code, out, err = run("place", "home", "41.90,12.50+-5km")
    assert code == 1 and "`home` is a word of the catalogue (under structure)" in err
    assert "`loop place my_home 41.90,12.50+-5km`" in err
    words = run.session.catalogue.dag.nodes
    root, taken, shown = Path(__file__).resolve().parent.parent, [], 0
    for doc in ("README.md", "docs/USER-GUIDE.md", "docs/REFERENCE.md"):
        for number, line in enumerate((root / doc).read_text(encoding="utf-8").splitlines(), 1):
            for name in re.findall(r"\bplace ([a-z][\w-]*) -?\d", line):
                shown += 1
                if name in words:
                    taken.append(f"{doc}:{number}: place {name}")
    assert not taken, "\n".join(taken)
    assert shown >= 8                           # the lines were found at all


def test_a_triangle_clears_in_the_default_catalogues_own_words(fresh, monkeypatch):
    """Every other test types its offers under a catalogue of a dozen
    words made for it. What a person has after `loop setup` is the default
    one, some five thousand words nobody chose for a test, and the 2026-11
    review found defects that show only there (R5a F1, F3). So the
    triangle once in its words, places typed as a newcomer types them:
    three makers, one loop, cleared, every offer under the root the setup
    built."""
    monkeypatch.setattr(setup, "node_status", lambda api: None)
    chosen = setup.run_setup(io.StringIO(), defaults=True)
    monkeypatch.setenv("LOOP_NOW", "2026-09-12T00:00:00Z")
    run = Runner()
    code, out, err = run.batch("""
set confirm off
place amara_flat 41.90,12.50+-5km
place bruno_farm 41.95,12.55+-15km
place chen_shop 41.91,12.51+-3km
set maker amara
give lesson amara_flat 100
want fruit amara_flat 104
set maker bruno
give apple bruno_farm 50
want repair bruno_farm 52
set maker chen
give repair chen_shop 80
want teaching chen_shop 83
loops
clearing
""")
    assert code == 0, err
    assert err.count("\n") == 1 and "adopted ontodag's prelude" in err     # the one note, of the first place
    assert re.search(r"cleared [0-9a-f]{16}", out), out
    assert out.count(f"pins     catalogue {chosen['catalogue_root'][:16]}") == 6
    assert run.ok("offers") == ""                       # nothing is left open
    assert run.ok("mine").count("\tfilled\n") == 2      # chen's two


def test_the_default_catalogue_is_the_same_everywhere(tmp_path):
    a = setup.build_catalogue(f"rs:{tmp_path / 'a'}")
    b = setup.build_catalogue(f"rs:{tmp_path / 'b'}")
    assert a == b


def test_with_a_node_and_its_batch_an_own_key_is_made_and_announced(fresh, monkeypatch, tmp_path):
    pytest.importorskip("coincurve", reason="a key needs the sig extra")
    monkeypatch.setenv("LOOP_REGISTRY", "memory:setup-test")
    monkeypatch.setattr(setup, "node_status", lambda api: fake_node())
    monkeypatch.setattr(setup, "xdai_balance", lambda address, rpc=None: KEY_ADDRESS_ENOUGH)
    monkeypatch.setattr(setup, "bee_config", lambda: None)
    out = io.StringIO()
    chosen = setup.run_setup(out, read=answers("3", small_store(tmp_path), "", "", ""))
    assert chosen["identity"] == "own" and chosen["postage"] == "existing"
    assert chosen["funded"] == "already" and chosen["announced"] is True
    assert chosen["book"] == f"swarm:loop-{chosen['address'][2:10].lower()}"
    cfg = open(os.path.join(fresh, "loop", "config")).read()
    assert "bee_signer = 0x" in cfg and "maker" not in cfg
    record = json.load(open(os.path.join(fresh, "loop", "setup.json")))
    assert "bee_signer" not in json.dumps(record)                 # never a key in the record


def test_defaults_spend_nothing(fresh, monkeypatch, tmp_path):
    pytest.importorskip("coincurve", reason="a key needs the sig extra")
    spent = []
    monkeypatch.setattr(setup, "node_status", lambda api: fake_node(batches=[]))
    monkeypatch.setattr(setup, "xdai_balance", lambda address, rpc=None: 0)
    monkeypatch.setattr(setup, "withdraw_xdai", lambda *a: spent.append("xdai"))
    monkeypatch.setattr(setup, "_postage", lambda d, node, chosen: (
        d.say("4. Postage: ..."), d.yes("   Buy it now with the node's wallet?", False)
        and spent.append("batch"), chosen.update(postage="none")))
    monkeypatch.setenv("LOOP_REGISTRY", "memory:setup-test-2")
    monkeypatch.setattr(setup, "DEFAULT_PACKS", ())                # a fast catalogue
    chosen = setup.run_setup(io.StringIO(), defaults=True)
    assert spent == [] and chosen["funded"] == "no" and chosen["announced"] is False


def test_funding_from_the_node_adds_the_key_to_beess_whitelist_when_asked(fresh, monkeypatch, tmp_path):
    pytest.importorskip("coincurve", reason="a key needs the sig extra")
    config = tmp_path / "config.yaml"
    config.write_text("api-addr: 127.0.0.1:1633\nwithdrawal-addresses-whitelist: []\npassword: x\n")
    listed, balance = [], {"wei": 0}

    def withdraw(api, address, wei):
        if address not in config.read_text():
            raise ValueError("provided address not whitelisted")
        listed.append(address)
        balance["wei"] = wei
        return "0xtx"
    monkeypatch.setenv("LOOP_REGISTRY", "memory:setup-test-3")
    monkeypatch.setattr(setup, "node_status", lambda api: fake_node())
    monkeypatch.setattr(setup, "xdai_balance", lambda address, rpc=None: balance["wei"])
    monkeypatch.setattr(setup, "withdraw_xdai", withdraw)
    monkeypatch.setattr(setup, "bee_config", lambda: str(config))
    # store, its path, identity (own), book (swarm), pay from node, add to the list,
    # Enter after the restart, announce
    out = io.StringIO()
    chosen = setup.run_setup(out, read=answers("3", small_store(tmp_path), "1", "", "y", "y", "", ""))
    assert listed == [chosen["address"]] and chosen["funded"] == "node"
    assert f"withdrawal-addresses-whitelist: [{chosen['address']}]" in config.read_text()
    assert any(p.name.startswith("config.yaml.before-loop-") for p in tmp_path.iterdir())
    assert chosen["announced"] is True


@pytest.mark.parametrize("line, after", [
    ("withdrawal-addresses-whitelist: []", "withdrawal-addresses-whitelist: [0xA]"),
    ("withdrawal-addresses-whitelist:", "withdrawal-addresses-whitelist: [0xA]"),
    ("withdrawal-addresses-whitelist: [0xB]", "withdrawal-addresses-whitelist: [0xB, 0xA]"),
])
def test_the_whitelist_line_takes_the_address_in_each_shape(tmp_path, line, after):
    path = tmp_path / "config.yaml"
    path.write_text(f"password: x\n{line}\ndata-dir: /d\n")
    setup.whitelist_address(str(path), "0xA")
    assert after in path.read_text().splitlines()
    assert "password: x" in path.read_text() and "data-dir: /d" in path.read_text()


def test_a_block_list_and_a_missing_key_take_it_too(tmp_path):
    path = tmp_path / "a.yaml"
    path.write_text("withdrawal-addresses-whitelist:\n  - 0xB\npassword: x\n")
    setup.whitelist_address(str(path), "0xA")
    assert path.read_text().splitlines()[:3] == ["withdrawal-addresses-whitelist:", "  - 0xA", "  - 0xB"]
    path = tmp_path / "b.yaml"
    path.write_text("password: x\n")
    setup.whitelist_address(str(path), "0xA")
    assert "withdrawal-addresses-whitelist: [0xA]" in path.read_text()


def test_the_nodes_key_is_read_from_its_key_file_with_its_password(tmp_path):
    eth_account = pytest.importorskip("eth_account", reason="the chain extra")
    acct = eth_account.Account.create()
    (tmp_path / "data" / "keys").mkdir(parents=True)
    (tmp_path / "data" / "keys" / "swarm.key").write_text(
        json.dumps(eth_account.Account.encrypt(acct.key, "s3cret")))
    config = tmp_path / "config.yaml"
    config.write_text(f"data-dir: {tmp_path / 'data'}\npassword: s3cret\n")
    assert setup.node_key(str(config), acct.address) == "0x" + bytes(acct.key).hex()
    with pytest.raises(ValueError, match="not the key of"):
        setup.node_key(str(config), "0x" + "00" * 20)


def test_building_the_catalogue_again_gives_the_catalogue_asked_for(tmp_path):
    """The 2026-11 review's R5b-10. `loop setup` filled the catalogue into
    the store that was there: after a first run with a domain pack, a
    second run asking for plain core left the pack in, under a root no
    default user pins, and said "done". The catalogue is built afresh
    beside the old store, which is kept when it differs."""
    import ontodag
    spec = f"rs:{tmp_path / 'catalogue'}"
    plain = setup.build_catalogue(spec, ())                      # prelude and loop's markers only: fast
    store = ontodag.open(spec)
    store.dag.put("left-by-an-earlier-choice", [])               # what another pack would have added
    store.save()
    from loopmarket import Ontology
    assert Ontology(ontodag.open(spec).dag).root != plain
    assert setup.build_catalogue(spec, ()) == plain
    assert Ontology(ontodag.open(spec).dag).root == plain
    kept = [p for p in tmp_path.iterdir() if p.name.startswith("catalogue.before-")]
    assert len(kept) == 1 and "left-by-an-earlier-choice" in ontodag.open(f"rs:{kept[0]}").dag.nodes
    assert setup.build_catalogue(spec, ()) == plain              # the same again: nothing moved aside
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith("catalogue")) == \
        ["catalogue", kept[0].name]


def test_a_key_of_loops_own_is_never_the_nodes_key(fresh, monkeypatch, tmp_path):
    """The 2026-11 review's R5b-11. A first setup chose the node's key as
    the identity. A second chose "a key of loop's own … separate from the
    node", and setup kept the configured key, which was the node's, and
    showed the node's address as "your address"."""
    pytest.importorskip("coincurve", reason="a key needs the sig extra")
    import secrets
    from loopmarket.sigs import maker_address
    node_key = "0x" + secrets.token_hex(32)
    node = fake_node(address=maker_address(node_key), batches=[])
    monkeypatch.setenv("LOOP_REGISTRY", "memory:setup-own-key")
    monkeypatch.setattr(setup, "node_status", lambda api: node)
    monkeypatch.setattr(setup, "xdai_balance", lambda address, rpc=None: 0)
    monkeypatch.setattr(setup, "bee_config", lambda: str(tmp_path / "bee.yaml"))
    monkeypatch.setattr(setup, "node_key", lambda path, address: node_key)
    monkeypatch.setattr(setup, "DEFAULT_PACKS", ())
    for step in ("_postage", "_fund", "_announce"):               # the identity step is what is asked here
        monkeypatch.setattr(setup, step, lambda *a, **k: None)

    def run(identity):
        given = iter(["1", identity])
        return setup.run_setup(io.StringIO(), read=lambda prompt: next(given, ""))

    first = run("2")
    assert first["identity"] == "node" and first["address"] == node["address"]
    second = run("1")
    assert second["identity"] == "own" and second["address"] != node["address"]
    third = run("1")                                             # and loop's own key, once made, is kept
    assert third["address"] == second["address"]


def test_the_copy_of_bees_config_is_private_and_the_list_is_edited_as_it_is_written(tmp_path):
    """The 2026-11 review's R5b-13. Bee's config is 0600 and holds the
    password of the node's key file. The dated copy setup keeps was made
    with the umask's mode, so any local user could read that password. It
    is 0600 now. And the smaller things beside it: an address already
    listed is not listed twice, a trailing comment stays a comment, a
    block list keeps its own indentation, and a list loop cannot edit is
    refused with what to add."""
    def config(text):
        path = tmp_path / "config.yaml"
        path.write_text(text)
        os.chmod(path, 0o600)
        for old in tmp_path.glob("config.yaml.before-loop-*"):
            old.unlink()
        return path

    previous = os.umask(0o022)
    try:
        path = config("password: s3cret\nwithdrawal-addresses-whitelist: [0xB]\n")
        copy = setup.whitelist_address(str(path), "0xA")
    finally:
        os.umask(previous)
    assert oct(os.stat(copy).st_mode & 0o777) == "0o600" and "s3cret" in open(copy).read()
    assert oct(os.stat(path).st_mode & 0o777) == "0o600"
    for text in ("withdrawal-addresses-whitelist: [0xB, 0xA]\n", "withdrawal-addresses-whitelist:\n  - 0xa\n"):
        path = config(text)
        assert setup.whitelist_address(str(path), "0xA") == "" and path.read_text() == text
        assert not list(tmp_path.glob("config.yaml.before-loop-*"))
    path = config("withdrawal-addresses-whitelist: [] # none yet\n")
    setup.whitelist_address(str(path), "0xA")
    assert path.read_text() == "withdrawal-addresses-whitelist: [0xA] # none yet\n"
    path = config("withdrawal-addresses-whitelist:\n- 0xB\npassword: x\n")
    setup.whitelist_address(str(path), "0xA")
    assert path.read_text().splitlines() == ["withdrawal-addresses-whitelist:", "- 0xA", "- 0xB", "password: x"]
    path = config("withdrawal-addresses-whitelist: [0xB,\n  0xC]\n")
    with pytest.raises(ValueError, match="add `0xA` to it yourself"):
        setup.whitelist_address(str(path), "0xA")
    assert path.read_text() == "withdrawal-addresses-whitelist: [0xB,\n  0xC]\n"
