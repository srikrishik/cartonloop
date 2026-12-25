# Phase 6 showcase

The synthetic showcase represents a small retailer shipping gift assortments, tea, jam, and soap. Dimensions, weights, stock, costs, and handling notes are illustrative inputs. The [original demo](benchmarks.md#existing-four-order-demo) remains a separate benchmark, with its unchanged fixtures and less favorable matched comparison against independent planning.

## Dataset and measured benchmark

| Order | Physical items |
| --- | --- |
| `SHOW-001` | One tea tin, one glass jam jar, and one soap bar |
| `SHOW-002` | Two tea tins |
| `SHOW-003` | One large gift assortment |
| `SHOW-004` | One large gift assortment |

Tea measures 80 × 50 × 60 mm, jam 62 × 70 × 68 mm, soap 60 × 45 × 35 mm, and the large assortment 205 × 140 × 108 mm. The jam has 5 mm clearance per face and the large assortment has 5 mm clearance per face. The former may turn in the horizontal plane and the latter remains in its declared orientation. All products are non-stackable. [Product fixture](../data/showcase/products.csv) · [Order fixture](../data/showcase/orders.csv)

| Carton | Interior (mm) | Stock | Recorded board mass | Cost per use |
| --- | --- | ---: | ---: | ---: |
| `SHOW-COMPACT` new | 190 × 125 × 94 | 2 | 104 g | ₹10.00 |
| `SHOW-LARGE` new | 245 × 175 × 138 | 2 | 218 g | ₹25.00 |
| `SHOW-REC-01` approved recovered asset | 230 × 165 × 126 | 1 | 184 g | ₹3.50 + ₹2.50 preparation |
| `SHOW-HOLD` pending inspection | 230 × 165 × 126 | 1 | 184 g | ₹3.00 + ₹2.50 preparation |

The pending carton is excluded by the existing approval and inspection rules. Payload and all other declarations are in the [carton fixture](../data/showcase/cartons.csv).

From the repository root, using the project's installed dependencies:

```bash
source .venv/bin/activate
python -m backend.app.planning.demo --showcase --mode cost-first --stage-time-limit-ms 5000
python -m backend.app.planning.demo --mode cost-first --stage-time-limit-ms 5000 --sizes
```

The first invocation seeds only the showcase in a temporary SQLite database and runs the same planning service as the application. The second reproduces the original demo and stock-contention cases in separate temporary storage. Each strategy receives identical inputs and retained candidates. The unchanged selection policies are described in the [benchmark methodology](benchmarks.md#method).

| Strategy | Orders | Physical items | Cost | New / recovered cartons | Known new board | Internal void |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Conventional | 4 / 4 | 7 / 7 | ₹70.00 | 4 / 0 | 644 g | 8.989680 L |
| Independent | 4 / 4 | 7 / 7 | ₹66.00 | 3 / 1 | 540 g | 11.538880 L |
| Global | 4 / 4 | 7 / 7 | ₹51.00 | 3 / 1 | 426 g | 7.854630 L |

Global saved ₹19.00 (27.14%) and 218 g of new board against conventional, and ₹15.00 (22.73%) and 114 g against independent, on the same four orders and seven items. Conventional used the new large cartons for both large assortments. Independent assigned the recovered asset to the first flexible order, saving ₹4.00 there. Global used the compact carton for that order and saved the recovered asset for one large assortment, where the replacement saved ₹19.00. Either large order can use the recovered carton at the same cost. These are modeled carton and preparation costs and recorded new board masses.

The measured isolated run retained 22 candidates, took 56.990 ms to generate candidates and 107.582 ms overall, and spent 38.655 ms on global allocation. Both CP-SAT stages reported `OPTIMAL` over the retained candidate pool. Every strategy reported zero independent validation and aggregate inventory violations. Times vary with the machine and solver scheduling.

In the measured `SHOW-001` layout, all three items use rotation `LWH`. The tea, jam, and soap product origins are (0, 0, 0), (85, 5, 5), and (0, 50, 0) mm. Orbit upward to see the soap behind the tea. The saved jam origin includes the 5 mm per-face clearance.

## Carton sizing

Start from an assigned carton in a saved optimization, benchmark, or shortage preview. CartonLoop revalidates the saved layout against its original snapshot. It sizes each interior side to the largest occupied padded-envelope coordinate on that axis, plus any user-entered extra length, width, or lid allowance. Existing clearance is already in the envelope. Coordinates and the supporting floor stay in place. Product volume divided by suggested internal volume gives utilization.

The design accepts 1–25 mm integer board thickness and 0–1,000 mm of extra space per axis. Suggested interior sides must be 10–2,500 mm. The conceptual net uses alternating length and width panels, a seam tab, and four flaps at each end. Its nominal fold pitches are each internal dimension plus one board thickness. Solid lines mark cuts and dashed lines mark folds. The download is an SVG, with millimetre dimensions and labels. The arrangement is checked geometrically against the suggested interior using the saved payload limit and recorded handling. Board performance, physical insertion, scoring and crush allowances, machine tolerances, and structural capacity require separate review. The design leaves stock, history, and Starter usage unchanged.

## Packaging carbon

A saved benchmark compares conventional and global packing on their intersection of assigned orders. Each material and carton-source row uses only recorded carton material grams from the saved layout. Each contribution is `mass_g ÷ 1000 × factor_kgCO2e_per_kg`. An unused group contributes zero. Missing mass or a missing applicable factor for any used carton makes the strategy total unavailable. The estimate reports baseline minus global in kg CO₂e and as a percentage of a positive baseline when both totals are available. Negative reduction means the modeled global emissions are higher.

The optional reference is **0.491 kg CO₂e/kg** of newly manufactured corrugated packaging, equivalent to FEFCO's **491 kg CO₂e per metric tonne**. The 2021 European industry data were published in 2022. The cradle-to-grave result includes fossil and biogenic emissions, removals, direct land-use effects, and a closed-loop recycling assumption. The reported average recycled fibre content is 88%. The reference represents those European conditions and should be selected only when applicable. [FEFCO primary report](https://www.fefco.org/sites/default/files/files/The%20carbon%20footprint%20of%20corrugated%20packaging%202021.pdf)

A reused carton has a different basis from a newly manufactured carton made with recycled fibre. The app requires a separate, positive documented factor for recovered packaging when used. To use your own data, enter a factor, source, data year, and geography for each used material and carton source. Declare a common system boundary and use compatible methods, including a per-use allocation for recovered packaging where applicable. The app validates inputs and arithmetic. The operator must verify geographic, material, and life-cycle applicability. For the synthetic showcase, the European reference models 0.316204 kg CO₂e conventional and a 0.209166 kg CO₂e global new-board contribution. The global total and reduction remain unavailable because the showcase has no applicable recovered-carton factor.

Carbon stays separate from board mass and packaging cost. Estimates cover carton material under the selected factors. Product footprint, void fill, outbound shipments, damage, and recovery activity require separate data. These figures are modeled estimates with the stated boundaries.

## Manual verification

Start a fresh showcase database and FastAPI on port 8001 in one terminal at the repository root:

```bash
source .venv/bin/activate
phase6_manual=$(mktemp -d /tmp/cartonloop-showcase-manual.XXXXXX)
python -m backend.app.cli seed-showcase --db "$phase6_manual/showcase.sqlite3"
CARTONLOOP_DB_PATH="$phase6_manual/showcase.sqlite3" \
  python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

Start Vite in another terminal at the repository root:

```bash
CARTONLOOP_API_TARGET=http://127.0.0.1:8001 npm --prefix frontend run dev -- --port 5174 --strictPort
```

1. Open **Optimization**, select all four `SHOW` orders, choose **Cost-first**, enter 5,000 ms per stage, and choose **Run benchmark**. Confirm all three strategies assign four orders and seven items and show the cost and material figures above. Verify four Starter orders were counted for the run.
2. Choose **Inspect packing** and select **Global** and `SHOW-001`. Confirm a single carton with three distinct product colors and labels. Leave **Show clearance** on to see the jam's padded envelope. Choose **Restart**, then **Next** three times and compare each item’s orientation and origin with the **Packing table**. Open the saved benchmark from **History** and confirm the same coordinates and sequence.
3. From the packing view, follow **Size a custom carton from this run**. Select Global, `SHOW-001`, and `SHOW-COMPACT`. Enter 3 mm board and 3 mm extra length. Generate the dieline. Confirm 155 × 95 × 78 mm inside and about 54.82% product utilization for the measured layout. Compare its item coordinates to the saved packing table, then use **Download SVG**. Open the file and confirm the solid cut and dashed fold lines. Try 0 mm board to check input validation.
4. Reopen the benchmark and expand **Packaging carbon estimate**. Check the missing factors before calculating. Enable the European reference and verify the conventional estimate, global new-board contribution, and unavailable global total above. Use your own documented factors under a common system boundary to exercise complete totals.
5. Repeat the carton export preview and carbon comparison at a 390 px viewport. Verify that wide tables scroll within their panels and the page stays within the viewport.

[Open CartonLoop locally](http://127.0.0.1:5174)

## Recorded verification

| Check | Result |
| --- | --- |
| Python dependencies | `pip check` passed. Dependency manifests and lockfiles were unchanged. |
| Backend | 202 passed in 83.16 seconds, including the original 183 and 19 new cases. The existing Starlette TestClient deprecation warning remains. |
| Frontend units | 11 passed. |
| Production frontend | Passed. Vite retained its size warning for the lazy-loaded 3D chunk. |
| Chromium | Nine passed in the full suite, including seven existing cases. Both selected Phase 6 cases passed again after the mobile carbon layout adjustment. |
| Original demo | Reproduced four conventional and global assignments at ₹54.50 each and three independent assignments at ₹32.50. The shortage preview assigned three at ₹46.00. Its matched comparison remains separate from the showcase claims. |

Browser verification used source-matched WSL-native storage, temporary demo and showcase databases, and ephemeral loopback ports. It exercised 1,440 px desktop WebGL, orbit controls, the three saved item placements and coordinate table, history, the SVG download, and the carbon and carton workspaces at 390 px. Backend tests independently checked geometric bounds and non-overlap, actual solver coverage and cost, missing mass and factors, signed carbon differences, and request validation. The initial sandboxed backend run stalled in TestClient setup. The isolated retry completed all cases.
