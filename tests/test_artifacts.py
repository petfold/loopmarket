"""The artifacts the package ships are their sources, compiled.

`src/loopmarket/contracts/*.json` is what `loop` deploys and what its
clients read their ABI from; `contracts/*.sol` is what a person reads and
what the other chain tests compile. Nothing held the one to the other: a
source edited without `scripts/build_beat.py` run after it would leave
the package deploying the code of before, with every chain test green on
the code of after. Skips without the `evm` extra."""

import importlib.util
import json
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
CONTRACTS = os.path.join(HERE, "..", "contracts")
SHIPPED = os.path.join(HERE, "..", "src", "loopmarket", "contracts")

#: The 32-byte IPFS digest of the compiler's metadata, before the 11 bytes
#: that close the code (`dsolcC`, the version, the length). It covers the
#: directory the sources were compiled in, so it is another one in every
#: checkout, and no instruction.
DIGEST = slice(-43, -11)

pytestmark = pytest.mark.skipif(not importlib.util.find_spec("solcx"),
                                reason="needs the evm extra: pip install 'loopmarket[evm]'")


@pytest.mark.parametrize("source, name", [
    ("BeatClearing.sol", "BeatClearing"), ("LegVerifier.sol", "LegVerifier"),
    ("LegVerifier.sol", "StatementVerifier"), ("SealedBeat.sol", "SealedBeat"),
    ("LoopEscrow.sol", "LoopEscrow"),
])
def test_a_shipped_artifact_is_its_source_compiled(source, name):
    import solcx

    with open(os.path.join(SHIPPED, name + ".json"), encoding="utf-8") as fh:
        shipped = json.load(fh)
    solcx.install_solc(shipped["solc"])
    compiled = solcx.compile_files([os.path.join(CONTRACTS, source)], output_values=["abi", "bin"],
                                   solc_version=shipped["solc"], optimize=True,
                                   optimize_runs=shipped["optimize_runs"], via_ir=shipped["via_ir"],
                                   allow_paths=CONTRACTS)
    fresh = next(v for k, v in compiled.items() if k.endswith(":" + name))
    assert shipped["abi"] == fresh["abi"], f"{name}: run scripts/build_beat.py (the ABI moved)"
    was, now = bytes.fromhex(shipped["bytecode"][2:]), bytes.fromhex(fresh["bin"])
    assert len(was) == len(now) and was[:DIGEST.start] == now[:DIGEST.start] and was[DIGEST.stop:] == now[DIGEST.stop:], \
        f"{name}: the shipped bytecode is not {source} compiled; run scripts/build_beat.py"
