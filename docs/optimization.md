# Advisory batch optimization

Phase 3 uses OR-Tools CP-SAT to assign independently validated Phase 2 layouts to existing orders. A batch reads the chosen orders, their products, and the carton catalogue in a single SQLite read transaction. The candidate pool is generated once per run using one configuration. Each benchmark strategy starts with the same saved stock and uses that pool. The pool keeps the Phase 2 carton-usage diversity and revalidates complete geometry before admitting each candidate. Selected layouts and aggregate stock usage are independently checked again before saving. See the [packing model](packing.md) for geometry and clearance rules.

## Assignment model

Let `x[i,c]` be a Boolean for choosing candidate `c` for order `i`, and `u[i]` a Boolean for leaving that order unassigned. Let `q[c,k]` be the number of cartons with SKU `k` used in layout `c`.

```text
for each order i:     sum(c, x[i,c]) + u[i] = 1
for each carton k:    sum(i,c, q[c,k] * x[i,c]) <= snapshot.stock[k]
for each asset k:     sum(i,c, q[c,k] * x[i,c]) <= 1
```

A candidate may use multiple cartons. Every unit contributes to the stock constraint. A single recovered asset retains its original catalogue SKU and can be allocated once across the whole batch. Recovery eligibility comes from Phase 2, including passed inspection, approval, and positive stock. Carton compatibility and handling notes remain operator review requirements. Assignments and stock balances are advisory and apply to the saved snapshot.

Stage A maximizes the number of assigned orders. Stage B fixes that number at the Stage A incumbent and minimizes the configured score. Each stage has its own time budget, with one worker and seed 0. The response preserves each solver status, exact integer incumbent objective, and the floating-point bound and relative gap where a feasible incumbent and finite bound are available. The objective stage receives the Stage A assignment as a hint. If Stage B returns no feasible improvement, the Stage A selection is retained. An equal-score Stage B optimum can establish the score proof while the unchanged incumbent remains selected. If Stage A returns no incumbent, the global plan has `solution_available: false` and Stage B is `NOT_RUN`.

`OPTIMAL` in Stage A proves maximum coverage over this finite pool. `OPTIMAL` in Stage B proves the best modeled score at the fixed coverage. A feasible Stage A can therefore coexist with a proven Stage B score at coverage that has yet to be proven maximal. These results apply to generated candidates and the stated model. [OR-Tools status reference](https://developers.google.com/optimization/cp/cp_solver)

## Objective modes

Cost is the sum of declared carton unit costs and recovered preparation costs in INR paise. Material is known new carton mass in grams if every admitted candidate has a known total. If any candidate has an unknown new carton mass, **the whole run** uses new carton count as the material proxy. Reported mass remains unknown where relevant. Void volume is total internal carton volume minus actual product cuboid volume, in mm³. Declared inputs cover carton purchase or usage and preparation costs. Rates, filler, and environmental impact require separate data.

For an axis, the reference is the largest value of that axis among the admitted candidates in the run. Normalized axis scores scale linearly against that reference and round half up to an integer. A zero reference contributes zero. With `N` orders, the cost-first and eco-first primary multiplier is `200N + 1`. Each secondary axis spans 0–100, so a one-unit primary improvement outweighs the entire batch's secondary scores.

| Mode | Stage B coefficient for a candidate |
| --- | --- |
| `cost-first` | Raw cost in paise × primary multiplier + normalized material + normalized void, with scale 100 |
| `eco-first` | Raw material in grams or carton count × primary multiplier + normalized cost + normalized void, with scale 100 |
| `balanced` | 50 × normalized cost + 30 × normalized material + 20 × normalized void, with scale 1,000 |

The response includes the basis, weights, scale, reference maxima, and formula. Integer coefficient totals are checked before model construction. Stable order IDs, candidate ordering, and one seeded worker keep runs reproducible when the solver completes in time. Wall-clock cutoffs can change the incumbent and proof status. Scores from separate snapshots can have different references or material bases. Compare their physical and cost metrics on the documented basis.

## API and saved runs

The API accepts 1–50 distinct order IDs, up to 10 physical items per order and 200 carton records per catalogue. Packing configuration can set up to 40 returned candidates per order and up to 10 cartons per candidate. Default stage limit is 1,000 ms and the validated range is 1–5,000 ms per stage.

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/api/planning/optimize` | Save one global optimization run |
| POST | `/api/planning/benchmark` | Save conventional, independent, and global plans over one pool |
| POST | `/api/planning/scenario` | Save an advisory shortage preview linked to its original run |
| GET | `/api/planning/runs` | List newest saved runs first, with `limit` and `offset` |
| GET | `/api/planning/runs/{run_id}` | Retrieve the full saved run by UUID |

Optimization and benchmark requests use the local Starter allowance. Check remaining orders at `GET /api/usage`. Both routes accept a UUID in the optional `Idempotency-Key` header to safely retry a saved request. Scenario previews use no allowance. See [starter usage](customer.md#starter-usage) for accounting and error responses.

With the [seeded backend](../README.md#synthetic-demo) running on port 8001, use the same body for optimization or benchmarking.

```bash
curl --fail-with-body -sS http://127.0.0.1:8001/api/planning/benchmark \
  -H 'Content-Type: application/json' \
  --data '{"order_ids":["DEMO-001","DEMO-002","DEMO-003","DEMO-004"],"mode":"cost-first","stage_time_limit_ms":1000}'
```

Use the response's run ID to simulate a shortage. The example ID below is a placeholder.

```bash
curl --fail-with-body -sS http://127.0.0.1:8001/api/planning/scenario \
  -H 'Content-Type: application/json' \
  --data '{"base_run_id":"00000000-0000-0000-0000-000000000000","stock_overrides":[{"sku":"DEMO-REC-01","stock":0}]}'
```

Each override must use a SKU in the parent snapshot and a stock value from zero to the saved quantity. A scenario regenerates the candidate pool against the copied inventory and inherits the parent packing configuration and solver limits. It can optionally change mode. The comparison records changes in eligible assignments, carton usage, absolute totals, and comparable matched-order deltas. Subsequent live catalogue edits leave the saved parent and scenario unchanged. A saved scenario can itself be used as the parent of another reduction.

Successful POSTs return 201 with a saved run. Input validation returns 422, unknown orders or runs return 404, and internal validation rejection returns 500 without publishing a plan. A solver without a feasible incumbent still returns its diagnostics and proof status in the saved run. Saved runs contain versioned documents with the input snapshot, solver and packing settings, candidate geometries, selected IDs, unassigned explanations, manual-review warnings, and comparison data. Resolve a selected `candidate_id` through the corresponding saved order's `pool.orders[].candidates` to retrieve the exact selected placement data.

The existing single-order endpoint remains available. See the [benchmark methodology and results](benchmarks.md) for baseline order, coverage comparisons, and measured scale.
