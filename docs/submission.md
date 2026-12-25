# CartonLoop

**Smarter packing. Less waste. Lower costs.**

- **Track** · Healthcare & Environmental
- **Creator** · Srikrishik Jena, solo entry

## Project description draft

Small online retailers often pack orders one at a time using the boxes closest at hand. Oversized cartons can use more material, and the only suitable recovered carton can go to an order that already had a cheap alternative.

CartonLoop checks how products fit in stock cartons, then allocates cartons across the whole batch. Operators can compare plans, step through the chosen 3D packing layout, and preview a stock shortage. The goal is to make the trade-offs between packaging cost, new material, and order coverage visible before packing.

A Python heuristic generates candidate layouts. A separate validator checks rotations, clearance, bounds, overlap, payload, and stacking. OR-Tools CP-SAT then maximizes assigned orders before optimizing the chosen objective under finite stock. FastAPI and Pydantic expose the workflow, SQLite persists input snapshots and results, and a React interface renders the saved geometry in Three.js. The same candidate pool feeds conventional, independent, and global strategies so their results can be compared on common coverage.

In the synthetic showcase, all three strategies packed four orders and seven items. Conventional packing cost ₹70 and used 644 g of new board, independent packing cost ₹66 and used 540 g, and global planning cost ₹51 and used 426 g. The global plan assigned the single inspected recovered carton to a large order where it displaced the ₹25 new alternative. On the separate original demo, the global plan tied conventional cost and was ₹13.50 more expensive on three orders matched with independent planning, while fulfilling one more order overall. The figures use declared carton prices, preparation costs, and material weights. [Reproduction and evidence](final-verification.md#synthetic-benchmarks)

The Starter prototype enforces 50 optimized orders per UTC month. Illustrative INR modules let customers explore a quote based on their volume and needs, and the savings calculator deducts fees and additional operating expenses. Essential fit and handling checks are included. Local support uses a curated knowledge base with persistent ticket references.

The hardest challenge was making the comparison fair while retaining real packing constraints. CartonLoop preserves order coverage, independent geometry checks, and inventory rules in each comparison. The browser verification also moved to WSL-native storage to avoid startup delays from the Windows mount.

CartonLoop runs locally with advisory plans and a bounded packing search. The SVG is a conceptual dieline. Carbon totals depend on applicable documented factors and remain unavailable when recovered-carton data are missing. Next steps could include physical validation and operational cost measurement with real supported packaging workflows.

The original code is MIT-licensed. OpenAI Codex assisted with development, testing, and documentation. Open-source tools include Python, FastAPI, Pydantic, SQLite, OR-Tools, React, Vite, Tailwind CSS, Three.js, React Three Fiber, Drei, Recharts, Pytest, and Playwright Core. [License](../LICENSE) · [Versions and attribution](final-verification.md#environment-and-dependencies)

## Demonstration sequence · target 2:48

Before recording, start the isolated showcase from the [launch guide](../README.md#synthetic-demo), select the four `SHOW` orders, and prepare the Pricing & Savings screen in a separate tab. Use the synthetic fixtures and local workspace for every shot.

| Time | Screen and action | Narration cue |
| --- | --- | --- |
| 0:00–0:17 | Show the four orders and the stock list with one approved recovered shipper. | “When orders compete for the same box, the cheapest choice for the first shipment can cost more across the batch.” |
| 0:17–0:54 | Run the Cost-first benchmark and show matched coverage, cost, and new board for both baselines. Open the global stock allocation. | “All three pack four orders and seven items. Global costs ₹51 versus ₹70 and ₹66, and uses 426 g of new board. It keeps the recovered shipper for a large assortment.” |
| 0:54–1:28 | Open Global packing for `SHOW-001`. Restart, tap Next through three items, orbit upward, and show the jam clearance and coordinate table. | “This is the validated arrangement used by the plan. The operator can follow each position and review the handling notes.” |
| 1:28–1:53 | Open **Size a custom carton from this run**. Enter 3 mm board and 3 mm extra length, then download the SVG. | “The saved padded geometry gives a 155 × 95 × 78 mm conceptual interior. The SVG distinguishes cut and fold lines.” |
| 1:53–2:22 | Reopen the benchmark's carbon section and select the European reference. Point at the recovered row and unavailable total. | “Carbon uses recorded material grams and a documented factor. The global total stays unavailable without a recovered-carton factor.” |
| 2:22–2:48 | Show Starter, toggle an optional quote module, then close on the project title. | “Starter allows 50 optimized orders a month. Shops can explore optional fees and savings before deciding what they need.” |

## Before submitting

- [ ] Record and review the demo at or below three minutes. Upload it to YouTube or Vimeo and check that embedding is enabled.
- [ ] Review the public code link and verify that a judge can open it. Keep the recorded synthetic comparisons and the AI assistance disclosure in the project description.
- [ ] Select Healthcare & Environmental and confirm the solo participant entry. Review the project page and required links before submitting.
- [ ] Submit before **December 26, 2026 at 5:00 PM EST**, equivalent to **December 27 at 3:30 AM IST**. The internal target is December 26 at 10:00 PM IST. [Official GenHacks submission instructions](https://genhacks-open.devpost.com/) · [Official rules](https://genhacks-open.devpost.com/rules)
