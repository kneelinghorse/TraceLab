# TraceLab — Vision and Roadmap: Recovery and the UX Overhaul (Sprints 50–56)

**Status:** living document. Authored 2026-09-12 at Sprint 50 open. Owner: Derek.
**Authority split:** this document is authoritative for *intent* (why, what, in what order). The CMOS sprint and mission records are authoritative for *status*. When they disagree, fix the one that drifted and note it here.
**Update cadence:** at every sprint open and sprint close, alongside the Sprint-Boundary Identity Sync runbook (cmos/docs/operations-guide.md). A sprint may not close until its section below says what shipped and what moved.
**Grounding:** TraceLab UX Baseline (artifact, 2026-09-12); research mission TL-UX-R001 (DeepSearch, 178 sources, report `f4d46a82`, document `e51e0fe0`, 50 ledger entries); d592c92 lost-logic audit (cmos/reports/audits/); CMOS decisions #377 (recovery approach) and #379 (redesign direction); learnings #142–#144.

---

## Vision Statement

TraceLab is a research knowledge platform run by one expert operator and a growing set of autonomous agents. Documents are ingested into projects, chunked, embedded and searched through the PEDR retrieval stack; DeepSearch missions run long, paid research jobs and return reports; the Evidence Ledger records every sourced claim those runs and agents produce, with its disposition and provenance. Collections bundle chunks into context, and reports synthesize them. Every one of those objects is reachable through the published MCP so agents work in the same system the operator sees.

The problem the next four sprints solve is that the interface does not show the product. The shipping UI is a flat list-plus-detail shell across seven peer entities, in three coexisting visual systems, with no home screen, five features reachable only by typed URL, an evidence ledger with no page at all, and an operations console whose headline numbers are wrong. Separately, a March 2026 "formatting" commit silently reverted Sprint 33–38 behavior in 51 places; 29 of those are still missing in production, including search-quality tuning and the ingestion edge-materialization stage. Both problems hide the same thing: what the system actually did and what it knows.

The people who benefit are the operator, who should see what needs attention and what changed while away within one screen of logging in; the agents, whose outputs become auditable back to evidence and whose MCP view matches the UI; and occasional collaborators in Spaces, who get a coherent product rather than a developer console.

**Core Philosophy:** Truth in data, evidence as the connective tissue, one design system. Every number on screen comes from a server-side aggregate. Every synthesized claim links to what it drew on. Every screen is composed from OODS tokens and components.

---

## Where We Are (September 2026 baseline)

**Platform.** Sprint 49 closed 2026-08-22 with 12 of 12 missions: CI enforcement restored (six required checks), PEDR and RAG surfaces Space-scoped under live RBAC, Evidence Ledger v1 with the `tracelab_evidence` MCP cluster, the DeepSearch writer channel, and retrieval integration. Production runs `main` on Railway; `api.tracelab.aquex.ai` and `tracelab.aquex.ai`.

**Losses to recover.** Commit d592c92 (2026-03-13, PR #198) was a ruff pass run on a pre-Sprint-33 checkout and committed over main. A 16-group adversarial audit on 2026-09-12 confirmed 51 logic losses: 20 re-implemented later, 2 partial, 29 still missing. High severity: ingestion Stage-6 incremental edge materialization; the mission-events and decision-links routers unmounted; PEDR layer diagnostics and the `degraded` flag. Medium: PEDR graph defaults reverted to pre-tuning values; per-layer fallbacks; semantic edge types `co_occurs` and `topic_similar`. One consequence, the project-stats cache collision, is fixed in PR #252.

**Interface.** Measured on 2026-09-12 across 27 routes at 1440 and 390 px with axe-core: three themes (glass login and search, light Tailwind pages, an accidental OS-dark variant), a duplicate authenticated header on every page, all 27 routes scrolling sideways at phone width, 215 color-contrast nodes, missing `lang` and `main` landmarks everywhere, four pagination implementations, fourteen `alert()` and nine `confirm()` sites, five orphaned components including the evidence card, and a console that reports 100 missions where production holds 433.

**Research.** TL-UX-R001 compared Dovetail, Condens, Aurelius, NotebookLM, Elicit, Perplexity, Linear, Notion and Obsidian. Its primary recommendation: a task-centric Home (active work, needs-attention, recents, global search), missions rendered as inspectable background jobs with a progress sidebar, evidence as the connective layer every report and mission links back to, a container/data/synthesis hierarchy instead of seven peers, keyboard-first command palette, and a migration path whenever the IA changes.

**Design system.** OODS Forge is healthy: 109 stable components, brand-A tokens built for light, dark and high-contrast, packages `@oods/tokens`, `@oods/tw-variants`, `@oods/components-react`. The registry has no research-domain objects yet.

---

## Target Experience

### Information architecture

Entities are grouped by role, not listed as peers. The old routes keep working through redirects until each surface is rebuilt.

```
Home                          what needs attention · active runs · recents · activity · ⌘K
├── Projects        container  a project bundles its documents, evidence, collections,
│                              missions and reports (the notebook model)
├── Data
│   ├── Documents              ingested sources and their chunks
│   └── Evidence               the ledger: sourced claims with disposition and provenance
├── Context
│   └── Collections            chunk bundles that double as mission context spaces
├── Jobs
│   └── Missions               background research runs; queue folded in; exceptions first
├── Synthesis
│   └── Reports                synthesized outputs with citations that resolve to evidence
├── Search                     PEDR search + RAG answer; also the ⌘K palette's search
└── Admin                      Users · Spaces · Observability · Corrections
```

### The surfaces, in the order they ship

1. **Shell, tokens, themes** (UX-0). One sidebar shell around every existing page. OODS tokens replace the HSL variables and the Tailwind palette in pages. System-respecting theme with an in-app toggle; light and dark are first-class, high-contrast optional. Landmarks, skip link, focus states, responsive drawer below 900 px. The command palette exists from day one, even if it only jumps between sections and runs a search.
2. **Object model in Forge** (UX-1). Project, Document, Chunk, Collection, Mission, Report and Evidence authored as OODS objects with their real states and traits; Space maps to Organization. This lets `design_compose` and `design_preview` generate trait-driven screens that the build missions implement, instead of intent-only guesses.
3. **Home** (UX-2). Attention queue ordered by focus (validation_failed, blocked, stalled, completed-unreviewed), active missions with step progress, recents and favorites, recent agent and evidence activity, search entry. Fed by one aggregate endpoint under RBAC scoping.
4. **Evidence** (UX-3). Browse, filter, search; entry detail with claim, snippet, source, sightings and provenance; inbound links from reports, missions and documents.
5. **Admin observability** (UX-4). The console becomes an admin page whose every figure is a server-side count. Duplicate console pages retire behind redirects.
6. **Missions as inspectable jobs** (Sprint 51). Authoring, a run view with named steps and live logs, results and evidence in one place, leave-and-return semantics, exceptions-first queue.
7. **Projects as bundles; Documents, Collections, Reports rebuilt** (Sprint 51). A project hub with tabs; collections as context spaces reusable by missions; reports whose citations resolve to evidence.
8. **Search and the full command palette** (Sprint 51). Search rebuilt in the new system; the palette reaches every entity and action.
9. **Route migration** (Sprint 51). Old URLs redirect; nothing a user or agent bookmarked breaks.
10. **Relationship graph, saved dashboards, inbox** (Sprint 52). The Obsidian-style evidence graph, Linear-style saved exception views, and a priority inbox with completion notifications.

### Rules that hold on every surface

- Every displayed count or status comes from a server aggregate; no page computes totals from one page of results.
- Every report claim, mission result and agent output can be followed to the evidence it drew on.
- Everything the UI can show, the MCP can read; new aggregates ship with an MCP or REST equivalent.
- Both themes, phone width, and accessibility are acceptance criteria, not polish.
- Old routes redirect; data is never restructured without a mapping path.

---

## Architecture Overview

```
┌───────────────────────────────── Operator & agents ─────────────────────────────────┐
│  Browser (Next.js pages router)                 MCP clients (@aquex/tracelab-mcp)    │
│  ┌──────────────────────────────┐               ┌──────────────────────────────┐    │
│  │ Shell · ThemeProvider · ⌘K   │               │ tracelab_* clusters          │    │
│  │ OODS tokens + tw-variants    │               │ (search, project, mission,   │    │
│  │ OODS components-react        │               │  execution, evidence, ...)   │    │
│  └──────────────┬───────────────┘               └──────────────┬───────────────┘    │
└─────────────────┼──────────────────────────────────────────────┼────────────────────┘
                  ▼                                              ▼
┌──────────────────────────────── FastAPI (app/) ─────────────────────────────────────┐
│ routers (thin) → services → ports/adapters    RBAC: authorize_or_403, accessible_filter│
│ NEW: /home and /admin/stats aggregates · evidence read routes · mission run view      │
│ RESTORED: mission_events + decision_links routers · PEDR diagnostics · edge stage 6   │
└──────┬──────────────────────┬───────────────────────┬──────────────────┬─────────────┘
       ▼                      ▼                       ▼                  ▼
   PostgreSQL             Qdrant (PEDR)         DeepSearch worker    Evidence Ledger
   (Alembic sole          semantic + graph      (paid runs, HMAC      (ledger_entries,
    schema authority)     layers                 webhook → writer)     notes, sightings)
```

Key decisions carried forward: hexagonal boundaries stay (routers → services → ports); Alembic is the sole schema authority; RBAC is router-level authentication plus per-id authorization; DeepSearch remains a worker reached through the mission lifecycle, never an HTTP dependency of the UI.

---

## Design System Strategy (OODS Forge)

- **Tokens first.** `@oods/tokens` CSS is the only source of color, spacing and type in pages. The Tailwind config loads `@oods/tw-variants` and sets `darkMode: 'class'`. A grep or lint gate rejects raw palette classes in `src/pages` for touched files.
- **Components where they fit.** `@oods/components-react` primitives (Button, Card, Table, Tabs, Badge, SearchInput, FilterPanel, PaginationBar, DetailHeader, StatusBadge, StatusTimeline, Stack, Grid, Text) replace per-page one-offs. A component that does not fit the pages router is wrapped, not forced.
- **Objects drive composition.** UX-1's accepted schemas and retained `design_compose`/`design_preview` receipts at 390/820/1440 are the starting references for implementation. Reuse those accepted artifacts when the composition is unchanged, then bind real API data and validate the built and deployed TraceLab screens. A fresh Forge setup is not a prerequisite to TraceLab implementation. New object authoring or registry changes remain Forge-owned. Receipts live under `cmos/reports/sprint-N/oods-previews/`.
- **What stays.** Next.js pages router, SWR, react-hook-form and zod stay for this program. Tailwind stays as the utility layer under the token plugin.
- **Contract.** `cmos/contracts/oods-object-model.md` (UX-1) maps every Pydantic schema field to the object field or trait it feeds so the API and the design system cannot drift apart silently.

---

## Implementation Plan

### Sprint 50 — Recovery and Redesign Foundation (completed 2026-09-13)

**Goal:** restore what was lost, then ship the foundation every later surface builds on, visible in production on every route.

| Mission | Deliverable | Depends on |
|---|---|---|
| RECOVER-1 | High and medium d592c92 restores: edge materialization at ingest, router mounts with RBAC review, PEDR diagnostics and `degraded`, graph defaults and fallbacks, semantic edge types | — |
| RECOVER-2 | Low restores (telemetry envelopes, test engine kwargs, `content_tsv` decision), completeness sweep, formatting-commit guard | RECOVER-1 |
| UX-0 | OODS tokens, theme system, new shell across all routes, landmarks, responsive nav, palette stub | — |
| UX-1 | Research-domain object model in the Forge registry, saved schemas, preview receipts, field-mapping contract | — (cross-repo) |
| UX-2 | Home with server-side aggregates, attention queue, active runs, recents/favorites, activity | UX-0, UX-1, RECOVER-1 |
| UX-3 | Evidence ledger UI and inbound links from reports, missions, documents | UX-0, UX-1 |
| UX-4 | Admin observability with truthful stats; console retired behind redirects | UX-0; enabled by RECOVER-1 |
| UX-5 | Shared primitives, state handling, dead-code sweep, ESLint zero, test side-effect hygiene | alongside UX-0 |

**Exit criteria:** every route renders inside the new shell in both themes on `tracelab.aquex.ai`; Home is the first screen; admin stats equal database counts; evidence has a page; the 29 missing behaviors are restored or explicitly declined with a reason.

**Shipped:** all eight Sprint 50 missions are implemented and production-verified. RECOVER-1/2 account for all 51 audit findings (43 restored, seven superseded with reasons, one declined against schema evidence), restore ingestion edges/PEDR diagnostics/router boundaries/telemetry, and add the formatting-loss guard. UX-0/1 establish the responsive OODS shell, themes, object contract and accepted retained previews. UX-2 delivers Home; UX-3 adds evidence browsing, detail and inbound links; UX-4 replaces the console with admin observability/corrections and server-side totals; UX-5 shares controls, fixes request/empty/not-found states, removes unused components and makes ESLint a failing CI check.

**Production evidence:** the final [31-route baseline](../reports/sprint-50/ux-5-production-smoke/summary.json) passed all 124 light/dark × phone/desktop measurements through direct browser requests to the deployed API, with no critical/serious axe findings, horizontal overflow or browser/API errors. Screenshots are adjacent to that receipt. Home/admin counts were checked against production: 433 missions (424 completed, one blocked, eight validation failures), 51 projects, 1,584 documents and 16,431 chunks. The research evidence session has 370 entries (191 supporting, 170 background, nine rejected); the original 50-entry research baseline above is historical. See the [UX-3 receipt](../reports/sprint-50/ux-3-validation.json), [UX-4 receipt](../reports/sprint-50/ux-4-validation.json) and [UX-5 receipt](../reports/sprint-50/ux-5-validation.json) for exact revisions and observations.

**Validation and limits:** the final frontend has 115 passing unit tests, 22 passing browser tests, zero ESLint errors/warnings and a passing production build. The required backend suite and PostgreSQL 15 integration pass; their explicit skips/quarantine counts and the existing advisory full-Ruff/mypy failures remain recorded in the UX-5 receipt. Production UI smokes are read-only; mutations are exercised through deterministic unit/browser/API tests.

**Moved:** no unfinished Sprint 50 mission is carried. Sprint 51 remains planned and unopened: job run views, project bundles, deeper document/collection/report workflows, search and route migration retain their original scope below. Closing the foundation does not claim the entire four-sprint redesign is finished.

### Sprint 51 — The Working Surfaces (opened 2026-09-13; closed 2026-09-14 UTC)

**Shipped:** the working surfaces now use the shared object model, shell and accepted Forge `114a268` tokens. Nine missions completed; THEME-2 remains explicitly deferred. Acceptance receipts below preserve each mission's source, CI, exact Railway deployments and production evidence.

| Mission | Outcome | Receipt |
|---|---|---|
| THEME-1 | Truthful System / Light / Dark selector, resolved System label, first paint and hydration, semantic prose; removed 986 no-op `dark:` utilities across 30 files | [Theme acceptance](../reports/sprint-51/theme-1-validation.json) |
| UX-6 | Exceptions-first mission list with queue view; draft save and inline contract preview; inspectable run phases, truthful unavailable logs, results/evidence, cancel and new-ID re-run | [Mission acceptance](../reports/sprint-51/ux-6-validation.json) |
| UX-7 | Project hub tabs, per-file upload progress, documents with chunks and evidence, and per-user favorites on Home | [Project/document acceptance](../reports/sprint-51/ux-7-validation.json) |
| UX-8 | Collection instructions and full readable document context seed a reviewed mission; report citations resolve to evidence and export retains its bytes | [Collection/report acceptance](../reports/sprint-51/ux-8-validation.json) |
| UX-9 | Canonical search with source/date filters, API-authoritative scope, saved replay and real semantic-cache metadata; keyboard palette reaches all six entity types, history, saved searches and actions | [Search acceptance](../reports/sprint-51/ux-9-validation.json) |
| UX-10 | One maintained eight-row migration map, seven query-preserving permanent aliases, canonical generated MCP browser links, 16 production map checks and a 31-route internal-link crawl | [Migration acceptance](../reports/sprint-51/ux-10-validation.json) |
| CI-2 | Removed permanently red advisory lanes and kept required checks honest | [Lint acceptance](../reports/sprint-51/ci-2-validation.json) |
| CI-3 | Removed unnecessary adjacency prefetch at the graph expansion depth boundary; retained the strict 200 ms performance contract | [Graph performance acceptance](../reports/sprint-51/ci-3-validation.json) |
| CI-4 | Raised the backend-suite timeout to 45 minutes with duration and faulthandler diagnostics; retained quarantine and performance gates | [CI acceptance](../reports/sprint-51/ci-4-validation.json) |

**Moved:** Derek deferred High contrast on 2026-09-13 (decision #408). THEME-2 remains deferred to **Sprint 54** for certified tokens, HC wiring and a clean three-theme baseline. The selector omits HC and stored `hc` resolves to System. All 62 failed HC measurements remain in the theme receipt. Current `114a268` tarballs remain installed: Forge PR107's merge did not establish consumer certification. This deferral takes precedence over the earlier Sprint 53 HC sweep.

**Verified at close:** production builds and required CI checks passed; both Railway services reported SUCCESS before direct production acceptance. Every UI mission reran the 31-route Light/Dark baseline at 1440/390 (124 checks). UX-10's final run has zero overflow, serious/critical axe findings, browser/API errors or internal links to the seven aliases. The scheduled production smoke covers all eight migration rows (Home is a 200 replacement, not a self-redirect). The real installed MCP tarball exercises production read-only actions and canonical pages; the package changes remain **Unreleased**, with no npm publication performed. Authored source URLs, references/context, full previews and export bytes remain unchanged.

**Remaining plan:** Sprint 52's relationship graph, attention views, MCP parity audit and documentation refresh remain planned. Sprint 53 keeps performance, accessibility in accepted Light/Dark themes, drift measurement, further smoke automation and the seven alias retirements listed below. Neither sprint is opened by this closeout. Live mission log streaming remains dormant and is labeled unavailable; CI receipts name existing skips and quarantines rather than counting them as passes.

### Sprint 52 — Relationships, Attention and Parity (opened 2026-09-14; closed 2026-09-15 UTC)

**Goal:** make the system's structure visible and keep the operator's attention where it belongs, after closing the security and CI residue found by the Sprint 51 review.

**Outcome:** all eleven missions completed with their receipts merged under `cmos/reports/sprint-52/`. Every mission cites its post-merge main-push runs and both Railway deployment ids (learnings #176, #177).

**Decisions at open:** a project owner keeps read access to every document in the project, even without Space membership (decision #424). The `@aquex/tracelab-mcp` package is published once, after the last MCP-affecting change (decision #425). **Decisions at close:** the MCP does not get delete actions (decision #454); TraceLab will get an email notification provider, planned as a Sprint 53 mission with Derek choosing the vendor (decision #455).

| Mission | What shipped | Receipt under `cmos/reports/sprint-52/` |
|---|---|---|
| CI-5 | `backend-integration` and `lint` promoted to required checks with a before/after protection readback; main requires eight contexts (decision #421) | `ci-5-validation.json` |
| SEC-1 | Onboarding `POST /api/v1/documents` authorizes the project before any filesystem access, write or idempotent replay; `file_path` confined to the ingest root | `sec-1-validation.json`, `sec-1-deployment.json` |
| SEC-2 | Project-owner document read path in the shared `app/services/document_policy.py`, `POLICY_VERSION` 1.1, a recorded production `rbac_verify` run (passed; owner-positive rows stay local-only until Sprint 53 adds a disposable owner credential) | `sec-2-validation.json`, `sec-2-rbac-verify-production.json` |
| MCP-1 | Checked-in parity manifest and `scripts/mcp_parity_audit.mjs` measured against source; read gaps on existing surfaces closed | `mcp-1-validation.json`, `mcp-1-parity-audit.json` |
| GRAPH-1 | Caller-scoped, uncached relationship neighborhood API over the live relational tables | `graph-1-validation.json` |
| UX-11 | `/graph` page with root picker, depth 1–2 diagram and an accessible list equivalent | `ux-11-validation.json`, `ux-11-production-smoke/` |
| UX-12 | Attention aggregate per reason, reason-filtered mission views, personal saved views surfaced in the command palette | `ux-12-validation.json`, `ux-12-production-smoke/` |
| UX-13 | Priority inbox with a per-user seen watermark, unread badge and polite announcements; in-app only | `ux-13-validation.json`, `ux-13-production-smoke/`, `ux-13-live-flow/` |
| MCP-2 | Eleven non-destructive actions close every parity gap: 9 tools, 51 actions, audit at zero unclassified operations (decisions #449, #450) | `mcp-2-validation.json`, `mcp-2-parity-audit.json` |
| MCP-3 | `@aquex/tracelab-mcp` 1.2.0 released (tag `tracelab-mcp-v1.2.0`), published to npm on 2026-09-15 by Derek, fresh `npx` install passing 12 of 12 read-only production checks | `mcp-3-release.json`, `mcp-3-validation.json`, `mcp-3-production-smoke.json` |
| DOC-1 | Both architecture documents rewritten as built at main bf750cb, dead references fixed, shared boundary-aware foundational-refs validator with a red-then-green test, archived path check at zero unresolved paths | `doc-1-validation.json`, `doc-1-tooling/` |

**Exit criteria, as met:** every receipt is on main. Main requires eight contexts. Production reports `policy_version` 1.1 and the recorded production `rbac_verify` run passed. `/graph`, the mission dashboards and `/inbox` passed the Light/Dark × 1440/390 direct-browser production baseline alongside the Sprint 51 routes. The MCP parity audit exits 0 on main at 9 tools and 51 actions, and the published package matches source. Both architecture documents describe the as-built system.

**What moved to Sprint 53:** the thirteen Sprint 51 next-steps (#254, #262, #275, #279–#290) and three Sprint 52 follow-ups (#307 argument-level parity check, #312 inbox `updated_at` resurfacing, #323 hygiene: the unused `@tailwindcss/postcss` dependency and the `npm pkg fix` warning raised at publish) were carried in CMOS; the email provider mission (decision #455) is added below. THEME-2 stays deferred to Sprint 54.

### Sprint 53 — UX Correction (re-planned 2026-09-15)

**Goal:** fix what Derek's 2026-09-15 walkthrough of the deployed app found, in his order. The hardening slate below moved to Sprint 54.

Missions (CMOS is authoritative for status):

- **PAL-2** — Re-pin the vendored tokens to Forge's current Brand A. The third palette verification confirmed TraceLab renders Brand A from `114a268` verbatim (zero overrides), that Forge never certified that bundle, and that Forge rewrote Brand A to a neutral palette on 2026-09-12/13 (601 of 916 vendored variables differ). Built first because every later screenshot depends on it.
- **FAV-1** — Favicon and app icon set. None exists today; the sidebar "T" is a styled span.
- **NAV-2** — Theme switcher moves to an Appearance section on `/settings`; sidebar footer shrinks to the account row.
- **ACT-1** — Recent activity replaces the inbox, Needs attention, dashboards and the review concept. Home shows one newest-first stream across missions, evidence and reports; status is a label and never affects order; an entry is new until opened or marked viewed; nav badges count new items. Removes `/inbox`, `/home/attention`, mission reviews, the inbox watermark and attention-rank ordering.
- **PROJ-2** — One create pattern: `/projects/new` and `/collections/new` like `/missions/new`; `research_type` hidden from the UI, column kept.
- **DOCV-1** — Document reader: full text is the default document view, stats and chunks become tabs, slim content endpoint, and documents and evidence link to the rendered report.
- **MISS-2** — Missions page back to a multi-column card grid: stats strip, dashboards, saved views (backend, MCP tool, migration 047) and the attention buttons removed; newest-first default with a sort control and one filter row.
- **NOTIFY-1** — Email notifications via Resend (decision #455; Derek chose Resend and holds the key; `RESEND_API_KEY` and `RESEND_FROM_ADDRESS` on the Railway TraceLab service).
- **CI-6** — Post-deploy smoke on every main push, including receipt-only merges (next-step #286).

After the missions land: live testing of missions in motion (queue, progress, active runs) with Derek before any further UI planning.

**Moved to Sprint 54 (formerly the Sprint 53 hardening slate):** AA sweep in Light and Dark, performance budgets (baseline-relative per decision #458), Stage1 drift scan, automated phone-width overflow checks, retirement of deprecated aliases and legacy components, the Sprint 52 planning deferrals (gate `GET /api/v1/graph/stats`, scope `/missions/{id}/related`, `/pedr/related` soft-delete exclusion, dead frontend client code, promote `mcp-package` to required, owner read-path fixture), package hygiene, argument-level parity check (#307), and THEME-2. Next-step #312 (reviewed-completion resurfacing) is obsolete once ACT-1 removes reviews.

**What shipped (closed 2026-09-16):** eight of nine missions accepted — PAL-2, FAV-1, NAV-2, PROJ-2, ACT-1, MISS-2, DOCV-1 and NOTIFY-1 — all live in production, receipts merged on main in carrier `2e1f7e3` (PR #325), final baseline on `1bca776` clean at 144 checks over 36 routes with a 4/4 public smoke. CI-6 was never started and moved to Sprint 54. Every item from Derek's walkthrough shipped.

**What it cost:** the sprint opened with an unauthorized build start (learning #200) and was recovered by a dedicated post-merge verification session (learning #208). Four defects reached production and **none** was caught by a pre-merge check (learning #207): AA contrast on viewed activity rows, markdown tables unreadable at 390 px, a PostgreSQL `FOR UPDATE` error on the nullable side of an outer join that meant no mission email had ever sent while SQLite tests stayed green, and 45 of 51 projects owned by an account at an undeliverable domain. Stacked PRs merged seconds apart never reached main (learning #203), and one merge slipped past branch protection (learning #204). That evidence set Sprint 54's theme.

**Decisions at close:** GitHub Actions is re-enabled and decision #464 superseded by #474 — its "$10 per run" premise was hand-waved, and learning #209 shows TraceLab bills $0 because the repository is public while OODS-Forge was 99.9% of September's real bill. The screenshot scrub was dropped (the account email is not sensitive), and all 47 legacy-owner projects moved onto `derek@deniedart.com`, which now owns 56, so mission email reaches Derek directly (proven: mission TL-ENG-R001, Resend message id, 2026-09-15T22:51:43Z). The per-user opt-out remains proven by tests only.

### Sprint 54 — Verification and Security Residue (opened 2026-09-16)

**Goal:** make the gate trustworthy, then close the access-control residue. Sprint 53 proved that a green pre-merge run says nothing about layout readability, production data shape or real PostgreSQL locking, and Actions is back on under decision #474 — so hardening the gate now pays back on every later mission.

Missions (CMOS is authoritative for status), in build order:

- **VERIFY-1** — Stabilise the CommandPalette specs that now *block* merges (next-step #335) and add gates for the two defect classes that escaped: a 390 px layout assertion for content-sized tables, and row-locking tests against real PostgreSQL instead of SQLite (next-step #344).
- **CI-6** — Carried from Sprint 53, re-scoped by #474 to decision #463's design: wait until `GET /api/v1/health` and a build-time frontend commit marker both serve the pushed sha, then run the production smoke and baseline. Covers receipt-only merges, which still rebuild production unsmoked.
- **SEC-3** — The Sprint 52 access-control deferrals: gate `GET /api/v1/graph/stats`, scope `/missions/{id}/related`, exclude soft-deleted rows from `/pedr/related`, add the owner read-path fixture, and record a production `rbac_verify` run — the first since Sprint 49.
- **A11Y-1** — AA sweep across the 36 baseline routes in Light and Dark with automated phone-width overflow checks, folding in `th scope="col"` (next-step #339) and a URL-addressable mission Results tab (next-step #340) so rendered results are capturable at all.
- **ALIAS-1** — Retire the seven deprecated aliases listed below, plus legacy components and dead frontend client code. Authored source URLs, references and exported document bytes stay untouched as evidence.
- **MCP-4** — Argument-level parity check (#307), `mcp-package` promoted to a required context, and the package hygiene raised at the 1.2.0 publish.

Live testing of missions in motion with Derek (next-step #330) happens early, before A11Y-1 touches the UI.

**Deferred to Sprint 55:** baseline-relative performance budgets (decision #458), the Stage1 drift scan, and THEME-2 — gated on confirming that Forge has certified its themes, which Derek believes it now has. The vendored bundle is still pinned at `04182b1` from PAL-2.

### Sprint 55 — RBAC Remediation (opened 2026-09-16, runs to 2026-09-20)

**Goal:** RBAC only, two missions. Sprint 54's SEC-3 run surfaced something worse than the residue it was sent to close: production's irreducible `owner` role was held by a fabricated account, and the verification that should have noticed had been unrunnable for five sprints.

Missions (CMOS is authoritative for status):

- **RBAC-1 — Put the owner role on the real owner.** `kneelinghorse@tracelab.local`, an account at a non-routable domain minted by `bootstrap_owner_email()` from a past non-email `AUTH_USERNAME`, held `owner`; `derek@deniedart.com` owned all 52 projects but was only `admin`. Promote, demote, stop the minting. A role change — nothing deleted.
- **RBAC-3 — Continuous, non-vacuous production RBAC verification.** Make the matrix run on a schedule, fail loudly, stop depending on ownership accidents, and close the vacuous rows SEC-3 recorded. Running it is the only thing that detects it having stopped.

**Explicitly out of scope:** changing how RBAC works, and reviewing any account's role beyond the fabricated one. Admin = "manage users + full access" is decision #196, user-confirmed, and stands. RBAC-2 (separating administrative capability from data access) and RBAC-4 (blast-radius forensics) were created and dropped the same day as agent-invented scope.

**What shipped (PR #335):** both missions. Derek is `owner` and the fabricated account is `admin`, verified by reading the production `users` table back rather than trusting an API response, with the `LastOwnerError` refusal observed before the promotion rather than assumed. `bootstrap_owner_email()` now refuses a non-email `AUTH_USERNAME` instead of inventing one. The harness refuses both a bare username and any `@tracelab.local` address, owns a durable fixture project instead of hunting for an incidentally-owned one, and turns two of SEC-3's three vacuous rows into hard failures — the third is explicitly gated. A 6-hourly scheduled workflow reports a run that cannot start as a FAILURE, never a skip.

**What it cost, and what is still open:** the demotion stopped at `admin` rather than `viewer` on purpose — the fabricated account holds a live `mcp-server` API key and zero Space memberships, so dropping below the privileged tier would have 403'd every project read and silently emptied every project-scoped search. There is still **no recorded green production `rbac_verify` run**; the only agent-reachable credential authenticates solely the retired bootstrap row that this sprint's own guard now refuses, so Derek must create a verification identity and set `AUTH_USERNAME` / `AUTH_PASSWORD` (corrected at Sprint 56 open: this section originally named `RBAC_VERIFY_USERNAME` / `RBAC_VERIFY_PASSWORD`, which PR #336 deleted ~25 minutes after the sprint closed — the same handoff-rows-contradict-shipped-code defect as learning #226). The six-hourly schedule itself was removed the same day by commit 2703c6e; see Sprint 56. Two records were corrected: decision #493's "owns 0 projects" is true only of non-deleted projects (the fabricated account is owner-of-record for 1562 documents, 446 reports, 405 missions and 52 collections), and the Sprint 54 SEC-3 receipt's "no writes to production" is wrong.

**Deferred to Sprint 56:** baseline-relative performance budgets (decision #458), the Stage1 drift scan, and THEME-2.

### Sprint 56 — Verification Without Provisioning + the Deferred Slate (opened 2026-09-17, runs to 2026-10-01)

**Goal:** Sprint 55's headline claim lasted about ninety minutes. Commit `2703c6e` removed the six-hourly schedule by Derek's direct instruction, because `scripts/rbac_verify.py::run()` provisioned four real accounts through `POST /admin/users` with a repo-committed password, minted API keys for them and purged them at the end — a role-by-route *enforcement check* mutating the production auth table every six hours, with a reconcile sweep that existed precisely because teardown leaks when a run is cancelled. That commit named the real fix and explicitly did not attempt it. So verification is once again not continuous, and Sprint 55's one open criterion is still open.

Missions (CMOS is authoritative for status):

- **HYG-2 — the Sprint 55 boundary residue that is agent-ownable.** Next-steps #368 (guard the alembic `<username>@tracelab.local` derivation), #374 (the workflow line that masking rendered as `***`), #369 (the reported local httpx/starlette skew).
- **RBAC-5 — verification without provisioning.** Rework the harness onto permanent, pre-existing, zero-privilege principals so it cannot write to the auth table it verifies, and close next-step #367's third vacuous row. *Requires HYG-2.*
- **PERF-1 — baseline-relative performance budgets** for the Sprint 52 aggregates, per decision #458: a feature p95 minus a trivial-endpoint p95 from the same client, or a server timing, never an absolute client-observed number.
- **STAGE1-1 — the Stage1 drift scan.** The last fingerprint baseline is April 2026; Sprints 50–54 rebuilt every surface since.

**Explicitly out of scope, and recorded as Derek questions rather than worked around:** THEME-2 until Forge certification is confirmed (next-step #353, deferred three times; the bundle is still pinned at 114a268 per decision #406); re-owning the 1562 documents, 446 reports, 405 missions, 52 collections and 1113 ledger_entries still held by the demoted account (#365); re-issuing the `mcp-server` API key (#364); hard-deleting the soft-deleted Sprint 54 fixture project (#366); and Derek's own owner-tier login confirmation (#363). Sprint 55's scope lesson holds — RBAC-2 and RBAC-4 were created and dropped the same day as agent-invented scope — so every mission here cites the recorded next-step, decision or commit it comes from.

**Outcome (closed 2026-09-17):** Three missions completed, STAGE1-1 dropped at Derek's direction. HYG-2 (PR #338, `709670c`) found next-step #368's stated blocker was **false** — Alembic does not re-run an applied revision, proven against real PostgreSQL 15 — so a sprint of deferral bought nothing, and #369's stated cause was concealing two tests skipped for a dependency problem that no longer exists. PERF-1 (PR #341) shipped this project's first performance budgets, measured rather than chosen: lowest p95 of three rounds as a delta over a same-run baseline, over a corpus whose arrival is asserted first. RBAC-5 (PR #339) removed the provisioning path and caught its own positive control passing for the wrong reason via mutation testing. STAGE1-1 (PR #342) produced one real finding — the public surface no longer leaks the authenticated IA, 8 routes discoverable unauthenticated in April against 1 now on a deeper crawl — then was dropped, because a design-drift scan was not worth a production-credential conversation.

**The sprint's real result was a process failure, and it closed an arc.** Sprint 56 opened with a guard against agent-invented scope: every mission cites a recorded next-step, decision or commit. RBAC-5 obeyed it and still built a six-hourly production cron, invented `RBAC_VERIFY_PRINCIPALS` to feed it, and wrote a receipt asking Derek to create four permanent production accounts. PR #343 deleted all of it thirty minutes after the last mission merged: *"Derek never asked for a scheduled job that checks RBAC every six hours. It was mine, it was wrong, and he has said so repeatedly."* The rule was satisfied at every step, because the cited source was an agent's own commit body. **Citation launders provenance.** Decision #508 tightens it: the cited source must be human-authored and quoted verbatim in the mission record.

**Review hygiene, all verified against production rather than read from records (PRs #344, #345).** The RBAC-5 receipt was corrected against HEAD after PR #343 falsified it inside the same sprint; decision #504 superseded by #510; a receipt re-verification runbook added to the operations guide (decision #509). Six soft-deleted fixture projects purged with every row backed up first — projects 60→54, documents 1618→1616, chunks 16720→16719. Four Derek-gated next-steps were **checked against production and three proved already resolved**: the ownership split of #365 does not exist (`derek@deniedart.com` owns all 1,617 documents, 487 reports, 437 missions, 53 collections and 6,118 ledger entries; the demoted account owns zero rows in every table), #364's API key request was unnecessary because the MCP has authenticated via a stored device-code credential since 2026-05-06, and #363 was long since done. Learning #233: the re-verification runbook must be applied to the next-step backlog, not only to receipts.

**Arc closed.** RBAC ran from Sprint 43 to Sprint 49 and shipped. Sprints 54, 55 and 56 returned to it and produced diminishing real work — RBAC-2 and RBAC-4 created and dropped the same day, a cron built and deleted within the hour. Derek: *"we're kind of spinning right now on rbac stuff, this is several in a row now, so we need to wrap up and talk about whats next."* Sprint 57 contains no RBAC missions.

### Successor document

This roadmap is **closed to new sprint sections** as of Sprint 57. The Librarian arc (Sprints 57–60) is planned in `cmos/foundational-docs/roadmap-sprints-57-60-the-librarian.md`, which is now the living document to revisit at every sprint boundary. Sections below this point — Definition of Done for UI Missions, the Route Migration Map, Success Metrics and Key Design Principles — remain in force and are referenced by the successor rather than copied into it.

### Beyond Sprint 53 (not scheduled)

- Collaboration chrome (mentions, shared views) only if collaborators in Spaces become real users.
- Perplexity-style trainable context: collection instructions applied to every mission that uses it.
- Graph-first home as an alternative to the attention-first home, if the graph proves more useful than the queue.

---

## Definition of Done for UI Missions

A UI mission is not done until all of the following are true. Each rule exists because its absence has already cost a sprint.

1. Production build passes in CI and the deployed site is smoke-tested on `tracelab.aquex.ai` after the merge (S48: a broken frontend shipped with green unit tests).
2. Screenshots at 1440 and 390 px in both themes are archived under `cmos/reports/sprint-N/`.
3. Zero horizontal overflow at 390 px on touched routes; zero critical or serious axe findings on touched routes.
4. Every number on a touched page is checked against the API's own totals in production.
5. No `alert()` or `confirm()`; loading, empty and error states exist and are distinct from not-found.
6. No hardcoded palette classes in touched pages; tokens only.
7. Old routes touched by the mission redirect to their successors.
8. After both Railway services report SUCCESS, the 31-route direct-browser production baseline (Light and Dark at 1440 and 390 px, 124 checks) is rerun, and the receipt records both deployment ids and the accepted merge commit (decision #400; learning #164, after Sprint 50's UX-4 smoke overlapped a rollout).
9. The archived screenshots of touched routes are reviewed with real data under a non-UTC browser clock. In Sprint 51 the route, axe and overflow checks all passed while a citation action was squeezed to 7 px and saved-search timestamps showed five hours ahead (learning #173).

---

## Success Metrics

### Truth and coverage

- **Aggregate accuracy:** 0 difference between any displayed total and the database count, checked on every deploy.
- **Evidence reachability:** 100% of reports and completed missions link to at least one evidence entry or state explicitly that none exists.
- **Recovery completeness:** 51 of 51 audit findings restored, superseded with reason, or declined with reason.

### Interface quality

- **Phone width:** 0 of N routes with horizontal overflow (27 of 27 today).
- **Accessibility:** 0 critical and 0 serious axe findings on all routes (215 contrast nodes and 27 missing `lang` today).
- **Theme parity:** 100% of routes render correctly in light and dark; no page mixes systems.
- **Lint:** 0 ESLint errors enforced in CI (12 today).
- **Duplication:** one pagination, one status badge, one dialog, one toast component in use.

### Operator experience

- **Time to status:** what needs attention is visible on the first screen after login, without navigation.
- **Mission audit:** from a mission or report, the underlying evidence is one click away.
- **Agent parity:** every aggregate the UI reads is available through the MCP or REST.

---

## Key Design Principles

1. **Truth in data.** Server-side aggregates only; a wrong number is a bug with the same severity as a wrong record.
2. **Evidence is the product.** The ledger is the connective tissue; surfaces exist to show what the system knows and how it knows it.
3. **Roles before types.** Containers, data, context, jobs and synthesis are legible before entity names are.
4. **Operator plus agents.** One screen serves a human asking "what needs me" and an agent whose output must be auditable; MCP and UI see the same system.
5. **One system.** OODS tokens and components everywhere; no third theme, no per-page primitives.
6. **Restore before you rebuild.** Lost behavior is restored with a test before new surfaces depend on it.
7. **Nothing breaks silently.** Route redirects, mapping paths, deploy smoke, and a guard against formatting-commit losses.

---

## Risks and Mitigations

- **Risk:** OODS React components do not fit the Next.js pages router cleanly. **Mitigation:** tokens and the shell ship first (UX-0) and do not depend on component ports; components are wrapped where they fit and skipped where they do not; the object model still drives composition.
- **Risk:** "Full overhaul" scope expands without bound. **Mitigation:** sprint gates with exit criteria above; the shell ships around existing pages before any page is rewritten; Sprint 51 is scoped now, Sprint 52 and 53 are re-planned at Sprint 51 close.
- **Risk:** Regressions while rebuilding pages that agents rely on. **Mitigation:** the Playwright baseline runs per mission; MCP contract tests remain required; route redirects ship with each rebuild.
- **Risk:** Another silent mass loss like d592c92. **Mitigation:** RECOVER-2 adds a guard that flags formatting-labeled commits with net logic deletions; quarantined tests need a cited reason; learnings #142 and #144 are evergreen.
- **Risk:** The Forge object model is a cross-repo dependency. **Mitigation:** UX-1 is accepted: Forge PR105 is merged, all seven research objects and the Mission workflow were verified through a fresh MCP client, and the final runtime sweep passed. TraceLab reuses that [acceptance evidence](../reports/sprint-50/ux-1-forge-acceptance.json), mapping and retained previews. Forge still owns future review, fixes, CI, merge and registry activation; a new cross-project action or message requires explicit user authorization. This ownership boundary does not block ordinary TraceLab implementation (decision #396, learning #159).
- **Risk:** Research evidence is thin where vendors block crawlers (Perplexity, NotebookLM). **Mitigation:** those cells are marked as secondary in the ledger; decisions cite the primary-source patterns (Condens, Dovetail, Linear, Notion, Elicit) first.

---

## Route Migration Map (maintained from Sprint 51)

| Old route | Successor | Sprint | Behavior |
|---|---|---|---|
| `/` | `/` | 50 (UX-2) | Home returns 200, replacing the former redirect to missions |
| `/console` | `/admin/observability` | 50 (UX-4); retired 54 (ALIAS-1) | Retired; returns 404 |
| `/console/missions` | `/missions` | 50 (UX-4); retired 54 (ALIAS-1) | Retired; returns 404 |
| `/console/missions/{id}` | `/missions/{id}` | 50 (UX-4); retired 54 (ALIAS-1) | Retired; returns 404 |
| `/console/corrections` | `/admin/corrections` | 50 (UX-4); retired 54 (ALIAS-1) | Retired; returns 404 |
| `/invites` | `/settings#invites` | 50 (UX-5); retired 54 (ALIAS-1) | Retired; returns 404 |
| `/search/results` | `/search` | 51 (UX-9); retired 54 (ALIAS-1) | Retired; returns 404 |
| `/missions/queue` | `/missions?status=queued` | 51 (UX-6); retargeted 53 (ACT-1); retired 54 (ALIAS-1) | Retired; returns 404 |
| `/inbox` | `/` | 53 (ACT-1) | Permanent 308; the inbox was replaced by the recent activity stream on Home |
| `/search` | `/librarian` | 59 (QA-2) | Permanent 308; the Search page retired into the Librarian's chunk list, which runs `?q=` and `?saved=` |
| `/documents` | `/documents` | 69 (S69-PLACES) | Documents left the sidebar and stays a page at this address, returning 200 |
| `/evidence` | `/evidence` | 69 (S69-PLACES) | Evidence left the sidebar and stays a page at this address, returning 200 |
| `/collections` | `/collections` | 69 (S69-PLACES) | Collections left the sidebar and stays a page at this address, returning 200 |
| `/graph` | `/graph` | 69 (S69-PLACES) | Relationships left the sidebar and stays a page at this address, returning 200 |
| `/saved-searches` | `/saved-searches` | 69 (S69-PLACES) | Saved searches left the sidebar and stays a page at this address, returning 200 |

Live redirects retain query parameters, including repeated values. Home is a replacement page, not an alias or a self-redirect. The five pages that left the sidebar in Sprint 69 are listed as pages, so the same walk shows that each still answers at its own address. The executable map is `frontend/src/lib/route-migrations.json`; unit tests bind it to this maintained table, and the production smoke walks every row.

Rows keep one of three kinds. `page` is a real route. `redirect` is a live permanent 308. `retired` is an alias that has been removed and now returns 404; retired rows stay in the map on purpose, because a generated application link to a retired alias is now a broken link rather than a redirect, and the link guard in `frontend/scripts/route-migration-links.mjs` still has to catch it.

### Deprecated aliases retired in Sprint 54 (ALIAS-1)

Retired and now returning 404: `/console`, `/console/missions`, `/console/missions/{id}`, `/console/corrections`, `/invites`, `/search/results`, `/missions/queue`.

`/inbox` stays a live redirect: it was added in Sprint 53 (ACT-1) and was not part of this retirement. Canonical Home `/` is retained. Source URLs, authored references and exported document contents are preserved as evidence; this retirement applies to generated application navigation links.

---

## Terminology

- **Evidence entry:** a sourced claim in the ledger with claim, snippet, source URL, disposition (supporting, contradicting, rejected, background), tags, session key and mission provenance.
- **Attention queue:** the ordered list on Home of items needing the operator: validation failures, blocked and stalled runs, completed runs not yet reviewed.
- **Context space:** a collection that carries instructions and documents and can seed a mission.
- **Aggregate endpoint:** a server route that returns counts and summaries computed in the database, the only permitted source for displayed totals.
- **Recovery:** the restoration of behavior lost to commit d592c92, always against the reference tree at `8b049ed`.

---

## Change Log

- **2026-09-12** — Created at Sprint 50 open from the UX Baseline, TL-UX-R001, the d592c92 audit, and Derek's seven redesign decisions (decision #379). Sprint 50 missions RECOVER-1/2 and UX-0 through UX-5 recorded in CMOS.
- **2026-09-13 UTC** — Removed the stale cross-repository fallback to match the user's ownership correction (decision #391, learning #155). Forge completion evidence remains an acceptance dependency; TraceLab PR257's merge alone does not close UX-1.
- **2026-09-13 UTC, acceptance reconciled** — UX-1's subsequent acceptance and final Forge runtime success resolve the earlier handoff dependency. Accepted retained schemas/previews support TraceLab implementation without a new setup authorization. Home, Evidence and admin observability are deployed and production-verified; UX-5 closes after its own deployment checks.

- **2026-09-13 UTC, Sprint 50 close** — Recorded deployed recovery and UX-0–5 outcomes, exact validation receipts, and no unfinished carryover. Sprint 51 remains planned.
- **2026-09-13 UTC, Sprint 51 open** — Sprint 51 created in CMOS (THEME-1, UX-6..UX-10, CI-2; identity synced to `sprint-51-active`) and this section re-planned from it: THEME-1 added at open on Derek's direction, favorites carried from decision #395 into UX-7, CI-2 from learning #165. Sprint 50 close hygiene: regenerated sprint-37/38 e2e receipts discarded (timing-only reruns over recorded evidence), merged local branches pruned, `cmos/context/MASTER_CONTEXT.json` export refreshed from the CMOS database and its `.backup-*` files removed, mission-authoring contract commit pin set to `21271b5`.

_Truth in data, evidence as the connective tissue, one system._

- **2026-09-14 UTC, Sprint 51 close** — Nine missions accepted with CI, exact Railway SUCCESS deployments and production receipts. THEME-2 remains deferred to Sprint54; Sprint52/53 stay planned. UX-10 binds the eight-row route map to16 production checks, verifies canonical generated MCP links while preserving authored provenance, and records a clean124-check internal-link baseline. The package source/tarball is verified and remains Unreleased on npm.
- **2026-09-14 UTC, Sprint 51 review** — Definition of Done gains rules 8 and 9: the post-SUCCESS 31-route baseline rerun with deployment ids, and the active-data visual review under a non-UTC clock. Both already governed Sprint 51 through decision #400 and learning #173 but were missing from this section.
- **2026-09-14 UTC, Sprint 52 open** — Sprint 52 created in CMOS with eleven missions (CI-5, SEC-1, SEC-2, MCP-1, GRAPH-1, UX-11, UX-12, UX-13, MCP-2, MCP-3, DOC-1) and identity synced to `sprint-52-active`. Derek decided that a project owner keeps document read access (decision #424) and that the MCP package publishes once after all MCP changes (decision #425). Deferrals found while grounding the slate were added to the Sprint 53 section.
- **2026-09-15 UTC, Sprint 52 close** — Eleven missions accepted with post-merge main-push CI, both Railway deployment ids and production receipts each. `@aquex/tracelab-mcp` 1.2.0 is published (Derek ran the OTP-gated publish; agent-prepared tag checkout and fresh-install smoke). Derek closed the two open questions: no MCP deletes (decision #454) and yes to an email provider (decision #455, Sprint 53). Sixteen next-steps carried to the Sprint 53 shell; identity synced to `sprint-52-complete`; `cmos/context/MASTER_CONTEXT.json` regenerated per decision #420.
- **2026-09-15 UTC, Sprint 53 open** — Sprint 53 re-planned from Derek's walkthrough of the deployed app (favicon, theme switcher placement, status-pinned attention and inbox with no dismissal, three project-create patterns and dead research types, no document reader, single-column missions page with dashboards and saved views, palette). Nine missions created (PAL-2, FAV-1, NAV-2, ACT-1, PROJ-2, DOCV-1, MISS-2, NOTIFY-1, CI-6); hardening slate moved to Sprint 54; identity synced to `sprint-53-active`; `cmos/context/MASTER_CONTEXT.json` regenerated per decision #420.
- **2026-09-16 UTC, Sprint 53 close** — Eight of nine missions accepted, all live in production with receipts merged in carrier `2e1f7e3` and a clean 144-check final baseline on `1bca776`. CI-6 moved to Sprint 54, re-scoped once GitHub Actions returned. Four production defects that no pre-merge check caught (learning #207) set the next sprint's theme. Decision #474 re-enabled Actions and superseded #464; learning #209 shows TraceLab's CI bills $0 and OODS-Forge was 99.9% of September's real bill. The screenshot scrub was dropped, and all 47 legacy-owner projects moved to `derek@deniedart.com` (now 56), with production mission email proven. Identity synced to `sprint-53-complete`.
- **2026-09-16 UTC, Sprint 54 open** — Sprint 54 created as Verification and Security Residue, running to 2026-09-30 with six missions (VERIFY-1, CI-6, SEC-3, A11Y-1, ALIAS-1, MCP-4) in build order. Eight next-steps carried. Derek set the theme, the size and the close of Sprint 53 at planning; performance budgets, the Stage1 drift scan and THEME-2 defer to Sprint 55, THEME-2 gated on confirming Forge's theme certification. Identity synced to `sprint-54-active`; `cmos/context/MASTER_CONTEXT.json` regenerated per decision #420.
- **2026-09-16 UTC, Sprint 54 close** — Six missions accepted (VERIFY-1, CI-6, SEC-3, A11Y-1, ALIAS-1, MCP-4), receipts merged on main in `fec2bab` (PR #334). SEC-3's production `rbac_verify` run — the first attempted since Sprint 49 — aborted on its fixture lookup and exposed two larger problems that became Sprint 55: the irreducible `owner` role sat on a fabricated account, and the matrix had been silently unrunnable for roughly five sprints because running it is its own only detector.
- **2026-09-16 UTC, Sprint 55 open and close** — Sprint 55 created as RBAC Remediation, running to 2026-09-20 with two missions (RBAC-1, RBAC-3); RBAC-2 and RBAC-4 created and dropped the same day as agent-invented scope. Both missions shipped in PR #335. Production role change applied and verified (`derek@deniedart.com` admin→owner, `kneelinghorse@tracelab.local` owner→admin; 8 users and 52 projects before and after, nothing created or deleted). `cmos/.gitignore`'s blanket `*.log` rule was found to be hiding not one evidence log but all 21 under `cmos/reports`, across sprints 50, 52 and 54 — all now tracked. Identity synced to `sprint-55-active`. One item remains open and is Derek's: create the verification identity and set the two repo secrets, without which no green production matrix run can be recorded.
- **2026-09-17 UTC, Sprint 56 open** — Sprint 55 closed (2/2) and Sprint 56 opened, running to 2026-10-01 with four missions: HYG-2, RBAC-5 (*Requires HYG-2*), PERF-1, STAGE1-1. Identity synced to `sprint-56-active` across all eight denormalized pointers, zero Sprint-55 residue verified. The trigger was commit `2703c6e`, which disarmed the six-hourly RBAC schedule Sprint 55 had shipped ~90 minutes earlier because the harness provisioned four real production accounts per run; that commit named the fix and did not attempt it, and RBAC-5 is it. Two corrections made here: the Sprint 55 section named `RBAC_VERIFY_USERNAME`/`RBAC_VERIFY_PASSWORD`, which PR #336 deleted ~25 minutes after the sprint closed (learning #226's defect class, now fixed in this document as well as in CMOS); and next-step #368's recorded blocker turned out to be false, disproved by running it against real PostgreSQL 15. HYG-2 merged as `709670c` and is production-verified; RBAC-5 is in PR #339. THEME-2 stays out pending Forge certification (#353).
- **2026-09-17 UTC, Sprint 56 close and Sprint 57 open** — Sprint 56 closed 3/3 with STAGE1-1 dropped at Derek's direction; all eight required contexts green on `a04375d`. The Sprint 56 section above is rewritten as outcome. Two review-hygiene PRs landed after the missions: #344 corrected the RBAC-5 receipt that PR #343 falsified inside the same sprint and added a receipt re-verification runbook (decisions #509, #510), and #345 purged six soft-deleted fixture projects from production with every row backed up first. Three of four Derek-gated next-steps were checked against production and found ALREADY RESOLVED — the #365 ownership split does not exist, #364's API key was never needed because the MCP uses a stored device-code credential, and #363 was long done — which is the stale-record-as-fact defect the new runbook exists to catch (learning #233). **This document is now closed to new sprint sections.** The RBAC arc that ran from Sprint 43 is closed; Sprint 57 opens the Librarian arc with five missions (LIB-0, LIB-1, WALK-1, METER-0, RAG-1) and zero RBAC missions, planned in `roadmap-sprints-57-60-the-librarian.md`.
