# CartonLoop final verification

- **Reviewed source** · `5cc128874f5f57588c7dfc55f2b40650bb6f6bb5` on `main`
- **Verification date** · 25 December 2026

The working tree started clean and `HEAD` matched the local `origin/main` reference. A Git archive was extracted to a new WSL-native directory. The 104 archived source files were byte-checked against `HEAD`. The application, dependencies, and both fixture sets are unchanged for Phase 7. Verification used temporary databases and left existing demo databases and services alone.

## Environment and dependencies

Ubuntu 24.04.5 LTS under WSL 2 (kernel 6.18.58.1-microsoft-standard-WSL2) ran Python 3.12.3, pip 24.0, Node.js 24.24.0, npm 11.21.3, and Git 2.43.0. Browser tests used the existing Chromium headless shell, Chrome for Testing 160.0.8195.19, with Playwright Core 1.66.1. The browser package came from the committed npm lockfile. The browser binary was reused from the local Playwright cache.

| Role | Version and license |
| --- | --- |
| API | FastAPI 0.168.4 and Pydantic 2.14.4 (MIT), Uvicorn 0.58.0 (BSD-3-Clause) |
| Local storage | SQLite 3.45.1 through the Python standard library (public domain) |
| Global solver | Google OR-Tools 9.15.6755 (Apache-2.0) |
| Interface | React and React DOM 19.3.1, Vite 7.3.8, Vite React plugin 5.2.0, Tailwind CSS and its Vite plugin 4.3.5 (MIT) |
| Visualization | Three.js 0.183.2, React Three Fiber 9.8.2, Drei 10.7.9, Recharts 3.11.3 (MIT) |
| Tests | Pytest 9.2.0 (MIT), HTTPX 0.29.0 (BSD-3-Clause), Playwright Core 1.66.1 (Apache-2.0) |

Original code is [MIT-licensed](../LICENSE). Third-party packages retain their own licenses. Full dependency sets are in the [Python pins](../backend/requirements.txt) and [npm lockfile](../frontend/package-lock.json). OpenAI Codex assisted with development, verification, and documentation.

## Clean installation and build

Python created a new virtual environment and installed all 30 pinned packages from the package index using a new download cache. `pip check` found no broken requirements.

A clean, offline `npm ci` installed 179 packages from the committed lockfile and local npm cache. The sandboxed attempt failed when esbuild's postinstall binary check returned `EPERM`. The authorized retry completed with the install scripts enabled. npm warned that esbuild 0.28.2's script was outside the `allowScripts` list.

All 11 frontend unit tests passed. Vite 7.3.8 built the production bundle in 2 minutes 19 seconds. It retained the size warning for the lazy-loaded packing scene, 947.73 kB minified and 257.55 kB gzip. The installed dependencies and build output stayed in the temporary archive.

## Regression and browser coverage

| Suite | Result |
| --- | --- |
| Backend | **202 passed** in 313.30 seconds. Starlette emitted its existing HTTPX TestClient deprecation warning. |
| Frontend units | **11 passed**. |
| Chromium integration | **9 passed** in 396.37 seconds. All cases ran against isolated FastAPI and Vite servers. |

The backend and browser suites ran outside the sandbox in temporary storage to permit the TestClient and browser process and socket operations. Browser coverage was headless Chromium at 1,440 px desktop and 390 px mobile. The browser suite exercised real WebGL using software rendering, plus the deliberate WebGL-disabled table fallback.

| Workflow | Verified behavior |
| --- | --- |
| Catalogue and validation | Products, cartons, and multi-line orders through CRUD APIs; valid and rejected CSVs; rollback, validation messages, and keyboard catalogue-to-packing flow. |
| Packing and planning | Deterministic geometry and independent validation for rotation, clearance, bounds, non-overlap, payload, fragility, and stacking. Cost-first, Eco-first, Balanced, all three benchmark strategies, and recovered asset approval and stock constraints. |
| Saved results and scenarios | 3D orbit, saved multi-item placements and sequence, exact coordinate table, historical snapshots after edits, and a stock shortage preview with live inventory unchanged. |
| Customer workflows | Catalogue and manual assessment, budget recommendations, Starter enforcement and idempotent retries, manual and matched benchmark savings, curated support answers, and ticket persistence. |
| Advanced tools | Saved geometry revalidated for custom sizing, conceptual SVG download, matched-order carbon calculations, and unavailable estimates for missing mass or factors. |

## Synthetic benchmarks

Both datasets ran through the application planning service in Cost-first mode with a 5,000 ms limit per solver stage. Each strategy began from the same stock snapshot and retained candidate pool.

| Dataset and strategy | Orders | Physical items | Modeled cost | New board | New / recovered cartons | Void |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original conventional | 4 / 4 | 5 / 5 | ₹54.50 | 362 g | 4 / 1 | 8.488060 L |
| Original independent | 3 / 4 | 4 / 5 | ₹32.50 | 194 g | 2 / 1 | 6.202060 L |
| Original global | 4 / 4 | 5 / 5 | ₹54.50 | 362 g | 4 / 1 | 8.488060 L |
| Showcase conventional | 4 / 4 | 7 / 7 | ₹70.00 | 644 g | 4 / 0 | 8.989680 L |
| Showcase independent | 4 / 4 | 7 / 7 | ₹66.00 | 540 g | 3 / 1 | 11.538880 L |
| Showcase global | 4 / 4 | 7 / 7 | ₹51.00 | 426 g | 3 / 1 | 7.854630 L |

The original global plan tied conventional cost on all four matched orders. On the three orders matched with independent planning, global cost ₹13.50 more and used 168 g more new board. It assigned `DEMO-REC-01` to `DEMO-004`. The independent plan used that asset on `DEMO-002` and left `DEMO-004` unassigned. A shortage preview removing the asset assigned three orders at ₹46.00.

In the showcase, global saved ₹19.00 and 218 g of new board against conventional, and ₹15.00 and 114 g against independent, at the same coverage. Independent used `SHOW-REC-01` on `SHOW-001`. The global run used it on `SHOW-003`, and packed the three items of `SHOW-001` in `SHOW-COMPACT`. The pending asset was excluded.

The original demo retained 11 candidates and took 171.729 ms overall. The showcase retained 22 candidates and took 657.578 ms overall. For both benchmarks and the shortage preview, Stage A coverage and Stage B objective reported `OPTIMAL` with 0% relative gaps over their retained pools. Each strategy reported zero independent geometry and aggregate inventory violations. Elapsed times are observations from this machine. The synthetic outputs describe modeled costs and recorded masses for these fixtures. [Original benchmark methodology](benchmarks.md) · [Showcase assumptions](showcase.md)

## Security and repository review

| Check | Scope and finding |
| --- | --- |
| Credentials | Gitleaks 8.30.1 scanned all seven locally reachable commits with redaction enabled and reported no leaks. |
| Personal information | Reviewed both synthetic fixture sets and the documentation. Contact-pattern checks found no email or international telephone matches. The documentation credits the project creator. Ticket tests use synthetic contact inputs. |
| Database and SQL | Request values are bound as query parameters. Interpolated table and column names come from resource enums and schema fields. SQLite enforces foreign keys and strict table constraints. Transaction tests cover invalid import rollback, concurrent quota accounting, and atomic run and ledger writes. After benchmark writes in both temporary fixture databases, `PRAGMA integrity_check` returned `ok` and `PRAGMA foreign_key_check` returned no violations. |
| Input and rendering | FastAPI and Pydantic validate request fields on the server. The CSV API accepts UTF-8 text with a 1 MiB body cap and a 1,000-row limit, parses it in memory, and commits validated records together. Uploaded filenames are unused. The application generates the SVG from bounded numeric geometry and fixed labels. Product and ticket text use React text rendering. |
| Dependency advisories | OSV returned zero matching advisory entries for 286 distinct locked public package and version pairs, covering 30 PyPI pairs and 256 npm pairs including optional packages. The request sent only package names, ecosystems, and pinned versions. The coverage is limited to advisories in OSV at the time of the check. [OSV batch query reference](https://google.github.io/osv.dev/post-v1-querybatch/) |
| Repository artifacts | Reviewed tracked paths and reachable history for database files, dependency directories, build output, and local configuration. Confirmed the final review diff contains only the Phase 7 documents. |

The audit was a local source review and dependency advisory check. It did not include penetration testing, an operating system or browser advisory scan, or a public deployment review. CartonLoop is a loopback-only development prototype for a trusted workspace. Data and tickets are stored in local SQLite. A shared or internet-facing service would require authentication, access controls, data protection, request limits, and operational security review. Gitleaks and the advisory query are scoped checks and do not certify the release.

## Reproduce the verification

From this repository, archive the approved source into a new directory and run the installation from there:

```bash
cartonloop_verify=$(mktemp -d /tmp/cartonloop-phase7.XXXXXX)
git archive 5cc128874f5f57588c7dfc55f2b40650bb6f6bb5 | tar -x -C "$cartonloop_verify"
cd "$cartonloop_verify"
python3 -m venv .venv
.venv/bin/python -m pip --disable-pip-version-check install --cache-dir "$cartonloop_verify/pip-cache" \
  --retries 1 --timeout 12 -r backend/requirements.txt
.venv/bin/python -m pip --disable-pip-version-check check
npm --prefix frontend ci --offline --cache /tmp/cartonloop-phase4-npm --no-audit --no-fund
```

The `npm ci` line is the cached verification invocation. On a machine without that populated cache, install with `npm --prefix frontend ci`. Use a local shell that permits dependency install scripts and test process startup. To populate a machine's Playwright Chromium cache, run `npm --prefix frontend exec -- playwright-core install chromium`.

```bash
.venv/bin/python -m pytest -q --basetemp "$cartonloop_verify/backend-test-db" backend/tests
npm --prefix frontend test
npm --prefix frontend run build

# Point to the same cached Chromium build when available.
CARTONLOOP_TEST_PYTHON="$cartonloop_verify/.venv/bin/python" \
CARTONLOOP_CHROMIUM_PATH="$HOME/.cache/ms-playwright/chromium_headless_shell-1259/chrome-headless-shell-linux64/chrome-headless-shell" \
CARTONLOOP_TEST_SCREENSHOTS="$cartonloop_verify/screens" \
  npm --prefix frontend run test:browser
```

The benchmark commands write reports outside the repository:

```bash
.venv/bin/python -m backend.app.planning.demo --mode cost-first --stage-time-limit-ms 5000 --sizes \
  > "$cartonloop_verify/original-benchmark.json"
.venv/bin/python -m backend.app.planning.demo --showcase --mode cost-first --stage-time-limit-ms 5000 \
  > "$cartonloop_verify/showcase-benchmark.json"
```

From the original repository root, the local history scan and whitespace checks were:

```bash
gitleaks git --log-opts=--all --redact=100 --no-banner --no-color \
  --report-format json --report-path "$cartonloop_verify/gitleaks-history.json" .
git ls-files -ci --exclude-standard
git diff --check
git diff --cached --check
git status --short --branch --untracked-files=all
```

To repeat the advisory check, construct a query from the exact PyPI versions in `backend/requirements.txt` and every external `packages` entry in `frontend/package-lock.json`. Deduplicate by ecosystem, name, and version, exclude the local root package, and save the JSON request as `osv-public-packages.json`. From the isolated archive:

```bash
python3 - <<'PY'
import json
from pathlib import Path

pairs = set()
for line in Path("backend/requirements.txt").read_text().splitlines():
    if line and not line.startswith("#"):
        name, version = line.split("==")
        pairs.add(("PyPI", name, version))
for path, record in json.loads(Path("frontend/package-lock.json").read_text())["packages"].items():
    if path:
        name = record.get("name") or path.removeprefix("node_modules/").split("/node_modules/")[-1]
        pairs.add(("npm", name, record["version"]))
queries = [{"package": {"ecosystem": ecosystem, "name": name}, "version": version}
           for ecosystem, name, version in sorted(pairs)]
Path("osv-public-packages.json").write_text(json.dumps({"queries": queries}))
PY
curl --silent --show-error --fail-with-body --connect-timeout 10 --max-time 50 \
  -H 'Content-Type: application/json' --data-binary @osv-public-packages.json \
  https://api.osv.dev/v1/querybatch -o osv-response.json
```

Match results to queries in order. Confirm the counts agree and resolve any `next_page_token` before treating the scan as complete.

## Manual launch and limits

Use the [local setup and launch commands](../README.md#local-setup) and the [showcase walkthrough](showcase.md#manual-verification). The [original workflow](workspace.md#start-the-local-app) and [customer walkthrough](customer.md#manual-verification) provide separate test paths.

Plans are advisory. The packing model uses bounded cuboid geometry and recorded handling rules. Physical insertion, product protection, and structural capacity require operator review. Costs are modeled, and the benchmarks use synthetic inputs. Carbon is a separate estimate based on recorded mass and factor applicability. Commercial subscription and payment processing, staffed escalation, certified dielines, production accounts, and camera measurement remain deferred.

The [submission draft and timed demonstration](submission.md) are prepared for review. Video recording, a judge-accessible repository link, and the Devpost submission are separate owner tasks.
