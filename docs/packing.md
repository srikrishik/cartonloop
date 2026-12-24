# Phase 2 packing candidates

CartonLoop builds advisory layouts for one order at a time. The packing service reads the order, product records, and carton inventory in one SQLite read transaction, then searches that snapshot. Each returned layout has passed independent validation. Inventory remains available for subsequent requests, so alternatives for two orders can both reference the same recovered asset.

## Coordinates and data

The origin is the inside floor corner of each carton. X follows internal length, Y follows internal width, and Z follows internal height upward from the floor. Coordinates reference minimum corners in integer millimetres. Length, width, and height describe the listed product before rotation. For example, `WHL` maps the product width to X, height to Y, and length to Z.

An order quantity expands into separate physical items with stable IDs such as `DEMO-MUG:1`. Product IDs are scoped to the order. Each candidate has its own carton instance IDs, such as `box-01`, and retains the authoritative carton snapshot, including both dimension sets, tare, payload rating, stock, source, approval, costs, and known material mass. The `placements` array is the packing sequence for that carton. Each placement gives the item ID, selected rotation, original and oriented dimensions, product and envelope origins, envelope dimensions, product mass, and the support reference if elevated.

### Rotation, envelopes, and support

- The engine considers only declared rotations. Geometrically equivalent rotations are collapsed after filtering for permission, retaining the first allowed code in `LWH, LHW, WLH, WHL, HLW, HWL` order. Validation still checks the exact selected code.
- Clearance `c` expands each oriented dimension by `2c`. The product origin is the envelope origin plus `c` on each axis. Touching envelope faces are allowed, with no interior overlap or boundary crossing.
- Floor placements have envelope Z equal to zero. Every elevated placement must sit flush with full footprint containment on a single earlier placement in that carton. Both products must have zero clearance. A valid base is stackable, non-fragile, and has a known top-load rating. Every base in the support chain must carry the total product mass above it, including branches. The payload check uses the assigned product mass. These checks model cuboid geometry and declared load ratings for decision support.
- Stock applies within each candidate. Recovered cartons require a passed inspection and approval. Failed or rejected records and zero stock are excluded. An individual recovered asset can appear once per candidate. The current catalogue represents compatibility and handling notes as free text. A candidate using those records carries `validation.manual_review_required` and identifies the notes an operator must review.

## Search and validation

1. Check each eligible carton against each distinct product. Record specific reasons for a lack of fit, including clearance, allowed rotation, and payload. The search shortlist keeps a small eligible option for each product when possible, then favors cartons that can individually fit more of the order's product types.
2. Try up to four distinct stable item orderings based on descending occupied volume, largest dimension, mass, and packing load-bearing items first. For each eligible single-carton trial, try two sweeps. The engine checks floor and eligible support planes by increasing Z and forms extreme points from the carton origin, positive edges of envelopes intersecting that plane, and the lower corners of bases on that plane. Within a plane the first sweep checks Y then X and uses the canonical orientation order. The second checks X then Y and reverses the orientation order. The first position and orientation satisfying all modeled constraints wins for that step.
3. Try multi-carton layouts by placing each item in the first feasible open carton. If it fits none, open the first in-stock carton that fits it from a fixed size-first, declared-cost-first, or largest-volume-first list. Each trial starts from the same stock snapshot. A trial that stalls yields no partial layout.
4. The independent validator reconstructs envelopes and payload from authoritative inputs, verifies item coverage, identity, dimensions, rotation, clearance, coordinates, stock, eligibility, and checks all placement pairs for overlap. It checks that each support points to an earlier contact with full containment and works backwards through the support graph to sum descendant loads. Every completed layout goes through this validator before deduplication and measurement.
5. Deduplicate equivalent product geometry and carton usage across label swaps, repeated SKU instances, and alternate valid loading sequences. The candidate ID is a deterministic digest of the order ID and canonical geometry. Prefer one representative of each carton usage pattern before returning additional geometric arrangements. Ordering favors fewer cartons, lower declared cost, and smaller total internal volume, with the candidate ID as the stable final tie-break.

The packing endpoint accepts orders of 1–10 physical items and catalogues of up to 200 carton records. The search uses at most 24 carton types, 4 item orderings, 204 trials, and 60,000 placement checks per request. The defaults return up to 12 candidates and allow up to 10 cartons per candidate. Callers can set `max_candidates` to 1–40 and `max_cartons_per_candidate` to 1–10. Limits are deterministic work bounds. Elapsed time is measured separately and depends on the host and inputs.

The response reports shortlist cuts, requested carton or output caps, and a placement-budget interruption in `truncation_reasons`. Diagnostics return up to 60 distinct findings with an omitted count when applicable. `trials_started` covers complete, incomplete, and interrupted attempts. `complete_layouts` contains `feasible_layouts` and independently `rejected_layouts`. The feasible count is before deduplication and output limits. `no_candidate_found` means this search did not find a complete valid layout, and other arrangements may exist.

## Metrics

| Field | Calculation |
| --- | --- |
| Product mass and carton tare | Sum of the ordered product masses and sum of the empty carton masses, reported separately in grams |
| Internal volume | Sum of internal length × width × height of the used cartons |
| Occupied product volume | Sum of the original product cuboid volumes |
| Padded envelope volume | Sum of the padded placement cuboid volumes |
| Unoccupied product volume | Total internal volume minus occupied product volume, including clearance and other space outside the products |
| Utilization | `100 × occupied product volume / internal volume`, rounded to four decimal places |
| Declared packaging cost | Sum of carton unit costs plus sum of reuse preparation costs, once per carton, in INR paise. Both components are also returned separately. |
| New and recovered carton counts | Count of used carton instances by source |
| Known new carton material mass | Sum of recorded material weights for used new cartons. The result is `null` if any used new carton has unknown material mass and zero if the candidate uses only recovered cartons. |

Volumes are in cubic millimetres. External dimensions remain available for downstream shipping estimates. The totals cover declared catalogue inputs. Assessing actual filler, transit loads, rates, damage risk, and environmental impact requires separate data or physical verification.

## API and reproducible demo

Start the backend using the [local commands](../README.md#local-setup) and seed the synthetic data as shown in the [demo setup](../README.md#synthetic-demo). With that demo database running on port 8001, request the multi-product order.

```bash
curl --fail-with-body -sS http://127.0.0.1:8001/api/packing/candidates \
  -H 'Content-Type: application/json' \
  --data '{"order_id":"DEMO-002","max_candidates":12,"max_cartons_per_candidate":10}'
```

The read-only POST returns 200 for a valid request, including a search with zero candidates. An unknown order returns 404. Invalid limits, requests, and orders or catalogues beyond the packing scope return 422. The response contains layouts, inventory usage, metrics, validator findings, explanations, and search statistics. Each candidate evaluates one order and the stock snapshot it saw. Batch-level stock allocation is a later phase.

Run the CLI to seed a fresh temporary database and evaluate all four synthetic orders. Add `--full` for serializable placement geometry and validation details.

```bash
source .venv/bin/activate
python -m backend.app.packing.demo
python -m backend.app.packing.demo --full
python -m pytest -q backend/tests
python -m pytest -q -s backend/tests/test_packing.py -k ten_item
```

See [catalogue assumptions](catalogues.md#synthetic-demonstration-assumptions) for demo provenance.

## Verification results

This local Uvicorn run used a temporary SQLite database and the unchanged synthetic fixtures. Timing is engine time reported by the endpoint. Manual review applies to all 11 returned layouts because the selected product or carton records contain operator notes.

| Order | Trials started | Complete layouts | Validated layouts | Validator rejections | Unique candidates returned | Engine time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DEMO-001 | 4 | 4 | 4 | 0 | 3 | 2.736 ms |
| DEMO-002 | 14 | 8 | 8 | 0 | 4 | 6.122 ms |
| DEMO-003 | 4 | 4 | 4 | 0 | 3 | 1.823 ms |
| DEMO-004 | 2 | 2 | 2 | 0 | 1 | 0.945 ms |

All four orders returned candidates. Six trials for DEMO-002 ended without a complete layout. DEMO-002 yielded both single- and multi-carton options. DEMO-004 yielded one option using `DEMO-REC-01`. The database file and reported carton stock were unchanged by the live requests.

The full backend suite passed 103 tests in 19.54 seconds, including all 40 Phase 1 tests. Starlette emitted the existing HTTPX TestClient deprecation warning. Three bounded 10-item fixtures covered a one-carton fit in 10.389 ms, a five-carton fit in 17.844 ms, and a stock shortage with no candidate in 7.357 ms. These small fixtures measure individual-order behavior. Python dependency consistency and the existing frontend production build passed. The Vite build took 6.68 seconds.
