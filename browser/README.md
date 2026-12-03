# loopmarket on Swarm, in the browser

The market as the books announced on Gnosis say it is: the page reads the
LoopBookRegistry's events (through Freedom Browser's chain access, or the
public RPC), each announced book's newest root through its Swarm feed, folds
the books with loopmarket's own `Aggregator` under Pyodide
(`loopmarket.browser.MarketPage`), and lists the open offers. It also keeps
your saved searches in a local file, never on Swarm, and marks what is new
after each reading (`SavedSearches`). With a key file it makes your own
offers from a line as `loop give` does, signs, publishes and withdraws
them in your book, and announces the book (`MakerBook`, `announce.js`).
Design: `docs/plans/BROWSER.md` §5a, §5b, §5c.

Stable address (a feed manifest; every publish advances the feed, so it
always opens the current version): `bzz://a0e5384ab667abe869c07c97c21a8e4b9dd68332f8c0760d9db60af31672b340/`. The publisher key is
`~/.ontodag/page-feeds/loopmarket.key` on the publishing machine (never
committed); `ontodag/demo/freedom/page_feed.py` makes and moves the feed.

Names: `bzz://loopmarket.gwei/` in Freedom Browser, `https://loopmarket.gwei.domains/`
in any browser, and `http://localhost:1633/bzz/loopmarket.eth/` with a local Bee
node such as Swarm Desktop, no gateway (all resolve the feed).

Published: `bzz://2abb4979d03acd202fe547cdb1902b86b06bd9ce16c341cd9cfe4d9a2e6b5442/`
(2026-10-15, feed update 5: loopmarket 0.18.0 with ontodag 0.34.0, your
offers and announcing included; before it `56f9ce1b…`, read-only;
Pyodide loaded from the shared folder `PYODIDE` in ontodag's `runtime.js`;
through a node: `http://localhost:1633/bzz/2abb4979d03acd202fe547cdb1902b86b06bd9ce16c341cd9cfe4d9a2e6b5442/`;
in any browser, serve `dist/` and add `?gateway=https://api.gateway.ethswarm.org`).

| file | what it is |
|---|---|
| `index.html`, `app.js` | the page: open offers (with a filter), your saved searches (a local file), your own offers under a key file (prepare, publish, withdraw, announce), the books announced on the registry, what the fold left out |
| `registry.js` | the registry's events, decoded in the page; the latest announcement per owner. Only this contract's events in the shape it emits are taken; the rest are counted and left out |
| `announce.js` | the transaction `loop announce` sends, built and signed in the page with the key file |
| `build.py` | assembles `dist/`: the page, ontodag's `demo/freedom/swarm.js` with its keccak, `localfile.js`, `pycall.js`, `publish.js` and `runtime.js` (one source), wheels built from the recordstore, ontodag and loopmarket checkouts; `--publish --batch ID` uploads it. Pyodide comes from the shared folder on Swarm, as in ontodag's page, at the address `runtime.js` fixes: no link names it, and `?gateway=` says only where books are read |
| `check.py` | runs `dist/` in Chromium through a stand-in for Freedom's provider (or `--url`, as a node or with `?gateway=`) and compares the offers with the same fold computed natively; then drives the saved searches through the page's buttons against the native search. `--publish` makes, publishes and withdraws an offer under a throwaway key: on Freedom's path the stand-in keeps the page's writes in memory (nothing uploaded, no postage) and declines one halfway; with `--url` they go to Swarm through the node. `--bridge retry` forces reading by retrying; `--iphone` runs the page as an iPhone does |
| `freedom_check.cjs` | runs the published page in real Freedom Browser from a Freedom checkout |
| `test/` | the page's own scripts under node, run by `tests/test_page_js.py`: `test_announce.mjs` (the announcement against eth_account's bytes), `test_registry.mjs` (the registry reader on the logs an RPC may answer with). The same file runs ontodag's `test_runtime.mjs` on this page's `app.js`, and opens the page in Chromium by a link that names another site for the runtime (with playwright) |

Run `check.py` with the checkouts on the path:
`PYTHONPATH=src:../ontodag/src python3 browser/build.py && PYTHONPATH=src:../ontodag/src python3 browser/check.py --publish`.
It needs a Bee node, playwright with its Chromium (`playwright install
chromium`), the `build` package for the wheels, and Pyodide's npm copy
beside ontodag's page (`npm install` in `../ontodag/demo/pyodide`).
