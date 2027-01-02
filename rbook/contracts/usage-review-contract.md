# Counted agent calls and the usage review (S69-READS)

Guiding plan: [Research you can check, Sprints 69–72](../foundational-docs/roadmap-sprints-69-71-research-you-can-check.md), section "S69-READS — Reads are counted". The admin totals route this sits beside is described in [Admin observability](admin-observability.md). Who wrote a row is described in the [mission authoring contract](mission-authoring-contract.md).

TraceLab counts the calls agents make, one small row each, and gives an administrator a weekly review of them. Before this, how agents used TraceLab could only be read from a week of request logs. These rows are a count. Nothing reads them to decide what a caller may do, to limit a caller or to bill one.

## Which calls are counted

A call gets a row when someone is signed in on it and either of these is true:

- it was made with an API key, whatever the client called itself;
- it was made with a signed-in token and the client named itself as the MCP package, which is a `User-Agent` that begins `tracelab-mcp/`. The package sends that name from 2.2.2 on.

A call with nobody signed in gets no row, whatever it calls itself. Anyone can send the package's name, so a count of such calls would let a stranger fill the table, use up the database and put words of their own in front of whoever reads the review. Those calls stay in the request logs. They are:

- a call with no key or token, or one that is wrong, expired or revoked (401);
- a call that is refused before the sign-in step runs, even with a valid key: a path that matches no route (404), a wrong method (405), a body that is not JSON (422), and a redirect to the same path with or without its last slash (307);
- the steps of signing in itself, which include the package's device sign-in and its polls.

A call that is refused after the sign-in step is counted with its caller: a body that is JSON but not valid (422), something that does not exist or cannot be read (404), and something the caller may not do (403), which includes the service account on routes that are for people.

The web app's own calls are made with a signed-in token and a browser's name, so they get no row. They stay in the request logs. A package older than 2.2.2 names itself `node`. It is counted when it uses a key, and not when it was set up with a signed-in token.

## What a row holds

The table is `access_events` (migration `061_access_events`, model `app/models/access_event.py`).

| Column | What it is |
| --- | --- |
| `occurred_at` | When the call arrived, in UTC |
| `kind` | The fixed name of the group of routes the call belongs to (see below) |
| `handler` | The route function that answered, for example `missions.get_mission_status`. Empty when the path matched no route. It lets calls of kind `other` be told apart |
| `method`, `status_code` | The request's method and the response's status. A call succeeded when the status is below 400 |
| `duration_ms` | From the call's arrival to the end of its answer. Work a route goes on doing after it has answered is not in it |
| `signed_in_by` | `key` or `token`. Never empty |
| `key_id`, `user_id`, `role` | The key when there is one, the user, and the user's role at the time. The service account's role is `service`. The user and the role are never empty |
| `client` | What the caller named itself as, cleaned of unprintable characters and cut to 200 characters as on written rows. It is text the caller chose |
| `tool_call` | The id the package sends in `X-TraceLab-Tool-Call`: one id for every request a tool call makes. Cut to 64 characters. Empty from packages that send none |
| `project_id`, `mission_id` | The project and mission the call was about, on the routes listed under "What the routes leave" below |
| `result_count` | How many results the answer returned, on the routes listed there |
| `page` | Which page was asked for, on a ledger search and the ledger list |
| `purpose` | `benchmark` when the call sent `X-TraceLab-Purpose: benchmark`. No other value is stored |
| `query_length` | The length of what was searched for or asked, after trimming |
| `query_text` | Empty unless `ACCESS_EVENTS_STORE_QUERY=true` |

The row names a key, a user, a project and a mission by id and holds no foreign key to any of them. A count stays when the key is revoked or the project is deleted, and writing one never waits on another table.

What was searched for is not kept, only its length. Setting `ACCESS_EVENTS_STORE_QUERY=true` in the API's environment keeps the text as well, from then on.

The table takes no row without its caller: `signed_in_by`, `user_id` and `role` are required.

Rows are removed once they are 180 days old. The regular background pass does it, at start-up and every 15 minutes. It is the first thing the pass does and has a database session of its own, so a failure elsewhere in the pass does not leave old rows standing, and a failed removal is logged and leaves the rest of the pass as it was. How many rows went is logged (`access events past their 180 days removed`). It is not among the pass's counts, because the public health route shows those.

## How a row is written

One middleware (`AccessEventsMiddleware` in `app/core/access_events.py`) writes the row after the answer has gone out. It puts the row together from what each step left behind: signing in leaves the caller, a route leaves the project, the mission, its result count, the page and the text searched for (`access_events.note(...)`), and the middleware adds the status and the time taken. The caller is left as soon as the key or token is accepted, so a call that a later step refuses is still counted with its caller.

Counting never costs the caller anything:

- Rows are written on two threads kept for the purpose, so a slow database cannot use up the threads the rest of the API shares, and counting holds at most two database connections.
- At most 200 rows wait to be written. Beyond that the database is not keeping up: further rows are left out until there is room again, and the log says so at most once a minute (`access events are not being counted: 200 rows are waiting to be written`).
- A row that cannot be written, for any reason, is logged as an error that begins `access event not counted`, and the answer is unchanged. The log names the method, the route function and the status, and for a database error only the database's first line, never the row's values.
- A call that breaks the server is counted with status 500 and still fails as it did before. Its error answer is not held back for the row: the row is written afterwards.

The row is written when the route has finished. For a route that goes on working after it has answered, such as one that starts processing a document, that is after the work, though the time taken ends with the answer. A row still waiting when the process is stopped can be lost.

A row that was left out, lost or could not be written is not in the review, and nothing in the review says so. The error log says when rows were left out or could not be written. Nothing says when one was lost at a stop.

## Kinds

A kind is a fixed name for a group of routes. The kind of a call is the kind of the route function that answered it, whatever the outcome. The table lives in `KIND_OF_HANDLER` and `KIND_OF_MODULE` in `app/core/access_events.py`; a test fails when a function named there no longer exists, so a renamed route cannot fall silently into `other`.

| Kind | Routes |
| --- | --- |
| `mission_status` | `GET /missions/{id}/status` |
| `evidence_capture` | `POST /evidence/capture` |
| `session_note` | `PUT /evidence/notes/{key}` |
| `mission_create` | `POST /missions` |
| `mission_create_submit` | `POST /missions/create-and-submit` |
| `mission_submit` | `POST /missions/{id}/submit` |
| `document_upload` | `POST /documents/upload`, `POST /documents` |
| `session_promote` | `POST /evidence/promote` |
| `document_chunks` | `GET /documents/{id}/chunks` |
| `document_content` | `GET /documents/{id}/content` |
| `document` | `GET /documents/{id}` |
| `report` | `GET /reports/{id}` |
| `ledger_list` | `GET /evidence` |
| `ledger_search` | `GET /evidence/search` |
| `ledger_entry` | `GET /evidence/{id}` |
| `document_search` | `POST /retrieval/search`, `POST /search`, `POST /pedr/search` |
| `ask` | `POST /search/ask` |
| `preflight` | `POST /pedr/preflight` |
| `saved_search` | every route under `/saved-searches` |
| `relationship_graph` | `GET /graph/neighborhood`, `GET /graph/stats`, `GET /missions/{id}/related`, `GET /pedr/related/{urn}` |
| `librarian` | every route under `/librarian` |
| `other` | everything else, and any call that matched no route |

`POST /synthesize` is `other`: it writes up chunks the caller already holds and is not a question put to the documents.

### What the routes leave

| Route | Project | Mission | Result count | Also |
| --- | --- | --- | --- | --- |
| Mission status | yes | yes | | |
| Create a mission, submit one, create and submit | yes | yes | | |
| Evidence capture | yes | when the capture names one | the entries written | |
| Session note, one ledger entry | yes | when it has one | | |
| Promote a session | yes | | | |
| Ledger search | from the address | | the entries on the page returned, so a page past the end counts none | the page, and the length of what was searched for |
| Ledger list | from the address | | entries and notes on the page | the page |
| Read a document, its content, a report | yes | | | |
| Document chunks | yes | | the chunks on the page | |
| Document search (all three routes) | when the search names one | | the passages returned | the length of what was searched for |
| Ask | yes | | the citations in the answer | the length of what was asked |
| Register a document | yes | | | |
| Upload a file | from the address | | | |

Where a route leaves no project or mission, the row takes the one the request's address names: a `project_id` or `mission_id` in the path or in the query string. A route that is not in this table leaves nothing else.

A refused call may or may not carry its project. A route leaves it at the point where it knows it, which on some routes comes before the refusal and on others after.

## The usage review

`GET /api/v1/admin/stats/usage-review` requires an administrator or the owner, with or without the permissions flag. Anyone else who is signed in receives 403, the service account included, and a caller who is not signed in receives 401. The answer is private and not cacheable. It is a route of its own, so the totals that the observability page asks for every 30 seconds carry none of it. No page shows it; the MCP package's `tracelab_home` tool has a `usage` action that returns it, from 3.0.0.

| Parameter | Meaning |
| --- | --- |
| `weeks` | How many seven-day periods to return, 1 to 26. Default 4 |
| `start` | The first day of the first period, as a date in UTC. Without it the periods are calendar weeks, Monday to Monday, ending with the week that holds today. With it they run from that day, which is how the weeks since counting began are read. A day before 2020-01-01 is refused (422). A day that has not come is answered with no weeks |

The answer holds `generated_at`, `counted_since` (the time of the oldest row still held), `kept_days` (180), `query_text_stored`, and `weeks`, oldest first. A period that has not begun is left out. A period still running has `complete: false` and is counted up to now. A call on a boundary belongs to the period it opens.

### Weeks counted only in part

Counting began on a day, and rows are removed after 180. The ledger and the usage records are older than that. So each week says whether it was counted whole: `fully_counted` is true when the oldest row still held is no later than the week's first moment. A week that is not fully counted holds the numbers of the part that was counted, and is not to be read as a whole week's: the week counting began in, every week before it, and the oldest weeks of a long review once their rows have gone. Asked for 26 weeks, which is 182 days, the oldest week can be one of those.

A research start is one only when it was made while calls were being counted. A session the ledger holds from before that has no searches to be set against, so it is not a start, and a week with nothing counted has no starts and no figures.

Each week keeps three groups of calls apart:

- `service_account`: calls whose caller's role is `service`. That is the DeepSearch worker.
- `benchmark`: calls sent with the benchmark label by anyone else.
- `agents`: every other counted call.

Each group gives `calls`, `succeeded`, `by_kind` and `by_client`. `by_kind` holds the kinds that were called, in the order of the table above; a kind nobody called is left out. `by_client` names the ten busiest clients, busiest first, each with the kinds it called, and `other_clients` says how many more names there were and how many calls they made. A client's name is whatever the caller sent, so it is to be read as a label and nothing more.

`rows` lays the agents' calls out as the plan's table "One week of calls", in its order:

| Row | Kinds |
| --- | --- |
| Agents waiting | `mission_status` |
| Agents writing | `evidence_capture`, `session_note`, `mission_create`, `mission_create_submit`, `document_upload`, `session_promote` |
| Agents reading documents and reports | `document_chunks`, `document_content`, `document`, `report` |
| Agents reading the ledger | `ledger_list`, `ledger_search`, `ledger_entry` |
| Agents searching and asking | `document_search`, `ask`, `ledger_search` |
| Agents, everything else | `mission_submit`, `other` |
| The pre-flight check, saved searches, relationship graph, Librarian | `preflight`, `saved_search`, `relationship_graph`, `librarian` |

A ledger search is in two rows, as it was in the plan's table, so the rows add up to the agents' calls plus the ledger searches. Every call counts in its row whatever its status. All seven rows are always returned. Each gives its `calls` and, under `kinds`, those of its kinds that were called.

The plan's table for 2026-12-25 to 2027-01-01 was made by hand from request logs. Sorting the same 2,016 log lines by the table above gives the same numbers with two differences, both of which move calls out of "everything else" (330, where that table has 348):

- session notes are counted under every note key: 61, where that table counted the 44 calls to the key `summary`;
- the unified search `POST /pedr/search` is a document search: 27, where that table has 26.

`mission_waits` says how many tool calls it takes to follow a mission. Among the agents' successful mission status calls of the week: `missions` is how many different missions were asked about, `status_requests` how many requests, and `tool_calls` how many tool calls those came from. Requests that carry the same tool-call id are one tool call. A request that carries none counts as one, which is what every request from a package before 3.0.0 was. `tool_calls_per_mission` is tool calls divided by missions. A mission followed across two weeks is counted in each.

`tokens` is read from the usage records of the week by kind (`usage_records`, decision #522). Tokens are not stored twice.

### The two figures

Both are about whether agents look at what is already known before they start new research.

A **research start** is either of:

- a mission an agent submitted: a successful agent call of kind `mission_submit` or `mission_create_submit`;
- an evidence session an agent began. A session is one project's session key. It began when its earliest ledger entry was written, and it is an agent's start when that entry came through the capture route (its origin is `mcp-agent`) and its writer record says a key wrote it, or a signed-in token whose client is the package. What the DeepSearch worker delivers for a mission is not a start: it is written with a key too, the service account's, and the mission's submit is already that research start. A session first written by a person in the web app, or before writers were recorded, is not an agent's start either, and an agent adding to any of these later does not begin it.

A **recall call** is a successful agent call of kind `ledger_search`, `document_search` or `ask`. Reading a list, an entry, a document or a report is not a recall call.

- **Recall before research** (`recall_before_research`): the share of research starts whose caller made a recall call on the same project in the sixty minutes before the start. The same caller means the same key. A caller with no key, which is a package set up with a signed-in token, is matched by its user. A document search that named no project counts for every project. Any page of a ledger search is a recall call. A start in the first hour of counting is left out of this figure, because the hour before it was not counted whole; so its `starts` can be fewer than the week's research starts.
- **Ledger recall per research start** (`ledger_recall_per_research_start`): the week's ledger searches that returned at least one entry, divided by the week's research starts. Only first pages are counted: a search read on through its pages is one search, so a way of searching that returns everything on one page is not counted differently from one that pages. It can pass 1. The plan's stop rule for the ledger uses this one.

Both count successful calls only, leave out benchmark calls and the service account's, and are `null` in a week with no research start to count.

### What the figures do not see

- A mission submitted by a person in the web app is not a research start: the web app's calls are not counted.
- A benchmark run that wrote to the ledger would begin a session like any agent. The call rows carry the benchmark label and the ledger does not. The benchmark runner only searches and asks.
- The hour is measured between arrival times. Two calls a caller makes at once, a search and a submit, can be read as the search coming first.
- A research start made while the API could not write its row is not in the count. The error log says when that happened.
- A document search limited to one document and naming no project counts as recall for every project, like any search that names no project. The package always sends the project.
- The same search asked twice is two searches. Only reading on through the pages of one is counted once.
- A package older than 2.2.2 that was set up with a signed-in token is not counted at all, so its searches and its submitted missions are not in the figures. Its evidence sessions are not starts either: the ledger's writer record holds the same name, `node`.

## Validation

`tests/test_access_events.py` (which calls are counted and which are not, every kind through the API, what a row holds, what each route leaves, that counting never fails or delays the caller, the writer threads and the limit on waiting rows, the 180 days), `tests/test_usage_review.py` (weeks, weeks counted only in part, groups, the table, mission waits, tokens, research starts, both figures, who may read the review) and `tests/integration/test_migration_061_access_events.py` (the migration up and down, the table against the model, that a row without its caller is refused, and the review's numbers on PostgreSQL).
