# TraceLab — Roadmap: Research you can check (Sprints 69–72)

**Status:** Sprint 69 approved by Derek on 2027-01-01 (decision #661); his answers are under "Open Questions for Derek". Sprint 69 opened on 2027-01-01 and is being built, one mission at a time in the order below; the record holds each mission's status. The sprints run in the order 69, 71, 70, 72: on 2027-01-01 Derek pulled the look work, Sprint 71, ahead of Sprint 70 (decision #672), and the skills and record links that had been planned as Sprint 71 became Sprint 72 (decision #673). No sprint or mission was renumbered, and this file keeps its name. Approval is per sprint, as before: each later sprint is re-planned at its open and put to Derek then. This is the living document, authoritative for INTENT from Sprint 69 on (constraint c:12); the Reasonbook record stays authoritative for STATUS. The file stayed out of git until the three patch missions were in, because its Upkeep table describes dependencies as they were before the patches in a public repository, and was committed with S69-PATCH-MCP's pull request (decision #670; see Opening steps).
**Opened:** 2026-12-31, at the self-review and planning session for this arc.
**Predecessor:** [roadmap-sprints-66-68-open-tracelab.md](roadmap-sprints-66-68-open-tracelab.md), which carried Sprints 66–68 and closes to new sprint sections once Sprint 68's outcome is written (see Opening steps).
**Guiding template:** [roadmap_template.md](roadmap_template.md).

Revisit this document at every sprint open and close. At close, rewrite the closing sprint's section as outcome. At open, re-plan the opening sprint's section from the record's missions. Append a dated line to the Change Log either way.

---

## Why this arc

> "lets look at our own internal stats and usage, see where we feel any improvements can be made … we have a lot of information that's competing for attention … if we were to build TraceLab today, we might make some different choices … our ledger and evidence have been a great sucess. but maybe its time to look at what we have, see how its been used and figure out how we make it more useful, continue to evolve it so it continues to be an important part of our tool mixture." — Derek, 2026-12-31

The review behind this document read the record, a year of production data, a week of production request logs, the code, Meridian's latest research and the current state of OODS Foundry, and rendered the app's main pages from the repository's browser-test fixtures.

**What it found.**

1. **Agents are the user.** In the last week of December agents made 2,016 calls and the web app 585. The person's week in the app was the mission list (92 loads), mission logs (65) and mission pages (21). Home was opened 4 times.
2. **The August plan is two-thirds done.** The August 2026 strategy call (decision #325) set three steps: agents write evidence, DeepSearch writes evidence, then recall, because "search-before-research is what sustains capture adoption". The first two shipped and filled the ledger with 73,300 entries. The third was kept small on purpose (decision #356 left ledger search keyword-only). In the logged week the ledger was written 310 times and searched 15.
3. **What is stored is not all findable, and answers are not checked.** Half of all stored documents are missing their closing text from the search index. 83 short notes are not indexed at all. An answer points at the first 280 characters of a passage, and nothing checks its wording against the source.
4. **Agents pay for it in calls and context.** About 24 status requests per mission. One evidence list answer reached 229,000 characters. The mission list sends 27 MB each time it loads.
5. **The mission page says things that mean nothing.** Every one of the 89 missions completed in December shows "Step progress unknown" and "Percentage unknown" on its Details tab, because nothing writes those fields. Ten sidebar destinations sit under six group labels.
6. **Dependencies have fallen behind on security fixes and nothing watches them.**
7. **The largest doubt about what is stored sits in DeepSearch, outside this repository.** In missions since November, 55.5% of cited URLs had no readable body, checking is sampled, and the quality record has no per-claim rows.

**What this arc does.** Sprint 69 stops the losses: patched dependencies, every document indexed whole, a fast mission list, a way for agents to wait, small answers, a mission page that shows what exists, a shorter sidebar, and counting of who reads what. Sprint 71 runs next, on Derek's direction of 2027-01-01: it moves the app to current design tokens and starts on how the pages read, typography and information hierarchy, one screen first, for him to judge. Sprint 70 then makes answers checkable and gives the ledger recall by meaning. Sprint 72 packages TraceLab's skills with the other tools and lets evidence and decisions point at each other.

**What the numbers cannot say.** The request logs cover one week, and it was Christmas week, with nightly automation starting on 2026-12-26. Nothing records which client made a call, so nobody can yet say whether research starts with a look at what is already stored. Sprint 69 fixes that first, and the two missions that are bets on use are judged by it (see Direction).

---

## Where we are (2026-12-31)

Sources: read-only SQL against production on 2026-12-31 (aggregates only); Railway HTTP request logs for 2026-12-25 to 2027-01-01 UTC; code at `ddf3de16`; the installed MCP package; OODS Foundry's own tools and npm metadata; `npm audit` and the OSV database. Rows marked *(reader)* come from a delegated code read that cited file and line. Rows marked *(rendered)* were seen on pages rendered from the repository's browser-test fixtures at 1440×900 in the light theme, not from production data: the live app needs Derek's sign-in.

### Who uses it

| Fact | Value |
| --- | --- |
| Missions created per month | December 2025 (launch month): 245. Then 2026: 40, 29, 27, 34, 12, 3, 16, 19, 22, 29, 41, **92**. 23 of December 2026's were nightly automation that began on the 26th |
| Evidence Ledger | 73,300 entries in five months, 46 projects. December: 37,183 from DeepSearch, 2,638 captured by agents in 83 sessions (August: 254 in 29 sessions) |
| Agent-written briefs | 83 since August; 53 of them in December. 27 were promoted into documents (14 of December's 53), which is the only way a ledger session reaches search by meaning today. The rest are reports, which search does not read |
| Questions asked through `ask` | 100 in the last 90 days, across 34 projects. December: 40 calls, about $0.62 by the repository's price table |
| DeepSearch | 92 runs in December, 235.6 million tokens, about 2.56 million a run. No price is recorded |
| People | 7 accounts exist today: the owner, one admin, three members, one viewer and one service account. None was created after 2026-09-30. Since the share-out on 2026-10-19 only the owner has signed in, the only keys used, among those that still exist, are the owner's and the service account's (a revoked key is deleted, so its use cannot be seen), and every mission, document, report, project and ledger entry written belongs to the owner. Five invite codes exist; two were used, the last on 2026-09-30; the one made on 2026-10-19 was never used. These tables cannot show every sign-up: accounts have been deleted since September, and deleting an account deletes the invite codes it made or used. The temporary member the Sprint 67 walk created on 2026-10-14, and the used invite that decision #638 meant to keep, are no longer there |
| What the person opened | Missions: 34 of the 92 created in December. Agent briefs: 5 of 53. Evidence views: 39 in November, 4 in December |
| Routes in use | 64 of about 170 declared API routes answered a successful call in the logged week (agents 51, web app 20, worker 4) |
| Librarian turns by month, Sep–Dec | 14, 24, 7, 0 |
| Collections | 58 holding 478 items; none created and no item added since 2026-09-30 |
| Attribution | `created_by` is empty on 603 of 609 missions. The MCP package sends no version, so logs say only "node". This machine's globally installed package is 2.1.2, and it is the copy the Aquex hub runs here (process list, 2026-12-31); the registry has 2.2.1; key labels say 1.0.1 and 2.2.1 |

### One week of calls (2026-12-25 to 2027-01-01)

| Kind | Calls |
| --- | --- |
| Agents waiting: mission status | 861 |
| Agents writing: evidence capture 310; session notes 44; missions created 36; documents uploaded 19; sessions promoted to briefs 11 | 420 |
| Agents reading documents and reports: document chunks 132; document 76; report 59 | 267 |
| Agents reading the ledger: list 48; search 15; one entry 11 | 74 |
| Agents searching and asking: document search 26; ask 20; ledger search 15 (also counted above) | 61 |
| Agents, everything else: lists, previews, navigation search, single reads and refused calls | 348 |
| The "check before researching" pre-flight, saved searches, relationship graph, Librarian | 0 |
| Web app: mission list 92, mission logs 65, mission detail 21, projects 24, Home 4; Reports, Evidence, Documents, Collections, Admin one each | 585 in all, 296 of them background polling |

### What is lost or wrong today

| Fact | Value | Where |
| --- | --- | --- |
| Closing text missing from the index | 854 of 1,754 stored documents (48.7%): the last piece of a document is discarded when it is under 500 tokens. Median about 670 characters lost, 90th percentile about 1,540 | `app/services/chunking.py:148-149` |
| Short notes not indexed at all | 83 documents of 1–1,999 characters have no chunks, yet all 83 are marked processed and chunked, and 70 embedded. 24 more have no text. This 83, the 83 sessions and the 83 briefs above are three separate counts that happen to agree; each was re-counted on 2026-12-31 | same rule |
| Oversized chunks | 703 over 1,000 tokens, 98 over 2,000, 2 over 50,000 (largest 233,760): text is split only at `.`, `!` or `?` followed by whitespace. On documents that are not deleted: 693, in 335 documents, and 3 are longer than the 8,191 tokens the embedding model accepts | `chunking.py:173` |
| Chunks with no embedding | 474 on live documents, by the database flag. The flag has not been compared with the vector store | |
| Stored passage positions | Reproduce the chunk's text for 7 of 4,000 sampled chunks | `chunking.py:86-109` |
| Deleted documents still retrievable | 22 of 27 deleted documents keep 255 chunks, 247 embedded. No search path filters them for the owner; for members, keyword search already does. Deleting a project does not mark its documents at all | `hybrid_search.py:326-354`, `faceted_search.py:288-290,336-344`, `project_query_service.py:161-187` |
| What an answer cites | One project, five passages read. Each citation is a chunk plus its first 280 characters. Nothing checks the answer's wording against the source | `app/services/corpus_qa.py:33,154-162` |
| Answer speed | 20 calls: 13.9 s average, 40 s longest | request logs |
| Answer cache | Two layers. An identical call within 5 minutes is answered from memory. After that, a question 0.92 similar in the same project can be served a stored answer for 24 hours; that store holds 3 entries. A caller cannot skip either layer, and the response does not say an answer was stored. A third cache holds retrieval results in memory for five minutes | `rag_service.py:268-346,419-442`; `app/schemas/rag.py:132-142,175-182`; `pedr/search_orchestrator.py:576-580,1134-1137`; vector store |
| Ledger search | Keyword only. Ledger entries are not embedded | `app/services/evidence_ledger.py:1211-1237` |
| Ledger claim quality | DeepSearch entries average 801 characters; 8,289 are Markdown table rows; 34,122 are "background" | |
| DeepSearch verification, 133 missions since 2026-11-01 | Sampled claims: 1,496 supported, 76 contradicted (4.8%); 54 missions had at least one. 55.5% of cited URLs had no readable body. December's label: 81 "usable with warning", 7 degraded, 3 failed, 1 clean | `execution_metadata.quality_record` |
| What the quality record holds | Counts only, parsed only in the browser. It has no per-claim rows, so a contradicted claim cannot be found in the ledger | key probe of 40 records; `MissionQuality.tsx` |
| Embedding model | Production runs `text-embedding-3-small` at 1,536 dimensions in `research_chunks` (19,290 vectors). The code's default model and dimension are the large model's, and a March 2026 report says production moved to it in `research_chunks_v2_3072d`, which holds 13,068 vectors (the count the March benchmark reports) and is not what production reads today. Whether production ever read it is not established here | live settings and vector store; `app/core/config.py:30,45-46`; `docs/deepsearch-sprint29-impact-report.md:66-77` |
| Benchmarks | Nine scripts, none on real questions with known answers and none in CI *(reader)* | `scripts/rag_baseline_benchmark.py`, `scripts/embedding_collection_benchmark.py` |

### What it costs agents and the page

| Fact | Value | Where |
| --- | --- | --- |
| Mission list weight | **27.5 MB** average per load (2.4 GB in the week): each row carries the full report text, protocol and run metadata, which no list reader uses. One MCP list call reached 125 MB | `app/api/v1/missions.py:117-157,279` |
| Mission page weight | About 1.2 MB per load | request logs |
| Waiting for a mission | 861 status requests for 36 accepted submissions, about 24 each. Status has a phase field and a percentage field, and both are empty in production | `missions.py:409-420` |
| What the worker already sends | Each log row names its phase (loading, compiled, running, upload) and event inside its message; no step counts. The longest silence between two log rows of one mission is about 19 minutes | `mission_logs` rows |
| Events | `mission.queued` fires twice on submit and on update, because the route emits on top of the service. Started and completed never fire for worker-run missions | `missions.py:261-266,689-698`; `mission_service.py:327-334`; `webhook_handler.py:176-197` |
| Large answers | Evidence list up to 235 KB; project list 27–59 KB; contract preview 8–12 KB; no compact form and no size limit | request logs; `packages/tracelab-mcp/src/index.ts` |
| Tool definitions | 9 tools, 50 actions, 28,334 characters (about 7,000 tokens) for clients that load definitions up front; no server instructions and no skills. In Derek's own sessions TraceLab arrives through the Aquex hub with its definitions deferred | measured from the installed package |
| Mission report read, export and promotion | The report copy the server writes for a mission holds a short shell rendered from the protocol, not the report text. Reading or exporting it through the MCP returns the shell, and promoting it would index the shell. No mission report has been promoted, so no shell is in the index | `auto_report.py:96-225,293-323`; `report_promotion.py:106` |
| Document text through MCP | Joins overlapping chunks, so passages repeat where chunks meet; the REST route that returns the text once is not used | `index.ts:1795-1806`; `documents.py:388-420` |
| Submit lint | The bare word "without" fails submission | `app/services/mission_linter.py:48-57` |

### The screen

| Fact | Value |
| --- | --- |
| Sidebar *(rendered)* | Ten destinations under six group labels (Data, Context, Jobs, Synthesis, Discover, Admin), plus three under Admin |
| Completed mission, Details tab | A "Run progress" panel reads "Step progress unknown" and "Percentage unknown" on all 89 missions completed in December, because nothing writes those fields. Its first line is the last phase the logs reported, which all 89 have; the test fixture has no logs, so it read "Phase unknown" as well. *(rendered)* Below it, a "Recent activity" panel warns that earlier events may be unavailable and is empty once the server has restarted; a "Contract preview" panel offers a preview that only matters before submission |
| Running mission *(rendered)* | The phase, then the same two "unknown" lines, the same empty activity panel and the contract preview. "Cancel run" and "Delete" sit side by side |
| Completed mission, Results tab *(rendered)* | Four buttons (View relationships, Re-run, Promote to Document, Delete) and up to six lines of quality text sit above the report, which starts about 700 px down the page in the quality-warning fixture. Sprint 67 recorded 607 px before the quality lines existed |
| Scope note | Reads "Scope outcome unknown" when a run has no readable scope audit. All 89 December missions carry one, so it does not show for them |
| Missions list *(rendered)* | A three-column grid of cards (title, status, id, objective, project, time), which Derek chose on 2026-09-15. No quality label |
| Home *(rendered)* | Eight blocks, as Derek's September redesign set them. A finished mission appears three times: as a mission row, as an evidence row in the same list, and again under "Agent & evidence activity". A running mission's row reads "Phase not reported" (`frontend/src/pages/index.tsx:130`). Opened 4 times in the logged week |
| Evidence page *(rendered)* | Eight filter inputs come before the first entry, which starts below 700 px. Loaded once in the logged week |
| Design system in the app | `@oods/tokens` and `@oods/tw-variants` 0.1.0, vendored tarballs from 2026-09-15 under PolyForm-Noncommercial. Colours go through 29 token aliases; 28 of 1,042 token properties are used; all 58 components are local *(reader)* |
| OODS Foundry today | 0.26.1: 114 components, three themes per brand, React and Vue generation. `@oods/tokens` 0.26.1 and `@oods/foundry` 0.26.1 are on npm under Apache-2.0; the token package declares no Tailwind requirement. `@oods/tw-variants` is not published |
| TraceLab's objects in Forge | The seven objects from Sprint 50 are still registered at 0.1.0 alpha, marked internal, with saved screen schemas from 2026-09-12. Nothing in the web app is generated from them |
| How text is set (counted in `frontend/src` on 2027-01-01, same commit) | One typeface, Inter. 787 text-size utilities in nine sizes: 524 are the small size, 154 the extra-small and 7 the base size. Three line-height utilities in the whole app, and no line height in the stylesheet. Letter-spacing in seven variants (40 uses), three of them one-off values; 33 uses of upper case. Five more font sizes set by hand in `globals.css`, in four values (0.65, 0.8, 0.875 and 0.9 rem). Report text is rendered with its line-length limit switched off (`MarkdownRenderer.tsx:113`), on the mission page too (`pages/missions/[id].tsx:392`). The installed token package carries a seven-step text scale (body-md, body-sm, caption, label-md, heading-md, heading-lg, heading-xl, each with size, weight, line height and letter spacing) and the app uses none of it |

### Upkeep

| Fact | Value |
| --- | --- |
| Frontend | `npm audit` on the lockfile lists 21 affected packages, 3 of them critical. The version of Next running in production is inside the affected range of three advisories; the tool names a fix inside Next 16 |
| MCP package | 18 affected packages in the repository's lockfile, 5 critical. The MCP SDK it runs on has three high advisories with a compatible fix. One runtime library's fix needs a major upgrade. The published package carries no lock file, so each install resolves afresh: this machine's copy holds SDK 1.32.1, outside the affected range, and the lockfile holds 1.24.3, inside it |
| Backend | 7 of the 23 exactly pinned libraries have known advisories in the OSV database. They include the library that parses uploads, the one that verifies sign-in tokens, the one that reads PDFs, and a second PDF library that nothing in the code imports. There is no lock file: the image build and CI resolve the floating libraries each time, and those were not checked |
| Repository root | A third lockfile, for one development tool. `npm audit` lists nothing |
| Who is watching | GitHub's dependency alerts are off for the repository, and no workflow runs an audit |
| The two build-tool advisories carried since October (follow-up #490) | One is no longer listed. The other now has a patched release on the 6.x line the app already uses |
| Local stack | The quickstart's Qdrant image is 1.7.3; production runs 1.15.5 |
| Not checked | Whether any advisory can be exploited here |

---

## What we would build differently today

1. **The ledger first.** One store of claims with their sources, searchable by meaning, that missions and agents both write to. Today it is a document search system with the ledger beside it and two search tools that behave differently.
2. **Agents first.** A few task-shaped tools with small answers, a way to wait, and skills that say when to use them. Today the MCP package mirrors the REST API action for action.
3. **A window, not a workbench.** The person watches missions, reads what came back and sometimes asks a question. The app has ten destinations and was used for one.
4. **Checking built in.** A citation is a quote that a program confirmed is in the source. Today checking is a sampled grade that arrives after the fact as a label, and 88% of December's missions carry the same label.
5. **Fewer bets ahead of users.** Seven sprints of access control, the Librarian page, Collections and multi-layer search were built for people and uses that did not arrive. None of it is removed here; none of it gets more investment until use calls for it.

## Direction, the bets and what is left out

**Direction.** TraceLab is where the ecosystem's research is kept: what was found, where it came from, and how far it was checked. Agents write to it and read from it; missions, uploads and briefs feed it; the web app is a window onto it. This finishes the August direction (decision #325) and stays inside it. It is not the "agent memory" lane that decision told us to avoid: nothing here stores an agent's conversations or preferences.

**Sprint 69 is repair, not a bet.** Patched dependencies, every document indexed whole, a fast mission list, a way to wait, small answers and a page without empty panels are worth doing whoever reads.

**Two missions in Sprint 70 are bets on use.**

- S70-ASK improves a route that was called 40 times in December.
- S70-KNOW bets that agents will recall from the ledger once recall is good. For it: agents read stored documents and reports 267 times a week. Against it: the ledger was written 310 times in the logged week and searched 15, and the pre-flight check built for this is never called.
- **Entry rule:** Sprint 70 opens once S69-READS has counted at least two full weeks, unless Derek opens it sooner. Sprint 71, the look work, runs in that wait and changes nothing that is counted (decision #672); Sprint 70 follows it. Sprint 70 is re-planned at its open from what has been counted by then, and those numbers are written into this document. Derek approves the sprint with them in front of him. He also chooses then whether the sprint's effort should go to DeepSearch's side of the problem instead (see "What this arc cannot fix"), which is work in another repository and his to direct.
- **Stop rule for the ledger:** one number decides. It is the weekly count of ledger searches by agents that returned at least one result, divided by research starts (missions submitted plus evidence sessions begun), from S69-READS with benchmark calls left out. Document searches and ask calls do not count toward it. The baseline is the mean of four counted weeks before the skills are installed where agents work and before this machine's package has ranking by meaning; the install and the move to 3.1.0 both wait for those four weeks. The test is the mean of four weeks that start once the skills are installed and this machine's package has ranking by meaning (3.1.0 or later), whichever comes later. If the number has not at least doubled, the ledger's read side gets no further work and the next arc is planned around documents and missions. Installing the skills at user level needs Derek's yes; without it the rule cannot run and the bet stays unproven.

**What this arc cannot fix.** Checking a quote confirms that an answer says what TraceLab stored. Whether what is stored is right depends on DeepSearch: unreadable sources, sampled checking and no per-claim verdicts. This arc sends DeepSearch a request with the numbers at Sprint 69's open (Opening step 4) and builds TraceLab's side so per-claim verdicts can be shown when they exist. Work inside DeepSearch's repository is Derek's to direct.

**The other reading of the same numbers.** One person and his automations run research missions and read the reports; the ledger is a by-product nobody has been shown to recall. On that reading the right plan is Sprint 69 alone and a month of read data. Approving Sprint 69 alone gives that: it delivers the patches, the repairs, the agent fixes, the quieter mission page and the shorter sidebar, and none of the checked answers, ledger recall, skills or token work. Sprint 70 is not opened before two weeks have been counted, and Derek can wait the full month before deciding it. The look work he pulled forward, Sprint 71, runs in that wait; it is approved on its own and commits him to nothing in Sprint 70.

**Not in this arc:**

- Connectors to other companies' tools. Decision #325 rejected them and nothing in the data reopens it.
- A hosted remote MCP endpoint with one-click sign-in. It matters only if outside users become the goal.
- Project-level sharing (Open Question 5 of the predecessor stays deferred).
- Deleting any feature's data or API. Unused pages leave the sidebar only.
- Changes to how the multi-layer search ranks, or to where it is used. Decision #324 (Derek: leave it as it is; no promotion, no removal) stands. Its queries get the same deleted-document filter as every other retrieval path (S69-INDEX), which leaves its ranking method as it is. The benchmark that decision names as its trigger is built here, and any change it suggests goes to Derek with the numbers.
- Changes to Home's layout or to the missions card grid. Both are as Derek set them in September, and Home was opened 4 times in the logged week.
- A Tailwind 4 migration. It was the assumed way to clear the two build-tool advisories (follow-up #490, decision #642). A patched release now exists on the line the app already uses, so S69-PATCH-WEB clears them without it.
- The high-contrast theme, which stays deferred as Derek decided on 2026-09-13 (decision #408). A restyle was on this list until 2027-01-01, when Derek asked for the look to change (decision #665): Sprint 71, which runs straight after Sprint 69 (decision #672), carries typography and information hierarchy on one screen (S71-READ). Sprint 69 restyles nothing, S71-TOKENS still changes colour values only, and Sprint 70's two screen changes follow the written scale if Derek has approved it by then.
- Work inside the DeepSearch or Forge repositories.
- A server-side web fetcher to re-check sources.
- Dollar cost tracking. Tokens are recorded; follow-up #415 left prices for when a usage policy is wanted, and was dropped in October.
- Mail follow-ups from the October incident (Purelymail sending, retiring the redundant inbound forwarder). They stay a carried follow-up; nothing here touches mail.
- The items under "Held" below.

## Recorded decisions this plan touches

The replacing decisions are recorded when Derek approves the sprint that carries the change, each restating what still holds. Archived decisions are treated as binding where nothing has replaced them. Sprint 69's were recorded on 2027-01-01: decision #666 replaces #642, #667 replaces #379, #668 replaces #640 and #669 replaces #619. Decisions #667 and #669 each keep one clause that Sprint 71 changes (the `tw-variants` package and the vendored tarballs) and are replaced again when that sprint is approved. The Sprint 69 part of the #547 row only adds to that decision (decision #660), so its replacement waits for Sprint 70. The rows for #356, #543, #635 and #613 wait for the sprints that carry them. Decision #671, Derek's of 2027-01-01, replaces #45.

| Decision | What stays | What changes |
| --- | --- | --- |
| #356, August 2026: ledger rows stay in evidence search; document search stays documents only | Raw rows stay in evidence search. Document search stays documents only. Promotion stays the bridge into documents | The indexed set of claims gets a vector index with its own lifecycle, evidence search can rank by meaning when asked, and ask may cite claims (S70-KNOW) |
| #543, September 2026: one question-answering service | One service. Its three refusal rules. Five document passages read. The answer budget rules. Citations only from what the model read, in documents that still exist. A link is identified by its chunk, and a missing chunk says so | Ask may cover several projects or all the caller can read. A citation carries a checked quote. Its link keeps opening the cited chunk and adds the quote, which is marked there. Up to five ledger claims join what the model reads. The quoted format uses neither layer of the answer cache (S70-ASK, S70-KNOW) |
| #547, September 2026: the ask route | People only; service callers are refused. Project read access is checked before the service. One path. Each paid call is metered. Existing response fields | `project_id` becomes optional and `project_ids` is added (S70-ASK). Administrators can skip the answer cache, and the response says when an answer came from a cache (S69-BENCH) |
| #635, October 2026: how mission quality is shown | Accuracy is never derived from counts. The sampled scope is stated. Unknown data stays inspectable. Plain reason labels | The sentences on the Results tab become one line of counts that still says the check was sampled (S70-CHECKED) |
| #619, October 2026: patched frontend versions; keep Tailwind 3 and the certified OODS tarballs | Tailwind 3. Vite stays on 7 and Vitest on 4. No audit suppression | Next moves from 16.3.8 to its patched 16.x release, and jsdom takes a test-only major upgrade (S69-PATCH-WEB). The vendored tarballs are replaced by the published token package (S71-TOKENS). Decision #669 replaces #619 for the Sprint 69 part |
| #613, Derek, October 2026: MIT, with the vendored OODS packages under their own licence | MIT for TraceLab, DeepSearch and the vendored compiler. AGPL not chosen | The clause about the vendored packages lapses when they are removed; the notice file names `@oods/tokens` under Apache-2.0 (S71-TOKENS) |
| #45, December 2025: Collections are the primary way to organise research | Decision #38: a collection is a kept, exportable set of passages | Derek retired it on 2027-01-01 (decision #671 replaces #45): projects and missions are the main way research is organised, and Collections stay inside projects and in the MCP. His first yes to the sidebar did not cover this, because the question put to him left it out; it was asked again as Question 5 and he said yes |
| #642, Derek, and follow-up #490: fix the build-tool advisories with a Tailwind 4 migration | The advisories are fixed, with no suppression | The fix is an in-range update and one override, not a migration (S69-PATCH-WEB). Derek approved this on 2027-01-01; decision #666 replaces #642 |
| #640, October 2026: the table-row clean-up is display-only | The clean-up stays display-only. REST returns raw claims, snippets, matching, order and fields unchanged; the MCP does too with `detail: "full"` and on a single entry | From package 3.0.0 an MCP list or search row carries the start of a claim (about 160 characters) and its full length by default (S69-LEAN). Decision #668 replaces #640 |
| #379, Derek, September 2026: the redesign direction | Home as the first screen, both themes, OODS Forge as the design system, admin observability. Evidence keeps its own page, and every report and mission result links to its evidence | Derek said yes on 2027-01-01 (decision #662; decision #667 replaces #379): the sidebar's group labels, which follow that decision's object categories, go, and Evidence leaves the sidebar (S69-PLACES). The `tw-variants` package it names is dropped, because the app uses none of its variants (S71-TOKENS, when Sprint 71 is approved). Its first point asked for a full overhaul, visual design and hierarchy included; S71-READ works inside that (decision #665) |

Built inside, unchanged:

- Derek's screen rules of 2026-09-15 and 2026-10-14 (decisions #459 and #627), including the missions card grid, and the rest of his September redesign direction (decision #379, restated in decision #667), including Home's blocks.
- The $40 monthly OpenAI limit with no increase (decision #643).
- REST and MCP list defaults keep returning every row (decision #624 kept them when it took mission copies out of the screen's default views).
- A run with no readable scope audit stays "unknown" (decision #598).
- High contrast stays deferred (decision #408).
- The health route is public and carries no corpus counts (learning #216); a new field there is an informational boolean that does not change readiness (as decision #360 did).
- 16 px body and 14 px small text (decision #629). S71-READ keeps both as a floor unless Derek's judgment of its screen changes them.
- Usage records are reused, not duplicated (decision #522).
- TraceLab neither reads nor writes Reasonbook's database (decision #609).
- The MCP never deletes (decision #454), and Derek runs each final npm publish (decision #456).

---

## How we will know it worked

Each row is measured by the mission named: from production with the read-only method this review used, or from the browser specs for the screen rows.

| Measure | Today | Target | Mission |
| --- | --- | --- | --- |
| Advisories that have a published fix, in what is actually installed | 21 and 18 packages flagged by npm; 7 of 23 backend pins; floating libraries unchecked | none outside a dated exceptions file, and a weekly check that says so | S69-PATCH-API, -WEB, -MCP |
| Stored documents whose closing text can be found | 51.3% | 100% | S69-CORPUS |
| Short notes indexed | 0 of 83 | all that have text | S69-CORPUS |
| Chunks the database calls embedded that are in the vector store | not compared | all | S69-CORPUS |
| Oversized chunks on documents that are not deleted | 693 | 38 or fewer: those in the 21 documents that a person's collection or report points at | S69-CORPUS |
| Mission list weight | 27.5 MB | under 200 KB | S69-LEAN |
| Largest MCP list or preview answer | 229,000 characters seen, at 100 rows | 8,000 at the package's default of 20 rows | S69-LEAN |
| Tool calls an agent makes while a mission runs | about 24 status requests; tool calls cannot be counted today | 5 or fewer for a run of up to 25 minutes, on a host that allows a 300-second tool call. Claude Code documents that it does for a local server; the Aquex hub's hop is measured once this machine runs 3.0.0 | S69-PROGRESS |
| New rows that say how they were written (key, signed-in token or server), with the key named where there was one | 0% | 100% | S69-WHO |
| Research preceded by a recall call | cannot be measured | a baseline, written here at Sprint 70's open | S69-READS |
| Benchmark: right source found, right answer, correct refusal, time | no benchmark | a baseline, then every later change re-measured | S69-BENCH |
| "Unknown" lines on a completed mission's Details tab | 2, on all 89 December missions | 0 | S69-QUIET |
| Where the report starts on a completed mission with a quality warning | about 700 px down, in the fixture | within 620 px | S69-QUIET |
| The same, once counts replace the quality sentences | — | within 520 px, restated at Sprint 70's re-plan against the page as Sprint 71 leaves it | S70-CHECKED |
| Sidebar destinations outside Admin | 10 under 6 labels | 5, no labels | S69-PLACES |
| Answer citations that carry a machine-checked quote | none | every citation shown, with no more than 3 correct answers lost | S70-ASK |
| Indexed ledger claims findable by meaning | none | all of the indexed set | S70-KNOW |
| How text is set on the one screen Derek judges | across the app: 787 size utilities in nine sizes, three line-height utilities, no line-length limit on report text | every text element takes its size, weight and line height from one written scale; report text holds that scale's line length; the report starts no lower than S69-QUIET left it; Derek has judged it | S71-READ |
| Ledger searches by agents that returned a result, per research start | to be set by four counted weeks of S69-READS | at least doubled over the four test weeks, which start when the skills are installed and this machine has ranking by meaning | the stop rule |

---

## Opening steps (on Derek's approval, before Sprint 69's first mission)

Derek approved Sprint 69 on 2027-01-01. Steps 3 and 4 and the constraint in step 2 were done that day. Step 1 was done when the build started, the same day: Sprint 68 is closed, its outcome is in the predecessor, and follow-ups #490, #494 and #495 are carried here. Of the rest of step 2, the context export was not committed (decision #674: a fresh export would put October's incident notes into the public repository; whether to commit it, commit it without its free-text notes, or retire the rule is a question for Derek), and the two file pointers went in with S69-PATCH-MCP's pull request, which also committed this document.

1. Close Sprint 68 safely. Sprint 69 is added to the record as planned when this plan is ratified, so follow-ups #490, #494 and #495 are carried to it before the close (a sprint close drops follow-ups whose lease has lapsed, learning #239). Run the receipt re-check the operations guide requires before a close (decision #509). Write Sprint 68's outcome into the predecessor, with Derek's answer to Question 2 for the share-out line (decision #664: nobody outside him has officially asked for it or tried it, and one possible legal prospect has not replied), and note that the Tailwind 4 advisory fix planned for that sprint did not happen. That edit goes in the first pull request. Set the sprint's end date to the close date (learning #248), close it, and read the close result for dropped follow-ups.
2. Point `agents.md:277`, `rbook/docs/operations-guide.md:267` and constraint c:9 at this document, and run the standing open routine: the status pointers and the context export (decision #420). Done on 2027-01-01: constraint c:12 names this document and c:9 is archived. The two file pointers wait for S69-PATCH-MCP's pull request, which also commits this document (decision #670). Until the three patch missions are deployed the file stays untracked in the main working tree, build sessions read it there (a git worktree will not contain it), and no committed file, pull request or receipt quotes its Upkeep table.
3. Tell Meridian which mission takes each of its reported items (table under Carry-forward dispositions). Sent on 2027-01-01, with a note that search can miss a document's closing text until the repair lands.
4. Send DeepSearch the request with the numbers: readable sources, per-claim verdicts, claim-sized units and progress inside log messages. Nothing in this arc waits on its answer. Sent on 2027-01-01, with Meridian's five source checks passed on. It asks DeepSearch to say which of the four is already settled on its side and what each would cost, for Derek's choice at Sprint 70's open.

---

## Sprint 69 — Stop the losses

**Outcome:** dependencies are patched and watched; every call says who made it and reads are counted; nothing stored is silently unsearchable; the things agents and the person hit every day are fixed. Thirteen missions, in this order. Derek approved the sprint on 2027-01-01 (decision #661), said yes to the sidebar (decision #662) and approved the spend, up to two DeepSearch missions and the temporary member (decision #663). Every done rule below therefore stands as written, and the fallbacks Question 3 gave for a no do not apply.

### S69-PATCH-API — Backend libraries patched, and a watch

- **Change:**
  - Raise every pinned backend library that has a known advisory to a release that has none. Remove `pypdf`, which nothing in the code imports.
  - Record the fully resolved versions in a constraints file that the image build and CI both install from, generated in a clean container of the image's base. What is audited is then what runs, and a rebuild cannot pick up a different library unannounced. That has broken CI twice: a pydantic release broke `mcp` 1.6.0 (learning #302), and pytest 9.2 broke the benchmark test (decision #651). The file is resolved with the development and test extras as well, since the second break came through a test tool; the image's install step copies it in before installing; and the install line in `agents.md:112` and `CONTRIBUTING.md:12` is updated with it.
  - Raising the upload parser is expected to release `mcp` from 1.6.0, where the old pin appears to hold it. Pin `mcp` at a release the suites pass on, keep the dormant Python MCP server behaving as it does (decision #650), then keep or lift the pydantic cap that was written for 1.6.0. The API itself does not import `mcp`; only `app/mcp_server/` and four test files do.
  - Remove the test-only pytest cap if a released pytest-benchmark passes the unchanged benchmark test (follow-up #495, decision #651); otherwise re-record it with the date.
- **UNVERIFIED-ASSUMPTION:** that the old upload-parser pin is what holds `mcp` at 1.6.0. It is inferred from the local environment and commit `7ee7c8cc`. The constraints file shows the answer either way, and the mission does not depend on it.
- **A watch:** a scheduled workflow audits the constraints file and all three npm lockfiles (frontend, MCP package and the repository root), weekly and on any dependency change. It fails on an advisory that has a published fix unless the advisory is in a dated exceptions file with its reason and a re-check date, and it fails when that date passes. The audit's own output is never filtered; the exceptions file only decides whether the watch turns red.
- **Proved twice:** first on a local stack built from the same image, with a rollback ready; then on production after deploy, as the deployed-done rule requires of a change to the library that verifies sign-in tokens (decision #321).
- **Done when:**
  - the image and CI install from the constraints file, and its audit lists no advisory with a published fix outside the exceptions file;
  - the backend gate and integration suite pass;
  - on the local stack sign-in, key access, an upload and PDF processing work;
  - on production after deploy: the smoke passes; a forged token and a wrong password are refused; one real sign-in succeeds; a key call through the MCP client works; a PDF uploaded through it is processed and found by search;
  - the watch exists and its Python job is green. The frontend and package jobs turn green with the next two missions.
- **The real sign-in** is made by a temporary member, as the Sprint 60 and Sprint 67 walks did (decisions #559 and #638), or by Derek signing in once. The member is created on Derek's yes, given on 2027-01-01 (decision #663), disabled after each use and never deleted, because deleting an account also deletes the invite code it used (`admin_users.py:171`). Its credentials stay outside the repository. The same member is re-enabled for the sprint's other access checks (S69-READS and S69-BENCH) and disabled again.

### S69-PATCH-WEB — Frontend libraries patched

- **Change:** apply the compatible fixes. Move Next from 16.3.8 to its patched 16.x release; its pin admits only 16.3.x today, and the lint preset pinned to the same version moves with it. Vite stays on 7 and Vitest on 4, at their patched releases. jsdom takes the major upgrade the tool asks for; it is used only by tests. The carried CSS-parser advisory (follow-up #490) is cleared by an in-range update to the patched 6.x release plus one override for the typography plugin, which pins an older one exactly. The other carried advisory is no longer listed.
- **Limits:** no audit suppression. Tailwind stays on 3. The override stays on the parser's 6.x line, and the built CSS is compared before and after. Playwright is not moved; if a fix forces it, the Ubuntu 24.04 pin on the two browser workflows is rechecked (decision #647).
- **Done when:** `npm audit` lists nothing with a published fix outside the exceptions file; the unit and browser suites and the production build pass; after deploy the production smoke and route check pass; the watch's frontend job is green.

### S69-PATCH-MCP — MCP package patched, released as 2.2.2

- **Change:** update the MCP SDK and every other dependency whose fix is compatible, and release it as 2.2.2, so a user gets those fixes without taking a breaking version. Raise the SDK's declared minimum to the patched release: the package ships no lock file, so the declared range is the only thing that protects a user's install. One runtime library's fix needs a major upgrade of that library. It goes into 2.2.2 if the package's behaviour and its Node requirement stay the same with it; otherwise it rides in 3.0.0 (S69-LEAN), is entered in the exceptions file until then, and the 2.2.2 notes say so.
- **One change that is not a patch:** from 2.2.2 every request carries `tracelab-mcp/<version> (<platform>)` as its client string, so a client that takes only the patch still shows up in the logs by version. Uploads build their own headers (`api-client.ts:944-951`) and carry it too. No machine name is sent: the device sign-in helper that builds a client string includes one (`auth/device-code.ts:85-91`) and is not reused.
- **This machine:** its installed copy is 2.1.2, and apart from the SDK its dependencies were not audited. On Derek's yes it moves to 2.2.2 when that is published: a patch release with no changed behaviour, which also puts his own sessions' version in the logs.
- **Done when:** `npm audit` lists nothing with a compatible published fix; the package's tests and both parity scripts pass; 2.2.2 is on the registry, the clean-install smoke passes, and `npm audit` in that clean install lists nothing with a compatible fix; a call from that clean install shows its version in the request logs; the watch's package job is green, which makes the whole watch green; this document and the two file pointers of Opening step 2 are committed in this mission's pull request (decision #670).

### S69-WHO — Every call says who made it

- **Change:** the package has sent its client string since 2.2.2 (S69-PATCH-MCP). From 3.0.0 it adds the host agent's name once the MCP handshake has supplied it (the client is built before the handshake, `index.ts:2767,2872`), and sends one id per tool call so a tool call that makes several requests is counted once. The server stores, on new missions, ledger entries, reports and documents, how the row was written: with a key, with a signed-in token (the web app, or a package set up with one, `api-client.ts:640-643`), or by the server itself (the result document and report copy it writes when a mission completes have no caller). It stores the client string whenever the request carried one, and for a row written with a key the key's id with a snapshot of its name. All are nullable columns. It fills `missions.created_by` from the signed-in principal when the caller sends none, and keeps each key's last seen client. Mission creation and the two ledger capture functions take no caller today (`mission_service.py:208`; `evidence_ledger.py:754-762,803-807`), so the writer is passed in at their eight call sites. One of the eight, in the dormant Python MCP server (`app/mcp_server/tools/missions.py:454`), has no caller; it is not mounted in production, and records the writer as unknown.
- **Limits:** no foreign key to the key table: keys are hard-deleted on revoke, user deletion and password recovery (`auth.py:363`, `admin_users.py:169`, `password_recovery.py:184`). Attribution is never used to decide access (constraint c:3). The columns are set by the server and are not part of the evidence delivery payload. The mission-authoring contract, which owns mission fields, is updated for `created_by`. Receipts name keys by id, not by name.
- **Done when:** a mission, an evidence batch and a brief created through the MCP client on production carry the key snapshot and client; a production count of missions, ledger entries, reports and documents created after deploy finds none without its writer recorded, and none written with a key without that key's snapshot, whatever package wrote them; a test revokes a key that authored a row and the row keeps its snapshot.

### S69-READS — Reads are counted

- **Change:** one small row per call that was made with a valid API key or carried the package's client string, by kind, with time, key, client, tool-call id, project, whether it succeeded and how many results it returned, kept 180 days. A kind is a fixed name for a group of routes, so every agent call is counted, including one from a package set up with a signed-in token. Nothing sees the key, the outcome and the result count in one place today, so the row is written by one response middleware: the sign-in step leaves the caller on the request, list and search routes leave their result count there, and the middleware adds the response's status. A count that cannot be written is logged as an error and never fails the caller. `/admin/stats` gains a usage review: per week, agent calls by kind and client, tool calls per mission wait, tokens by kind, and the two figures below. The service account's calls, which are DeepSearch's worker, are shown apart from agents'. The MCP `tracelab_home` tool gains an admin-only `usage` action that returns the review.
  - **Recall before research:** the share of mission submits and new evidence sessions where the same key made a recall call (ledger search, document search or ask) on the same project in the 60 minutes before.
  - **Ledger recall per research start:** ledger searches that returned at least one result, divided by mission submits plus new evidence sessions. The stop rule uses this one.
  - Both figures count successful calls only. A new evidence session is counted from the ledger itself: the first agent-written entry under a session key. Call rows carry no session key.
- **Limits:** tokens are read from the existing usage records, not stored twice (decision #522). No page is added: the review is an answer from the existing admin route and from the MCP action. A call that sends the header `X-TraceLab-Purpose: benchmark` is stored with that label and left out of both figures; S69-BENCH's runner sends it. The web app's own page loads are not counted; they stay in the request logs. Search text is not stored, only its length; `ACCESS_EVENTS_STORE_QUERY=true` turns storing on.
- **Done when:** for the days since deploy, the usage review returns every agent row of the "One week of calls" table and both figures without anyone reading request logs; one day's counts agree with that day's request logs to within 2%; on production a caller who is not an administrator is refused the review, through the route and through the MCP action.

### S69-BENCH — A number for accuracy before anything changes

- **Change:** a fixed set of about 80 questions of four kinds: a fact in a document; a fact in a document's closing text; a claim that exists only in the ledger; a question the corpus cannot answer. At least ten of the ledger-only questions are worded so that keyword search misses them. Each answerable question records its source, a gold quote that the set builder has confirmed is in the stored text, and a key fact (a name, number or short phrase).
- **Graders are programs.** Answer correct: the answer contains the key fact after case and whitespace are normalised. Cited text supports it: a cited passage contains the gold quote. Refused correctly: the `no_evidence` flag. Time: seconds per question. No model grades another.
- **Scope is frozen:** questions name fixed projects and documents as of 2026-12-31, and retrieval is limited to those projects, so nightly growth elsewhere does not move the numbers.
- **The caches are skipped:** ask gains a flag, for administrators only, that skips both layers of the answer cache and the five-minute cache of retrieval results, for reading and writing, and the response says when an answer came from a cache. A caller who is not an administrator and sets the flag is refused. The retrieval cache can be switched off today only by a global setting, so the flag is passed down to it as a new argument (`pedr/search_orchestrator.py:400,560-580`). The runner sets the flag, sends the benchmark header (S69-READS) and fails on a cached answer. Without it a second run would replay the first, and a run after a change could return answers from before it.
- **Noise is measured, not assumed:** two runs on the same commit are compared, and the largest difference on any count is recorded here as the benchmark's noise. Every later limit in this document is widened by it.
- **What runs where:** answer numbers for today's path come through the live API with that flag, labelled as benchmark calls. Retrieval numbers (right source in the top 5 and top 20) are taken for today's multi-layer path and for plain retrieval through their existing routes, and for the large-model index out of process, as `scripts/embedding_collection_benchmark.py` already does, on the documents that index covers.
- **Private data:** the production set is kept in a git-ignored local file and as a report in a TraceLab project made for it. A report is not in the search index unless promoted, and this one never is. It never enters this public repository. A small invented set under `tests/` keeps the runner tested in CI.
- **Spend:** about $1.25 a run at December's average cost per question. The runner stops at the first quota error and does not retry.
- **Done when:** the flag is live, and a test shows a flagged call neither reads nor writes any of the three caches; the baseline table and the noise are in this document with date and commit, from two runs that were not served from a cache; the invented set runs in the backend suite; on production a flagged call from a caller who is not an administrator is refused.

### S69-INDEX — New documents are indexed whole, and the index is watched

- **Why it comes before the repair:** these are code changes. The only thing they write to what is already stored is embeddings for chunks that have none. They stop the loss growing and put the check in place before the riskier mission runs.
- **The splitter, for new documents:** the final piece is always kept (a short document becomes one chunk); a piece over 1,000 tokens is split at paragraph, line or word boundaries; every new chunk is an exact slice of the stored text.
- **Flags tell the truth, from here on:** a new document is marked chunked only when it has a chunk, and one with no text gets a recorded reason. Whether a document's chunks reach the end of its text is recorded when they are written; the stored positions cannot answer it, and documents stored before this are unknown until S69-CORPUS checks them. `scripts/reprocess_embeddings.py:325-327` stops marking zero-chunk documents as embedded. Rows already stored are corrected by S69-CORPUS, not here.
- **Deleted means not retrieved:** every retrieval query excludes deleted documents and the documents of deleted projects, for every caller: keyword, vector and the multi-layer path's own (`hybrid_search.py:324-354`, `pedr/hybrid_rerank.py:284-312`, `qdrant_service.py:408`). Vectors stay, because restoring a document does not re-embed it (`soft_delete_service.py:60-93`) and the owner may restore at any time (decision #405).
- **A standing check:** `/admin/stats` reports four counts, over documents that are not deleted, in projects that are not deleted: documents with text and no chunk; documents whose chunks do not reach the end, or are not yet known to; chunks with no vector in the store; chunks over 1,000 tokens. The scheduler the app already runs computes them on its tick and stores the result. The public health route serves one informational boolean from it: true when the first three are zero for documents older than an hour. The route reads no database today and still will not: it answers from the scheduler's memory, as it does for the reconciler's state. The stored result is loaded in the app's startup hook, before the scheduler's loop begins, so the first answer after a deploy already has it; where the scheduler is switched off, as under tests, the field is absent. A restored document that still lacks an embedding turns the boolean false until the retry has drained. The boolean does not change readiness. It reads false until S69-CORPUS has run, so the scheduled Production Smoke starts asserting it there.
- **Self-healing:** only mission result documents are re-embedded today: the reconciler retries those on every tick, with no limit, and counts each failure (`result_materialization.py:602-614,846-858`; `auto_ingest.py:287-292`). Any other failed embedding stays failed until someone reprocesses by hand, which would keep the check red. The scheduler gains a retry for every chunk the reconciler does not pick up: a chunk with no embedding, unless it belongs to a mission result whose flags tell the reconciler to re-ingest it; and a chunk that the check found flagged as embedded with no vector in the store, whatever its document. It takes a bounded batch per tick and at most three attempts per chunk, runs after the scheduler has recorded its own state, and stops for the tick at the first quota error. Its failures stay out of the reconciler's counts. A chunk the provider refuses as too long is recorded with that reason, stays listed on `/admin/stats` and is left out of the boolean. Once deployed, the retry embeds the chunks that have no embedding today (474 by the database flag), for well under a cent.
- **The scheduler stays alive:** an exception that escapes a tick ends the loop until a restart, and only the reconcile step is caught today (`reconciler_scheduler.py:80-122`). Each job added here has its own catch, and checks its own deadline between batches, because a job running in a thread cannot be stopped from outside. The check's result is stored in the database, so a deploy does not empty it before the post-deploy smoke reads it.
- **Done when:** a 150-word note uploaded through the MCP client is found by search; a test document made of one long table with no sentence punctuation yields no chunk over 1,000 tokens, and its chunks join back into its text exactly; a test deletes a document and a project and neither is retrieved by any path or caller, then restores the document and it is; a test fails an embedding on a document that is not a mission result, and the retry repairs it without touching the reconciler's counts; a test makes the new job raise, and the next tick still runs; on production `/admin/stats` shows the four counts, a search for a phrase from a deleted document returns nothing from it (the receipt names the document by id, not its text), and the post-deploy smoke passes. Once the retry has drained, S69-BENCH is run again: that run, not the first, is the baseline the repair is judged against.

### S69-CORPUS — What is already stored is repaired

- **Where it runs:** a script in `scripts/`, run from the build session through `railway run` against production's database (over its public address) and vector store, the way this review took its read-only counts. It is not an API route.
- **Before any write:** the dry run's totals are put to Derek, and the write run waits for his yes. The command writes a journal of every row and vector it adds, changes or deletes, and has an undo that replays it. A dated copy of the chunk table and a snapshot of the collection in Qdrant Cloud are taken as well, after reading that the cluster has room for the snapshot. The undo is rehearsed on a local stack raised to production's Qdrant version. The command refuses to run unless the live model, dimension and collection are the ones recorded above.
- **The repair** (resumable, with a dry run, one document at a time; deleted documents are repaired too, so that a restore brings back a whole document):
  - compares every chunk the database calls embedded with the points in the live collection, and embeds the difference along with every chunk that still has no embedding;
  - adds the missing closing chunk at the next index, links it from the chunk before it and builds its graph links; adds one chunk for each short note. For the documents that still have no chunk, which are the 24 with no text, it records the reason and corrects the flags, except on a mission result document: that one is listed and left, because the reconciler acts on those flags;
  - checks, for every document, deleted ones included, whether its chunks now reach the end of its text, and records the answer;
  - rebuilds a document's chunks only where an oversized chunk exists **and** nothing a person chose points at that document's chunks: no collection item, no insight source, no saved citation, and no source row of a written or Librarian report. The dry run lists every such reference per document. By today's count 314 of the 335 documents qualify, holding 655 of the 693 oversized chunks; the other 21 documents are listed and left;
  - rewrites, for a rebuilt document, the source rows that a mission's own report copy holds. Those rows were written mechanically for the document's first ten chunks (`auto_report.py:329-343`), have no foreign key, and would otherwise point at nothing. Production agrees with the code: all 5,818 such rows run from a document's first chunk with no gaps, and none reaches past the tenth. They are rewritten by the same rule, and only where a report's rows for the document are exactly its first chunks in order; any other is listed and its document left. Old rows and graph links are deleted and new ones inserted, never updated in place, because the graph build only sees rows added since its last run; links are matched in both forms a chunk address takes (`pedr/edge_materialization.py:295-296,507-508`). A rebuild also regenerates the document's vector payloads;
  - embeds a rebuilt document's new chunks first, then swaps its chunks in one transaction and leaves its flags true, so the reconciler never finds a result document half rebuilt and re-ingests it (`auto_ingest.py:285-305`). A document whose new chunks cannot all be embedded is left as it was and listed. Inside the transaction the old chunks are deleted and flushed before the new ones go in, because a chunk's index is unique within its document and chunks link to their neighbours (`chunk.py:49-50,60-62`). The old vectors are deleted straight after the commit: until then the store holds both sets, and plain search does not check that a vector's row still exists (`hybrid_search.py:287-302,468-495`);
  - deletes the synthesis cache's entries that cite a rebuilt document's chunks. Search history keeps its old chunk ids, and a link from it to a chunk that is gone says so, as citation links already do;
  - refuses to delete any chunk that a collection item or insight source points at, because the database would delete those rows with it;
  - leaves the text, ids and stored positions of every other chunk alone: only a rebuilt document's chunks are replaced. Saved citations are pinned by a hash of the text and keep matching. Nothing in this plan reads the stored positions.
- **Way back:** S69-BENCH is re-run after the repair. If it loses more correct answers than its noise plus 2, or finds the right source in the top 5 less often than before, the repair is undone from its journal and the cause is found before it runs again. A benchmark run after an undo would be a fifth, beyond the four that the approved $5 covers (decision #663), and needs a new yes.
- **Done when:** on production the first three counts are zero, apart from chunks recorded as too long to embed, and the fourth equals the oversized chunks in the listed documents (38 by today's count); a passage from a named document's closing text is returned by keyword search on a phrase from it and by meaning search on a paraphrase that shares no rare word with it; the undo has been run once on the local stack; the benchmark re-run is inside the limit above and its numbers are written here; the health boolean reads true and the scheduled Production Smoke asserts it.

### S69-INBOX — The small things Meridian hit

- **Change:** (1) "without" alone no longer fails the exclusion lint; explicit exclusion words still do. (2) A mission report reads, exports and is promoted with its full text: each falls back to the mission's result text when the report is the copy the server itself wrote for that mission. That copy is known by the marker the server writes in its prompt field (`auto_report.py:59-66`) together with the mission's link to it. `reports.origin` alone does not tell: a report that a caller linked to a mission by hand carries the same origin, and that one keeps its own text. No stored data needs changing: no mission report has been promoted. (3) `tracelab_document get_content` returns the stored text once, through the existing REST content route.
- **Done when:** each is proved through the MCP client against a built package: a focus sentence containing "described without a date", the phrase in Meridian's message of 2026-11-14, submits; a December mission report, read and exported, is at least 90% of the length of its result document; on the local stack, so that no duplicate document is left in production, a promoted mission report's indexed text matches its result (read and export check the same fallback on production); no 200-character passage repeats in returned content unless it repeats in the source.

### S69-PROGRESS — A running mission says where it is, in one call

- **Change:**
  - Status fills its existing phase field from the mission's log rows, and adds the time of the last activity and the warning count. Nothing is written to the mission row: a write on every log batch would reorder Home and re-trigger sync (`mission.py:290-295`). Status also returns elapsed time and the three timestamps the MCP action drops today. The percentage field stays empty unless the worker sends a number. The job id arrives only with the final result, and status says so. Home's running rows use the same reader, so "Phase not reported" gives way to the phase.
  - Status accepts a wait. The server holds a request for up to 25 seconds in an async route, so a waiter holds no worker thread. It opens a short database session per check, as the event stream already does (`mission_events.py:78-96`), and holds no connection while waiting. The MCP action gains `wait_seconds`, default 0 and at most 300, and repeats server waits itself inside one tool call. While it waits it sends a progress notice every 20 seconds to a host that asked for them. By default a wait returns only on a final state or when the time is up; `until: "change"` returns on a phase change as well. The status action's description and the answer to a submit both tell the agent to wait this way and not poll. A host that cuts calls sooner sets `TRACELAB_MAX_WAIT_SECONDS`, and the package never waits longer than that.
  - `mission.queued` fires once: the route-level emits at submit and update, which repeat the service's own, are removed.
- **Limits:** status will show a long silence as it is. Started and completed events for worker-run missions are left as they are; waiting replaces watching for them.
- **What the hosts allow (checked 2026-12-31):**
  - Claude Code's documentation gives a tool call on a local server about 28 hours, ends it after 30 minutes with no response or progress, and moves a call that passes two minutes into the background. A server reached over HTTP is cut at 60 seconds per request unless its timeout is raised. The Aquex hub is connected on this machine as a local server with no timeout set.
  - The MCP SDK's own default for a client is 60 seconds, and progress does not extend it unless the client asked (read from the installed SDK, 1.32.1).
  - Codex's documented default is 60 seconds per tool call, adjustable per server. That figure came through a page summary and was not read word for word.
- **UNVERIFIED-ASSUMPTION:** that the Aquex hub's hop to the TraceLab package lets a call run longer than the SDK's 60 seconds. The hub is another project's code, and neither it nor its configuration was read. It cannot be measured inside this mission either: on this machine the hub runs the globally installed package, which is 2.1.2 today (process list, 2026-12-31), and the wait ships in 3.0.0. This mission measures a directly connected client. The hub's hop is measured once this machine runs 3.0.0 (see S69-LEAN), with waits of 50, 120 and 300 seconds, and the skills recommend the longest that survived. If nothing over 60 seconds survives there, the hub is asked to raise its limit and this route's target is restated here.
- **Also (follow-up #494, the October incident's tail):** it asks for a check of the worker's receipt acknowledgements. TraceLab's stored mission logs hold five "Completion receipt unacknowledged" lines, in five missions, all from 2026-08-20 and 21, and none since. Whether the worker still writes that line was not checked, so the mission says how an unacknowledged receipt would show on TraceLab's side today, and counts them.
- **Done when:** a test replays log batches from a real mission and status moves through its phases; 20 waits at once against a pool of 15 connections all return; through the MCP client connected directly, a 300-second wait on a running mission is one tool call, and a real mission on production that runs for up to 25 minutes is followed to completion in 5 tool calls or fewer, counted by S69-READS; one submit produces one queued event; the count of unacknowledged receipts since 2026-10-01 is written here with how it was taken.
- **Tell DeepSearch:** TraceLab now reads `phase` from log messages and would show a numeric progress value sent inside the message.

### S69-LEAN — Small answers by default, released as 3.0.0

- **Change:**
  - `GET /missions` stops returning report text, protocol and run metadata, and returns the run's delivery label, read in SQL from the same three places, in the same order, as the page reads it (`MissionQuality.tsx:11-24`). `include=results` restores the old shape. No list reader, web or package, uses the three fields (`index.ts:1960-2013`; `useMissions.ts:38`; `ProjectResources.tsx:37`).
  - Mission detail gains a light form that the web page and the new package ask for: the result text and a fixed summary of what the page shows (status and times, phase, the quality record, the scope audit, the timeline). The page fetches the full protocol only when the person exports it. The default is unchanged.
  - MCP package 3.0.0: every list, search, preview and snapshot action returns a compact form by default, with `detail: "full"` for the rest. The same rows come back; each row is smaller. A compact row keeps what a caller needs to choose what to read next (ids, name or title, status, source, dates and counts) and cuts long text to about its first 160 characters, giving the full length. Compact answers are printed without indentation. The exact cut is set by measuring against the 8,000-character target: if a row does not fit, the excerpt shortens and the target holds. An evidence row therefore carries the start of its claim, not all of it; `detail: "full"` and a read of the single entry return everything, unchanged (decision #640, in the table of decisions this plan touches). Contract preview returns the summary unless asked.
  - One size budget where every tool result passes, errors and uploads included (`index.ts:2790-2868`): a list or preview answer over 40,000 characters is replaced by its size and the narrower call. Content actions return up to the budget and say how to get the rest.
- **Rule for this arc:** a server default does not change under an older package; new defaults arrive with a package major. The mission list is the one exception, because nothing reads what is removed.
- **Release:** 3.0.0 carries this mission's changes, those of S69-WHO, S69-READS, S69-INBOX and S69-PROGRESS, and the move of the package's own input checks to the schema library's current interface, which rewords input errors (the library itself moved in 2.2.2, decision #685; follow-up #515, which also asks whether 3.0.0 raises the Node minimum). Aquex hub and Meridian are told the version and what changed.
- **When it reaches Derek's own sessions:** those sessions get TraceLab through the Aquex hub. On this machine the hub runs the globally installed package, 2.1.2 today (process list, 2026-12-31; the hub's own configuration was not read). None of the package's changes (the wait, the small answers, the client name) reach those sessions until that install is 3.0.0 and the hub has started again. That changes what every project's sessions on this machine receive at once, so the install is updated on Derek's yes at the time, after the hub and Meridian have been told what changed. No build session restarts the hub, because other sessions share it: Derek restarts it, or it picks the new version up at its next start. **UNVERIFIED-ASSUMPTION:** that updating the install and a fresh start of the hub is all it takes. If the hub holds a version of its own, the move is the hub's to make and TraceLab asks for it. A dated follow-up, seven days after the release, lists which versions are still calling and records the long wait measured through the hub (see S69-PROGRESS).
- **Done when:** a test walks every list, search, preview and snapshot action named in the parity manifest and holds each default answer to 8,000 characters on fixture data; measured through the MCP client on production data at the package's default of 20 rows, the project list, mission list, evidence list, contract preview and Home snapshot are each 8,000 characters or fewer; in the request logs the mission list response is under 200 KB, and the mission page's is under 150 KB for a report of December's average length (about 40,000 characters); `scripts/mcp_parity_audit.mjs` and `scripts/mcp_argument_parity.mjs` pass; the mission browser specs pass; 3.0.0 is on the registry and the clean-install smoke passes.

### S69-QUIET — The mission page shows what exists

- **Why here:** this is the page the person uses, and every change is a removal or a re-arrangement that needs nothing from later sprints.
- **Change, a running mission:** phase, elapsed time, time of last activity and the logs. The lines "Step progress unknown" and "Percentage unknown" go. The "Recent activity" panel shows only when it has events. The contract preview shows only on drafts, where it is used. "Cancel run" stays in the header; "Delete" moves to the first tab, whatever its label for that status (Plan, Progress or Details).
- **Change, a completed mission:** it still opens on results (decision #627). The "Run progress" panel and its "unknown" lines do not show on a finished run; its logs stay. The header becomes two lines: status, id, project and date on one; the title with Re-run and Promote to Document on the other. View relationships and Delete move to the first tab. The raw quality record stays as it is, closed until opened.
- **Not changed:** the quality text on the Results tab (S70-CHECKED replaces it); the scope note, which stays as decision #598 set it; the missions card grid; every route.
- **What has to follow:** the browser spec that opens the contract preview on a finished mission moves those steps to a draft (`authored-scope.spec.ts:75-85`). `mission-protocol.spec.ts:65`, `mission-run.test.tsx:36` and `rbook/contracts/mission-authoring-contract.md:136-138` describe lines this removes, and are updated with it.
- **Done when:** in the browser specs a completed mission's page contains none of "Phase unknown", "Step progress unknown", "Percentage unknown", an empty "Recent activity" panel or "Contract preview"; a running mission shows its phase; the report starts within 620 px on the quality-warning fixture at 1440×900; accessibility checks pass in both themes and there is no sideways scroll at phone width; after deploy the production smoke passes.

### S69-PLACES — Five places in the sidebar

- **Approved:** Derek said yes on 2027-01-01 (decisions #662 and #667). Whether decision #45 is retired, and the answer to his collections-versus-reports question, were not part of that yes. He answered both later the same day (Question 5, decision #671), and neither changes this mission.
- **Change:** the sidebar shows Home, Librarian, Missions, Reports and Projects, then Admin, with no group labels. Documents, Evidence, Collections, Relationships and Saved searches leave it. Documents, Evidence and Collections remain tabs inside each project, and every page stays reachable from search and by its address. Search and the toolbar title are built from the sidebar's own list today (`CommandPalette.tsx:69`, `AppShell.tsx:31-32,74`), so that list is split in two: what the sidebar shows, and everything search can reach. A toggle on the Settings page, "Show every destination in the sidebar", brings the other five back. It is kept per browser and account, the way the theme choice is (`ThemeContext`).
- **Limits:** no page, route or data is removed. No sidebar counts, and the dot on Missions stays (decision #627).
- **Done when:** the sidebar has five entries outside Admin; search still finds all ten destinations and each page shows its title; the route tests pass for every former destination; the setting restores all ten; accessibility checks pass in both themes.

### Closing Sprint 69

Sprint 69 may be where the arc stops, so it closes as a whole:

- every Sprint 69 row of "How we will know it worked" is re-measured and written here as outcome;
- the entries in the audit exceptions file are listed with their reasons and re-check dates;
- the seven-day follow-up on package versions is recorded as a dated follow-up, along with the hub measurement it carries;
- the date S69-READS began counting is written here, because the stop rule's four baseline weeks and Sprint 70's two counted weeks both run from it;
- Sprint 71, the look work, is re-planned from the app as this sprint leaves it and put to Derek as a block. It is the next sprint in running order, not Sprint 70 (decisions #672 and #673).

---

## Sprint 71 — How it reads (runs second, ahead of Sprint 70)

**Outcome:** the web app uses current design tokens under a licence that fits the repository, and one screen shows how the app should read, for Derek to judge before anything else is restyled. Three missions, in this order. Derek pulled this work ahead of Sprint 70 on 2027-01-01 (decision #672): it runs in the wait for Sprint 70's two counted weeks and depends on nothing in Sprint 70. The sprint keeps its number and its missions keep their ids (decision #673). Re-planned at Sprint 69's close, from the app as that sprint leaves it, and approved by Derek as a block before it starts.

### S71-SEE — Before pictures of every page

- **Change:** extend the existing fixed-fixture captures (`frontend/tests/e2e/density.spec.ts` covers nine pages) to every route page, in both themes at desktop and phone widths, with fixtures shaped like production. Run Stage1 on the result for token drift and accessibility findings.
- **Also for S71-READ:** the fixtures carry the text a real page has to handle: a report of December's average length with headings, lists, a wide table and block quotes; long ids and URLs; a title that wraps; empty and one-line states. These captures are the before pictures Derek's judgment is made against. They are taken after Sprint 69, so they show the mission page and the sidebar as that sprint leaves them.
- **Done when:** a committed text receipt names each route page, what is on it and the Stage1 counts. The images stay outside the repository, which removed its screenshots in PR #440.

### S71-TOKENS — Current design tokens

- **Change:** replace the two vendored 0.1.0 packages with the published `@oods/tokens` 0.26.1, which also ends the non-commercial licence inside an MIT repository. Map the app's 29 colour aliases onto the new names. Remove the one import of `@oods/tw-variants` (`frontend/tailwind.config.ts:3`): the app uses none of the variants or base rules it adds, only two attributes it sets on the page body (`AppShell.tsx:77`). Update the notice file.
- **Limits:** body text stays 16 px and small text 14 px (decision #629). Spacing, type and radius are not touched here, so that the swap can be checked on colour values alone; type is S71-READ's. Tailwind stays on 3. No theme is added. The mission also lists the text scale the new package carries, so that S71-READ starts from what the design system offers: the installed 0.1.0 has seven steps, and what 0.26.1 holds has not been read.
- **UNVERIFIED-ASSUMPTION:** that everything the app takes from the old package has a counterpart in 0.26.1. The mission lists each before changing anything: the 29 aliases, the stylesheet import (`_app.tsx:5`), the brand-and-theme selectors the theme code depends on (`_document.tsx:8`) and the 14 theme variables that `globals.css` uses directly. A missing counterpart keeps its current value and is reported to Forge.
- **Done when:** no vendored tarball remains; S71-SEE's captures are repeated, the differences are limited to colour values Foundry changed, and the receipt lists each changed colour with its old and new value; the contrast and accessibility specs pass in both themes.
- **Tell Forge:** TraceLab now uses the published token package.

### S71-READ — One screen that reads well, for Derek to judge

- **Why:** Derek, 2027-01-01 (decision #665): "the overall fit and finish is pretty loose, mostly typography and information heirarchy, make sure it reads well and is well organized, easy to scan on the page. There is very little in terms of graphics or images, so we need to be quite competent with our text handling."
- **Where it starts from:** the last row of "The screen" above. In short: two thirds of the places that set a text size use the small one, only three places choose a line height (everywhere else it is the framework's default for the size), report text has no line-length limit, and the design system's text scale is installed and unused. Those are counts of the source. No page was looked at on production for this.
- **Order:** after S71-SEE and S71-TOKENS, so the before pictures exist and the screen is built on the current tokens. No other page is restyled before Derek has judged this one. The page is the one S69-QUIET has just changed: nothing that mission removed comes back, and the report starts no lower than it left it.
- **Change, the rules first:** a short written type scale, taken from the token package's text scale where it fits: page title, section heading, body, small text and data (ids, counts, code), each with its size, weight and line height; a line length for long text; and rules for what the app is mostly made of: long ids and URLs (where they wrap, where they are cut and how the full value is reached), quotes, lists, tables wider than the column, numbers in columns, dates and upper-case labels. With them, a hierarchy rule for a page: one thing is primary, what supports it is secondary, and metadata is quiet and in one place.
- **Change, one screen:** the rules are applied to the completed mission's page with its report, which is the page the person opens to read and the longest text in the app. It is generated from Foundry, as Question 4 said. If the generator cannot carry the type rules, the screen is built by hand on the same tokens and the gap is reported to Forge: the Sprint 50 attempt at generated screens cost five of eight sessions (learning #163). Both themes, at desktop and phone widths.
- **Limits:** no new typeface unless the scale calls for one and Derek agrees. No illustration or imagery: the text does the work. Body text no smaller than 16 px and no text smaller than 14 px (decision #629), unless Derek's judgment changes that. Home's blocks and the missions card grid stay as he set them.
- **Done when:** the scale and the rules are written in a contract under `rbook/contracts/`; on the screen every text element takes its size, weight and line height from the scale, with no one-off value; report text holds the scale's line length at 1440 px and nothing scrolls sideways at phone width; the report starts no lower than S69-QUIET left it, within 620 px on the quality-warning fixture; the accessibility and contrast specs pass in both themes; S71-SEE's captures of the page, before and after, are put in front of Derek; and his judgment is recorded as his decision. The other pages are planned from that decision, in Sprint 72 or the next arc.
- **Tell Forge:** what the generator could and could not carry.

### Closing Sprint 71

S71-READ's row of "How we will know it worked" is re-measured and written here as outcome, with the colours S71-TOKENS changed. Derek's judgment of the screen is written here with its decision number, and what it opens for the other pages is planned into Sprint 72 or named for the next arc. If his judgment is still open when Sprint 70 is due, the screen and Sprint 70's re-plan are put to him together, and this sprint closes when his judgment is recorded.

---

## Sprint 70 — Answers you can check (runs third, after Sprint 71)

**Outcome:** an answer quotes its source and the quote is checked; the ledger can be searched by meaning; a mission says in numbers how far it was checked. Four missions, in this order. It runs after Sprint 71, the look work (decision #672), and its entry rule is unchanged: two counted weeks of read data, unless Derek opens it sooner. Re-planned at open from Sprint 69's numbers and approved by Derek then. Its two screen changes, S70-CHECKED's line of counts and card label and S70-ASK's marked quote, are set in the written type scale if Derek has approved it by then. If his judgment of the Sprint 71 screen is still open when this sprint is due, the screen and this re-plan are put to him together; this sprint does not wait for it. The re-plan also names how each access rule is proved on production; a temporary member for that needs a new yes. Derek is asked once at the re-plan whether the legal prospect he mentioned on 2027-01-01 has replied (decision #664); if it has, the private-mode measurement under Held moves to the front of this sprint.

### S70-ASK — Quotes that are checked, across projects

- **Change:**
  - Ask gets a quoted answer format, chosen by a parameter in the shared pipeline. `POST /search` and its prompt are unchanged. The quoted format neither reads nor writes either layer of the answer cache: both would hand it unquoted answers, and hand its answers to unquoted calls.
  - Ask accepts one project, several, or everything the caller may read. This mission covers documents; ledger claims join in S70-KNOW.
  - The model returns each statement with the exact words it relies on. The server confirms each quote is in the source text with whitespace collapsed. A statement whose quote is not found is dropped; if none survive, the answer is the existing refusal.
  - Each citation returns the quote, the document, the date the document was stored and a link. The link keeps its chunk address, which report citations and about a dozen test files share, and adds the quote. It opens the cited chunk, as today, with the quoted words marked in the chunk's plain text, matched with whitespace collapsed; the full-text tab renders Markdown, where a quote taken from raw text cannot be matched reliably. When the chunk or the quote is no longer there, the page says so.
  - An owner-only retrieval switch (multi-layer or plain) so the benchmark can compare answers, not just retrieval. The switch is part of the retrieval cache's key.
  - The benchmark records time per stage: retrieval, model, checking.
- **Limits:** people only, metered per paid call, five document passages read, the existing answer budgets, as today. The Librarian's "Ask the documents" uses the same service and keeps working; its citation check accepts chunk ids, which is what this mission returns.
- **Done when,** on the benchmark against the post-repair baseline, with each limit widened by the recorded noise: every citation shown has a verified quote; no more than 3 answerable questions lose a correct answer; wrong refusals are at most baseline plus 2; cited text supports the claim no less often than baseline; median time is at most 25% above baseline and the stage table is in this document. One question is answered from two projects. The alternate-caller sweep passes through the mounted app: signed-in and key callers, access control on and off, person and service, and a member who cannot read a project gets none of its passages. A browser spec follows a citation link to the marked words. On production a caller who is not the owner is refused the retrieval switch. The Librarian's browser specs pass.

### S70-CLAIMS — The ledger tells claims from table rows

- **Change:** each worker entry gets a class, claim or extract (a table row or a block with no sentence), as a column the server derives at intake. Existing rows are back-filled in SQL, so no row's modified time changes. Evidence list and search accept a class filter and return the count of each class. No server default changes: an unfiltered call returns every row, in the same order, with the same fields (decisions #624 and #640). The Librarian's evidence tool and promotion are untouched, as are Sprint 67's display clean-up and the raw text.
- **Limits:** the delivery replay check hashes every field of every item (`evidence_ledger.py:606-628`), and a changed hash is refused as a conflict. Nothing is added to the payload, and a test replays a batch delivered before this change and gets the same answer.
- **Done when:** that test passes; through the MCP client a project with a mission lists its claims in one compact page with the filter; production counts 8,289 or more table rows as extracts; nothing is deleted.
- **Tell DeepSearch:** what was observed (801-character average, 8,289 table rows).

### S70-KNOW — The ledger becomes searchable by meaning

- **Indexed set:** every claim an agent captured, and worker claims whose disposition is supporting or contradicting. Rejected, background and extract rows stay keyword-only. At most about 37,000 entries today.
- **Change, the index:** an embedding state on each ledger entry, drained by the scheduler the app already runs (`reconciler_scheduler.py`); the back-fill is the same drain. The drain runs after the scheduler has recorded its own state, takes a bounded batch per tick and keeps its failures out of the reconciler's counts, so a long back-fill cannot fail the post-deploy smoke, which checks that state. Capture makes no provider call. The vectors live in their own Qdrant collection at the small model's 1,536 dimensions.
- **Change, search:** ledger search gains a ranking mode, chosen by a parameter. The default stays today's keyword search, with its paging and its exact total, and the function the Librarian's evidence tool calls stays keyword. The 3.1 package and the skills ask for the new mode. In it:
  - the answer is one ranked page of at most 50 entries, merged from keyword and meaning in the application; there are no further pages, `total` is the number returned, and the response names the ranking used;
  - the project, session, mission, disposition, tag, date and source filters go into the vector query. The report and document filters cannot: they are SQL over source rows and report text, and need a project. They are applied on the re-read, which can leave the page short, and the response says how many hits that removed;
  - a hit found by meaning alone must pass a minimum similarity, set from the benchmark, so that "returned at least one result" still means something to the stop rule;
  - every hit is re-read through the normal access filter;
  - `project_id`, required today, may be left out, and the search then covers every project the caller may read. Claims of deleted projects are excluded for every caller, the owner and administrators included; nothing does that today when no project is named;
  - if the provider or the collection fails, the call answers by keyword, says so in the response and logs an error;
  - rejected entries are never returned.
- **Change, ask:** ask gains up to five ledger claims as a second source. A claim citation returns the entry, its disposition, its source URL and a quote checked against the entry's snippet. Rejected entries are never used.
- **Access:** the vector query is limited to the caller's readable projects before it runs, and rows are re-read through the normal access filter afterwards, as the ledger contract requires of list and search (decision #338). An empty scope returns nothing before any provider call (learning #133).
- **Limits:** the Librarian's answer mode stays documents-only until its citation check accepts entry ids. The existing outbox table belongs to DeepSearch's deliveries and is not used.
- **Cost:** under 15 million tokens of the small model, about $0.30 at the $0.02 per million the repository records, and about 225 MB of vectors. The mission reads the cluster's usage first and stops to ask if the new collection would not fit what is free.
- **Way back:** drop the collection and clear the state column; search falls back to keyword when the collection is absent.
- **Done when:** no entry of the indexed set is without a vector, compared against the collection; of the benchmark's ledger-only questions that keyword search misses, at least half find their claim in the top 5; the similarity floor's value is written here, with the share of the benchmark's unanswerable questions that still get a claim back by meaning alone; with claims added, ask still meets S70-ASK's limits on lost answers, wrong refusals and time; the alternate-caller sweep passes, and a caller without access to a project gets none of its claims; a test shows capture makes no provider call.

### S70-CHECKED — A mission says how far it was checked, in numbers; released as 3.1.0

- **Change:** the server reads the quality record with a typed reader and returns its counts in mission status, results and the list, through REST and MCP: the delivery label, claims cited, cited URLs with and without a readable body, sampled, supported, contradicted, hallucinated and dead references. The reader looks where the page looks today, in the same order: run metadata first, then the protocol's copy, with the label from three places (`MissionQuality.tsx:11-24`). The list extracts the counts in SQL and does not load the protocol. Keys the reader does not know are kept and returned raw. On the Results tab one line replaces the quality sentences: the label, then the counts, stated as a sample. Each mission card shows the label.
- **Limits (decision #635):** counts are shown as counts. No accuracy figure is derived from them. The line says the check was sampled. The raw record stays one click away.
- **Release:** 3.1.0 carries this sprint's MCP changes, with the same rollout step as 3.0.0. This machine moves to it only once the stop rule's four baseline weeks are counted, so ranking by meaning stays out of the baseline.
- **Done when:** through the MCP client a December mission returns its counts in under 1,000 characters and they equal the stored record; a record with an unknown version returns raw with a flag; in the browser spec the report starts within 520 px of the top on the quality-warning fixture, a number restated at this sprint's re-plan against the page as Sprint 71 leaves it; 3.1.0 is on the registry and the clean-install smoke passes.
- **Ask DeepSearch:** per-claim verdicts would let TraceLab mark the contradicted claim itself, and readable sources would raise what can be checked at all. Verdicts cannot ride the current evidence delivery, whose body rejects extra fields. This goes to DeepSearch as a request with the numbers. Nothing here waits on it.

### Closing Sprint 70

Re-run the benchmark and write the numbers here. If plain retrieval beats the multi-layer path for ask by more than the benchmark's recorded noise, Derek is asked whether ask should use it: decision #324 was his, and its remedy was about the search page's default, so this is a new call. Nothing is removed either way. The embedding model is recorded the same way. The March index is left alone unless the numbers say to adopt it; deleting it is Derek's call, made only after confirming nothing reads it. Correct the documents that still say the large model is live.

---

## Sprint 72 — One kit (runs last, after Sprint 70)

**Outcome:** agents are told when to use TraceLab, in the same way as the other tools, and decisions and evidence point at each other. Two missions so far, planned as Sprint 71 and keeping the ids they were given (decision #673); whatever Derek's judgment of the Sprint 71 screen opens for the other pages is planned here or in the next arc. Re-planned at open and approved by Derek then.

### S71-SKILLS — Skills that say when to use TraceLab

- **Why:** Meridian's research on packaging several agent tools (mission MER-20261225-BUNDLES) recommends one small plugin per tool with task-named skills and short routing text, and found context size is the cost that matters.
- **Change:** a Claude Code plugin and a Codex plugin in this repository, following the layout of the Reasonbook 4.20 plugin installed on this machine (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `skills/<name>/`). Three skills: check what we already know; capture evidence while researching, including findings from a Stage1 run and the record reference; run a research mission and wait for it with `wait_seconds`. A routing paragraph in the MCP server's `instructions`. The plugin carries skills and text; its server entry is optional, because where the Aquex hub already serves TraceLab a second entry would load the tools twice. The manifest format is confirmed against current Claude Code and Codex documentation before it is written.
- **Done when:** the plugin installs from this repository on a clean profile; given only "research X for project Y", an agent makes a recall call before it submits, captures evidence and waits without polling, and the transcript is in the receipt; each skill is under 80 lines.
- **Needs Derek's yes at the time:** installing it at user level. The install waits until S69-READS has counted four weeks, so the stop rule has its baseline. The rule's four test weeks start once the skills are installed and this machine's package has ranking by meaning (3.1.0 or later), whichever comes later; a test run on keyword search could end the ledger work wrongly.
- **Tell Meridian:** the skills exist and can be named in the ecosystem bundle.

### S71-RECORD — Evidence and decisions point at each other; released as 3.2.0

- **Change:** evidence capture, notes and briefs accept a record reference (a Reasonbook address with a decision, mission or session id), stored as text and indexed; evidence can be listed by it. The skills tell agents to cite evidence in a decision by its canonical TraceLab link, which Reasonbook's evidence field accepts today. TraceLab neither reads nor writes Reasonbook's database (decision #609), and nothing is needed from Reasonbook.
- **Limits:** the reference joins the delivery replay hash only when it is set, so batches delivered before it still replay.
- **Why now:** 47 evidence sessions in the last 60 days already use Reasonbook session ids as their key.
- **Release:** 3.2.0 carries this sprint's MCP changes, with the same rollout step.
- **Done when:** through the MCP client, a capture with a reference is returned by a list on that reference; the replay test from S70-CLAIMS still passes; 3.2.0 is on the registry and the clean-install smoke passes.
- **Tell Reasonbook:** the reference format.

### Closing Sprint 72

Every row of "How we will know it worked" is re-measured and written here as outcome. The stop rule's four-week check is recorded as a dated follow-up.

---

## Held: not planned, and what would open each

**For a legal or private-deployment prospect** (opens when Derek names one; on 2027-01-01 he said there is "one possible legal prospect" who has not replied, so it stays held and he is asked again at Sprint 70's re-plan, decision #664):

- A review record on claims: accepted, corrected or flagged, with who and when, append-only. Derek's September rule against a review concept was about the interface then; a claim record would need his yes.
- Page numbers in citations. Stored text has none; PDFs would be parsed again, and whether original files survive a redeploy has not been checked.
- A mode that reads every document in a set and reports a per-document finding. Top-five retrieval cannot answer "find every clause that…".
- Private mode, measured: a Compose profile with local embedding and answer models, run with outbound network blocked, and the benchmark run on it. Calls that leave the server today: OpenAI (embeddings and answers), DeepSeek (the Librarian), Qdrant Cloud, Resend, OpenAlex and Semantic Scholar, and DeepSearch with its own web sources.
- An exportable audit trail and retention controls.
- Already built toward it by this arc: checked quotes, passage links, check counts and attribution.

**For an organisation** (opens when there is one):

- Project-level sharing, Space-wide ask and Home, notification preferences including text messages, a hosted endpoint with one-click sign-in, and connectors only if the organisation asks.
- Already built toward it: access control and Spaces exist; this arc adds attribution, ask across everything a person may read, the record reference and the skills.

**A restyle of every page, or Foundry-generated screens throughout.** Opened in part on 2027-01-01: Derek wants the look changed, starting with typography and information hierarchy (decision #665), so Sprint 71, which runs straight after Sprint 69 (decision #672), carries one screen for him to judge (S71-READ). What stays held is everything after that screen: the other pages, and generated screens as the way to build them. The published generator reads a consumer's own objects from the folder named by `OODS_OBJECTS_DIR`, TraceLab's seven objects exist in Forge at 0.1.0 alpha, and the Sprint 50 attempt cost five of eight sessions (learning #163). It opens when Derek has judged the one screen, and what he opens is planned into Sprint 72 or the next arc.

**A smaller core toolset for the MCP package.** It would roughly halve the 28,334 characters of tool definitions for a client that loads them up front. Derek's own sessions get TraceLab through the Aquex hub with definitions deferred, so it would change nothing here. It opens when such a client is in use.

**Seen and left alone for now:**

- Home's three appearances of one mission. Home is Derek's September design and was opened 4 times in the week.
- The Evidence page's eight filters ahead of its content.
- The project overview's Chunks and Tokens tiles.
- A two-pane reader for results beside their sources.
- The answer cache on the search route, which holds 3 entries.
- Upstream source links on citations into our own mission reports.
- Started and completed events for worker-run missions.

---

## How the tools fit together

| Tool | Today | This arc adds | What we tell it |
| --- | --- | --- | --- |
| Reasonbook | Agents already use its session ids as evidence keys | A record reference on evidence, and a convention for citing evidence from a decision (S71-RECORD) | The reference format |
| OODS Foundry and Forge | Tokens from a September snapshot, used for colour only: its text scale is installed and unused; seven objects in Forge, unused | The published token package (S71-TOKENS); one screen set from its text scale, generated from Foundry if the generator can carry the rules (S71-READ) | That TraceLab uses the published package; what the generator could and could not carry |
| Stage1 | Not used on TraceLab | Before-and-after captures of TraceLab itself (S71-SEE, S71-TOKENS, S71-READ); a skill line for filing Stage1 findings as evidence | Nothing needed |
| Meridian | Reported eight items; wrote the bundle research | The eight items (Sprint 69); skills to bundle (S71-SKILLS) | Which mission takes each item; when the skills exist |
| DeepSearch | Sends phases in logs and counts in the quality record | TraceLab reads both (S69-PROGRESS, S70-CHECKED) | A request with the numbers: readable sources, per-claim verdicts, claim-sized units, progress inside log messages |
| Aquex hub | Runs this machine's globally installed MCP package, 2.1.2 today | — | Each new version and what changed in it; once it launches 3.0.0, what a long tool call on its hop measured, with a request to raise the limit if it is 60 seconds |

---

## Interfaces this arc touches

| Surface | Change | Compatibility |
| --- | --- | --- |
| REST `GET /missions` | Results and run metadata leave the list | `include=results` restores them; no known reader uses them |
| REST mission detail and status | A light form; phase, last activity, warnings, elapsed; optional wait; typed check counts | Additive; defaults unchanged |
| REST evidence | Entry class and a class filter; a ranking mode, in which `project_id` is optional; record reference | Defaults unchanged, including keyword ranking, paging and the exact total; the delivery payload and its replay hash are unchanged except a reference when set |
| REST ask | Several projects or all; quoted format; a flag for administrators that skips the caches, and a field that says an answer came from one | `project_id` keeps working; `POST /search` unchanged |
| REST health | One informational boolean for index completeness | Additive; no counts; readiness unchanged |
| MCP package | 2.2.2 (patched), 3.0.0 at Sprint 69 (compact defaults), 3.1.0 at Sprint 70, 3.2.0 at Sprint 72 | Only 3.0.0 breaks |
| Database | Nullable columns and new tables only; one Alembic migration per mission that needs one, applied to production before the mission closes | No column or table is dropped |
| Contracts to update | `rbook/contracts/mission-authoring-contract.md`, `evidence-ledger-contract.md`, `mission-log-delivery-contract.md`, `admin-observability.md`, `home-api.md` (it says a missing phase stays empty, and still describes an attention queue that was removed), `mcp-parity-manifest.json`, `oods-object-model.json` and `.md` (its test fails on any unmapped field) | |

**Standing rules that apply throughout:**

- A deployed change is done only after the production build, the deploy and a route-level check against production, with its migration applied there first (decision #321).
- A published package is smoke-tested by installing the published artifact in a clean directory, and a new environment variable is verified in the deployed environment (agents.md, DoD-1 and DoD-2).
- Each mission gets an adversarial review before it closes, and nobody runs `ruff format` (decision #311).
- Anything that changes who can read what passes the alternate-caller sweep through the mounted app (decision #402).
- The MCP never deletes (decision #454), and MCP changes are proved through the MCP client.
- Access control changes are additive and lock no one out (constraint c:3).
- Tests never reach production's vector store (learning #256, decision #577).
- Email addresses are redacted from a receipt before it is staged, and both receipt checks then run on the staged files before commit (learning #315). This plan adds one rule of its own: receipts name keys by id, never by name.
- Work in another project's repository needs Derek's permission; messages do not (constraint c:10).

## Alternatives considered

| Alternative | Why not |
| --- | --- |
| Sprint 69 alone, then a month of read data | Not an alternative any more: it is what approving Sprint 69 gives. Sprint 70 opens after at least two counted weeks unless Derek opens it sooner, he can wait the full month, and it is decided from those numbers |
| Spend Sprint 70 in DeepSearch on per-claim verdicts and readable sources | It may well do more for "research you can check" than quote checking. It is another project's repository, so it goes to DeepSearch as a request at Sprint 69's open (Opening step 4) and is put to Derek as a choice at Sprint 70's open, with Sprint 69's numbers |
| Lead with a visual rebuild on Foundry | The app's heavy use is watching missions, and its worst faults there are a 27 MB response and panels that say "unknown", so showing less comes first. On 2027-01-01 Derek asked for the look to change as well; it follows straight after Sprint 69, as one judged screen in Sprint 71, not as a rebuild |
| A product push: hosted endpoint, one-click sign-in, marketing | Nobody new is in the accounts that exist today, and the outside review in the 2026-09-24 planning conversation recommended keeping it internal unless narrowed hard |
| Go to the legal market first with a private deployment | No named prospect: one possible, who had not replied by 2027-01-01 (decision #664). The accuracy work it needs is the same work our own use needs, so that comes first |
| Rebuild the index from scratch | It would change every chunk id and break collections, saved citations and graph links. Repair reaches the same counts |
| Embed the whole ledger | 34,122 background rows and 8,289 table rows would double the index with material nobody should be answered from |
| Make claims the default in evidence lists | Existing callers would silently lose rows, which decision #624 ruled out for reports. A filter and a count do the job |
| Fold TraceLab into Reasonbook | Different shapes and scales: a hosted store with 73,300 evidence rows and vector search against a local decision record. Link them and package them together instead |

## Dependencies, permissions and spend

- **DeepSearch, Forge, Meridian, Reasonbook, Aquex hub:** told or asked, as the table above says. No mission waits on any of them. One outcome needs a step outside the repository: the package's changes reach Derek's own sessions when this machine's installed package is updated, on his yes, and the hub has started again (see S69-LEAN).
- **npm:** four package releases; Derek runs each final publish step when npm asks for his one-time code.
- **OpenAI:** everything stays inside the $40 monthly limit Derek set in October (decision #643); no increase is asked for. Sprint 69's own use is about $5: four benchmark runs at about $1.25 (two for noise, one after S69-INDEX, one after S69-CORPUS), and a few cents of embeddings for the repair. A fifth run needs a new yes. The arc's is about $15, held to $8 in any calendar month. December's recorded answer spend was about $0.62. What else bills to that OpenAI organisation is not visible from TraceLab, so a benchmark run stops at the first quota error.
- **DeepSearch runs:** up to two per sprint to prove behaviour on production, against the 92 run in December. What a run costs is not recorded anywhere this review could read; December's averaged 2.56 million tokens each.
- **Derek's time:** the answers he gave on 2027-01-01, to all six questions; an approval at each later sprint's open, Sprint 71 first; four publish steps; a yes on the repair's dry run before it writes; a yes each time this machine's package moves to a new release; one look at the OpenAI billing page (the open line of follow-up #494); a yes for the user-level skills install; and, in Sprint 71, his judgment of one screen.

## Carry-forward dispositions

| Item | Disposition |
| --- | --- |
| Follow-up #490, build-tool advisories | S69-PATCH-WEB |
| Follow-up #495, pytest cap | S69-PATCH-API |
| Follow-up #494, October incident tail | Receipts: S69-PROGRESS. OpenAI balance and refund: waits on Derek's look at the billing page. Mail items: stay carried, not in this arc |
| Decision #642, Report versus Collection | Answered by Derek on 2027-01-01 (decision #671): a report is something written and a collection is a saved set of passages |
| Decision #642, Plan-a-mission simplification | Unchanged: "Plan a mission" keeps opening drafting |
| Decision #642, notification preferences; decision #627, text-message notifications | Held for an organisation: one person receives notifications |
| Decision #642, the Tailwind 4 advisory fix | Replaced by S69-PATCH-WEB's update and override (decision #666) |
| Predecessor Open Question 5, project sharing | Stays deferred; held for an organisation |
| Predecessor Sprint 68, "what people hit at the share-out" | Opening step 1, with Derek's answer to Question 2 (decision #664) |
| Predecessor Sprint 68, DeepSearch's opening | DeepSearch's own work; not carried |
| Meridian 2026-11-14: lint on "without"; export shell; repeated passages | S69-INBOX |
| Meridian 2026-11-14 and 11-21: nothing while running; doubled queued event | S69-PROGRESS |
| Meridian 2026-11-21: 20,000-character preview; 229,000-character evidence list | S69-LEAN, S70-CLAIMS |
| Meridian 2026-11-21: three relevant sources the reports did not retrieve, and two caveats they left out of sources they cited | DeepSearch's research recall, passed on to it; they become S69-BENCH cases where the sources are in our corpus |

---

## Open Questions for Derek

Add to this list rather than resolving items silently. Sprint 69's approval and Questions 1 to 4 were answered on 2027-01-01; Derek's message is stored word for word with decisions #661 to #663. Questions 5 and 6 were answered later the same day, in a second message stored word for word with decisions #671 and #672. Nothing is open.

**Approval.** *Answered: Sprint 69 is approved* (decision #661). Derek: "yes approved". Approving it also changed one thing he decided in October: the two build-tool advisories are cleared by an update and one override, not by the move to Tailwind 4 he chose then (decision #666 replaces #642). A patched release now exists on the line the app already uses, so the migration is no longer needed for that purpose.

1. **May the sidebar show five places?** *Answered: yes* (decision #662; decision #667 replaces #379). Derek: "yes no problem, sounds good actually". As asked: it would keep Home, Librarian, Missions, Reports and Projects, and lose its group labels. Documents, Evidence, Collections, Relationships and Saved searches would leave it; the first three stay inside each project, and all five stay reachable from search. Nothing is deleted and one toggle on the Settings page restores it. Home and the missions card grid stay as you set them. Librarian stays although it had no turns in December, because it is the one place a person asks the corpus a question and Sprint 70 improves what sits behind it. Evidence leaves because it is read inside a project or a mission; the page on its own was loaded once in the logged week. If no, S69-PLACES is dropped. A yes changes your September redesign direction (decision #379) in two places: the group labels, which follow its object categories, go; and Evidence, which it gave a first-class page, keeps the page and loses its sidebar entry. The question put to him in the session was shorter than this one: it left out the two things a yes could also carry, so his yes covers the sidebar only and they are Question 5.
2. **Has anyone outside you asked for TraceLab, or tried it, since October?** *Answered: not officially* (decision #664). Derek: "no not officially, we had one possible legal prospect but have not heard back". The share-out's outcome is written as no outside use, and the legal and private-deployment work stays held; he is asked once at Sprint 70's re-plan whether the prospect replied. As asked: the data shows nobody else using it: since the share-out only your account has signed in, and everything written is yours. It cannot show who asked, or whether an account that was later deleted tried it. Two things rest on your answer. The first is what to write as the share-out's outcome. The second is the legal and private-deployment work: the review found no record of the jobs or contracts that wanted a tool like this. If there is a prospect, the private-mode measurement moves to the front of Sprint 70 and the rest of that Held list is planned after it. If not, it stays held.
3. **May Sprint 69 spend about $5 of OpenAI use, inside your $40 monthly limit, run up to two DeepSearch missions, and use one temporary member account?** *Answered: yes* (decision #663). Derek: "yes, spend and usage approved". The fallbacks written here for a no do not apply. As asked: what a DeepSearch run costs is not recorded anywhere I could read. The account is for the production sign-in check after the backend patch, and for showing that someone who is not an administrator is refused the two new administrator-only features. It is disabled after each use and never deleted. If no to the spend, the benchmark measures retrieval only, which costs cents. If no to the missions, behaviour is proved on missions that already exist. If no to the account, you sign in once after the patch deploys, and the refusals are proved in the test suite only.
4. **Do you want the look itself changed, or is showing less enough?** *Answered: change it, starting with typography and information hierarchy* (decision #665). Derek: "I think the look itself can be changed, the overall fit and finish is pretty loose, mostly typography and information heirarchy, make sure it reads well and is well organized, easy to scan on the page. There is very little in terms of graphics or images, so we need to be quite competent with our text handling." Sprint 71 gains S71-READ: one screen for him to judge before anything else is restyled. As asked: this plan takes things off the screen and swaps in current Foundry tokens; spacing, type and layout stay as Sprint 67 left them. If you want the look changed, Sprint 71 opens with one screen generated from Foundry for you to judge before anything else is restyled. If showing less is enough, Sprint 71 only swaps the tokens. Nothing in Sprint 69 waits on this.
5. **Two things the sidebar question could have carried and did not.** *Answered: yes* (decision #671, which replaces #45). Derek: "yes to both, pull the look work forward"; "both" is this question and Question 6. As asked, with nothing in Sprint 69 waiting on either:
   - Derek's October question about collections versus reports (decision #642, restated in #666) would get this answer: a report is something written, a collection is a saved set of passages, and only reports are in use (no collection has changed since September).
   - The December 2025 decision that Collections are the main way to organise research (decision #45) would be retired: projects and missions are the primary organisation, and Collections stay inside projects and in the MCP.
6. **Should the look work run in the wait after Sprint 69, ahead of Sprint 70?** *Answered: yes* (decision #672). Derek: "yes to both, pull the look work forward". The three look missions now run as Sprint 71, straight after Sprint 69; the skills and record links that had been planned as Sprint 71 became Sprint 72, and nothing was renumbered (decision #673). As asked: Sprint 70 cannot open until S69-READS has counted two full weeks, and no mission is planned for that wait. The three look missions (S71-SEE, S71-TOKENS and S71-READ) depend on nothing in Sprint 70. Running them in the wait would put the screen in front of Derek about a sprint sooner and leave Sprint 71 with the skills, the record links and whatever his judgment opens. S70-CHECKED's line of counts would then be set by the new scale. They would still be re-planned and approved as a block before they start. Nothing in Sprint 69 waits on this; the answer is needed by its close.

---

## Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| A dependency upgrade changes behaviour, or locks the owner out | Three missions, one set each; full suites; sign-in proved on a local stack built from the same image, then on production after deploy, with a rollback ready; production smoke, an upload and a key call proved after deploy |
| The index repair damages production search | Journal and undo, table copy and snapshot first; undo rehearsed; dry run; per document and re-runnable; chunk text and ids change only on rebuilt documents; Derek sees the dry run's totals before anything is written; the benchmark before and after |
| A rebuilt document breaks something that pointed at its chunks | A document is rebuilt only when nothing a person chose points at it; a mission copy's source rows are rewritten by the rule that wrote them; no chunk is deleted while a collection item or insight source points at it; the rest are listed and left |
| Smaller answers break an agent that read the old shape | Breaking defaults arrive only with package 3.0.0; `detail: "full"` and `include=results`; the changelog names each change; a dated follow-up lists which versions still call |
| Moving this machine to a breaking package changes every project's sessions at once | Done on Derek's yes, after the hub and Meridian are told what changed; `detail: "full"` restores the old shapes; the earlier version can be reinstalled |
| A held status request ties up the server, or a host cuts off a long wait | 25-second server cap; no connection held; tested with more waits than the pool has connections; the wait defaults to none and is capped at 300 seconds, and a host that cuts calls sooner sets `TRACELAB_MAX_WAIT_SECONDS` |
| Quote checking drops true statements the model paraphrased | The done rule limits lost answers to 3; the prompt asks for exact words; the refusal path already exists |
| Ask across projects leaks between Spaces | Scope applied before retrieval and again on read; the alternate-caller sweep; the quoted format does not use the cache |
| A new evidence field makes DeepSearch's redelivery fail | Nothing joins the delivery payload except a record reference when set; a replay test of an old batch guards it |
| The benchmark uses up the month's OpenAI limit and stops production answers and embeddings, as the enforced limit did for about a week in October | About $1.25 a run; $8 a month ceiling; stop at the first quota error |
| Removing panels from the mission page hides something Derek reads | Nothing is deleted: logs, the raw record, relationships and Delete stay on the mission's first tab |
| Hiding pages removes something Derek uses | One setting restores them; addresses keep working; the week's logs show one load each |
| The ledger bet fails | The stop rule ends it at a cost of about thirty cents and one mission |
| The look change grows into a rebuild, as the Sprint 50 attempt did | One screen, judged by Derek before any other page changes; the generator is used only if it can carry the type rules; everything after is planned from his judgment |
| Plans two sprints ahead go stale | Sprints 71, 70 and 72 are each re-planned at open, from what Sprint 69 counted and left on the screen, and approved then |
| The look work, running first, holds up Sprint 70 or collides with its screen changes | Three missions and one screen; Sprint 70's entry rule is unchanged and it does not wait for Derek's judgment of the screen (both go to him together); its two screen changes are restated at its re-plan against the page as Sprint 71 leaves it |
| Sprint numbers no longer follow the running order (69, 71, 70, 72), and a session opens the wrong sprint | Every sprint is named with its title and its place in the order; the record's sprint focus lines and a follow-up on Sprint 69's close say which comes next (decision #673) |

---

## Change Log

- **2026-12-31, created at the self-review and planning session.** Derek asked for a review of messages, usage and history and a plan to revamp TraceLab. The first draft had four sprints and 28 missions. Three independent reviewers read each version, and the unpatched dependencies were found along the way.
  - Round one. The code reviewer found eight blocking faults: replacing chunks would break saved citations and graph links; deleted vectors would break restore; writing phase to the mission row would reorder Home; the outbox named for embeddings belongs to DeepSearch; a new evidence field would break delivery replay; ask shares a cache with search; the benchmark could not compare settings through the live API; a key reference would block key deletion. The scope reviewer found the draft over-built, with unreachable targets and no read evidence for its central claim. The record reviewer found ten places where the draft overturned recorded decisions without saying so.
  - Round two, on the rewrite. The draft had turned the missions card grid into rows and rearranged Home, both of which Derek set in September; both changes were dropped. It had re-opened the high-contrast theme he deferred; dropped. "No sign-ups" rested on account tables that have lost rows; it became a question. The patch mission was split in three and made to audit what is actually installed. Several targets were restated against baselines.
  - Round two, code. A repeated benchmark run would have replayed cached answers, and ledger search's default ranking would have changed under existing callers; both were fixed. A production count then showed that 655 of the 693 oversized chunks can be rebuilt once the source rows of mission copies are rewritten, against 241 without. The agent hosts' documented limits on a long tool call were read, and the one hop that could not be read is named.
  - Round three. The record reviewer found the production sign-in check missing after the backend patch, and one misquoted rule. The scope reviewer found that the stop rule could not fail and that three done rules could not be met in the written order; the rule now rests on one ledger-only number with a held baseline, the index work was split into a code-only mission and the production repair, and the text says plainly that package changes reach Derek's own sessions only when the Aquex hub moves its pinned version. The code reviewer found that rows the server writes for itself can never name a key, that mission result documents already have a retry owner, and that a third cache sat between the benchmark and a fresh answer. A production count prompted by that review corrected one of this document's own facts: a finished mission shows two "unknown" lines, not the three the test fixture showed.
  - Round four, the last that could block. All four readers, the three reviewers and one reading the document cold, found nothing blocking. Their notes were folded in: what a compact evidence row keeps, and the decision it touches (#640); the sidebar question names the September redesign direction it changes (#379); the index counts cover documents that are not deleted, and the repair covers deleted ones too; the repair's dry run goes to Derek before anything is written; the client string moved into the 2.2.2 mission; the wait is named in the tool's own description; counted calls include refused ones; Sprint 70 opens after two counted weeks. Two of this document's own facts were corrected on the way. The Aquex hub on this machine runs the globally installed package (2.1.2), so a release should reach Derek's sessions by updating that install, not by a change in the hub; the text marks what was not verified. And five missions, not seven, logged an unacknowledged receipt, all in August.
  - Round five, verification only. The four readers confirmed the round-four edits and found no sentence false about the code or the record. Their remaining notes were wording and cross-references, corrected here, and build details, carried as follow-ups on the missions they touch. The review closed at five rounds.
  - This version has three sprints and 21 missions, patching first, with the cut items listed under Held. The plan is proposed; nothing is built.
- **2027-01-01, Derek's answers.** He approved Sprint 69 (decision #661), said yes to the five-place sidebar (decision #662), approved the sprint's spend, two DeepSearch missions and the temporary member (decision #663), said nobody outside him has officially asked for TraceLab or tried it and that one possible legal prospect has not replied (decision #664), and asked for the look to change, "mostly typography and information heirarchy" (decision #665).
  - Recorded with them: the decisions that replace #642, #379, #640 and #619 (decisions #666 to #669); constraint c:12, which makes this document the statement of intent in place of c:9; and the rule that this file stays out of git until the three patch missions are deployed (decision #670). Opening steps 3 and 4 were sent the same day.
  - Changed here: the status line; the Opening steps, with what is already done; Sprint 69's fallbacks, which no longer apply; a fifth Sprint 71 mission, S71-READ, with a count of how the app sets its text today; the restyle, which left "Not in this arc" and half left Held; the questions section, which now carries his answers.
  - Found on the way: the sidebar question put to Derek left out decision #45 and his collections-versus-reports question, so his yes does not cover them. They are Question 5. His answer on the look also raised Question 6: whether the three look missions run in the wait after Sprint 69, ahead of Sprint 70.
  - No review round was run on these edits. The five rounds were used, and Sprint 71 is re-planned at its open.
  - This version has three sprints and 22 missions. Sprint 69 is approved; nothing is built.
- **2027-01-01, Derek's second answer: the look work moves ahead of Sprint 70.** Asked the two questions the first round left open, he said "yes to both, pull the look work forward".
  - Recorded: a report is something written and a collection is a saved set of passages, and projects and missions are the main way research is organised, which retires the December 2025 decision that Collections are (decision #671 replaces #45); the three look missions run in the wait after Sprint 69, ahead of Sprint 70 (decision #672); and how the record holds that (decision #673): Sprint 71 keeps the look missions and runs second, and the skills and record links become Sprint 72. No sprint or mission was renumbered, because earlier decisions, follow-ups and the request sent to DeepSearch already name Sprint 70 as the checked-answers sprint and Sprint 71 as the one with the token mission.
  - Changed here: the title and status line; the Sprint 71 section, which moved ahead of Sprint 70 and now holds the three look missions; a new Sprint 72 section for S71-SKILLS and S71-RECORD, which keep their ids; Sprint 70's header and S70-CHECKED's pixel target, which is restated at its re-plan against the page as Sprint 71 leaves it; S71-READ, which now starts from the page as S69-QUIET leaves it and holds where the report starts; the #45 row; Questions 5 and 6; two new risks.
  - No review round was run on these edits. Sprint 71 is re-planned at Sprint 69's close, and S71-READ gets its first critic pass then (follow-up #504).
  - This version has four sprints and 22 missions, run in the order 69, 71, 70, 72. Sprint 69 is approved; nothing is built.
- **2027-01-01, Sprint 69 opened.** Derek asked for the build to start. Sprint 68 was closed first, four of four, with its outcome written into the predecessor and three follow-ups carried here (#490, #494, #495). The context export the open routine asks for was not committed (decision #674); that question is with Derek.
  - S69-PATCH-API is the first mission and is in progress. Three things it found change what this document says. The watch audits four npm lockfiles, not three: listing the tracked lockfiles found `services/markdown-ingestion`, a Sprint 2 service that nothing builds, runs or references, and its job stays red until that folder is patched or removed, which is Derek's call and bears on S69-PATCH-MCP's "the whole watch green". The assumption marked UNVERIFIED in that mission's section is confirmed from the package index's metadata. And the watch does not take an audit tool's word that an advisory has no fix: it asks the package registry for the newest release and the advisory database which advisories apply to it, and cross-checks that answer against the range the advisory really has (decision #680, which replaces #679 and #676: two independent reviews before the commit each found a way a fixable advisory could pass as unfixable).
  - The mission sections below still read as plan. Each is rewritten as outcome at the sprint's close, as the line under the header says.
- **2027-01-01, the backend patch is deployed and the frontend patch is in review.** Built the same day Sprint 69 opened.
  - S69-PATCH-API merged as pull request #444 and is live. Every production check that needs no password passed: the deploy check and smoke, the refusals, a key call and a PDF uploaded, processed and found by search through the MCP client. It is blocked on one thing, the real sign-in, which waits for Derek because the building agent does not type passwords into production. Two independent reviews each found a way the watch could show green for an advisory that had a fix; both were fixed before the merge (decision #680 holds the final rule).
  - What it found that later missions need. A document under 500 tokens is processed but gets no passage, so search cannot find it: the first test PDF showed this on production, and it stays in the fixture project "Sprint 69 acceptance" as a live case for S69-INDEX and S69-CORPUS (learning #342). A deploy of the API drops requests for a few seconds, because the service has no health check path on Railway; changing that is a production setting and waits for Derek (follow-up #511). The production image's own pip, setuptools and wheel are outside the watch (follow-up #509).
  - S69-PATCH-WEB is pull request #445. Two things differ from its section below. The lint preset that comes with the patched framework tightened one React rule, which now reports sixteen existing effects in nine files; the rule is switched off for those files only and rewriting them is follow-up #510, so that the patch changes no application code. And the file-matching advisory was cleared by an in-range update of the tool that pulled the library in, which no longer uses it, so there is one override, as planned, and not two.
  - What it found that this document did not say. The production frontend is built on Node 24 with npm 11.6.1, leaving development dependencies out, not on the Node 22 and npm 10 that CI uses; the patch was therefore also installed and built that way. The unit tests now need Node 22.22.2 or newer.
  - Scoped ahead for S69-PATCH-MCP, in a scratch copy only: the compatible fixes clear every production advisory in the package except the schema library's, whose fix is a major version. On that version the package does not compile and four of its 160 tests fail, so by this document's own rule that fix rides in 3.0.0 (S69-LEAN) with a dated exception; the mission confirms it when it runs.

- **2027-01-01, the frontend patch is deployed and the package patch is in review.** Still the day Sprint 69 opened.
  - S69-PATCH-WEB merged as pull request #445 and is live. The deploy check and its production smoke passed, and 35 signed-out paths answer on production exactly as on a local build of the merged code. Follow-up #490, the two build-tool advisories carried since October, is closed: one is cleared and the other was withdrawn upstream.
  - What its independent review found, each checked before the merge. The patch is not invisible to a user, as its first description said: the schema library's patched release counts length in characters, so the create-mission form now counts an emoji once, as the API always has. That is accepted and pinned by a test (decision #682). The unit tests now need Node 22.22.2, so the dev container moved from Node 20 to 22 (decision #683). The patched framework release also adds reminders aimed at coding agents, on by default: it writes upgrade instructions into a file in the app folder and stops an agent-run build once when the framework has a security advisory with a fix. That was left as the vendor ships it, because switching off a security reminder is Derek's call (follow-up #512).
  - What it found that this document did not say. CI tests the frontend on Node 22 and npm 10 while production builds it on Node 24 and npm 11, and the lockfile's form follows CI's npm, so production installs a second, unused build of each platform binary (follow-up #514). The report page now and then throws an uncaught error in the browser suite, on the old code as well as the new (follow-up #513).
  - S69-PATCH-MCP is built and in review, and one thing differs from the line above. The schema library's fix does not wait for 3.0.0. An independent review of the first build showed that the library's patched major release still ships the interface the package uses, so the package takes that release in 2.2.2 and behaves exactly as 2.2.1: the two builds were compared over 67 protocol probes and 1,222 tool calls, and every answer is the same. No exception was entered (decision #685). What that does not do is said in the 2.2.2 notes: the package's own input checks stay on the old interface, which does not have the fix, and move to the fixed one in 3.0.0, where the wording of input errors changes (follow-up #515, on S69-LEAN). The S69-LEAN release line above now says so.
  - Two smaller things from the same review. The version in the client string is now read only from the package's own manifest (decision #688). And 2.2.2 keeps Node 18 as its minimum although a fresh install on Node 18 carries one moderate advisory in a library the package never loads (decision #689); 3.0.0 decides whether the minimum rises.
  - "The whole watch green" still waits for one thing outside that mission: the fourth lockfile, in a folder nothing builds or runs, which is Derek's to keep or remove.
  - This document and the two file pointers are committed with S69-PATCH-MCP's pull request, as decision #670 set. The status line and the Opening steps now say so.
