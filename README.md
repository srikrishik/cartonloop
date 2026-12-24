# CartonLoop

**Smarter packing. Less waste. Lower costs.**

CartonLoop is a packaging intelligence project for small and medium-sized e-commerce businesses, built by Krish Jena with OpenAI Codex for the GenHacks 2026 Healthcare & Environmental track.

## The problem

Oversized cartons and inefficient packing can increase packaging waste and shipping costs. Smaller businesses may have limited access to tools that account for product protection, multiple orders, and the finite stock of new and recovered cartons they have on hand.

## The proposed solution

CartonLoop will generate constraint-aware 3D packing candidates, then allocate cartons across a batch of orders. A shared view of available stock will help it weigh the cost and material implications of using a carton for one order when other orders may also need it. Packers will be able to inspect the chosen arrangements and follow the packing sequence.

## Planned functionality

- Validated manual entry and CSV imports for products, multi-product orders, and cartons, plus a customer assessment that recommends suitable features.
- Deterministic 3D packing with product rotation, clearance, payload, support, and stacking restrictions, plus independent placement validation.
- Finite inventory of new and approved recovered cartons, with cost-first, eco-first, and balanced batch planning.
- Interactive 3D views and sequential instructions based on computed placements, plus advisory what-if planning on inventory snapshots.
- Reproducible comparisons with conventional sequential selection and independent per-order optimization, with explicit order coverage and material data limitations.
- A proposed free starter tier, a calculator for modeled savings, and local knowledge-base support with ticket tracking.

## Proposed architecture

| Area | Planned implementation |
| --- | --- |
| API and storage | Python 3.12, FastAPI, Pydantic, and SQLite |
| Packing | Custom deterministic Python heuristic and independent geometry and constraint validator |
| Allocation | Google OR-Tools CP-SAT over feasible candidates and finite inventory |
| Interface | React, Vite, Tailwind CSS, Three.js with React Three Fiber, and Recharts or a lightweight charting alternative |
| Support | Local Python FAQ and knowledge-base retrieval with a support ticket workflow |
| Verification | Pytest, frontend production build, end-to-end workflow checks, and reproducible benchmarks |

The core workflow is designed to operate without paid third-party APIs. The initial prototype targets about 50 orders per batch and 10 physical items per order, subject to testing. The plan uses millimetres, grams, and minor currency units and distinguishes internal fit dimensions from external shipping dimensions.

## Development status

**Phase 0 covers repository documentation, planning, and local environment verification.** The repository contains project documents, license and ignore rules. All application features, dependency setup, benchmarks, and demo deliverables are planned. A runnable application and setup commands are scheduled for Phase 1 onward.

Phase 1 requires explicit authorization. The proposed feature freeze is **26 December 2026, 2:00 PM IST**, the internal submission target is **26 December 2026, 10:00 PM IST**, and the official deadline in the project brief is **27 December 2026, 3:30 AM IST**.

See the [roadmap](ROADMAP.md) for dependencies and acceptance gates and the [development instructions](AGENTS.md) for project constraints.

## License and acknowledgments

Original CartonLoop code is licensed under the [MIT License](LICENSE). Krish Jena is the solo participant and uses OpenAI Codex for development assistance. The architecture table lists proposed dependencies. Dependency versions, licenses, and attributions will be recorded as packages are adopted.
