# TourOps v3 — Tour Dispatch & Disruption Recovery

**[Live interactive app](https://tourops-shara.convivialfoxglove2.chatgpt.site)** · No sign-in required · First load downloads the browser Python runtime.

An AI-assisted educational prototype, supplied as a learning scaffold and reviewed and tested by Shara Fahmida Islam. Inspired by the operational challenges of inbound tourism, with **entirely fictional** guides, bookings, itineraries, travel estimates and costs. No employer affiliation or live booking integration.

## Overview
- Validate booking exports with a read-only quality gate, including duplicate IDs, guide overlap, capacity, timestamp and handover checks.
- Model guide check-ins, delayed or absent guides, customer arrival and no-shows, activity windows, overrunning tours and cascading itinerary conflicts.
- Compute feasible recovery assignments using a mixed-integer linear program (SciPy/HiGHS); compare continuity, speed and estimated cost while maximizing booking and guest coverage.
- Keep conditional route changes separate until variant-specific customer consent is recorded; publish only local plan snapshots.
- Preserve an audit trail and enforce language, qualification, capacity, availability and travel constraints.

**Technology:** Python, NumPy, SciPy MILP, local JSON persistence, HTML/CSS/JavaScript, standard-library HTTP server, unittest, GitHub Actions, Web Workers and Pyodide (WebAssembly).

**Local application:** Python 3.11+; install dependencies from requirements.txt and run `python dispatch.py --state runtime/demo.json`. Open http://127.0.0.1:8766. Run `python -m unittest discover -s tests -v` for all 28 automated tests.

On December 24, 2026 (JST), the 28 tests passed on the extracted source and the actual local UI was verified with the fictional rain + guide absence scenario: 3 of 5 bookings were covered without new consent while the two conditional alternatives could cover the remaining bookings. This is a simulation, not measured business performance.

## Browser deployment

The [browser demo source](browser-demo/README.md) runs the original Python dispatcher, event model and SciPy MILP optimizer in a dedicated Pyodide Web Worker. Each browser tab has isolated simulation state; no server-side database or real customer information is required. The first visit loads the pinned Python runtime and scientific libraries. The supplied local HTTP server remains available unchanged for native Python development.

Verification: 28/28 native automated tests passed locally and in GitHub Actions. All 27 browser-compatible original tests passed in the actual WebAssembly runtime; one CLI subprocess-only test is explicitly excluded because browsers cannot spawn OS processes. Browser adapter checks verified baseline and disruption recovery, consent, plan acknowledgement, restoration, reset, delayed customers and generated variant approval. The live interactive app was separately verified in a browser: rain and guide absence recovered 3/5 bookings; adding fictional consent for one specific alternative increased coverage to 4/5.

See [V3 guide](V3_GUIDE.md) for the full event model and demonstration steps, and [V2 guide](V2_GUIDE.md) for the prior recovery version. The original read-only booking quality documentation is retained below.

---

**Version 3: [V3_GUIDE.md](V3_GUIDE.md) · [Git handoff](GIT_HANDOFF.md).**

**Version 2 is available: [V2_GUIDE.md](V2_GUIDE.md). The original CLI documentation below is retained.**

# Booking Quality — read-only booking export validation

A standard-library Python quality gate inspired by tour booking and administrative workflows. It audits a real input CSV and produces actionable exception reports, without modifying the source file or exposing customer names. The demonstration is fictional; no tour company or real bookings are represented. This is an AI-assisted learning scaffold.

## Run

Python 3.11+ recommended; no dependencies.

```sh
python -m unittest discover -s tests -v
python booking_quality.py examples/bookings.csv --buffer 15 --json audit.json --csv exceptions.csv
```

Exit codes: 0 no error records (warnings possible), 1 audit completed with errors, 2 invalid input or processing failure. For the supplied example, exit 1 is expected. The outputs can be opened in a text editor or spreadsheet. Outputs must be distinct from source and each other.

## Data contract

Required CSV columns: booking_id, guide_id, start_at, end_at, guests, capacity, status. Dates must contain an explicit time and UTC offset (or Z); timestamps are compared in UTC. Counts must be positive integers. Status is confirmed, pending or cancelled. Identifiers are case-sensitive. Additional named columns are ignored, including names, email addresses and phone numbers. Report record numbers are one-based data record indices, not physical file line numbers.

## Rules

- Detect repeated required fields for a booking ID and conflicting versions of the same ID; neither is removed from input.
- Reject malformed rows, missing IDs, invalid timestamps, invalid intervals, invalid counts, unknown statuses and bookings over their stated capacity.
- Missing guide is an error for a confirmed booking and a warning otherwise.
- Compare active bookings for the same guide after UTC normalization. Confirmed/confirmed overlaps are errors; overlaps involving pending bookings are warnings.
- Configurable turnaround buffer flags adjacent appointments too close together; cancelled bookings do not consume guide time.
- Exact duplicate rows are collapsed only for conflict analysis. Conflicting versions remain visible for manual reconciliation.
- Flag whitespace and status casing for review. Report only rule codes, severity, affected record numbers and fixed explanations, not raw customer fields or identifiers.

## Observed local sample

12 fictional records audited; 9 records have errors, 1 has warnings only and 2 are clean. Seven issues: one conflicting ID, one identical duplicate, one guide overlap, one invalid interval, one invalid timestamp, one over-capacity booking and one turnaround warning. Issues and affected records are different units. The actual JSON and CSV files are in `evidence/`. The SHA-256 of the input snapshot supports reproducibility. These figures are from a deliberately constructed test file, not real booking defects or measured workplace savings.

## Limits and next work

- The tool checks stated capacity; it cannot independently know the real vehicle or provider capacity.
- The turnaround buffer is policy input, not a real route or journey-time estimator.
- It cannot infer whether conflicting rows are corrections or separate bookings; human review is required.
- It does not validate prices, external availability or customer identity. No automated booking changes or external calls.
- CSV limit: 25 MB, 50,000 records, and 100,000 potentially overlapping comparisons; dense inputs should be partitioned by date or guide with appropriate boundary overlap.
- No live AI, cloud or booking system integration is implemented. Deterministic rules are safer for these known checks. A future AI-assisted column mapper for Japanese/English export schemas could be tested against reviewed examples; it must never silently change a booking.
- For personal work, manually create a labeled set including overnight bookings, timezone offsets, missing capacity, multilingual source labels and overlapping guides. Add a rule, verify false positives and document decisions.

## Interview discussion

Explain how comparing UTC timestamps prevents false overlaps, why duplicate and conflicting ID checks differ, why cancelled and pending reservations are handled differently, and how input hashing plus read-only outputs support accountability. Clearly disclose your personal contribution and the AI-assisted starter implementation.
