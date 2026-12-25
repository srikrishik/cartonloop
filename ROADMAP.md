# CartonLoop roadmap

Each phase needs explicit authorization. Check off a task after verification and record actual results, limitations, and the tested scale. M01–M12 refer to the mandatory scope in [AGENTS.md](AGENTS.md).

| Milestone | Time in IST |
| --- | --- |
| Proposed feature freeze | 26 December 2026, 2:00 PM |
| Internal submission target | 26 December 2026, 10:00 PM |
| Official deadline in the project brief | 27 December 2026, 3:30 AM |

## Phase 0 — Briefing, environment, and documentation

**Dependencies.** Local repository and master project brief.

- [x] Verify workspace path, branch, configured Git remote, repository status, and tool versions.
- [x] Inspect the workspace for existing project files and applicable repository instructions.
- [x] Document permanent rules, architecture, scope, data requirements, and quality gates in `AGENTS.md`.
- [x] Describe the project and planned functionality in `README.md` and capture dependencies and acceptance criteria in `ROADMAP.md`.
- [x] Add the MIT license and ignore rules for local dependencies, runtime data, secrets, and generated files.
- [x] Verify document consistency, representative ignore patterns, and the five-file project footprint.

**Completion criteria.** All five files are reviewable, the Phase 0 verification passes, and the repository is ready for the user’s review before any commit or push.

**Recorded verification.** Ubuntu 24.04.5 LTS under WSL 2 ran Git 2.43.0, Python 3.12.3, pip 24.0, Node.js 24.24.0, and npm 11.21.3. The local branch was `main` with a configured `origin` and no commits. Checks covered document links, deadlines, mandatory scope, phase gates, the license notice, 22 ignore cases, and the five-file workspace. Remote access was outside this local check.

## Phase 1 — Application foundation and catalogues

**Dependencies.** Phase 0 review and explicit Phase 1 authorization. Covers M01 and M02.

- [x] Set up the Python, FastAPI, Pydantic, SQLite, and Pytest foundation with reproducible dependency definitions and documented local commands.
- [x] Initialize React, Vite, and Tailwind with development and production build commands. Establish the frontend connection to the FastAPI REST API.
- [x] Model products, cartons, orders, and order lines using the required field definitions and integer units. Keep fit and shipping dimensions distinct.
- [x] Implement manual catalogue and order input through validated APIs and their application entry points. Support multiple products per order.
- [x] Define and document the supported CSV schemas. Implement imports with actionable validation by row and field and consistent database state when validation fails.
- [x] Test API and persistence behavior, validation and CSV failures, and deterministic synthetic seeding. Document the local setup and [catalogue reference](docs/catalogues.md).
- [x] Verify the final frontend production build and the live FastAPI and Vite workflow in Chromium.

**Completion criteria.** A clean setup can run both applications, create and retrieve validated records through supported entry points, handle invalid manual and CSV submissions, and build the frontend.

**Recorded verification.** The backend suite passed 40 tests on isolated SQLite databases. `pip check`, a clean npm lockfile install, and the Vite production build passed. The live FastAPI and Vite check imported all three CSVs and verified persisted orders, protected deletion, and rollback of an invalid update. Chromium verified product and carton creation and editing, form validation, CSV feedback, multi-product order creation, live counts, and page width at a 390 px viewport. TestClient emitted a Starlette HTTPX deprecation warning. Browser coverage was limited to Chromium.

## Phase 2 — 3D packing and independent validation

**Dependencies.** Phase 1 data models, validation, and catalogue fixtures. Covers M04.

- [x] Define the item, carton, placement, and candidate representations and the support and clearance rules used to evaluate them.
- [x] Implement deterministic, bounded candidate generation with allowed axis-aligned orientations and multiple carton sizes. Support single- and multi-item orders with single-carton and multi-carton candidates.
- [x] Implement the independent validator for order item coverage, rotation, clearances, bounds, overlap, payload, support, fragility, and stacking rules.
- [x] Validate candidates before downstream use, record candidate limits, and describe unsuccessful searches as inconclusive.
- [x] Expose the read-only candidate endpoint, document the packing model, and run the CLI and live API against all four synthetic demo orders.
- [x] Verify deterministic results and constraint rejection with valid and invalid cases, including payload overflow, unsupported or fragile placements, disallowed rotations, and clearance and geometry edge cases.

**Completion criteria.** Repeat runs yield the same independently validated candidates on fixed fixtures, and intentionally invalid arrangements fail validation with useful reasons.

**Recorded verification.** The full backend suite passed 103 tests in 19.54 seconds, including the 40 Phase 1 tests. Dependency checks and the existing frontend production build passed. Live requests returned 11 unique candidates across four synthetic orders and preserved the temporary SQLite database byte for byte. Three ten-item tests covered a one-carton fit, a five-carton fit, and a stock shortage. See [packing verification results](docs/packing.md#verification-results) for counts, timings, and manual-review requirements.

## Phase 3 — Circular inventory, batch allocation, and benchmarks

**Dependencies.** Phase 1 persistence and Phase 2 validated candidates. Covers M05, M06, M08, and the planning logic for M09.

- [x] Track finite new and recovered stock, approved compatible assets, and preparation costs. Enforce individual recovered asset uniqueness.
- [x] Implement fulfillment-first CP-SAT allocation with cost-first, eco-first, and balanced objectives. Define and document the objective terms, units, and any material proxies.
- [x] Set bounded solve times. Capture runtime, actual statuses, fulfillment, and objective results. Distinguish proven candidate-pool optimality from a feasible result returned under a limit.
- [x] Persist input snapshots and outputs. Keep scenario changes isolated and implement advisory replanning with explanations for changed allocations.
- [x] Implement conventional sequential carton selection and independent per-order optimization using realistic selection logic, compatible constraints, finite stock, and the same input snapshots as global optimization.
- [x] Report assigned and unassigned orders, packaging cost, empty volume, known new material mass or labeled proxies, new and recovered counts, runtime, and violations. Compare matched order coverage and disclose remaining coverage differences.
- [x] Verify inventory conservation and asset uniqueness, allocation objectives on small checkable fixtures, status reporting, snapshot repeatability, and scenario isolation. Measure candidate and solver behavior around the provisional 50-order and 10-item targets.

**Completion criteria.** Each planning mode returns inventory-feasible advisory results with truthful solver reporting. All three benchmark strategies run reproducibly on the same snapshot and disclose coverage and validation outcomes. A shortage scenario leaves live stock intact.

**Recorded verification.** OR-Tools 9.15.6755 and its dependencies passed `pip check`. The full backend suite passed 143 tests, including all 103 Phase 1 and 2 tests, and the existing Vite production build passed in 6.82 seconds. The four-order benchmark assigned all four orders globally versus three independently and four conventionally. The recovered-carton scenario preserved live inventory. The measured 50-order workload admitted 406 candidates and assigned 49 orders in 1,716.782 ms end to end, with both solver stages `OPTIMAL` in the finite pool. See the [optimization reference](docs/optimization.md) and [benchmark evidence](docs/benchmarks.md).

## Phase 4 — Integrated planning and 3D workspace

**Dependencies.** Phase 1 frontend foundation, Phase 2 placement data, and Phase 3 planning and analytics endpoints. Covers M07 and the browser workflows for M08 and M09.

- [x] Connect dashboard, products and cartons, multi-product orders, planner, and benchmark views to actual API data. Surface validation, loading, empty, and failure states.
- [x] Render actual placements in Three.js through React Three Fiber with carton selection, orbit and zoom, distinct product colors, dimensions, and ordered packing steps. Provide a table for environments without WebGL.
- [x] Explain candidate and allocation decisions, including unassigned orders, differences between modes where relevant, and reported solver limits.
- [x] Build scenario inputs and result comparisons. Make advisory status and preview effects clear in the interface. Reopen saved geometry and parent runs through planning history.
- [x] Verify responsive layout, readable contrast and units, keyboard access to controls, and the end-to-end flow from catalogue input to planning, 3D instructions, benchmarks, and replanning.

**Completion criteria.** Users can complete the planning workflow in the browser. The selected carton, placements, dimensions, and packing sequence match the corresponding backend result.

**Recorded verification.** `pip check`, all 143 backend regressions, 8 frontend unit tests, a clean cached lockfile install, and the Vite production build passed. Four live Chromium scenarios plus a separate catalogue-to-packing keyboard check passed on source-matched WSL-native storage. The checks used temporary SQLite databases and confirmed shortage isolation, saved geometry after catalogue edits, WebGL and table rendering, and the 390 px mobile layout. See the [workspace guide and results](docs/workspace.md#recorded-verification).

## Phase 5 — Assessment, affordability, and support

**Dependencies.** Phase 1 catalogue and persistence, Phase 3 model outputs, and Phase 4 integrated navigation. Covers M03, M10, and M11.

- [x] Implement assessment using product characteristics, monthly volume, current packaging, budget, inventory, and sustainability preferences. Support manual and CSV-based product assessment and explain recommendations and optional modules.
- [x] Enforce the local Starter allowance of 50 optimized orders per UTC month and quote optional modules in INR. Keep essential item protection checks in Starter.
- [x] Calculate modeled savings from current packaging costs, optimized packaging costs, subscription costs, and incremental operations. Show input assumptions and render zero or negative savings accurately.
- [x] Build local FAQ and knowledge-base retrieval for inputs, recommendations, errors, plan limits, packing results, and environmental measures. Offer escalation when the knowledge base has no answer.
- [x] Implement ticket submission and status lookup. Display contact channels only when configured with actual details.
- [x] Verify assessment recommendations, allowance presentation, savings calculations, answerable and unanswered questions, ticket validation, and ticket status.

**Completion criteria.** Users can receive a recommendation, explore transparent modeled savings, get local help, and submit and check a support ticket. Verify the complete mandatory user workflow before considering optional work.

**Recorded verification.** `pip check` passed, 183 backend tests and 11 frontend unit tests passed, and Vite built the production bundle. All seven Chromium cases passed across the source-matched native run and a targeted desktop rerun. See the [customer workspace guide](docs/customer.md) for verification details, usage and pricing rules, and reproducible manual steps.

## Phase 6 — Selected advanced features

**Dependencies.** Verified Phase 0–5 workflows and explicit Phase 6 authorization.

1. [x] Benchmark the separate synthetic showcase and verify cost and material differences at equal coverage.
2. [x] Demonstrate and independently verify a three-item, single-carton saved packing layout.
3. [x] Revalidate suggested carton dimensions and export a dimensioned conceptual SVG with cut and fold lines.
4. [x] Compare packaging carbon on matched orders using documented factors and explicitly report unavailable estimates.

**Completion criteria.** Reproduce the showcase using the existing three strategies. Verify saved geometry, carton sizing, and carbon estimates in automated tests and Chromium on desktop and mobile. Complete the Phase 0–5 regression suite and production build. Other optional extensions remain deferred. [Phase 6 showcase and verification guide](docs/showcase.md)

**Recorded verification.** The showcase assigned all four orders and seven items in all strategies. Global used ₹51.00 in modeled packaging and 426 g of new board. `pip check`, 202 backend tests, 11 frontend unit tests, all nine Chromium cases, and the production build passed. Both Phase 6 browser cases passed again after the mobile carbon layout adjustment.

## Phase 7 — Final verification and submission preparation

**Dependencies.** Verified Phases 0–6 and authorization for final local verification and submission preparation. The feature freeze is active. Covers M12.

- [x] Run the full automated test suite, frontend production build, and integrated workflow from a fresh install.
- [x] Regenerate the original demo and showcase benchmarks from versioned fixtures and verify matched comparisons, coverage, and constraint counts.
- [x] Review local history, fixture privacy, application input and database controls, dependency advisories, and repository artifacts.
- [x] Finalize local setup, architecture, limits, attribution, and benchmark documentation.
- [x] Prepare the project description draft and a 2:48 demonstration sequence.
- [ ] Owner verifies the judge-accessible repository link and repository visibility.
- [ ] Owner records and reviews a demo of at most three minutes and verifies video embedding.
- [ ] Owner reviews the required links and submits through Devpost before the official deadline.

**Recorded verification.** From `5cc1288`, a fresh Python install and offline npm lockfile install passed. `pip check`, 202 backend tests, 11 frontend unit tests, nine Chromium cases, and the production build passed. Both benchmarks reproduced their documented outcomes. The [verification report](docs/final-verification.md) records the local evidence, audit scope, and warnings. The [submission draft](docs/submission.md) separates the prepared materials from the owner checklist.
