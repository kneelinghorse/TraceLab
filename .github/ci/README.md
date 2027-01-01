# CI enforcement baseline and promotion ratchet

This directory records the measured baseline behind CI-1. The introducing pull
request must reproduce the blocking results below; this file is evidence, not a
substitute for green GitHub checks.

## Safe test providers (S62-ISO)

Run application tests through `pytest` from the repository root. Root
`tests/conftest.py` installs `scripts/pytest_isolation.py` **before** settings and
cached clients load. Shell and `.env` Qdrant endpoints, credentials and collection
names cannot survive this boundary. The SDK uses in-memory Qdrant by default;
semantic cache remains enabled and real payload serialization stays exercised.
Direct remote clients (including gRPC) are rejected. Real HTTPX transports are
blocked; injected SDK doubles, MockTransport and in-process API clients still work.
OpenAI/Librarian receive dummy credentials; mail and worker credentials are empty.
Tests which need configured credentials must provide their own non-secret fixtures.

```bash
pytest tests/unit/test_test_isolation.py tests/test_rag_service.py tests/test_caching.py
pytest tests/integration/test_qdrant_isolation.py --disposable-qdrant
pytest tests/integration/test_collection_locking_postgres.py
```

`--disposable-qdrant` opts into a **new local Docker container**, never a supplied
endpoint. Its fixture registers only the allocated HTTP origin, uses a unique
`test_*` collection, deletes that collection and destroys the container on exit.
Arbitrary endpoint/key environment variables cannot opt out of isolation. Without
the flag the container test is explicitly skipped. PostgreSQL's existing
testcontainer fixture remains unchanged. Do not load production credentials into
pytest; use separately authorized live verification scripts for deployed checks.

Entrypoint inventory: all `tests/{unit,integration,e2e,mcp_tools}` conftests inherit
the root boundary, as do both backend GitHub workflows. The only application SDK
constructor is `app/core/qdrant_client.py`; semantic cache, vector storage, retrieval
and startup prewarming share it. SDK class references imported earlier are guarded
at construction too. Loading app settings before this boundary fails explicitly.
The CMOS JS integration runner validates the planning workspace, not app providers.

## Controlled backend deadline (S62-CI)

`python scripts/run_pytest.py -- <pytest arguments>` prints verbose test IDs and
retains the existing 120-second all-thread stack dump. At the 35-minute process
deadline it sends SIGINT to the test process group, allows 20 seconds for fixture
cleanup/JUnit output, then kills any surviving descendants and exits 124. Genuine
pytest exit codes are preserved; cancellation exits 130. This POSIX runner uses
only the standard library. It does not disable tests or modify their assertions.

CI caps dependency installation at five minutes and keeps its 45-minute job ceiling,
leaving time after the controlled test stop for diagnostics. `set -euo pipefail`
preserves failure through `2>&1 | tee`; the always-run artifact step retains the
combined log and any generated JUnit report for seven days. A hard stop may prevent
JUnit creation, so the combined log is the primary timeout evidence. The original
12-node quarantine and its exact-count ratchet remain unchanged.

`tests/unit/test_pytest_deadline.py` launches real passing, failing, hanging and
interrupt-resistant pytest fixtures through the same tee pipeline, checking test
identity, stack output, exit status and cleanup. The smoke transport regressions
exercise both production and local-proxy branches: only the two exact viewed PUTs
are fulfilled locally, while other mutations abort before production transport.
The shell smoke defaults to Light/Dark at 390, 820 and 1440 pixels.

## Pinned Python packages and the dependency watch (S69-PATCH-API)

`constraints.txt` pins every Python package that `pip install -e '.[dev,test]'`
resolves. The image build (`Dockerfile`) and both backend workflows install with
`-c constraints.txt`, and `backend-suite` then runs
`python scripts/dependency_watch.py installed`, which fails when the installed
packages differ from the file in either direction. After changing a dependency in
`pyproject.toml`, regenerate the file with `scripts/update_constraints.sh` (it
resolves inside a clean container of the image's base) and commit both.

`.github/workflows/dependency-watch.yml` runs every Monday, on demand, and whenever
a dependency file changes. It is not a required check. It runs `pip-audit` on
`constraints.txt` and `npm audit` on every tracked `package-lock.json` (one job per
lockfile, found by listing them), prints each tool's output in full, and then lets
`scripts/dependency_watch.py` decide the colour:

- red for an advisory that has a published fix and no exception; for a package
  reported as malicious and not covered by an exception; for an exception whose
  re-check date has passed; for an audit report or exceptions file that cannot be
  read, or an audit that did not cover every pin; and for a question about a fix
  that could not be answered;
- green otherwise. Advisories with no published fix are printed, not failed.

"Has a published fix" is not taken from the audit tools alone. pip-audit can lose a
fix when it folds two records of one advisory together, and npm's "fix available"
only says whether the current dependency ranges can reach a fix (a parent package
that pins the affected version makes npm answer no while a fixed release exists).
So for every advisory a tool leaves without a fix, the script asks the package
registry (PyPI or npm) for the newest release and the OSV database which advisories
apply to it:

- an advisory that applies to the installed version and not to the newest release
  has a published fix;
- the database's answer is cross-checked, because its query ignores an upper bound
  it stores beside some ranges: a newest release outside that bound, or outside the
  range npm prints in its own report, is not affected, so a fix is published;
- when the newest release is affected, a later fixed version that the registry
  really offers still counts as a fix, and so does an affected stretch that ends
  before the newest release;
- when the registry or the database gives no answer, or a version or range cannot
  be read, the advisory counts as fixable and the run is red: run it again.

The watch covers the packages this project asks for. It does not cover the base
image's own contents: its operating-system packages, and the `pip`, `setuptools`
and `wheel` that come with it.

To leave a red finding in place for a while, add an entry to
`.github/dependency-audit-exceptions.json`: `id` (the advisory id the watch prints
first on that line; an alias in the brackets after it does not match), `package`
(for npm, spelled exactly as npm spells it), `scope` (`python` or
`npm:<lockfile folder>`), `reason`, `added` and `recheck_by` (both `YYYY-MM-DD`).
`recheck_by` may be at most 90 days after `added`. The watch turns red the day
after `recheck_by`, whether or not the advisory is still there. An exception is the
only way past a red finding, a malware report included (a wrong flag does happen),
and every covered finding is printed in full on every run.

GitHub disables scheduled workflows in a public repository after 60 days without
activity. After a long quiet spell, check that this workflow is still enabled
(`gh workflow list --all`) and enable it again if not.

## 2026-08-21 post-PEDR-1C baseline

| Lane | Command | Result |
| --- | --- | --- |
| Clean collection | Fresh Python 3.11.9 virtualenv, `pip install -e '.[dev,test]'`, then `pytest --collect-only -q` | 2,304 collected, 0 errors |
| Backend suite | `pytest --ignore=tests/integration` with every node in `backend-quarantine.txt` passed as `--deselect` | 2,142 passed, 3 skipped, 49 deselected |
| PostgreSQL integration | `pytest tests/integration -v` with a PostgreSQL 15 testcontainer | 106 passed, 4 skipped |
| Frontend unit | `npm run test:unit -- --run` | 66 passed |
| Frontend types | `npm run type-check` | Passed |
| Frontend production build | `npm run build` | Passed |
| Changed-file Ruff | Ruff 0.8.0 against every changed Python file | Passed |
| Secret scan | `python scripts/check_no_credential_literals.py --tracked` | Passed |

The three backend skips are declared integration-with-external-services cases:
one auto-ingest case requires an embedding service and Qdrant, and two PEDR
orchestrator cases require OpenAI and Qdrant.

The four PostgreSQL-lane skips are also explicit: one live RBAC matrix needs
`RBAC_VERIFY_BASE_URL`, one CLI flow needs a running authenticated server, and
two RAG pipeline cases retain an OpenAI/httpx compatibility skip.

At that historical baseline, frontend lint reported 12
errors and 13 warnings, full-repository Ruff 0.8.0 reported 1,893 findings, and
mypy reported 970 errors. These were not passing gates. UX-5 subsequently cleaned
up frontend lint, but its check remained advisory until CI-5 promoted it on
2026-09-14. CI-2's current disposition for Ruff/mypy is below.

## Quarantine contract

`backend-quarantine.txt` contains exactly 12 unique pytest node IDs. Every row
has a reason, tests remain collected, and the workflow fails unless pytest's own
summary reports exactly 12 deselections. A stale, duplicate, or misspelled node
therefore breaks the gate instead of quietly shrinking coverage.

## Promotion ratchet

Repository maintainers own this ratchet. A streak counts successful `push` runs
on `main` from the original attempt; manual reruns do not manufacture a streak.
A failure resets the streak to zero. A concurrency cancellation neither counts
nor resets it.

- `backend-integration` became required in CI-5 after qualifying green runs and
  a dedicated branch-protection change with a GitHub API readback.
- No standalone Playwright advisory lane exists yet. It becomes required only
  after its deterministic job records five consecutive qualifying green runs.
- ESLint reached zero errors and zero warnings in UX-5. CI-5 promoted its `lint`
  job after verifying five consecutive qualifying green runs at the job level.
- `mcp-package` is required in the current readback below. Future promotions
  continue to use the five-run ratchet; S62 does not change branch protection.
- Any future full-repository Ruff or Python type-checking lane must first have
  a scoped remediation plan and reach a green baseline without a mechanical
  repository-wide rewrite. It then needs five consecutive qualifying green
  runs before promotion; CI-2 removes the existing never-green advisory jobs.

The nine current required contexts, read from GitHub protection on 2026-10-01
UTC, are `backend-suite`, `vitest`, `type-check`, `ruff-diff`,
`build-frontend-production`, `Secret Scan`, `backend-integration`, `lint`, and
`mcp-package`. Strictness remains enabled and every context is bound to GitHub
Actions app 15368. Production smoke remains advisory; no standalone Playwright,
full-repository Ruff, or mypy lane is required. This records current state without
inventing when `mcp-package` was promoted.

## CI-5 required-check promotion (2026-09-14)

Decision #421 applies the existing ratchet to `backend-integration` and frontend
`lint`. At main `7a3ceb61c387adc93e1fee0b82043dce2d341a84`, integration had ten
consecutive original-attempt green main pushes and lint had twelve verified
consecutive original-attempt green main pushes. The latest five were:

| Context | Main push run IDs, oldest to newest |
| --- | --- |
| `backend-integration` | `34798716010`, `34801078119`, `34802291852`, `34807471446`, `34812225107` |
| `lint` | `34798716002`, `34801078078`, `34802291839`, `34807471366`, `34812225041` |

Lint is measured per job: run `34797659698` failed on vitest while its lint job
succeeded. `lint` is a generic context name bound to GitHub Actions app ID
`15368`, as are all eight required contexts. Strict branch protection remains
enabled; all other protection fields are preserved. The `mcp-package` lane had
four qualifying main pushes at that historical check and was still on the ratchet.

The [CI-5 receipt](../../rbook/reports/sprint-52/ci-5-validation.json) archives the
full streak evidence, before/after protection readbacks, rollback payload,
required PR checks, post-merge main CI, and both Railway deployment IDs. Sprint
51 receipt corrections preserve the earlier PR-head results but explicitly
record the failed main integration run `34788411358` (253.82 ms against the
unchanged 200 ms gate), green follow-up `34790859840`, and failed main vitest
run `34797659698` (learning #177).

## CI-2 lint-lane disposition (2026-09-13)

Measured on `d51ed2c` with Python 3.11.9. These findings remain diagnostic debt;
removing the jobs does not fix them or claim repository-wide lint/type safety.

| Lane | Current command and version | Findings | Disposition |
| --- | --- | --- | --- |
| `ruff-full` | Ruff 0.8.0, `ruff check .` | 1,635 findings in 139 files | **Drop** the advisory job. Changed-file Ruff remains required and checks each touched Python file in full. A blanket cleanup would exceed this mission and risk another formatting-loss incident; a large grandfathered baseline would add maintenance without establishing a clean repository. |
| `mypy` | mypy 2.3.1, `mypy app/ --config-file pyproject.toml` | 1,043 errors in 124 files, 237 files checked | **Drop** the advisory job. It has no passing baseline and no working promotion path. Type remediation needs its own scoped mission; `pyproject.toml` retains the configuration and dev dependency for local diagnostics. There is no replacement Python type-checking CI gate. |

`Backend Lint` now contains only `ruff-diff`, with no `continue-on-error`. Its
pinned Ruff version, changed-file selection, and per-commit logic-deletion guard
are unchanged. Do not run `ruff format` for this work. No application code or
test quarantine is changed.

The retained lane is already required in `main` branch protection. Its five
consecutive original-attempt `push` runs on `main` were verified green:
`34761469702`, `34762305255`, `34764003123`, `34764874442`, `34768817913`.
The same runs show the retired jobs failing; their overall workflow success
was due to advisory handling and is not presented as all-jobs-green evidence.
The CI-2 receipt records the first post-change run and branch-protection readback.
No new lane is introduced or promoted, so the five-run promotion requirement
does not apply to the removed jobs. Future lanes still follow the ratchet above.

## RECOVER-1 restoration (2026-09-12)

Re-enabled 24 nodes: ingestion edge materialization (7), semantic edge inventory
(2), mission-event endpoints (6), event smoke flows (3), and evidence linking (6).
The evidence fixtures now include the current owner/Space columns; the mission
status smoke uses the current PATCH verb. Restored behavior has additional
regression coverage for partial search diagnostics, disabled layers, caching,
canonical YAML/update dispatch, telemetry failures, and route RBAC.

## RECOVER-2 restoration (2026-09-12)

Re-enabled ten nodes: eight telemetry/correction assertions, DeepSearch ingest
persistence, and the twelve-query graph acceptance case. DeepSearch now injects
only external embedding/vector providers; real linking, quality gates, and the
canonical mission writes remain under test. Nine actual telemetry writers have
additional envelope/payload and failing-sink coverage. The twelve remaining
quarantine reasons record reproduced failures rather than claiming the recovered
contracts were intentionally retired.

The required `ruff-diff` job also checks every commit in the change range with
`scripts/check_format_only_changes.py`. Formatting-only/style claims with net
non-whitespace deletions in `app/` fail when the Python AST changes (non-Python
files are conservatively flagged). Identical Python ASTs permit line wrapping
and comment cleanup. Rename detection is disabled so deleting or renaming a
module cannot bypass the check. A deliberate behavioral change must be described
as such in the commit message. This guard flags d592c92 and tests intermediate
commits even when a later commit restores their deletions.
