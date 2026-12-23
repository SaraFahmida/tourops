# TourOps v3 browser port

The original fictional scheduling/dispatch prototype runs unchanged Python modules inside Pyodide 0.27.7 (NumPy 2.0.2 / SciPy 1.14.1), using a Web Worker for its real MILP optimization. HTTP transport is replaced with local JSON messages; state is sessionStorage in this browser tab, isolated from other visitors. Reset is explicit. No API key, backend, real bookings or external provider contact. Runtime is loaded from pinned jsDelivr URL; initial download is ~35 MB and requires network access.

Start a local static server in dist: `python -m http.server 8766 --bind 127.0.0.1`. Open its URL to explore the fictional TourOps manifest, recovery, live operations, simulated consent and plan approval. Original modules, examples, and tests are under dist/python; browser_bridge.py is the adapter. No original Python engine changes. Existing source and tests retain original byte contents. See dist/python/V3_GUIDE.md for scenario demonstrations.

## Verify actual optimizer

Use Node 22+ and network access for the pinned runtime package:

```sh
cd verification
npm ci
node verify.mjs
```

The check runs the exact browser adapter in WebAssembly Python, performs baseline, disrupted and consent-dependent scheduling, verifies state restoration and reset, exercises a late-customer event and generated-variant consent, and runs 27 browser-compatible tests from the original 28-case Python suite (the subprocess CLI-only test is excluded because Pyodide cannot spawn OS processes; the unchanged full suite is for native Python). Tests use fictional evidence only. No live booking, customer, or provider interactions. The Pyodide distribution, NumPy, SciPy and OpenBLAS retain their own upstream licenses; the runtime is fetched from the pinned public CDN and is not committed here.

The browser resets use a fresh virtual filesystem path to preserve the original Dispatcher atomic-write semantics reliably across storage restoration and repeated resets.
