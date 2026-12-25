# Customer assessment, pricing, and support

CartonLoop assesses existing catalogue products or one manually entered product at a time. Import product CSVs in Products before selecting their SKUs in Assessment. Manual measurements use millimetres and grams. Leave unknown values blank and review the confirmations before recording a product for optimization. Camera-based measurement remains planned. Custom carton sizing and packaging carbon estimates are included in the local workspace. [Phase 6 guide](showcase.md)

## Assessment rules

| Signal | Recommendation |
| --- | --- |
| Any business | Include catalogue data, validated fit, handling and protection checks, and packing instructions in Starter. |
| More than 50 orders per month | Suggest the proposed additional order allowance. Warn when the proposed configuration falls short of stated volume. |
| Multiple physical items per order or at least 100 orders per month | Suggest the batch workflow and benchmark module. Show a manual confirmation above the planner limit of 10 items per order. |
| Positive recovered stock and a material-reduction priority or current recovered or mixed sourcing | Suggest the recovered stock and scenario module. |
| Cost alone, material reduction alone, or any other priority combination | Suggest Cost-first, Eco-first, or Balanced, respectively. |

The quote fits modules into the stated budget in order of capacity, batch workflow, and recovered stock. Relevant modules outside the budget remain optional. An unspecified budget leaves priced modules out of the suggested quote. Current packaging cost is a savings input and is flagged when missing.

Catalogue stock uses the packing engine’s eligibility filters. Catalogue fit uses the recorded allowed rotations, clearance, payload, and compatibility for one item. Manual fit uses the entered orientation, padded dimensions, and payload when those values are known. A count of carton types is an individual fit screen. Confirm multi-item arrangements through the planner. Manually entered stock counts alone provide no evidence of carton fit or approval. Confirm unknown fragility, protective clearance, stacking, top-load ratings, and handling notes before packing.

## Starter usage

The 50-order allowance applies to one local SQLite workspace. `GET /api/usage` reports the limit, used and remaining orders, and the next reset. Each calendar month starts at 00:00 UTC on the first day. The ledger assigns usage to the UTC month in which the plan saves. The previous month’s records stay available to the application, and earlier planning history created before metering starts carries no charge.

- A saved optimization uses one order per assigned order in the global plan. A benchmark uses the same rule once for its global result across all three strategies. Unassigned orders and runs without a usable solution use zero allowance.
- The requested batch must fit the remaining allowance. The backend checks this before planning and again when it saves. A batch exceeding remaining capacity returns HTTP 429 with the count and reset date. Reduce the selection or wait for the reset.
- A failed request with no durable run uses zero allowance. The run and ledger entry commit together. An optional UUID in the `Idempotency-Key` header makes retries of a saved optimization or benchmark return the same run and charge at most once. Reusing a key with different inputs returns HTTP 409. A fresh action with a new key, or an API call without a key, counts as a separate run if successful.
- History, read-only packing candidates, stock shortage previews, catalogue work, assessment, pricing, and support use zero allowance.

## Illustrative INR pricing

| Service | Proposed monthly price | Contents |
| --- | ---: | --- |
| Starter | ₹0 | 50 optimized orders, catalogue, validated fit, handling checks, and packing instructions |
| Additional order allowance | ₹149 | Adds 200 orders to the proposed monthly capacity |
| Batch workflow and benchmarks | ₹99 | Proposed commercial bundle for the existing batch, benchmark, and history tools |
| Recovered stock and scenarios | ₹79 | Proposed commercial bundle for the existing recovered allocation and shortage preview tools |

Toggle modules in Pricing & Savings to update the proposed monthly fee and capacity. The demo offers the existing tools under the local Starter usage rules. The quote changes the estimate only. Local processing avoids mandatory per-request third-party API charges. Commercial pricing would need to cover infrastructure, maintenance, and support. The workspace has no payment processing, subscription purchases, or production accounts.

## Savings calculations

Enter packaging costs per order and comparable monthly shipment volume, or choose a saved benchmark and either the conventional or independent baseline. A benchmark uses only orders assigned by both the baseline and global strategy. It divides each strategy’s matched packaging total by the same count of assigned orders. Unassigned orders contribute no savings. When the comparison has no matched orders, choose another benchmark or enter comparable costs manually.

Let **B** be baseline packaging cost per order, **O** optimized packaging cost per order, **V** comparable monthly shipments, **F** proposed monthly service fees, and **E** additional monthly operating expenses. Enter ongoing expenses directly. To include a one-time implementation cost, enter its monthly equivalent using your chosen amortization period.

| Result | Calculation |
| --- | --- |
| Gross monthly savings | `(B − O) × V` |
| Net monthly savings | `gross − F − E` |
| Annualized net savings | `12 × monthly net`, assuming constant inputs |
| Break-even monthly shipments | Round `(F + E) ÷ (B − O)` up to a whole shipment when unit savings are positive. Otherwise unavailable. |
| Packaging cost reduction | `100 × (B − O) ÷ B` when the baseline is positive. Otherwise unavailable. |

Money is stored as integer paise. Calculations retain the exact matched totals and divide before rounding monthly gross to the nearest paise, with half paise rounded away from zero. Displayed per-order benchmark costs are rounded separately. Fees and user-entered expenses are deducted from the rounded monthly gross. Zero and negative results are valid. Benchmark packaging costs and user-entered costs remain separate from the proposed service price. Actual results depend on shipment mix, stock, labor, and realized packaging costs.

## Support

The assistant matches questions against a curated Python knowledge base for catalogues, CSV order, optimization modes, packing instructions, handling, inventory shortages, usage, pricing, common errors, and contact options. Suggested questions and workspace links are available. An ambiguous or unfamiliar question offers a local ticket. The assistant cannot certify packaging safety.

Choose a category and enter a description of 10–2,000 characters. Optional contact information must be an email address or a phone number. A ticket saves in the current workspace database and returns a unique reference. Status lookup uses that reference and returns the category, creation time, and status without returning the description or contact. The prototype exposes the saved state only. Submitting a ticket does not send email or notify a support person. Treat the database as private and use synthetic text when demonstrating the form.

Set `CARTONLOOP_SUPPORT_EMAIL` or `CARTONLOOP_SUPPORT_PHONE` in the backend environment to display organization-controlled contact details. Leave them unset when no real support channel exists. The UI indicates which channels are unconfigured.

## Manual verification

Use a fresh seeded database to start with a full allowance. In the repository root, run the following in one WSL terminal, reusing the installed Python and npm dependencies.

```bash
source .venv/bin/activate
phase5_manual=$(mktemp -d /tmp/cartonloop-phase5-manual.XXXXXX)
python -m backend.app.cli seed-demo --db "$phase5_manual/demo.sqlite3"
CARTONLOOP_DB_PATH="$phase5_manual/demo.sqlite3" CARTONLOOP_SUPPORT_EMAIL= CARTONLOOP_SUPPORT_PHONE= \
  python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

In another terminal at the repository root, start Vite and open the workspace. [Local workspace](http://127.0.0.1:5174)

```bash
CARTONLOOP_API_TARGET=http://127.0.0.1:8001 npm --prefix frontend run dev -- --port 5174 --strictPort
```

1. Open **Assessment**. Select `DEMO-MUG`, enter 100 monthly orders, 3 typical items, and a ₹149 monthly software budget. Select **Reduce new material use** and get recommendations. Verify Eco-first, the ₹149 proposal, and essential handling checks.
2. Choose **Review suggested pricing** and select **Batch workflow and benchmarks** as well as **Additional order allowance**. Confirm the ₹248 monthly proposal and 250 proposed orders. Enter ₹40 current cost, ₹28 optimized cost, 100 comparable monthly shipments, and ₹25 monthly expenses. Verify ₹1,200 gross monthly, ₹927 net monthly, ₹11,124 annualized, 23 monthly shipments at break-even, and 30% packaging cost reduction. Try equal costs to see zero gross savings and an unavailable break-even.
3. Open **Optimization**, select the four demo orders, choose **Cost-first**, and run a benchmark. Confirm the remaining allowance falls by the global assigned order count once. Inspect the saved result in **History** and try a shortage in **Scenarios**. Confirm the allowance stays the same when returning to **Optimization**. In **Pricing & Savings**, choose **Use a saved benchmark**, select that benchmark and the independent baseline, and calculate with a comparable shipment volume. Verify the matched-order count and benchmark link.
4. Set the browser viewport to 390 px. Open **Assessment**, choose **Manual measurements**, and enter a product name, 20 monthly orders, and 1 typical item. Leave dimensions and mass blank and verify the assessment requests the missing measurements.
5. Open **Support**. Confirm both contact channels are unconfigured. Ask **How do I import a CSV?**, then type “When was the first telescope invented?” and follow **Create a local ticket**. Choose a category and enter a synthetic description, then save. Copy the reference, reload, and use **Check status**. Confirm **Saved locally**. Check that the controls fit without horizontal scrolling.

The health endpoint and usage endpoint can be checked from another terminal. To exercise duplicate handling, repeat the following POST verbatim. The second POST returns the same run ID and leaves the allowance unchanged. Use a different UUID for a deliberate new run.

```bash
curl --fail-with-body -sS http://127.0.0.1:8001/api/health
curl --fail-with-body -sS http://127.0.0.1:8001/api/usage
phase5_key=$(python3 -c 'import uuid; print(uuid.uuid4())')
curl --fail-with-body -sS http://127.0.0.1:8001/api/planning/optimize \
  -H 'Content-Type: application/json' -H "Idempotency-Key: $phase5_key" \
  --data '{"order_ids":["DEMO-001"],"mode":"cost-first"}'
curl --fail-with-body -sS http://127.0.0.1:8001/api/planning/optimize \
  -H 'Content-Type: application/json' -H "Idempotency-Key: $phase5_key" \
  --data '{"order_ids":["DEMO-001"],"mode":"cost-first"}'
curl --fail-with-body -sS http://127.0.0.1:8001/api/usage
```

Automated tests additionally exercise exhaustion, month rollover, duplicate and competing requests, rollback, support validation, and regression coverage. See the [isolated browser test commands](workspace.md#automated-verification).

## Recorded Phase 5 verification

| Check | Result |
| --- | --- |
| Python dependencies | `pip check` passed. Phase 5 added no dependencies. |
| Backend | 183 tests passed, including the original 143. Starlette emitted the existing HTTPX TestClient deprecation warning. |
| Frontend units | 11 passed, including the original 8. |
| Production build | Vite passed with the existing size warning for the lazy-loaded 3D chunk. |
| Chromium | All seven cases passed across two runs on source-matched WSL-native storage. The suite passed six cases, including the five Phase 4 regressions and mobile assessment and support. The desktop assessment and savings case passed on a targeted rerun after correcting an ambiguous test selector. |

The initial browser attempt timed out during FastAPI startup while Python dependencies were on the Windows mount. The native run used temporary databases and loopback ports. It verified WebGL and the placement-table fallback, all three optimization modes, shortage previews, saved history, keyboard navigation, and the single benchmark usage charge. At 1,440 px, the desktop case verified a budget-based recommendation, editable INR quotes, ₹927.00 net monthly savings with manual inputs, and −₹450.00 gross monthly savings for three matched benchmark orders. At 390 px, the mobile case verified missing measurement prompts, known and unknown support questions, saved ticket lookup after reload, and horizontal fit.
