"""Settings: one table, one precedence rule (odag's), and the files kept in
the loop home.

flag > global flag > environment > loop config > odag config > default:
`~/.loopmarket/config` in odag's `key = value` format, and the settings the
two tools share (`bee_*`, the default catalogue) inherited from
`~/.ontodag/config`. The flag layer is `_OVERRIDES`, which `shell.main`
fills for one invocation. Output goes through two ContextVars, so an
embedder captures both streams (`shell.dispatch`)."""

from __future__ import annotations

import contextvars
import json
import os
import re
import sys
from collections import namedtuple

from ontodag import settings as _odag_settings


_Setting = namedtuple("_Setting", "env default flag help secret odag",
                      defaults=(False, None))

#: The announcement channel every `loop` reads unless told otherwise: the
#: LoopBookRegistry deployed on Gnosis, through Gnosis's public RPC, so a
#: fresh install sees the announced books with nothing to set (Peter,
#: 2026-10-11). `loop set registry none` turns it off.
DEFAULT_REGISTRY = "chain:https://rpc.gnosischain.com@0xD4379E494a488411D964BebDb210C0bf628d97af"

_SETTINGS = {
    "book": _Setting(
        "LOOP_BOOK", "", "-f SPEC",
        "my writable book: rs:PATH or swarm:TOPIC (default rs:~/.loopmarket/book)"),
    "catalogue": _Setting(
        "LOOP_CATALOGUE", "", "--catalogue SPEC",
        "the ontodag store offers pin (any odag store spec; default: odag's "
        "active store)", odag="store"),
    "peers": _Setting(
        "LOOP_PEERS", "", "--peer SPECS",
        "read-only books folded into every answer (comma-separated; "
        "swarm:TOPIC@OWNER follows someone else's feed); books you trust "
        "— the announced books come from `registry`"),
    "registry": _Setting(
        "LOOP_REGISTRY", DEFAULT_REGISTRY, "--registry SPEC",
        "the announcement channel: chain:RPC_URL@CONTRACT (the "
        "LoopBookRegistry on the EVM chain Swarm settles on), file:PATH "
        "(sessions on one machine), memory:; several comma-separated are "
        "one channel, the newer chain last; every announced book is folded "
        "into every answer, as its announced owner's. Default: the registry "
        "on Gnosis, through its public RPC; none: no channel, my book alone"),
    "beat": _Setting(
        "LOOP_BEAT", "", "--beat SPEC",
        "the clearing contract: chain:RPC_URL@CONTRACT (BeatClearing); "
        "`propose` posts each cleared loop as a beat, `challenge BEAT` "
        "re-verifies one from its record, `finalize BEAT` records its fills "
        "after the window"),
    "auction": _Setting(
        "LOOP_AUCTION", "", "--auction SPEC",
        "the sealed-proposal beat: chain:RPC_URL@CONTRACT (SealedBeat) or "
        "memory:; `commit` seals this session's loops for the current beat, "
        "`reveal` opens them, `outcome BEAT` derives a closed beat's winners "
        "and posts them to `beat`"),
    "maker": _Setting(
        "LOOP_MAKER", "", "--maker NAME",
        "my identity; the signer's address when bee_signer is set and the "
        "sig extra is installed"),
    "terms": _Setting(
        "LOOP_TERMS", "", "--terms 'TERM ...'",
        "terms added to every offer whose line does not name that head, "
        "e.g. 'home now..+90d'; unset: anywhere, any time"),
    "valid": _Setting(
        "LOOP_VALID", "30d", "--valid DURATION",
        "how long my offers stand (a duration, or an absolute window)"),
    "bond": _Setting(
        "LOOP_BOND", "", "--bond DEPOSIT",
        "the deposit I hold against my performance, on every give I publish: "
        "an amount on my scale, deposited as default_asset at my price for "
        "it, or `QTY[UNIT] CATEGORY... VALUE` — the asset by the grammar "
        "(quantity first), its worth to me on my scale last (v5; a "
        "declaration until the escrow of `escrow` holds it)"),
    "default_asset": _Setting(
        "LOOP_DEFAULT_ASSET", "", "--default-asset 'CATEGORY UNIT PRICE'",
        "the asset a bare-number `bond` deposits and a `require_point` with "
        "no `require_accepts` accepts, with MY price per unit on my scale — "
        "e.g. `xdai xDAI 1.2` for the chain's gas token; the category is a "
        "word of the catalogue, and `set` says when it is not. No default "
        "(2026-09-29, Peter): the price is my own judgement, so a bare amount "
        "that needs it is refused until I state it; the record names the asset "
        "explicitly, and the protocol names none"),
    "escrow": _Setting(
        "LOOP_ESCROW", "", "--escrow SPEC",
        "the escrow contract holding my deposit: chain:RPC_URL@CONTRACT "
        "(LoopEscrow; the record names the address); `deposit [ID]` funds "
        "a give's declared bond there (the address alone: the record names "
        "it and nothing reads the contract, a declaration only)"),
    "trust": _Setting(
        "LOOP_TRUST", "", "--trust KEYS",
        "makers whose choices of arbitrators I count beside my own in "
        "`loop arbitrators` (a personal view: never a gate)"),
    "registers": _Setting(
        "LOOP_REGISTERS", "", "--registers ID=SPEC...",
        "registers I read (R3a) beyond those announced under the register "
        "role: ID=SPEC pairs, a register's book by spec (`rs:PATH`, "
        "`swarm:TOPIC@OWNER`); each is read at its head, pinned in my "
        "proposals, and consulted for credentials, accredited resolvers and "
        "watch's lapsed statements"),
    "resolver": _Setting(
        "LOOP_RESOLVER", "", "--resolver ADDRESS",
        "who resolves a contested claim on a deposit my clearing reserves: "
        "factbond's Assertions contract (a give's declared arbitrator wins); "
        "empty: my own key rules directly. The deployed Assertions "
        "0x3c1B…e270 is for test amounts only: its adjudicator and final "
        "rung are the operator's own keys, a stand-in until a named, "
        "independent final rung exists"),
    "escrow_claim": _Setting(
        "LOOP_ESCROW_CLAIM", "7d", "--escrow-claim DURATION",
        "how long after a leg's handover window a claim on its deposit may "
        "be opened before the reservation returns to the giver by itself, "
        "when the want asks none (never beyond the give's claim_max)"),
    "claim_min_challenge": _Setting(
        "LOOP_CLAIM_MIN_CHALLENGE", "", "--claim-min-challenge DURATION",
        "the least dispute window a claim on a reservation my clearing makes "
        "must leave the giver (the escrow refuses a shorter one at `hold`); "
        "0: the resolver's own bound"),
    "claim_min_ruling": _Setting(
        "LOOP_CLAIM_MIN_RULING", "", "--claim-min-ruling DURATION",
        "the least ruling window such a claim must name: the claim class's "
        "evidence period plus its rung's ruling period; 0: the resolver's own"),
    "arbitrator": _Setting(
        "LOOP_ARBITRATOR", "", "--arbitrator ADDRESS",
        "the arbitrator my gives name for claims on their deposit — by "
        "default one key both sides accept, whose ruling is final (chosen by "
        "reputation or accreditation); factbond's Assertions, a bonded "
        "ladder, is the option for higher stakes among strangers; never "
        "mine; a want requiring resolvers matches only a give naming one it "
        "accepts; empty: the clearing's `resolver`"),
    "deductible": _Setting(
        "LOOP_DEDUCTIBLE", "", "--deductible AMOUNT",
        "what a ruled claim on my deposit leaves with me, on my scale like "
        "`bond`: held as the deposit's asset at the price my deposit states "
        "(its worth per unit), for the give's whole quantity like the deposit "
        "(a fill takes its share); a claim pays what it is, at most the "
        "reservation, less it (C5, a v7 record). A deposit counts against a "
        "wanter's neutral point only up to what it can pay"),
    "claim_max": _Setting(
        "LOOP_CLAIM_MAX", "", "--claim-max DURATION",
        "the longest claim period my give's deposit carries after the "
        "handover window (v6, plan A1); a want asking longer is not matched. "
        "The clearing contracts read v6 records since their 2026-09-29 redeploy"),
    "options": _Setting(
        "LOOP_OPTIONS", "off", "--options on|off",
        "on: every plain give I publish also writes its option — the right "
        "to hold it, for `option_window` at `option_premium` — both shown in "
        "one approval block (2026-09-29); off by default"),
    "option_window": _Setting(
        "LOOP_OPTION_WINDOW", "1/4", "--option-window FRACTION|DURATION",
        "how long an option on my offer may be held: a fraction of the lead "
        "to the offer's handover time (its validity's end without one), or a "
        "duration; the window closes before the handover, so a lapsed hold "
        "leaves time to sell again"),
    "option_premium": _Setting(
        "LOOP_OPTION_PREMIUM", "suggest", "--option-premium suggest|N%|AMOUNT",
        "what an option on my offer costs, on my scale: `suggest` (the "
        "chance a buyer comes during the hold and none after it, from the "
        "book's demand for the thing, times the price, the holder assumed to "
        "exercise half the time), a percentage of the offer's price, or an "
        "amount"),
    "require_claim": _Setting(
        "LOOP_REQUIRE_CLAIM", "", "--require-claim DURATION",
        "the claim period I ask of a giver's deposit (v6): only gives whose "
        "claim_max reaches it are matched"),
    "require_resolvers": _Setting(
        "LOOP_REQUIRE_RESOLVERS", "", "--require-resolvers ACCEPT",
        "the resolvers I accept for a claim on a deposit — the giver's, and on "
        "my gives my own (v6, E2; §7a): keys, and/or by property — `root:ID` "
        "(its rungs accredited as arbitrators under a register I trust), "
        "`min:AMOUNT` (at least that at stake on a reversed ruling, on my "
        "scale, priced by my acceptances), `clean:DURATION` (no ruling "
        "reversed within it, on a record at least that long); a leg's "
        "resolver is the first both sides accept, never a party to it"),
    "require_credentials": _Setting(
        "LOOP_REQUIRE_CREDENTIALS", "", "--require-credentials ENTRIES",
        "what my wants require the giver to present (v6, R4): entries "
        "separated by `;`, each `CATEGORY KIND[,KIND...] [root:ID]... "
        "[age:DURATION] [min:AMOUNT]` — a statement of a category under "
        "CATEGORY, of one of the kinds (attested, signed, self-bonded), "
        "reaching a named root through registers no older than age, its "
        "deposit's free share at least min on my scale; unmet is never "
        "matched"),
    "require_point": _Setting(
        "LOOP_REQUIRE_POINT", "", "--require-point AMOUNT",
        "my neutral point on a no-show, on my scale, on every want I publish: "
        "what makes me whole — payments to the leg's other counterparties, "
        "the substitute, the inconvenience; whoever gives to me must have a "
        "deposit reserved covering it (admissibility by declaration, v5) or "
        "the leg is never matched. Not applied to my gives: no deposit "
        "stands behind a want"),
    "require_cancel": _Setting(
        "LOOP_REQUIRE_CANCEL", "", "--require-cancel AMOUNT",
        "what a cancellation costs at the far end of the ladder (at most "
        "require_point); the ladder rises from it to require_point over "
        "the lead to the leg's time term, in the shape of `ladder`"),
    "ladder": _Setting(
        "LOOP_LADDER", "linear", "--ladder SHAPE",
        "the cancellation ladder's shape over the lead at posting: linear "
        "(default), late (flat, then rising over the last quarter), early "
        "(rising over the first quarter, then flat), flat (a step at the "
        "window); the record carries only the points"),
    "require_accepts": _Setting(
        "LOOP_REQUIRE_ACCEPTS", "", "--require-accepts TABLE",
        "the durable assets I accept as compensation, with my price per "
        "unit on my scale: `CATEGORY... UNIT PRICE; ...` (e.g. "
        "`btc sat 1/2000; stablecoin-eur EUR 1`)"),
    "require_escrows": _Setting(
        "LOOP_REQUIRE_ESCROWS", "", "--require-escrows ESCROWS",
        "the escrows I accept for the deposit of whoever gives to me, on my "
        "wants: `mine` (the one `escrow` names) or addresses (0x…); a "
        "deposit in any other escrow, or in none, is not matched; empty: any"),
    "require_door": _Setting(
        "LOOP_REQUIRE_DOOR", "", "--require-door possession|photo",
        "the door witness my wants require of the person at the handover: "
        "`possession` (the default meaning: a fresh challenge signed with "
        "their key — they control it, nothing else is learned) or `photo` "
        "(possession plus the attested photo, which hands the counterparty a "
        "provable link from their face to their key: ask it only where the "
        "stakes need it, THREATS T19); empty: none"),
    "require_transfer": _Setting(
        "LOOP_REQUIRE_TRANSFER", "", "--require-transfer REGISTERS",
        "for registered goods (land, vehicles; I4): the title registers whose "
        "transfer of the item to me my wants accept as the handover witness "
        "— a give declaring `registry-transfer(ID)` for one of them; the leg "
        "is performed when that register shows the item held by me"),
    "oracle": _Setting(
        "LOOP_ORACLE", "countersign", "--oracle TYPE",
        "the witness my gives settle against: countersign (default), "
        "possession (I sign a fresh challenge at the door) or photo-match "
        "(possession plus my attested photo — the counterparty's device "
        "receives it and can link my face to my key, THREATS T19), or, for a "
        "registered item, registry-transfer(REGISTER) (the title register's "
        "transfer to the wanter is the performance, I4)"),
    "interval": _Setting(
        "LOOP_INTERVAL", "30s", "--interval DURATION",
        "how often `watch` polls the fold"),
    "now": _Setting(
        "LOOP_NOW", "", "--now TIME",
        "the clock (unix seconds or ISO-8601), for reproducible runs; "
        "default: wall clock"),
    "confirm": _Setting(
        "LOOP_CONFIRM", "auto", "--confirm MODE",
        "auto / on / off: auto asks at a terminal and proceeds in a batch "
        "unless a price was reused"),
    "render": _Setting(
        "LOOP_RENDER", "auto", "--render / --raw",
        "readable output (auto = on at a terminal, off in a pipe)"),
    "limit": _Setting(
        "LOOP_LIMIT", "auto", "-n N",
        "max result lines (auto = 50 at a terminal, all in a pipe; 0 = all)"),
    "bee_api": _Setting(
        "BEE_API", "http://localhost:1633", "--bee-api URL",
        "Bee node API endpoint, for swarm: stores", odag="bee_api"),
    "bee_batch": _Setting(
        "BEE_BATCH", "", "--bee-batch ID",
        "postage batch to pay for Swarm writes", odag="bee_batch"),
    "bee_signer": _Setting(
        "BEE_SIGNER", "", "--bee-signer KEY",
        "private key: publishes my swarm: book and is my maker identity",
        secret=True, odag="bee_signer"),
}

# Settings given as flags on this invocation (main() fills it): the flag layer
# of the table, applying to every command of a batch.
_OVERRIDES: dict[str, str] = {}

_TTY_LIMIT = 50


def _home_dir() -> str:
    return os.environ.get("LOOP_HOME") or os.path.join(
        os.path.expanduser("~"), ".loopmarket")


def _odag_home_dir() -> str:
    return _odag_settings.home_dir()


def _config_path() -> str:
    return os.path.join(_home_dir(), "config")


# The config file's format, reader and owner-only writer are odag's own
# (`ontodag.settings`, ontodag 0.31: the review's item 10, the settings
# half); loopmarket keeps only its table and its two-file precedence.

def _read_config() -> dict[str, str]:
    return _odag_settings.read_config(_config_path())


def _read_odag_config() -> dict[str, str]:
    return _odag_settings.read_config()


def _write_config(cfg: dict[str, str]) -> None:
    """Owner-readable only: the file can hold `bee_signer`."""
    _odag_settings.write_config(cfg, _config_path())


def _configured(key: str, flag=None) -> str:
    """flag > global flag > environment > loop config > odag config > default.

    Empty strings count as unset, so `BEE_BATCH=` does not shadow config.
    The odag layer exists for the settings the two tools share: configure
    the Bee node once in odag and `loop` inherits it; odag's active store
    is the default catalogue."""
    if flag:
        return flag
    if _OVERRIDES.get(key):
        return _OVERRIDES[key]
    setting = _SETTINGS[key]
    env = os.environ.get(setting.env)
    if env:
        return env
    cfg = _read_config()
    if cfg.get(key):
        return cfg[key]
    if setting.odag:
        odag_cfg = _read_odag_config()
        if odag_cfg.get(setting.odag):
            return odag_cfg[setting.odag]
    return setting.default


_ADDRESS_RE = re.compile(r"0x[0-9a-fA-F]+")


def _contract(key: str, value: str | None = None) -> tuple[str, str] | None:
    """What a contract setting (`beat`, `escrow`, `auction`) names, as
    (RPC, address), or None when it is empty: `chain:RPC_URL@CONTRACT`
    is both; an `escrow` may be the contract's address alone, RPC "", which
    an offer's record names and nothing reads (a declaration); an `auction`
    may be `memory:`, RPC "memory:" and no address. Anything else is
    refused wherever the setting is read, and by `set`: a clearing contract
    typed without `chain:RPC_URL@` read as no contract at all, the book's
    fills were the authority again, and an escrow misspelt went whole into
    the offer's record, its RPC with it."""
    spec = (_configured(key) if value is None else value).strip()
    if not spec:
        return None
    if spec.startswith("chain:"):
        rpc, _, address = spec[6:].rpartition("@")
        if rpc and address:
            return rpc, address
    elif key == "escrow" and _ADDRESS_RE.fullmatch(spec):
        return "", spec
    elif key == "auction" and spec in ("memory", "memory:"):
        return "memory:", ""
    other = {"escrow": ", or the contract's address alone (a declaration: nothing reads it)",
             "auction": " or memory:"}.get(key, "")
    # an endpoint is never printed, in whatever spelling it failed to read
    said = spec if "://" not in spec else spec.partition("://")[0] + "://…"
    raise ValueError(f"{key} is chain:RPC_URL@CONTRACT{other}, not {said}")


def _on_chain(key: str) -> bool:
    """Is the contract of this setting one this session reads?"""
    named = _contract(key)
    return bool(named and named[0] and named[1])


def _registry() -> str:
    """The announcement channel in effect: the `registry` setting, or ""
    when it is `none` (or `off`): no channel, my book alone."""
    spec = _configured("registry")
    return "" if spec.strip().lower() in ("none", "off") else spec


def _registry_is_default() -> bool:
    """Is the channel in effect the built-in one? Then a failure to read it
    (no `chain` extra, no network, no Bee node) is a note, never an error:
    a fresh install must work offline too."""
    return _registry() == DEFAULT_REGISTRY


def _default_book_spec() -> str:
    return "rs:" + os.path.join(_home_dir(), "book")


def _book_spec() -> str:
    return _configured("book") or _default_book_spec()


def _kept(key: str, value: str) -> str:
    """A setting's value as the config keeps it: every path in it
    absolute, as ontodag keeps its own store. The config is read from
    every directory, and a path kept as typed named another store from the
    next one: a catalogue with no word in it, a new and empty book. A flag
    and the environment are read where they are typed, as any path is."""
    def absolute(spec: str) -> str:
        for prefix in ("rs:", "file:"):
            if spec.startswith(prefix):
                return prefix + os.path.abspath(os.path.expanduser(spec[len(prefix):]))
        return spec
    if not value:
        return value
    if key == "catalogue":
        from ontodag.settings import normalize_spec
        return normalize_spec(value)
    if key == "book":
        return absolute(value.strip())
    if key in ("peers", "registry"):
        return ",".join(absolute(spec.strip()) for spec in value.split(",") if spec.strip())
    if key == "registers":
        return " ".join(f"{rid}{sep}{absolute(spec)}"
                        for rid, sep, spec in (pair.partition("=") for pair in value.split()))
    return value


def _peer_specs() -> list[str]:
    value = _configured("peers")
    return [s.strip() for s in value.split(",") if s.strip()] if value else []


# --------------------------------------------------------------------------- #
# Output streams (odag's ContextVars: an embedder captures both)
# --------------------------------------------------------------------------- #

_OUT = contextvars.ContextVar("loop_out", default=None)
_ERR = contextvars.ContextVar("loop_err", default=None)


def _out():
    stream = _OUT.get()
    return sys.stdout if stream is None else stream


def _err():
    stream = _ERR.get()
    return sys.stderr if stream is None else stream


def _isatty(stream) -> bool:
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def _want_render(args, out) -> bool:
    flag = getattr(args, "render_mode", None)
    if flag is not None:
        return flag
    value = _configured("render").strip().lower()
    if value in ("0", "off", "raw", "false", "no"):
        return False
    if value in ("1", "on", "render", "true", "yes"):
        return True
    return _isatty(out)


def _want_limit(args, out) -> int:
    value = _configured("limit", getattr(args, "limit", None))
    value = value.strip().lower()
    if value in ("auto", ""):
        return _TTY_LIMIT if _isatty(out) else 0
    if value in ("all", "none", "off"):
        return 0
    try:
        return max(0, int(value))
    except ValueError:
        raise ValueError(
            f"limit must be a number, `all` or `auto`, not {value!r}") from None


# --------------------------------------------------------------------------- #
# Files in the loop home
# --------------------------------------------------------------------------- #

def _read_json(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _without_secrets(url: str) -> str:
    """An endpoint as it may be shown: its scheme and host, and `/…` where
    it has a path, a query or a login. A provider's key is part of the RPC
    URL (`https://host/v2/KEY`), so no URL from the configuration is
    printed whole."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url)
    except ValueError:
        return "…"
    if not parts.scheme or not parts.netloc:
        return url
    host = parts.netloc.rpartition("@")[2]
    hidden = bool(parts.path.strip("/") or parts.query or parts.fragment or "@" in parts.netloc)
    return f"{parts.scheme}://{host}" + ("/…" if hidden else "")


def _shown(value: str) -> str:
    """A setting's value as `set` and `status` print it: every `chain:`
    spec with its RPC endpoint reduced to scheme and host
    (`chain:https://host/…@0xContract`), and any other URL likewise."""
    def one(spec: str) -> str:
        spec = spec.strip()
        if spec.startswith("chain:") and "@" in spec:
            rpc, _, address = spec[6:].rpartition("@")
            return f"chain:{_without_secrets(rpc)}@{address}"
        return _without_secrets(spec) if "://" in spec else spec
    return ", ".join(one(spec) for spec in value.split(",")) if value else value


def _redact(text: str) -> str:
    """`text`, an error's line, without what the configured endpoints keep
    to themselves: each RPC URL whole, and its path and query where they
    are long enough to be a key (an HTTP client's error names the path
    beside the host, not the URL)."""
    from urllib.parse import urlsplit
    text = str(text)
    for key in ("registry", "beat", "escrow", "auction", "bee_api"):
        for spec in (_configured(key) or "").split(","):
            spec = spec.strip()
            url = spec[6:].rpartition("@")[0] if spec.startswith("chain:") else spec
            if "://" not in url:
                continue
            text = text.replace(url, _without_secrets(url))
            try:
                parts = urlsplit(url)
            except ValueError:
                continue
            for piece in (parts.path, parts.query, parts.netloc.rpartition("@")[0]):
                if len(piece.strip("/")) >= 8:
                    text = text.replace(piece, "/…" if piece.startswith("/") else "…")
    return text


def _write_text(path: str, text: str) -> None:
    """`text` as the whole of a file in loop's home, private to its user,
    put in place in one step: written to a temporary file beside it and
    renamed over it. Written in place, a file cut short (a full disk, a
    kill, a value that could not be encoded half way) was left truncated:
    the drafts lost every draft after the one that failed, and `watch`
    stopped until its `seen` file was removed by hand (the 2026-11
    review's R5a F4 and R5b-24)."""
    os.makedirs(_home_dir(), mode=0o700, exist_ok=True)
    temporary = f"{path}.{os.getpid()}.tmp"
    try:
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                       encoding="utf-8") as fh:
            fh.write(text)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.remove(temporary)
        raise


def _write_json(path: str, value) -> None:
    _write_text(path, json.dumps(value, sort_keys=True))     # encoded whole before a byte is written
