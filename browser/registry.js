// The books announced on the LoopBookRegistry (Gnosis), read in the page:
// the contract's event log, the latest announcement per owner, retractions
// removing it (loopmarket's announce.py, ChainAnnouncements, does the same
// through web3). In Freedom Browser the log comes through the browser's own
// chain access (window.ethereum, which checks log answers against several
// RPCs); elsewhere from a public RPC, which allows any origin.

import { keccak_256 } from "./vendor/noble-hashes/sha3.js";
import { hex, unhex } from "./swarm.js";

const utf8 = new TextEncoder();
const topic0 = (signature) => "0x" + hex(keccak_256(utf8.encode(signature)));

export const ANNOUNCE = topic0("Announce(address,string,uint8)");
export const RETRACT = topic0("Retract(address)");
const ROLES = ["maker", "clearing", "register"];

// EIP-55: the mixed-case address loopmarket writes as an offer's maker; the
// fold compares a book's owner with its offers' makers as strings.
export function checksummed(address) {
  const lower = address.replace(/^0x/, "").toLowerCase();
  const digest = hex(keccak_256(utf8.encode(lower)));
  let out = "0x";
  for (let i = 0; i < 40; i++) {
    out += parseInt(digest[i], 16) >= 8 ? lower[i].toUpperCase() : lower[i];
  }
  return out;
}

async function getLogs({ rpc, contract, fromBlock }) {
  const filter = { address: contract, fromBlock: "0x" + fromBlock.toString(16), toBlock: "latest" };
  if (globalThis.ethereum && typeof globalThis.ethereum.request === "function") {
    try {
      // A wallet may hold a request for its user; a read waits 10 s at most.
      const logs = await Promise.race([
        globalThis.ethereum.request({ method: "eth_getLogs", params: [filter] }),
        new Promise((_, reject) => setTimeout(() => reject(new Error("no answer")), 10_000)),
      ]);
      if (Array.isArray(logs)) return { logs, via: "the browser's chain access (window.ethereum)" };
    } catch {
      // not offered to this page, or no answer: the public RPC below
    }
  }
  const res = await fetch(rpc, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_getLogs", params: [filter] }),
  });
  const body = await res.json();
  if (body.error) throw new Error(`eth_getLogs: ${body.error.message}`);
  if (!Array.isArray(body.result)) throw new Error("eth_getLogs: the answer is no list of logs");
  return { logs: body.result, via: rpc };
}

const HEX = /^0x([0-9a-fA-F]{2})*$/;
const WORD = /^0x[0-9a-fA-F]{64}$/;
const word = (data, i) => data.slice(2 + 64 * i, 2 + 64 * (i + 1));

function decodeAnnounce(data) {
  const at = parseInt(word(data, 0), 16) / 32;          // where the string starts
  const role = parseInt(word(data, 1), 16);
  if (!Number.isInteger(at) || at < 2 || Number.isNaN(role)) return null;
  const length = parseInt(word(data, at), 16);
  const start = 2 + 64 * (at + 1);
  if (!Number.isInteger(length) || data.length < start + 2 * length) return null;
  const book = new TextDecoder().decode(unhex(data.slice(start, start + 2 * length)));
  return { book, role: ROLES[role] || "maker" };
}

// One log as an event of this registry, or null. A log is the RPC's word,
// and outside Freedom one RPC's alone: what is not this contract's event in
// the shape the contract emits is left out. Applied as it came, another
// contract's Retract removed a maker's announcement, and a log with one
// topic stopped the page.
function eventOf(log, contract) {
  try {
    if (!log || typeof log.address !== "string" || log.address.toLowerCase() !== contract.toLowerCase()) return null;
    if (!Array.isArray(log.topics) || log.topics.length !== 2 || !log.topics.every((t) => WORD.test(t))) return null;
    if (typeof log.data !== "string" || !HEX.test(log.data)) return null;
    const at = { block: BigInt(log.blockNumber), index: BigInt(log.logIndex) };
    const owner = checksummed("0x" + log.topics[1].slice(26));
    const kind = log.topics[0].toLowerCase();
    if (kind === RETRACT) return { ...at, owner, retract: true };
    if (kind !== ANNOUNCE) return null;
    const said = decodeAnnounce(log.data);
    return said && { ...at, owner, ...said };
  } catch {
    return null;                                        // a block number that is no number
  }
}

const order = (a, b) => (a.block < b.block ? -1 : a.block > b.block ? 1 : a.index < b.index ? -1 : a.index > b.index ? 1 : 0);

// The standing announcements: [{owner, book, role}], where they came from,
// how many logs the RPC gave and how many of them were not the registry's.
export async function standing(registry) {
  const { logs, via } = await getLogs(registry);
  const events = logs.map((log) => eventOf(log, registry.contract)).filter(Boolean).sort(order);
  const latest = new Map();
  for (const e of events) {
    if (e.retract) latest.delete(e.owner.toLowerCase());
    else latest.set(e.owner.toLowerCase(), { owner: e.owner, book: e.book, role: e.role });
  }
  const announcements = [...latest.values()].sort((a, b) => (a.owner < b.owner ? -1 : 1));
  return { announcements, via, logs: logs.length, skipped: logs.length - events.length };
}
