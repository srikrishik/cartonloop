# Reproducible planning benchmarks

## Method

Use the same catalogue snapshot, inventory quantities, mode, packing options, and validated candidate pool for all three strategies. The sequential baselines both process ascending case-sensitive order IDs. Every strategy tracks a separate stock balance.

| Strategy | Selection policy |
| --- | --- |
| Conventional sequential | Prefer a feasible all-new layout. Within that group choose fewer cartons, then the smallest total internal carton volume, then the lowest declared cost. If no all-new layout can be assigned from the remaining stock, apply the same ranking to recovered or mixed layouts. |
| Independent sequential | Select the best in-stock layout for the current order by its configured mode coefficient. Earlier choices consume simulated availability for subsequent orders. |
| CartonLoop global | Use the same layouts in a joint CP-SAT model. Maximize assigned-order coverage first, then optimize the configured score. |

Candidate ID resolves ties in both sequential baselines. Compare coverage first, including assigned physical items. The API exposes absolute totals for each strategy. A cost saving or material and void difference is calculated only on the intersection of assigned order IDs. Matched cost savings are reference minus result, so negative values indicate that the result costs more on the same orders. Other matched deltas are result minus reference. An empty intersection yields unavailable matched totals. New carton count is an explicit proxy when material weights are missing. Recovered usage is a count of cartons allocated in the model.

Planning time covers snapshot loading where applicable, packing, allocation, independent checks, and analysis through result assembly. Allocation time includes model construction and both solver stages for the global strategy. API transfer and history serialization and writes are outside these measurements. All measurements are from bounded synthetic runs on the local WSL environment.

## Reproduce

```bash
source .venv/bin/activate
python -m backend.app.planning.demo --mode cost-first --stage-time-limit-ms 2000 --sizes 4 10 25 50
python -m backend.app.planning.demo --mode balanced --sizes
python -m pytest -q backend/tests
```

The CLI seeds the existing demo CSVs into a temporary database, benchmarks them, and removes one recovered asset in a saved shortage preview before closing that database. The separate regression and scale datasets are deterministic inputs in [fixtures.py](../backend/app/planning/fixtures.py). The scale dataset cycles product patterns with 1–10 items, varied carton sizes and stock, approved recovered lots and individual assets, and a pending recovered asset. All dimensions, masses, stock, and costs are synthetic.

## Existing four-order demo

This measured cost-first run had 11 candidates and generated the pool in 7.918 ms. Global allocation took 152.575 ms, and total planning took 164.491 ms. CP-SAT reported `OPTIMAL` in both stages for the finite candidate pool.

| Strategy | Orders assigned | Physical items assigned | Packaging cost (paise) | New / recovered cartons | Void (mm³) | Utilization | Known new material (g) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Conventional | 4 / 4 | 5 / 5 | 5,450 | 4 / 1 | 8,488,060 | 41.18% | 362 |
| Independent | 3 / 4 | 4 / 5 | 3,250 | 2 / 1 | 6,202,060 | 33.95% | 194 |
| Global | 4 / 4 | 5 / 5 | 5,450 | 4 / 1 | 8,488,060 | 41.18% | 362 |

| Global assignment | Carton usage |
| --- | --- |
| DEMO-001 | 1 × DEMO-WIDE |
| DEMO-002 | 2 × DEMO-SMALL |
| DEMO-003 | 1 × DEMO-SMALL |
| DEMO-004 | 1 × DEMO-REC-01 |

Global tied conventional packing on the measured outcomes. Independent allocation put `DEMO-002` in the scarce recovered carton and left `DEMO-004` unassigned. Global assigned one additional order. On their three matched orders, global cost **1,350 paise more** and used 168 g more known new material and 516,000 mm³ more void. All strategies had zero independent geometry or aggregate inventory violations. Demo assignments retain their operator manual-review flags.

## Hand-checkable stock contention

The separate Phase 6 showcase extends the stock contention example to equal coverage and a three-item packing layout. Reproduce its fixture and cost, material, and volume comparisons from the [showcase guide](showcase.md).

`STOCK-01` contains a 60 × 40 × 40 mm item, and `STOCK-02` contains an 80 × 50 × 50 mm item. `NEW-SMALL` has a 70 × 45 × 45 mm interior and costs 700 paise. `REC-ONLY` has a 90 × 60 × 60 mm interior, a declared cost of 250 paise, and 75 paise preparation. Each carton has one unit of stock. Both items fit the recovered carton. Only `STOCK-01` fits the new carton.

Independent cost-first planning selected the 325-paise recovered option for `STOCK-01` and assigned 1 of 2 orders. Global selected the new carton for `STOCK-01` and saved the recovered carton for `STOCK-02`, assigning 2 of 2 for 1,025 paise. Conventional also assigned both at that cost. On the one shared order, global cost 375 paise more than independent planning. The pool contained four candidates, and both global solve stages reported `OPTIMAL`.

## Inventory shortage preview

Reducing `DEMO-REC-01` from one unit to zero in the original demo snapshot left `DEMO-004` without an eligible candidate. Global coverage fell from 4 of 4 to 3 of 4, the recovered carton count fell from one to zero, and modeled total cost changed from 5,450 to 4,600 paise. On the three orders present in both plans, the cost difference was zero. The scenario produced seven candidates, both stages reported `OPTIMAL`, and live carton quantities remained unchanged.

## Batch-scale measurements

These varied synthetic batches used cost-first and a 2,000 ms time limit per solver stage. Each scale case includes the full three-strategy benchmark. Both global solve stages reported `OPTIMAL` over the finite candidate pool in all four cases, with zero independent validation and aggregate inventory violations.

| Requested orders | Physical items | Candidates | Conventional assigned | Independent assigned | Global assigned | Global items assigned | Generation (ms) | Global allocation (ms) | Total planning (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 8 | 30 | 4 | 4 | 4 | 8 | 38.878 | 49.149 | 91.827 |
| 10 | 33 | 81 | 9 | 10 | 10 | 33 | 210.291 | 46.466 | 268.516 |
| 25 | 91 | 199 | 24 | 24 | 25 | 91 | 555.550 | 73.888 | 659.638 |
| 50 | 183 | 406 | 46 | 47 | 49 | 182 | 1,189.196 | 468.134 | 1,716.782 |

The 4-order scale fixture gives a fully matched cost comparison. Global cost 3,995 paise versus 6,925 conventional and 5,495 independent. An earlier concurrent run at the default 1,000 ms limit returned Stage A `UNKNOWN` for the initial four-order demo. That run reported no global incumbent and omitted global comparisons for the affected result. The table uses the subsequent isolated run. Solver limits and elapsed times are reported separately because local scheduling and initialization affect measured time.
