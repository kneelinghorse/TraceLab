# Changelog

## Unreleased (3.0.0)

- **Breaking:** `tracelab_document` `get_content` returns the document's stored
  text with nothing repeated. It used to join the document's passages, which
  overlap, so text repeated where two passages met and text that no passage
  held was missing.
  A long document now comes in parts counted in characters: `offset` (default
  0) and `limit` (default 40,000, at most 200,000). The answer's `pagination`
  holds `offset`, `limit`, `total_characters`, `next_offset` and `has_more`;
  pass `next_offset` as the next `offset` to read on. `page` and `page_size`
  are refused for this action, with a message that names the replacement, and
  `pagination.page`, `page_size`, `total_chunks`, `total_pages` and
  `continuation.next_page` are gone.
- A document with no extracted text answers with an empty `content` and a
  `note` that says so.
- Against an API from before it could answer in parts, the package cuts the
  part itself, so the action behaves the same.
- `offset` and `limit` are advertised as whole numbers, which is what was
  already accepted, and `offset` is refused above 2^53 − 1.
- An answer from the API whose `next_offset` does not come after the part's
  start is refused with an error, because a reader following it would never
  reach the end.
- The hint given for a tool name from before 2.0 no longer says the new tool
  takes the same arguments.
- Every API request now also names the agent that is calling. Once the agent
  has connected, the `User-Agent` is
  `tracelab-mcp/<version> (<platform>) <agent>/<agent version>`, from the name
  and version the agent gave in the MCP handshake. Only the letters A to Z in
  either case, digits, dots, dashes and underscores are kept (and `+` in the
  version), anything else becomes a dash, dashes that meet become one, the
  name is cut to 40 characters and the version to 24, and a name with no
  letter or digit left is not sent. The package adds nothing about the
  machine; the agent's name is whatever the agent calls itself.
- `tracelab_home` has a `usage` action: the API's weekly review of the calls
  agents made, for an administrator only. It takes `weeks` (1 to 26, default
  4) and `start` (a date, `YYYY-MM-DD`), and returns the review with nothing
  added or left out, printed without indentation: agents' calls by kind and
  client, the same calls in the seven rows of a table, tool calls per mission
  waited on, tokens by kind, and the two figures about looking before
  researching. A week says whether counting had begun by its first moment
  (`counted_from_start`). Anyone who is not an administrator gets the API's
  refusal.
- Every request made for a tool call carries `X-TraceLab-Tool-Call`, a random
  id that is the same on all of that call's requests and new for the next
  call, so the API can count a tool call once however many requests it takes.
  It is not sent outside a tool call, and it says nothing about the machine,
  the agent or the arguments.

## 2.2.2

- Security fixes, with no change to the tools. The MCP SDK and the libraries it
  brings in move to their patched releases, and the package now requires SDK
  1.32.0 or newer and zod 4.6.6 or newer, so a fresh install cannot resolve an
  older one.
- zod moves to 4.6.6 or newer, the first release where the advisory
  GHSA-mrhx-c7xc-m3w5 is fixed, so a fresh install no longer carries it and the
  MCP SDK checks protocol messages with the fixed code. (Installed beside a
  project that has its own zod, the SDK uses that project's copy, as it always
  has.) The package's own input checks stay on zod's version-3 interface
  (`zod/v3`), which 4.x still ships, so ids and input errors are exactly as in
  2.2.1. That interface does not have the fix: a list far over its size limit
  is still checked item by item before it is refused. Only the local MCP client
  can send one. The checks move to the fixed interface in 3.0.0, which rewords
  input errors.
- Every API request now says which package version sent it: the `User-Agent` is
  `tracelab-mcp/<version> (<platform>)`, on uploads too. It says nothing about
  the machine. Device sign-in is unchanged: its requests still send the
  machine's name, which the approval page shows.
- The version the package reports, in that header, at sign-in and as the MCP
  server's own version, is read only from its own `package.json` and only if it
  is a plain version number. Built files copied beside another project's
  `package.json` report `unknown` and not that project's version.
- Still runs on Node 18 and newer, checked from an installed copy on Node 18,
  20, 22 and 24. On Node 18, npm picks an older release of one of the SDK's
  HTTP-server libraries, and that release has one moderate advisory. The
  package never loads that library. Node 20 and newer get the patched one.

## 2.2.1

- Preserve REST submit warnings in `tracelab_mission_execution.submit`, including
  warnings about project inputs the public-web researcher cannot access.
- Verify warning preservation through the installed stdio entrypoint and its
  actual HTTP POST verb. Older API responses without warnings return an empty list.

## 2.2.0

- Report list/get expose stored origins and readable source labels; list accepts origin filters. Home excludes duplicate mission reports.
- Home activity exposes viewed state and a three-day new window. Activity summary adds completed_missions_new for the Missions results dot.
- Fresh-installed stdio contract tests preserve origin, source names, viewed state and completion counts.

## 2.1.3

- Replace the mission tool's incomplete output-schema example with a compilable
  output descriptor containing `kind`, `title` and `format`.
- Document the object-only authoring boundary and structural preview workflow,
  and use `@latest` in the global-install command.
- Verify the installed tool's own example and output-descriptor preservation
  through actual stdio create, update, get, list and preview calls.

## 2.1.2

- Preserve `context.authored_scope` during mission creation, URL-only structured
  references, and explicit context/reference clearing during updates.
- Include typed planned scope and canonical/source/compiler identity in preview
  summaries as well as full responses. Structural preview does not imply deployed
  worker enforcement.


All notable changes to `@aquex/tracelab-mcp` are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [2.1.1] — 2026-10-01

### Fixed

- Correct the adapter's MIT license link and clarify its package scope.
- Replace obsolete installation advice with current version guidance and a
  numbered invited-account, device-login, project-list and cited-answer path.
- Explain personal Spaces, empty projects, document processing and `no_evidence`;
  complete the historical account of the nine-tool, fifty-action surface.

Documentation-only patch: runtime, tool schemas, dependencies and Node >=18
support are unchanged.

## [2.1.0] — 2026-09-23

A **minor** release: one new action; nothing is removed or changed (mission
MCP-6, decision #547).

### Added

- `tracelab_search.ask`: answers a question from one project's documents through
  the same Q&A service as the Librarian's "Ask the documents", over
  `POST /search/ask`. Required `project_id` and `question` (1–20,000 characters);
  optional `max_tokens` answer budget (64–4000; omitted uses the server default;
  the Librarian offers 600 for a short answer and 2000 for a full synthesis).
  Returns `answer`, `passages` (each paragraph with the chunk ids it cites),
  `citations` (`chunk_id`, `document_id`, `document_name`, `chunk_index`,
  `snippet`, `href` and an absolute `url` that opens the chunk), `project_url`
  and `no_evidence`, which is true when nothing in the project answers the
  question; the answer then asserts nothing. Every citation is a chunk the model
  read, in a document that still exists. It answers only from a project the
  caller can read (403 otherwise, 404 for an unknown project) and needs a human
  credential; each paid model call is recorded as the caller's usage.

## [2.0.0] — 2026-09-23

A **major** release: the removals below break callers of the 1.2.0 action
surface (decision #459, mission ACT-1).

### Removed

- `tracelab_home.attention`, `tracelab_home.inbox_summary` and
  `tracelab_home.inbox_list`; the API no longer serves `GET /home/attention`,
  `GET /inbox` or `GET /inbox/summary`.
- `tracelab_mission.views` (`GET /mission-views` was removed with saved mission
  views).
- The `view` and `reason` parameters of `tracelab_mission.list`; the API no
  longer accepts them.
- `attention` in the `tracelab_home.snapshot` response (the server dropped it
  together with `stalled_after_seconds` and the per-mission `reason`).

### Added

- `tracelab_project.create`: optional `workspace_id` (UUID), the Space to create
  in; omitted means the caller's personal Space. The server requires membership
  of the named Space (403), and owners and admins may name any existing Space
  (404 when missing). `tracelab_project.list` items and the `create` result now
  include `workspace_id` (PERSONAL-2, decision #533).
- `tracelab_home.activity`: `GET /activity` with optional `page` (1) and
  `page_size` (20, max 100). One recency-ordered stream of missions, reports and
  evidence; each item carries `type`, `id`, `title`, `subtitle`, `status`,
  `occurred_at`, `href`, a caller-relative `new` flag and a canonical `url`.
  Server `total` and `new_total` are preserved.
- `tracelab_home.activity_summary`: `GET /activity/summary` with `new_total`
  and `by_type` counts.
- `activity` in the `tracelab_home.snapshot` response, linked like the other
  sections.
- `tracelab_mission.list` accepts optional `sort` (`created_desc` default,
  `created_asc`, `updated_desc`, `updated_asc`), forwarded verbatim; omitting it
  keeps the request URL unchanged.
- Marking activity as viewed (`PUT /activity/viewed`) stays REST/UI-only, like
  the inbox mark-seen it replaced.

## [1.2.0] — 2026-09-15

### Added

- Eleven read actions: home snapshot/favorites, navigation, optional PEDR search,
  project/evidence detail, document list, collection documents/mission seed,
  and persisted mission logs/events (nine clusters total).
- UI parity manifest and AST audit enforced in package CI; traces live page
  consumers, retains dead client code, and rejects unclassified operations.
- Mission view, collection scope/pagination/instructions, evidence source/date
  filters, knowledge source/date filters, and explicit md/json/txt report export.
  Server totals, authored fields and legacy no-format export bytes are preserved.
- Collection list filters work on early Node 18 runtimes without
  `URLSearchParams.size`, preserving the package’s existing Node >=18 contract.
- Evidence filters match the deployed API: calendar dates, UUID source IDs,
  one report/document context at a time, and validated date order.
- PEDR exposes graph controls and diagnostics without changing plain knowledge
  retrieval. These changes ship in 1.2.0, the single Sprint 52 publish that decision #425 called for.

- Canonical browser navigation metadata on every entity response through one
  link helper, with an explicit `TRACELAB_FRONTEND_URL` override for custom
  deployments. Authored URLs, source provenance and export content are preserved.
- A real stdio MCP contract covering all 40 source actions, HTTP verbs, authentication,
  canonical links and content preservation. CI installs an `npm pack` tarball
  in a clean directory and exercises its actual entrypoint.
- MCP-2: six non-destructive actions on research objects that mirror the exact
  web routes: `tracelab_mission_execution` `cancel` (the only status an agent
  may write, enforced by a literal schema) and `promote_report`,
  `tracelab_document` `process`, `tracelab_collection` `update` and
  `add_document`, and `tracelab_report` `update`.
- MCP-2: Sprint 52 surface reads: `tracelab_project` `neighborhood` (canonical
  links for all six node types), `tracelab_home` `attention`, `inbox_summary`
  and `inbox_list`, `tracelab_mission` `views`, and a repeatable `reason`
  filter on `tracelab_mission` `list` that leaves the plain request URL
  byte-identical. Nine clusters now expose 51 actions; the stdio contract
  asserts the count and every new verb, path and query string.

### Changed

- Bumped the public package to 1.2.0: nine clusters now expose 51 actions (up
  from 40 in 1.1.1), an additive public API change released once after every
  Sprint 52 MCP change landed (decision #425).
- Upload `next_steps` now name `tracelab_document(action="process")` and
  `tracelab_search(action="knowledge")` instead of a REST path and the retired
  `search_knowledge` tool.
- The UI parity manifest dispositions every remaining gap: eleven rows closed by
  MCP-2 source actions, and per-user acknowledgements (result review, inbox
  mark-seen, favorites, saved searches, saved views) plus every DELETE route
  recorded as REST/UI-only by decision #426 (no delete approval recorded).

## [1.1.1] — 2026-08-21

### Added

- **Canonical evidence-source metadata.** Evidence entry responses now expose
  the backend-owned `source_id` and `source_sighting_count` fields so agents can
  recognize repeated citations of the same normalized project source. The MCP
  keeps serializing evidence responses wholesale, and its full-response
  contract fixture now requires both fields.

### Changed

- **Search-before-research boundary.** Documented that raw findings remain in
  `tracelab_evidence(action="search")`, while `tracelab_search` remains a
  document-chunk search. `tracelab_evidence(action="promote",
  target="document")` is the explicit path into ingestion, Qdrant, and
  PEDR/preflight. No MCP input schema or action changed.
- Bumped the public package to 1.1.1 for the additive evidence response fields.

### Fixed

- Corrected MCP setup examples to use the production FastAPI origin
  (`https://api.tracelab.aquex.ai`) without an `/api/v1` suffix, and added the
  supported Codex stdio configuration. TraceLab does not expose an SSE MCP
  endpoint at `https://aquex.ai/mcp`.

## [1.1.0] — 2026-08-20

### Added

- **Evidence Ledger MCP surface.** Added the eighth action-clustered tool,
  `tracelab_evidence`, with `capture`, `note`, `list`, `search`, and
  `promote` actions. It uses the authenticated TraceLab REST API to batch
  capture sourced findings, upsert keyed working notes, reuse project-scoped
  evidence across sessions, and promote a session to a report or document.
- **Evidence contract guards.** The package now locks tool-descriptor,
  action-enum, and real CallTool-dispatch parity. Handler-level tests assert
  each evidence action's exact HTTP verb, encoded URL, request body, shared
  API-key forwarding, and full unprojected REST response round-trip.
- **Boundary-safe evidence input.** Required evidence text and tags now mirror
  backend trimming/nonblank validation. Dot-only note keys are rejected before
  WHATWG URL normalization can turn them into navigation, and dispatcher
  lookups ignore inherited object-prototype names.

### Changed

- Bumped the public package to 1.1.0 because the eighth visible MCP tool is an
  additive public API change.

## [1.0.2] — 2026-08-20

### Fixed

- **serverInfo version identity.** The MCP handshake hardcoded
  `version: '1.0.0'` in `serverInfo`, so 1.0.1 installs still introduced
  themselves as 1.0.0. The server now reads the version from
  `package.json` at startup via the same `readPackageVersion()` helper
  the device-code User-Agent already uses — one source of truth, no
  literal to forget on the next bump.

### Added

- **Cross-service lifecycle fields in `tracelab_mission_execution`
  `action: "status"`.** The status projection now passes through
  `deepsearch_job_id`, `lease_expires_at`, `result_document_ids`, and
  `result_report_id` under their REST names (matching
  `GET /api/v1/missions/{id}/status`). The REST API already returned
  them; the MCP projection stripped them, leaving agents unable to
  confirm DeepSearch job identity, lease deadlines, or materialized
  result artifacts for cross-service lifecycle acceptance.

## [1.0.1] — 2026-04-30

### Added (retroactive addendum)

Documented after the fact: the 1.0.1 tarball also carried the post-tag
mission-authoring changes from TraceLab commit `21271b5`.

- **Mission-authoring passthrough (T40.1/T41.2).** The 12 authoring
  columns — `background`, `focus`, `references`, `required_entities`,
  `excluded_entities`, `expected_output_schema`, `coverage_thresholds`,
  `validation_thresholds`, `deliverable_format`, `max_loops`,
  `min_loops`, `constraints` — survive the packaged flow: accepted on
  mission create/update and returned by `action: "get"` instead of
  being stripped by the hand-rolled response shape.
- **Lease-era status typing.** `MissionStatusResponse` in the API client
  gained the lease-lifecycle fields (`deepsearch_job_id`,
  `deepsearch_attempt_count`, `lease_expires_at`,
  `result_document_ids`, `result_report_id`, materialization state,
  `search_ready`) matching the post-lease REST status endpoint.

Hotfix release. The 1.0.0 build crashed on startup for every fresh
install. Anyone who ran `npx -y @aquex/tracelab-mcp` or
`npm install -g @aquex/tracelab-mcp` against the 1.0.0 tarball got an
immediate `ReferenceError: __dirname is not defined` before any
device-code prompt could appear.

### Fixed

- **ESM/CJS mismatch in `auth/device-code.ts`.** The package ships as
  ESM (`"type": "module"`) but `readPackageVersion()` referenced the
  CommonJS-only `__dirname` global. Replaced with the standard ESM
  derivation (`fileURLToPath(import.meta.url)`). The User-Agent string
  sent to `/api/v1/auth/device/code` once again carries the correct
  package version.

Local smoke test against `https://api.tracelab.aquex.ai` confirmed the full
device-code flow now completes: prompt prints → user approves → key
mints → MCP server starts → authenticated `/missions` call returns.

## [1.0.0] — 2026-04-29

First public release on npm. The package shipped previously inside the
TraceLab repo under the un-published name `@tracelab/mcp-server`; v1.0.0
re-publishes it as the public `@aquex/tracelab-mcp` on the post-T42.4
modernized auth base.

### Added

- **RFC 8628 device-code login.** First launch on a fresh machine prints a
  short user code + URL to stderr; the user approves on the TraceLab
  `/device` page and the MCP picks up a freshly minted API key within
  seconds. Persists at `~/.config/tracelab-mcp/credentials.json`
  (`chmod 600`). Replaces the prior hand-paste-an-API-key install UX.
- **Credential store** with stored-vs-effective `TRACELAB_API_URL`
  comparison; switching between deployments forces a fresh login per
  environment instead of leaking credentials across them.
- **Action-clustered tool surface.** Seven tools — `tracelab_search`,
  `tracelab_project`, `tracelab_collection`, `tracelab_report`,
  `tracelab_document`, `tracelab_mission`, `tracelab_mission_execution`
  — each dispatched by an `action` parameter. Replaces the earlier flat
  ~24-tool layout.

### Auth resolution order

1. `TRACELAB_TOKEN` env var (JWT).
2. `TRACELAB_API_KEY` env var (`tl_*` key).
3. Stored credential, only if its `apiBaseUrl` matches the effective URL.
4. Interactive device-code flow.

### Compatibility

- Node ≥ 18.
- Targets the TraceLab FastAPI service (any deployment that ships
  alembic migrations through 029).
- Tool input/output shapes match `rbook/contracts/mission-authoring-contract.md`
  at the pin recorded in the TraceLab repo.

### Migration

If you used the un-published `@tracelab/mcp-server` from a local checkout,
swap the install line to `npm install -g @aquex/tracelab-mcp` (or `npx
@aquex/tracelab-mcp`). Tool names, schemas, and behavior are unchanged.
Calls against legacy flat tool names continue to return a friendly
migration error pointing at the cluster equivalent.

[2.0.0]: https://github.com/kneelinghorse/TraceLab/releases/tag/tracelab-mcp-v2.0.0
[1.2.0]: https://github.com/kneelinghorse/TraceLab/releases/tag/tracelab-mcp-v1.2.0
[1.1.1]: https://github.com/kneelinghorse/TraceLab/releases/tag/tracelab-mcp-v1.1.1
[1.1.0]: https://github.com/kneelinghorse/TraceLab/releases/tag/tracelab-mcp-v1.1.0
[1.0.0]: https://github.com/kneelinghorse/TraceLab/releases/tag/tracelab-mcp-v1.0.0
