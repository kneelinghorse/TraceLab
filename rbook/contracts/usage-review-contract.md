# Counted agent calls and the usage review (S69-READS)

Guiding plan: [Research you can check, Sprints 69–72](../foundational-docs/roadmap-sprints-69-71-research-you-can-check.md), section "S69-READS — Reads are counted". The admin totals route this sits beside is described in [Admin observability](admin-observability.md). Who wrote a row is described in the [mission authoring contract](mission-authoring-contract.md).

TraceLab counts the calls agents make, one small row each, and gives an administrator a weekly review of them. Before this, how agents used TraceLab could only be read from a week of request logs. These rows are a count. Nothing reads them to decide what a caller may do, to limit a caller or to bill one.

## Which calls are counted

A call gets a row when someone is signed in on it and either of these is true:

- it was made with an API key, whatever the client called itself;
- it was made with a signed-in token and the client named itself as the MCP package, which is a `User-Agent` that begins `tracelab-mcp/`. The package sends that name from 2.2.2 on.

A call with nobody signed in gets no row, whatever it calls itself. Anyone can send the package's name, so a count of such calls would let a stranger fill the table, use up the database and put words of their own in front of whoever reads the review. Those calls stay in the request logs.

The rule is that a row needs a caller, and a caller is left only when a route's sign-in step has run and accepted the call. So none of these gets a row, even when a valid key was sent:

- a call whose key or token is missing, wrong, expired or revoked (401), or belongs to an account that has been disabled (403);
- a call refused before any sign-in step runs: a path that matches no route (404), a wrong method (405), a body declared as JSON that cannot be read as JSON (422), and a redirect to the same path with or without its last slash (307);
- a call to a route that has no sign-in step: the health check, the API's own documentation, and the steps of signing in itself, which include the package's device sign-in and its polls.

A call that is refused after its sign-in step is counted with its caller: a body that can be read but is not valid (422), which includes a form or a file upload that is broken; something that does not exist or cannot be read (404); and something the caller may not do (403), which includes the service account on routes that are for people.

The web app's own calls are made with a signed-in token and a browser's name, so they get no row. They stay in the request logs. A package older than 2.2.2 sends no name of its own and arrives under its runtime's, `node`. It is counted when it uses a key, and not when it was set up with a signed-in token.

## What a row holds

The table is `access_events` (migration `061_access_events`, model `app/models/access_event.py`).

| Column | What it is |
| --- | --- |
| `occurred_at` | When the call arrived, in UTC |
| `kind` | The fixed name of the group of routes the call belongs to (see below) |
| `handler` | The route function that answered, for example `missions.get_mission_status`. It lets calls of kind `other` be told apart |
| `method`, `status_code` | The request's method and the response's status. A call succeeded when the status is below 400 |
| `duration_ms` | From the call's arrival to the end of its answer. Work a route goes on doing after it has answered is not in it |
| `signed_in_by` | `key` or `token`. Never empty |
| `key_id`, `user_id`, `role` | The key when there is one, the user, and the user's role at the time. The service account's role is `service`. The user and the role are never empty |
| `client` | The product names the caller's name began with, and nothing else it sent (see "The caller's name" below). Empty when it sent no name |
| `tool_call` | The id the package sends in `X-TraceLab-Tool-Call`: one id for every request a tool call makes. Cut to 64 characters. Empty from packages that send none |
| `project_id`, `mission_id` | The project and mission the call was about, on the routes listed under "What the routes leave" below |
| `result_count` | How many results the answer returned, on the routes listed there |
| `page` | Which page was asked for, on a ledger search and the ledger list. A number larger than the column holds is stored as the largest it holds, 2,147,483,647 |
| `purpose` | `benchmark` when the call sent `X-TraceLab-Purpose: benchmark`. No other value is stored |
| `query_length` | The length of what was searched for or asked, after trimming and without any NUL character |
| `query_text` | Empty unless `ACCESS_EVENTS_STORE_QUERY=true`. Then the text, trimmed and without any NUL character, which PostgreSQL cannot hold |

The row names a key, a user, a project and a mission by id and holds no foreign key to any of them. A count stays when the key is revoked or the project is deleted, and writing one never waits on another table.

What was searched for is not kept, only its length. Setting `ACCESS_EVENTS_STORE_QUERY=true` in the API's environment keeps the text as well, from then on.

The table takes no row without its caller: `signed_in_by`, `user_id` and `role` are required.

### The caller's name

A caller chooses the name it sends, and the review that names clients is read by an administrator's agent. So the name is not stored as sent. What is kept is the product names it begins with, three at most:

- a part of the form `name/version`, such as `tracelab-mcp/2.2.2` or `python-httpx/0.28.1`;
- as the first part only, a name alone, such as `node`;
- after the first part, a single word in brackets, such as `(darwin)`.

A name is up to 40 letters, digits, dots, hyphens and underscores, and a version up to 24 of those and `+`, which are the lengths the MCP package cuts an agent's name and version to before it sends them. The word in brackets is up to 16. Keeping stops at the first part that has none of these forms. So `tracelab-mcp/3.0.0 (darwin) claude-code/2.1.0` is kept whole, a browser's long name is kept as `Mozilla/5.0`, and a sentence is not kept at all. A name that does not begin with a product is stored as `unrecognised`. The longest value this can store is 197 characters.

The package's next release adds the calling agent to its name, as `name/version`. An agent that gives no version, or whose name or version begins with a character that is not a letter or a digit, is not kept: its calls stay under the package's name and platform.

Whether a call is counted is decided from the name as it was sent, so a signed-in token whose name begins `tracelab-mcp/` is counted even when nothing of the name can be kept.

What is left is still the caller's choice: a signed-in member can have a few product-shaped words shown as a client. They are to be read as a label and never as an instruction.

### Kept 180 days

Rows are removed once they are 180 days old. The API's regular background pass does it: once at start-up, then every `RECONCILER_INTERVAL_SECONDS`, which is 900 by default, for as long as the pass is switched on (`RECONCILER_ENABLED`, on by default). It is the first thing the pass does and has a database session of its own, so a failure elsewhere in the pass does not leave old rows standing, and a failed removal is logged and leaves the rest of the pass as it was. How many rows went is logged (`access events past their 180 days removed`). It is not among the pass's counts, because the public health route shows those.

## How a row is written

One middleware (`AccessEventsMiddleware` in `app/core/access_events.py`) writes the row after the answer has gone out. It puts the row together from what each step left behind: signing in leaves the caller, a route leaves the project, the mission, its result count, the page and the text searched for (`access_events.note(...)`), and the middleware adds the status and the time taken. The caller is left as soon as the key or token is accepted, so a call that a later step refuses is still counted with its caller.

Counting never costs the caller anything:

- Rows are written on two threads kept for the purpose, so a slow database cannot use up the threads the rest of the API shares, and counting holds at most two database connections.
- At most 2,000 rows wait to be written. All callers share that room. It fills only when calls keep finishing faster than two writers can write their rows, or when the database is not answering. Further rows are then left out until there is room again, and the log says how many at most once a minute (`access events not counted: N left out since this was last said, because 2000 rows were already waiting to be written`).
- A call whose route fails before it has answered is counted with status 500 and still fails as it did before. Its error answer is not held back for the row: the row is written afterwards. A call that fails after its answer has begun, such as a stream that breaks part-way, is counted with the status it had already sent.

The row is written when the route has finished, and the call's task stays until then. For a route that goes on working after it has answered, such as one that starts processing a document, that is after the work, though the time taken ends with the answer.

A stop that waits for the calls in progress therefore waits for the rows still to be written too. With the database answering that is a moment. With the database not answering it lasts until the platform ends the process.

### Rows that are not written

A row that is not written is not in the review, and nothing in the review says so. The API's error log says so in every case but the last:

- a row that could not be put together or written: an error that begins `access event not counted`, naming the method, the route function and the status, and for a database error only the database's first line, never the row's values;
- a row left out for want of room: the line quoted above, with how many;
- a row still waiting when its call was cancelled, which happens when the server is made to stop before its calls have finished: `access event not counted: ... the call was cancelled while its row waited to be written`. A row a writer had already begun is still written;
- a row still waiting, or being written, when the process is killed: nothing is logged.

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
| `other` | every other route |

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

`GET /api/v1/admin/stats/usage-review` requires an administrator or the owner, with or without the permissions flag. Anyone else who is signed in receives 403, the service account included, and a caller who is not signed in receives 401. The answer is private and not cacheable. It is a route of its own, so the totals that the observability page asks for every 30 seconds carry none of it. No page shows it. The MCP package's `tracelab_home` tool gets a `usage` action that returns it in the package's next release, which is planned as 3.0.0. The package at 2.2.2 has none.

| Parameter | Meaning |
| --- | --- |
| `weeks` | How many seven-day periods to return, 1 to 26. Default 4 |
| `start` | The first day of the first period, as a date in UTC. Without it the periods are calendar weeks, Monday to Monday, ending with the week that holds today. With it they run from that day, which is how the weeks since counting began are read. A day before 2020-01-01 is refused (422). A day that has not come is answered with no weeks |

The answer holds `generated_at`, `counted_since` (the time of the oldest row still held), `kept_days` (180), `query_text_stored`, `table_rows` and `weeks`, oldest first. A period that has not begun is left out. A period still running has `complete: false` and is counted up to now. A call on a boundary belongs to the period it opens.

An agent reads this answer, so it is kept small. What the table's rows are is said once, in `table_rows`, and not in every week. A kind nobody called is left out. Clients are named with their calls and nothing more. Asked for four weeks with nothing counted, the answer is under 5,000 characters.

What the review holds in memory does not grow with the names callers send: the database does the grouping and hands over at most ten clients a group. Nor does it grow with how many calls were made, with one exception. The searches and asks a figure is worked out from are read one at a time and not kept, but one small item is kept for each successful submit and each successful capture call in the weeks asked for, and for each session that began then, since those are what a research start can be.

### Weeks counted only in part

Counting began on a day, and rows are removed after 180. So each week says whether counting had begun by its first moment: `counted_from_start` is true when the oldest row still held is no later than that moment.

When it is false, the week's calls and figures are of a part of the week and are not to be read as a whole week's. That is the week counting began in, every week before it, and the oldest weeks of a long review once their rows have gone. Asked for 26 weeks, which is 182 days, the oldest week can be one of those. The week's `tokens` are the exception: they are read from the usage records, which do not depend on the count, so they are the whole week's either way.

When it is true, nothing is known to be missing. It does not prove that every call was counted: it cannot see rows that were not written in between (see "Rows that are not written"). What protects the two figures from such a gap is that everything in them is read from the count, as described under "The two figures".

### Groups, kinds and clients

Each week keeps three groups of calls apart:

- `service_account`: calls whose caller's role is `service`. That is the DeepSearch worker.
- `benchmark`: calls sent with the benchmark label by anyone else.
- `agents`: every other counted call.

Each group gives `calls`, `succeeded`, `by_kind`, `by_client` and `other_clients`. `by_kind` holds the kinds that were called, in the order of the table above; a kind nobody called is left out. `by_client` names the ten busiest clients with their calls, busiest first, and those with as many calls in the order of their names, one that sent no name first. `other_clients` says how many more names there were and how many calls they made. A client's name is what was kept of the name the caller sent (see "The caller's name").

### The table of one week of calls

`table_rows` gives the rows of the plan's table "One week of calls", in its order, each with its name, its label and its kinds:

| Row | Name in the answer | Kinds |
| --- | --- | --- |
| Agents waiting | `waiting` | `mission_status` |
| Agents writing | `writing` | `evidence_capture`, `session_note`, `mission_create`, `mission_create_submit`, `document_upload`, `session_promote` |
| Agents reading documents and reports | `reading_documents_and_reports` | `document_chunks`, `document_content`, `document`, `report` |
| Agents reading the ledger | `reading_the_ledger` | `ledger_list`, `ledger_search`, `ledger_entry` |
| Agents searching and asking | `searching_and_asking` | `document_search`, `ask`, `ledger_search` |
| Agents, everything else | `everything_else` | `mission_submit`, `other` |
| The pre-flight check, saved searches, relationship graph, Librarian | `little_used` | `preflight`, `saved_search`, `relationship_graph`, `librarian` |

Each week's `rows` holds the agents' calls in each of the seven, under the row's name. All seven are always there. A ledger search is in two rows, as it was in the plan's table, so the rows add up to the agents' calls plus the agents' ledger searches. Every call counts in its row whatever its status. Which of a row's kinds were called is in the agents' `by_kind`.

The plan's table for 2026-12-25 to 2027-01-01 was made by hand from request logs. The same 2,016 log lines, which are the package's requests from 2026-12-25 04:55 to 2027-01-01 02:48 UTC, were sorted by the kinds above on 2027-01-02. Neither the logs nor the script that sorted them is in the repository, so the comparison cannot be repeated from it. It gave the plan's numbers with two differences, both of which move calls out of "everything else" (330, where that table has 348):

- session notes are counted under every note key: 61, where that table counted the 44 calls to the key `summary`;
- the unified search `POST /pedr/search` is a document search: 27, where that table has 26.

The test that feeds the plan's numbers to the review shows only that the rows add them up as that table did.

### Mission waits and tokens

`mission_waits` says how many tool calls it takes to follow a mission. Among the agents' successful mission status calls of the week: `missions` is how many different missions were asked about, `status_requests` how many requests, and `tool_calls` how many tool calls those came from. Requests that carry the same tool-call id are one tool call. A request that carries none counts as one. The package at 2.2.2 sends no id, so each of its requests is one tool call; the id is sent from the package's next release. `tool_calls_per_mission` is tool calls divided by missions. A mission followed across two weeks is counted in each.

`tokens` is read from the usage records of the week by kind (`usage_records`, decision #522). Tokens are not stored twice.

### The two figures

Both are about whether agents look at what is already known before they start new research. Everything in them is read from the count. So a call the count does not hold, because it was made before counting began or because its row was not written, is missing from both sides of a figure, and cannot make one read lower than it was.

A **research start** is either of:

- a mission an agent submitted: a successful agent call of kind `mission_submit` or `mission_create_submit`;
- an evidence session an agent began with a capture call the count holds.

A session is one project's session key, and it began when its earliest ledger entry was written. Only the ledger knows that. It is an agent's research start when all of these are true:

- the entry came through the capture route (its origin is `mcp-agent`) and its writer record says a key wrote it, or a signed-in token whose client is the package;
- the count holds the capture call that wrote it: a successful agent call of kind `evidence_capture` on the same project that wrote at least one entry, that had arrived by the moment the entry was written, and whose answer had not ended more than a second before that moment;
- that call was made by the entry's writer: with the same key, or, for an entry written with a signed-in token, with a token of the entry's owner. An entry keeps its owner only while the account exists. For one that has lost its owner, a token's capture call on the project at that moment is taken.

The start is dated at that call's arrival, as a submitted mission is dated at its call's. So a session whose call arrived in one week and wrote its entry in the next belongs to the first.

None of these is a start: what the DeepSearch worker delivers for a mission, which is written with the service account's key through another route, and whose mission's submit is already the start; a session first written by a person in the web app, or before writers were recorded; an agent adding to a session it did not begin; a session begun by a capture call sent with the benchmark label; and a session whose capture call is not in the count.

A **recall call** is a successful agent call of kind `ledger_search`, `document_search` or `ask`. Reading a list, an entry, a document or a report is not a recall call.

- **Recall before research** (`recall_before_research`): the share of research starts whose caller made a recall call on the same project in the sixty minutes before the start. The hour is measured between the two calls' arrivals. The same caller means the same key. A caller with no key, which is a package set up with a signed-in token, is matched by its user. A document search that named no project counts for every project. Any page of a ledger search is a recall call. A start in the first hour of counting is left out of this figure, because the hour before it was not counted whole; so its `starts` can be fewer than the week's research starts.
- **Ledger recall per research start** (`ledger_recall_per_research_start`): the week's ledger searches that returned at least one entry, divided by the week's research starts. Only first pages are counted: a search read on through its pages is one search, so a way of searching that returns everything on one page is not counted differently from one that pages. It can pass 1. The plan's stop rule for the ledger uses this one.

Both count successful calls only, leave out benchmark calls and the service account's, and are `null` in a week with no research start to count.

### What the figures do not see

- A mission submitted by a person in the web app is not a research start: the web app's calls are not counted.
- A research start is counted from the two submit routes. A mission put in the queue by creating or updating it with the status `queued` is not one. The MCP package and the web app always submit.
- A call whose row was not written is in no number. If it was a research start, the week has one start fewer. If it was a recall call, a start it preceded reads as not preceded, and the second figure is that much lower. The error log says when rows were not written; the review does not.
- Two calls a caller makes at once, a search and a submit, can be read as the search coming first, or the other way round: the hour is measured between arrivals.
- A document search that names no project counts as recall before every start its caller makes in the next hour, on any project. The package's two document searches take the project as an optional argument, so a search made without one is such a call.
- The same search asked twice is two searches. Only reading on through the pages of one is counted once.
- A package older than 2.2.2 that was set up with a signed-in token is not counted at all, so its searches, its submitted missions and its evidence sessions are in no figure.
- The figures describe what callers did, and a caller can move them by how it calls. Forty cheap first-page searches that each find an entry raise the second figure as forty careful ones would, and one capture call under a new session key is a research start. The review has no view by caller, so it cannot show who did so.

## Validation

`tests/test_access_events.py` (which calls are counted and which are not, every kind through the API, what a row holds, what is kept of a caller's name, what each route leaves, that counting never fails or delays the caller, the writer threads, the room for waiting rows and that a place in it always comes back, the 180 days), `tests/test_usage_review.py` (weeks, weeks counted only in part, groups, the named clients, the table, mission waits, tokens, research starts and the calls they need, both figures, who may read the review) and `tests/integration/test_migration_061_access_events.py` (the migration up and down, the table against the model, that a row without its caller is refused, what PostgreSQL refuses and SQLite does not, and the review's numbers on PostgreSQL).
