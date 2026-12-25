# CartonLoop development instructions

## Project and authorization

- CartonLoop is Srikrishik Jena’s solo GenHacks 2026 entry for the Healthcare & Environmental track, developed with OpenAI Codex. The tagline is “Smarter packing. Less waste. Lower costs.”
- Follow the latest explicit user authorization. Work on one authorized phase at a time, verify its acceptance criteria, record the outcome, and then stop for authorization before advancing. Ask before major architectural or scope changes.
- Phase 0 authorization covers the five project foundation files and local verification. Wait for review before committing or pushing. Repository visibility changes and external deployment require separate authorization.
- Protect the submission schedule. The proposed feature freeze is 26 December 2026 at 2:00 PM IST, the internal submission target is 26 December at 10:00 PM IST, and the official deadline in the project brief is 27 December at 3:30 AM IST.
- Impact, technical execution, creativity, and presentation each account for 25% of judging. Prioritize a reliable end-to-end workflow, measurable results, and clear presentation. Complete mandatory scope before optional work.

## Architecture

- Use Python 3.12 for computational logic and backend services. Use FastAPI and Pydantic for the REST API and validation, SQLite for persistence, and Pytest for automated backend verification.
- Implement a custom deterministic 3D packing heuristic in Python. Prefer an extreme-point approach. Keep the independent geometry and constraint validator separate from candidate generation. Use Google OR-Tools CP-SAT for global batch allocation.
- Keep packing, validation, allocation, persistence, analytics, and presentation separate. The frontend communicates with the application’s FastAPI REST API.
- Use React, Vite, Tailwind CSS, Three.js with React Three Fiber, and Recharts or a suitable lightweight chart library.
- Use local Python FAQ and knowledge-base retrieval with a support ticket workflow. The mandatory application must run without paid third-party APIs. Docker and cloud deployment are optional.

## Mandatory scope

| ID | Requirement |
| --- | --- |
| M01 | Maintain a modular repository with documentation, configuration, development commands, and automated tests as implementation progresses. |
| M02 | Support manual entry and documented CSV imports for products, cartons, and multi-product orders. Validate every input. |
| M03 | Assess product characteristics, monthly order volume, current packaging, budget, inventory, and sustainability preferences. Support manual product assessment and CSV import. Recommend the minimum useful features and explain optional modules. |
| M04 | Generate a bounded set of feasible single- and multi-carton candidates for single- and multi-item orders across carton sizes. Enforce allowed axis-aligned rotations, protective clearance, boundaries, non-overlap, payload, conservative support and stacking, fragility, and non-stackable items. Independently validate generated placements. Treat a failed heuristic search as inconclusive. |
| M05 | Track finite stock, preparation costs, and inspection and approval state for new and recovered cartons. Exclude rejected, uninspected, and incompatible recovered cartons. Prevent duplicate allocation of individually tracked assets. |
| M06 | Use CP-SAT to maximize fulfilled orders first, then optimize cost-first, eco-first, or balanced objectives. Enforce all inventory and packing constraints. Report actual solver status and runtime. Qualify optimality by the finite modeled candidate pool and the reported status. |
| M07 | Render actual Python-generated placements in 3D with orbit and zoom, distinct product colors, dimensions, carton selection, sequential packing instructions, and decision explanations. |
| M08 | Benchmark conventional sequential carton selection, independent per-order optimization, and global batch optimization on the same snapshots, finite stock, and compatible constraints. Use realistic baselines. Report fulfilled and unassigned orders, packaging costs, empty volume, known new material mass or explicitly labeled proxies, counts of new and recovered cartons, runtime, and violations. Account for differences in coverage when interpreting comparisons. |
| M09 | Recompute plans for inventory shortages and supported input changes and explain the differences. Keep scenario changes isolated from live stock. Label plans advisory unless reservation or consumption is implemented with explicit confirmation, transactions, and stock revalidation. |
| M10 | Propose a free starter tier with a defined allowance, such as 50 optimizations per month, and offer optional modules. Keep essential packing and protection constraints available in the starter tier. Model savings using current and optimized packaging costs, subscription costs, and incremental operational expenses. Display negative savings. Keep the functionality free of actual billing and payments. |
| M11 | Provide a local support chatbot for inputs, recommendations, errors, plan limits, packing results, and environmental measures. Offer escalation when an answer is unavailable, with support ticket submission and status. Display email or telephone contact only when actual contact details are configured. |
| M12 | Deliver automated tests, a frontend production build, integration verification, reproducible benchmarks, documentation, the GitHub repository, and a demonstration video of at most three minutes. |

Use an original, responsive interface with accessible contrast, consistent units, clear validation errors, and functional controls. Organize the workflow around the dashboard, assessment, catalogues, planning, 3D instructions, benchmarks, scenarios, savings, and support. Derive metrics and visualizations from actual inputs and computed results.

## Data and engineering rules

- Use integer millimetres for dimensions, integer grams for mass, and integer minor currency units for money. Store internal fit dimensions separately from external shipping dimensions.
- Products record dimensions, mass, quantity in order lines or supported imports, allowed rotations, fragility, clearance, and stacking restrictions. Validate dimensions, quantities, rotations, masses, and restrictions at input boundaries.
- Cartons record internal and external dimensions, tare mass, payload limit, material information, cost, stock, condition, inspection, and approval. Record preparation cost and individual asset identity where applicable. Validate dimensions, payload, stock, and cost. Orders can contain multiple products. Keep shipments for unrelated customers separate.
- Store reproducible input snapshots and optimization results. Use deterministic demonstration fixtures and explicit seeds where applicable. Bound candidate generation and solver runtime. Start with a provisional prototype target of about 50 orders per batch and 10 physical items per order and report the tested limits.
- Preserve unknown values and label simulation data, estimates, and material proxies. Track empty space as a separate metric. Base environmental claims on measured or sourced material data and state the comparison basis. Avoid unsupported carbon, physical safety, and damage-prevention claims.
- Keep secrets, credentials, and personal information out of repository files, fixtures, logs, and submissions. Start from this repository and build original project code. Reuse third-party dependencies within their terms and disclose dependencies and AI assistance.
- Keep Git commits meaningful once authorized. Record implementation status, assumptions, limitations, and genuine verification results. Describe the combination of features without claiming that cartonization is new or that CartonLoop is a world first.

## Phase gates

- Phase 0 verifies the local environment, repository, project documents, license, and ignore rules. Defer dependency installation, application implementation, and deployment until separately authorized.
- Implementation phases verify their affected workflows and failure cases using the normal entry points. Mark a roadmap item complete only after its stated acceptance criteria are met. Record the commands run and any limitations or blockers.
- Verify geometry independently, check inventory feasibility and solver reporting, and use reproducible fixtures for comparisons. For final verification, run automated tests, build the frontend for production, exercise the complete workflow, and regenerate benchmark results and the demo. See [ROADMAP.md](ROADMAP.md) for phase-specific gates.

## Optional and deferred scope

Consider P1 items only after the mandatory workflow passes its gates and time remains, in this priority order subject to feasibility.

1. Custom carton sizing and conceptual SVG dieline export.
2. Carbon estimation using verified, applicable, and licensed emission factors.
3. Nesting for explicitly compatible products with measured cavities.
4. Reusable packaging cycle and return tracking.
5. Material sustainability comparison.
6. Smart disposal QR codes.
7. Material-specific void-fill, plastic, and tape estimates.
8. Printable packing instructions and reports.
9. Eligible sponsor integrations or deployment.
10. Experimental camera-assisted measurement with calibration and manual confirmation.

Defer production-grade AR scanning, structural stress and drop testing, deep reinforcement learning, manufacturing-certified CAD, live courier rates, Shopify and WooCommerce integrations, global recycling databases, production billing, enterprise multi-tenancy, and staffed telephone support beyond the hackathon build.
