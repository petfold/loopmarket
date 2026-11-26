// node browser/test/test_registry.mjs
// registry.js on the logs an RPC may answer with: the registry's own events
// stand, and what is not one (another contract's log, a log of another
// shape, a number that is none) is left out and stops nothing.
import { standing, ANNOUNCE, RETRACT } from "../registry.js";
import { hex } from "../swarm.js";

let failures = 0;
const check = (ok, what) => { console.log(`${ok ? "ok  " : "FAIL"} ${what}`); if (!ok) failures++; };

const CONTRACT = "0xD4379E494a488411D964BebDb210C0bf628d97af";
const utf8 = new TextEncoder();
const word = (n) => n.toString(16).padStart(64, "0");
const pad = (h) => h + "0".repeat((64 - (h.length % 64)) % 64);
const owner = (b) => "0x" + "0".repeat(24) + b.repeat(20);
const at = (block, index) => ({ blockNumber: "0x" + block.toString(16), logIndex: "0x" + index.toString(16) });
function announce(who, book, role, block, index, address = CONTRACT) {
  const bytes = typeof book === "string" ? utf8.encode(book) : book;
  return { address, topics: [ANNOUNCE, owner(who)],
    data: "0x" + word(64) + word(role) + word(bytes.length) + pad(hex(bytes)), ...at(block, index) };
}
const retract = (who, block, index, address = CONTRACT) =>
  ({ address, topics: [RETRACT, owner(who)], data: "0x", ...at(block, index) });

async function read(logs) {
  globalThis.ethereum = { request: async () => logs };        // the browser's chain access
  const got = await standing({ rpc: "http://unused.invalid", contract: CONTRACT.toLowerCase(), fromBlock: 0 });
  // sorted here: the page lists by the mixed-case address
  return { said: got.announcements.map((a) => `${a.owner.slice(2, 6).toLowerCase()} ${a.book} ${a.role}`).sort(), skipped: got.skipped };
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const honest = [announce("aa", "swarm:loop-aaaaaaaa", 0, 100, 0), announce("bb", "swarm:loop-bbbbbbbb", 1, 101, 0)];
const standingNow = ["aaaa swarm:loop-aaaaaaaa maker", "bbbb swarm:loop-bbbbbbbb clearing"];

let got = await read(honest);
check(same(got.said, standingNow) && got.skipped === 0, "the registry's announcements stand");

got = await read([...honest, retract("aa", 102, 0), announce("bb", "swarm:loop-other", 0, 102, 1)]);
check(same(got.said, ["bbbb swarm:loop-other maker"]), "a retraction removes, a later announcement replaces");

got = await read([announce("bb", "swarm:loop-other", 0, 102, 1), retract("aa", 102, 0), ...honest.slice().reverse()]);
check(same(got.said, ["bbbb swarm:loop-other maker"]), "whatever order the logs come in");

const elsewhere = "0x" + "99".repeat(20);
got = await read([...honest, retract("aa", 102, 0, elsewhere), announce("bb", "swarm:forged", 0, 103, 0, elsewhere)]);
check(same(got.said, standingNow) && got.skipped === 2, "another contract's logs are not applied");

const noAddress = retract("aa", 102, 0);
delete noAddress.address;
got = await read([...honest, noAddress]);
check(same(got.said, standingNow) && got.skipped === 1, "nor is a log that names no contract");

const malformed = [
  { address: CONTRACT, topics: [ANNOUNCE], data: "0x", ...at(1, 0) },                                  // one topic
  { address: CONTRACT, topics: [ANNOUNCE, owner("cc"), owner("cc")], data: "0x", ...at(1, 1) },        // three
  { address: CONTRACT, topics: [ANNOUNCE, "0x1234"], data: "0x", ...at(1, 2) },                        // a short topic
  { address: CONTRACT, topics: [ANNOUNCE, owner("cc")], data: "0x", ...at(1, 3) },                     // no data
  { address: CONTRACT, topics: [ANNOUNCE, owner("cc")], data: "0x" + word(64) + word(0) + word(900), ...at(1, 4) },   // a length past the end
  { address: CONTRACT, topics: [ANNOUNCE, owner("cc")], data: "0x" + word(2 ** 40) + word(0), ...at(1, 5) },          // an offset past the end
  { address: CONTRACT, topics: [ANNOUNCE, owner("cc")], data: "0xzz", ...at(1, 6) },                   // no hex
  { address: CONTRACT, topics: [RETRACT, owner("aa")], data: "0x", blockNumber: "soon", logIndex: "0x0" },            // no block
  { address: CONTRACT, topics: [RETRACT, owner("aa")], data: "0x", logIndex: "0x0" },
  { address: CONTRACT, topics: ["0x" + "12".repeat(32), owner("aa")], data: "0x", ...at(200, 0) },     // another event
  { address: CONTRACT, topics: "none", data: "0x", ...at(1, 7) },
  null, 5, "log",
];
got = await read([...honest, ...malformed]);
check(same(got.said, standingNow) && got.skipped === malformed.length, "a log of another shape is left out and stops nothing");

got = await read([...honest, announce("cc", Uint8Array.of(0xff, 0xfe), 0, 105, 0), announce("dd", "x", 7, 106, 0)]);
check(got.said.length === 4 && got.said[2].startsWith("cccc �") && got.said[3] === "dddd x maker",
  "a book that is no UTF-8 reads as replacement characters; a role the page does not know is a maker's");

globalThis.ethereum = undefined;
globalThis.fetch = async () => ({ json: async () => ({ jsonrpc: "2.0", id: 1, result: "none" }) });
let refused = "";
try { await standing({ rpc: "http://unused.invalid", contract: CONTRACT, fromBlock: 0 }); } catch (e) { refused = e.message; }
check(refused.includes("no list of logs"), "an RPC answer that is no list is an error with its reason");

if (failures) { console.log(`${failures} failed`); process.exit(1); }
console.log("all passed");
process.exit(0);        // registry.js leaves its 10 s wait for the browser's chain access running
