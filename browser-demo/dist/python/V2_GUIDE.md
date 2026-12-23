# TourOps v2 — dispatch disruption recovery
Shara Fahmida Islam · Independent portfolio project using invented bookings and guides, inspired by tour coordination experience.

## Run
```sh
python -m pip install -r requirements.txt
python dispatch.py
```
Open http://127.0.0.1:8766. State persists in runtime/state.json. Use `--state runtime/new-demo.json` for a clean run.
CLI example:
```sh
python tour_ops.py --absent Hana --blocked outdoor
python tour_ops.py --absent Hana --blocked outdoor --approve B101:museum --approve B102:craft
```
The original booking_quality.py audit CLI remains available.

## Demonstration
Five fictional tours totaling 34 guests. First recover with no disruption: all five covered with original guide plans. Simulate rain and Hana's absence: three covered (19 guests), two require itinerary approval. The conditional optimized alternative covers all five if the two specific customer permissions are granted. Record explicit consent for B101 museum to make four bookings confirmed-eligible. Record B102 craft for five. Approve a snapshot and see manager handover tasks. Consent withdrawal invalidates prior approved snapshot.
 
The primary plan never silently changes an itinerary without recorded consent; conditional recovery is a separate proposal. Guides must meet language, capacity, qualification, availability, route travel and handover constraints. Missing routes are incompatible. The optimizer prioritizes number of bookings, guests, itinerary continuity, guide continuity and then a travel-friction proxy. Candidate rejection evidence explains why options were excluded. It is not a route optimizer or a live weather service; advisories and travel estimates come from the scenario. The original booking audit checks CSV input quality separately; converting external booking records into optimizer-ready scenarios is not implemented.

## Proof and boundaries
```sh
python -m unittest discover -s tests -v
```
See evidence/v2-tests.txt and evidence/http-smoke.txt. All data is synthetic. No real customer consent, no email/booking-system actions, no production auth, and no actual business outcomes claimed. A deployment would need privacy safeguards, authenticated roles, secure persistent storage, and approved booking, weather and routing adapters.
