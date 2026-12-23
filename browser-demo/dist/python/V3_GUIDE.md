# TourOps v3 — disruption and incident recovery
Independent educational prototype, fictional data, no employer affiliation.

## Run
Python 3.11+:
```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python dispatch.py --state runtime/v3-demo.json
```
Open http://127.0.0.1:8766. Start clock at Jan 8 2027 09:00 JST. Clock only moves forward. Existing v2 static recovery remains available until a live clock is set.

## Demonstrations
- At 09:30 check readiness/departure alerts. Missing check-in is not automatically considered no-show.
- Log B101 guide Hana delayed with ETA 10:30; compare continuity/speed/cost options. Explicitly absent guides are excluded. For store-wide guide absence use Unavailable guides control. Verify potential replacements against language, capacity, qualifications, availability and travel.
- Log B101 customer delayed until 10:30; alternative start times are generated, but need recorded variant-specific approval. Record consent and replan. No contact is sent.
- Clean scenario: log B101 guide arrived 09:55, customer arrived 09:58, started 10:00. At 11:45 log overrun expected finish 13:30. Hana's B104 at 13:00 is flagged as a cascading conflict; solver seeks replacement, preserves busy guide's occupancy and travel buffer.
- No-show: after 10:15 B101 can be closed only after explicit contact/confirmation evidence; cannot label arrived customer as a no-show.
- Fixed reservation activity cannot be shifted; ordinary activity blocks must remain inside supplied operating windows. No automatic attraction booking or complete route optimization.
- Compare recovery plans using synthetic cost assumptions, guest coverage, delay and handover actions. Closed and running tours are separate from open recovery totals. No business impact claims.

## Limitations
Local single-dispatcher demo. All guides, times, financial estimates, activities and bookings fictional. No authenticated user or guide mobile interface, live transport, weather, push notification, GPS, ticket availability or external booking platform integration. Activity model checks timings and fixed reservations; doesn't dynamically generate new attractions or recalculate internal travel between activities. Time is an explicit simulation clock (not an automatic wall-clock schedule). ETA after guide delay is manager-supplied, and alerts do not prove no-show. Conditional plan never automatically accepts a customer change. 
Tests: 28 automated cases. Browser JavaScript syntax checked; visual browser interaction and external integration not tested.
