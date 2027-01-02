// Exercise the actual stdio entrypoint and HTTP verbs, including from an installed tarball.
import assert from 'node:assert/strict';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';

const root = fileURLToPath(new URL('../', import.meta.url));
const entrypoint = path.resolve(process.argv[2] ?? path.join(root, 'dist/index.js'));
const web = 'https://tracelab.aquex.ai';
// The package the entrypoint belongs to, which for an installed tarball is the installed copy.
// Requests are compared with this exact string, so nothing else, such as a machine name, can ride in it.
const packageVersion = JSON.parse(readFileSync(path.join(path.dirname(entrypoint), '..', 'package.json'), 'utf8')).version;
// This check's own MCP client is the host agent. Its name is written awkwardly on purpose: what
// reaches the API is the cleaned form, so a host cannot put a space, a bracket, a line break or
// a header of its own into the request.
const hostAgent = { name: 'Canonical link (contract)\r\nX-Injected: 1', version: '1.0.0 beta' };
const clientString = `tracelab-mcp/${packageVersion} (${process.platform}) Canonical-link-contract-X-Injected-1/1.0.0-beta`;
const toolCallId = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const toolCallsSeen = new Set();
const ids = Object.fromEntries(['project', 'document', 'mission', 'report', 'collection', 'evidence', 'chunk', 'note'].map((kind, i) => [kind, `00000000-0000-4000-8000-${String(i + 1).padStart(12, '0')}`]));
const archivedUrl = web + '/console/missions/ARCHIVED-1?q=original';
const markdown = `# Authored evidence\n\n[Original reference](${archivedUrl})\n`;
const references = [{ title: 'Original reference', url: archivedUrl }];
const pagination = { page: 1, page_size: 20, total: 1, pages: 1 };
const project = { id: ids.project, project_id: ids.project, name: 'Project', status: 'active' };
const document = { id: ids.document, name: 'Document', project_id: ids.project, file_type: 'md' };
const chunk = { chunk_id: ids.chunk, document_id: ids.document, content: markdown, score: 0.9, chunk_index: 0 };
const collection = { instructions: markdown, id: ids.collection, name: 'Collection', item_count: 1, items: [{ id: ids.chunk, chunk_id: ids.chunk, document_id: ids.document, chunk_content: markdown }] };
const report = { origin: 'written', origin_label: 'Written from collection Collection', origin_href: `/collections/${ids.collection}`, project_name: 'Project', id: ids.report, title: 'Report', content: markdown, citations: references, sources: [{ id: ids.chunk, source_type: 'chunk', source_id: ids.chunk, name: 'Document', href: `/documents/${ids.document}#chunk-${ids.chunk}` }] };
const mission = { id: ids.mission, mission_id: 'MIGRATION-1', title: 'Mission', objective: 'Preserve authored evidence', status: 'completed', project_id: ids.project, context: { references }, references, success_criteria: ['Canonical navigation'], result_report_id: ids.report, result_document_ids: [ids.document] };
const evidence = { id: ids.evidence, project_id: ids.project, claim: 'Sourced claim', source_url: archivedUrl, disposition: 'supporting' };
const note = { id: ids.note, project_id: ids.project, content: markdown };
const authoredScope = { version: 'authored-scope-v1', reference_urls: [archivedUrl], restriction: 'exact_pages', allowed_urls: [archivedUrl], allowed_domains: [], min_words: 300, max_words: 500, max_sources: 2 };
mission.context.authored_scope = authoredScope;
const preview = { contract_version: '1.2', contract_id: 'preview-fixture', canonical_contract_id: '8ca1ebfaa604dc7e', canonical_contract_sha256: '163e7af36080b8440afe55f501b023cb2e3aba84e1b8644298fc0784167b5cb6', compiler_revision: '79ef84842fb84259bafe59924b21fe2f5ad05d7d', compiler_source_revision: '79ef84842fb84259bafe59924b21fe2f5ad05d7d', compiler_semantic_revision: 3, fidelity: 'structural_only', authored_scope: authoredScope, mission_id: mission.mission_id, mission_uuid: ids.mission, objectives: [], evidence_slots: [], acceptance_checks: [], deliverable_schemas: [], references };
const calls = [];
const routes = new Map();
const route = (method, pathname, payload) => routes.set(method + ' ' + pathname, payload);
route('POST', '/retrieval/search', { results: [chunk] });
const pedrMetadata = { degraded: false, total_candidates: 83, layer_diagnostics: [{ layer: 'lexical', status: 'ok' }] };
route('POST', '/pedr/search', { results: [{ ...chunk, rrf_score: 0.7 }], metadata: pedrMetadata });
route('GET', '/projects', { data: [project], pagination });
route('POST', '/projects', project);
route('PUT', `/projects/${ids.project}`, project);
route('GET', `/projects/${ids.project}/stats`, project);
route('GET', '/collections', { data: [collection], total: 1 });
route('GET', `/collections/${ids.collection}`, collection);
route('POST', '/collections', collection);
route('POST', `/collections/${ids.collection}/chunks`, collection.items[0]);
route('GET', `/collections/${ids.collection}/export`, markdown);
route('POST', '/synthesize', { content: markdown, citations: references, report_id: ids.report });
route('GET', '/reports', { items: [report], ...pagination });
route('GET', `/reports/${ids.report}`, report);
route('POST', '/reports', report);
route('GET', `/documents/${ids.document}`, document);
route('GET', `/documents/${ids.document}/content`, { id: ids.document, name: 'Document', mime_type: 'text/markdown', content: markdown, links: [], total_characters: [...markdown].length, offset: 0, next_offset: null });
route('POST', '/documents/upload', document);
route('GET', '/missions', { data: [mission], pagination });
route('GET', `/missions/${ids.mission}`, mission);
route('POST', '/missions', mission);
route('PATCH', `/missions/${ids.mission}`, mission);
const submitWarnings = [{ rule: 'project-private-reference', field: 'objective', message: 'DeepSearch can only see this mission’s fields and the public web.', suggestion: 'Put the items in the background and list source URLs.' }];
route('POST', `/missions/${ids.mission}/submit`, { uuid: ids.mission, mission_id: mission.mission_id, status: 'queued', mode: 'worker', warnings: submitWarnings });
route('GET', `/missions/${ids.mission}/status`, mission);
route('GET', `/missions/${ids.mission}/contract-preview`, preview);
route('GET', '/evidence', { entries: [evidence], notes: [note], entry_total: 1, note_total: 1 });
route('GET', '/evidence/search', { entries: [evidence], total: 1 });
route('POST', '/evidence/capture', { entries: [evidence], count: 1 });
route('PUT', '/evidence/notes/working', note);
route('POST', '/evidence/promote', { project_id: ids.project, report_id: ids.report, document_id: ids.document, target: 'document' });

const section = items => ({ total: 83, items });
const recentProject = { id: ids.project, title: 'Project', href: `/projects/${ids.project}` };
const recentReport = { id: ids.report, title: markdown, href: `/reports/${ids.report}` };
const activityItems = [{ type: 'mission', id: ids.mission, title: markdown, subtitle: mission.mission_id, status: 'completed', occurred_at: '2026-09-14T00:00:00', href: `/missions/${ids.mission}`, new: true, viewed: false }, { type: 'report', id: ids.report, title: markdown, subtitle: null, status: 'final', occurred_at: '2026-09-13T23:00:00', href: `/reports/${ids.report}`, new: false, viewed: true }, { type: 'evidence', id: ids.evidence, title: 'run', subtitle: 'mcp-agent', status: null, occurred_at: '2026-09-13T22:00:00', href: `/evidence?project_id=${ids.project}`, new: true, viewed: false }];
const activity = { generated_at: '2026-09-14T00:00:00.123456', refresh_seconds: 30, page: 1, page_size: 20, total: 83, new_total: 2, items: activityItems };
const home = { missions: { total: 83, by_status: { completed: 83 } }, activity, active_runs: section([mission]), recent_reports: section([recentReport]), recent_projects: section([recentProject]), favorites: section([recentProject]), evidence_activity: section([{ project_id: ids.project, href: `/evidence?project_id=${ids.project}` }]) };
const seed = { collection_id: ids.collection, project_id: ids.project, background: markdown, references: [{ document_id: ids.document, title: markdown, href: `/documents/${ids.document}`, url: archivedUrl }], context: { references } };
const jsonExport = '{\n "content": "Keep exact JSON whitespace"\n}\n';
route('GET', '/home', home);
route('GET', '/home/favorites', section([recentProject]));
route('GET', '/navigation/search', { query: 'A & B', groups: [{ entity_type: 'document', total: 83, page: 2, page_size: 3, items: [{ id: ids.document, title: markdown, href: `/documents/${ids.document}` }] }] });
route('GET', `/evidence/${ids.evidence}`, { entry: evidence, links: [{ id: ids.report, title: markdown, href: `/reports/${ids.report}`, kind: 'report' }] });
route('GET', '/documents', { data: [document], pagination: { ...pagination, total: 83 } });
route('GET', `/projects/${ids.project}`, project);
route('GET', `/collections/${ids.collection}/documents`, { items: [document], total: 83, page: 2, page_size: 3 });
route('GET', `/collections/${ids.collection}/mission-seed`, seed);
route('GET', `/missions/${ids.mission}/logs`, [{ id: ids.note, message: markdown }]);
route('GET', '/missions/events/recent', [{ mission_id: ids.mission, event_type: 'mission.completed', details: { references } }]);
// MCP-2 (sprint-52): Sprint 52 surface reads and non-destructive actions.
const neighborhoodNode = kind => ({ key: `${kind}:${ids[kind]}`, type: kind, id: ids[kind], title: markdown, href: `/${kind === 'evidence' ? kind : kind + 's'}/${ids[kind]}`, attributes: {} });
const neighborhood = { root: neighborhoodNode('project'), nodes: ['project', 'document', 'collection', 'mission', 'report', 'evidence'].map(neighborhoodNode), edges: [{ from: `project:${ids.project}`, to: `document:${ids.document}`, relation: 'documents', basis: 'persisted fixture relationship' }], groups: [{ from_key: `project:${ids.project}`, relation: 'documents', target_type: 'document', total: 83, shown: 1 }], truncated: true };
// ACT-1 (decision #459): the activity stream replaced attention, inbox and saved mission views.
const activitySummary = { generated_at: activity.generated_at, completed_missions_new: 1, new_total: 6, by_type: { mission: 1, report: 2, evidence: 3 } };
route('GET', '/graph/neighborhood', neighborhood);
route('GET', '/activity', activity);
route('GET', '/activity/summary', activitySummary);
// S69-READS: the weekly review of the calls agents made. The API gives it to an administrator only.
const usageWeek = { start: '2027-01-04', end: '2027-01-11', complete: false, counted_from_start: true, agents: { calls: 12, succeeded: 11, by_kind: { mission_status: 7, ledger_search: 5 }, by_client: [{ client: 'tracelab-mcp/3.0.0 (darwin)', calls: 12 }], other_clients: { names: 0, calls: 0 } }, rows: { waiting: 7, reading_the_ledger: 5, searching_and_asking: 5 }, mission_waits: { missions: 2, status_requests: 7, tool_calls: 4, tool_calls_per_mission: 2 }, recall_before_research: { starts: 2, preceded_by_recall: 1, share: 0.5 }, ledger_recall_per_research_start: { ledger_searches_with_results: 3, research_starts: 2, per_research_start: 1.5 } };
const usageReview = { generated_at: '2027-01-06T15:30:00Z', counted_since: '2027-01-02T09:00:00Z', kept_days: 180, query_text_stored: false, table_rows: [{ row: 'waiting', label: 'Agents waiting', kinds: ['mission_status'] }], weeks: [usageWeek] };
route('GET', '/admin/stats/usage-review', usageReview);
route('POST', `/missions/${ids.mission}/promote-report`, { document_id: ids.document, document_name: markdown, status: 'completed', message: 'Promoted', chunk_count: 3 });
route('POST', `/documents/${ids.document}/process`, { document_id: ids.document, status: 'processing', message: markdown });
route('PUT', `/collections/${ids.collection}`, collection);
route('POST', `/collections/${ids.collection}/documents`, { id: ids.document, name: markdown, project_id: ids.project, file_type: 'md' });
route('PUT', `/reports/${ids.report}`, report);
// MCP-6: corpus Q&A through QA-1's one service; the citation href opens the chunk.
const askHref = `/documents/${ids.document}?chunk=${ids.chunk}&index=0`;
route('POST', '/search/ask', { answer: markdown, passages: [{ text: markdown, citations: [ids.chunk] }], citations: [{ chunk_id: ids.chunk, document_id: ids.document, document_name: markdown, chunk_index: 0, snippet: markdown, href: askHref }], no_evidence: false, model: 'gpt-test' });
route('GET', `/reports/${ids.report}/export`, requestUrl => ({ bytes: requestUrl.searchParams.get('format') === 'json' ? jsonExport : markdown, contentType: requestUrl.searchParams.get('format') === 'json' ? 'application/json' : 'text/plain' }));

const server = http.createServer(async (request, response) => {
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  const requestUrl = new URL(request.url, 'http://localhost');
  const pathname = requestUrl.pathname.replace(/^\/api\/v1/, '');
  const key = request.method + ' ' + pathname;
  calls.push({ key, userAgent: request.headers['user-agent'], toolCall: request.headers['x-tracelab-tool-call'], injected: request.headers['x-injected'] !== undefined, query: requestUrl.search.slice(1), authenticated: request.headers['x-api-key'] === 'tl_contract_test', body: request.headers['content-type']?.includes('application/json') ? JSON.parse(Buffer.concat(chunks).toString() || 'null') : null });
  if (!routes.has(key)) { response.writeHead(405); response.end('Unexpected HTTP verb or route'); return; }
  const payload = routes.get(key);
  if (typeof payload === 'function') {
    const exported = payload(requestUrl);
    response.writeHead(200, { 'Content-Type': exported.contentType });
    response.end(exported.bytes);
    return;
  }
  response.writeHead(200, { 'Content-Type': typeof payload === 'string' ? 'text/markdown' : 'application/json' });
  response.end(typeof payload === 'string' ? payload : JSON.stringify(payload));
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const api = `http://127.0.0.1:${server.address().port}`;
// The server is started from a folder that holds another project's package.json, with npm's
// version variables set as `npm run` would set them there. Neither may reach the client string:
// the version in it is the installed package's own.
const decoyFolder = mkdtempSync(path.join(os.tmpdir(), 'tracelab-mcp-check-'));
writeFileSync(path.join(decoyFolder, 'package.json'), JSON.stringify({ name: 'decoy-app', version: '9.9.9-decoy' }));
const transport = new StdioClientTransport({ command: process.execPath, args: [entrypoint], cwd: decoyFolder, env: { TRACELAB_API_URL: api, TRACELAB_FRONTEND_URL: web, TRACELAB_API_KEY: 'tl_contract_test', npm_package_name: 'decoy-app', npm_package_version: '9.9.9-decoy' }, stderr: 'pipe' });
transport.stderr?.on('data', () => {});
const client = new Client(hostAgent);
const checks = [];
const url = (kind) => `${web}/${kind === 'evidence' ? kind : kind + 's'}/${ids[kind]}`;
async function check(tool, args, expectedCalls, links, verify, expectedQueries) {
  const start = calls.length;
  const result = await client.callTool({ name: `tracelab_${tool}`, arguments: args });
  assert.ok(!result.isError, `${tool}/${args.action}: ${JSON.stringify(result)}`);
  assert.deepEqual(calls.slice(start).map(call => call.key), expectedCalls);
  assert.ok(calls.slice(start).every(call => call.authenticated), 'Every HTTP request uses the MCP API-key credential');
  assert.deepEqual([...new Set(calls.slice(start).map(call => call.userAgent))], [clientString], `${tool}/${args.action}: every HTTP request names the package, its version and the host agent`);
  // One id for the whole tool call, however many requests it made, and a new one each time.
  const toolCalls = [...new Set(calls.slice(start).map(call => call.toolCall))];
  assert.equal(toolCalls.length, 1, `${tool}/${args.action}: every HTTP request of one tool call carries the same id`);
  assert.match(String(toolCalls[0]), toolCallId, `${tool}/${args.action}: the tool call's id is a random UUID`);
  assert.ok(!toolCallsSeen.has(toolCalls[0]), `${tool}/${args.action}: the id was not used by an earlier tool call`);
  toolCallsSeen.add(toolCalls[0]);
  const value = args.action === 'export' ? result.content[0].text : JSON.parse(result.content[0].text);
  for (const [field, target] of Object.entries(links)) {
    const actual = field.split('.').reduce((node, key) => node?.[key], value);
    assert.equal(actual, target, `${tool}/${args.action} canonical ${field}`);
  }
  if (expectedQueries !== undefined) assert.deepEqual(calls.slice(start).map(call => call.query), expectedQueries, `${tool}/${args.action} exact query strings`);
  verify?.(value);
  checks.push({ tool, action: args.action, links: Object.keys(links).length, http: expectedCalls, queries: calls.slice(start).map(call => call.query) });
}
try {
  await client.connect(transport);
  // The installed verb must guide old clients to the contract after the record move.
  const legacy = await client.callTool({ name: 'create_mission', arguments: {} });
  assert.equal(legacy.isError, true);
  assert.match(legacy.content[0].text, /Use tracelab_mission\(action="create"/);
  const contractPath = 'rbook/contracts/mission-authoring-contract.md';
  assert.ok(legacy.content[0].text.includes(contractPath));
  assert.ok(readFileSync(path.resolve(root, '../..', contractPath), 'utf8').includes('create_mission'));
  assert.equal(calls.length, 0, 'A legacy tool migration error must not create a mission');
  // An old name whose arguments have changed since must not be said to take the same ones.
  const legacyRead = await client.callTool({ name: 'get_document_content', arguments: { document_id: ids.document, page: 2 } });
  assert.equal(legacyRead.isError, true);
  assert.match(legacyRead.content[0].text, /Use tracelab_document\(action="get_content"/);
  assert.doesNotMatch(legacyRead.content[0].text, /same parameters/);
  assert.equal(calls.length, 0, 'A legacy tool migration error must not read a document');
  checks.push({ tool: 'create_mission', action: 'migration_error', links: 0, http: [], queries: [] });
  checks.push({ tool: 'get_document_content', action: 'migration_error', links: 0, http: [], queries: [] });
  const tools = (await client.listTools()).tools;
  const homeDescription = tools.find(tool => tool.name === 'tracelab_home').description;
  assert.match(homeDescription, /within the last 3 days/);
  assert.match(homeDescription, /viewed/);
  assert.match(homeDescription, /completed_missions_new/);
  // Exercise the example exposed by the installed tool, not a hand-copied fixture.
  const outputField = tools.find(tool => tool.name === 'tracelab_mission').inputSchema.properties.expected_output_schema;
  assert.equal(outputField.type, 'object');
  const outputDescriptor = JSON.parse(outputField.description.split('Example: ')[1]);
  for (const field of ['kind', 'title', 'format']) {
    assert.ok(typeof outputDescriptor[field] === 'string' && outputDescriptor[field].trim(), `Documented output descriptor requires ${field} for compilation`);
  }
  mission.expected_output_schema = outputDescriptor;
  preview.deliverable_schemas = [outputDescriptor];
  assert.equal(tools.length, 9);
  assert.equal(tools.reduce((count, tool) => count + tool.inputSchema.properties.action.enum.length, 0), 51, 'S69-READS action count (the 50 MCP-6 actions plus tracelab_home usage)');
  await check('search', { action: 'knowledge', query: 'provenance' }, ['POST /retrieval/search'], { 'results.0.document_url': url('document') });
  await check('project', { action: 'list' }, ['GET /projects'], { 'projects.0.url': url('project') });
  await check('project', { action: 'create', name: 'Project' }, ['POST /projects'], { 'project.url': url('project') });
  await check('project', { action: 'update', project_id: ids.project, name: 'Project' }, [`PUT /projects/${ids.project}`], { 'project.url': url('project') });
  await check('project', { action: 'stats', project_id: ids.project }, [`GET /projects/${ids.project}/stats`], { url: url('project') });
  await check('collection', { action: 'list' }, ['GET /collections'], { 'collections.0.url': url('collection') });
  await check('collection', { action: 'get', collection_id: ids.collection }, [`GET /collections/${ids.collection}`], { url: url('collection'), 'items.0.document_url': url('document') });
  await check('collection', { action: 'create', name: 'Collection' }, ['POST /collections'], { 'collection.url': url('collection') });
  await check('collection', { action: 'add', collection_id: ids.collection, chunk_id: ids.chunk }, [`POST /collections/${ids.collection}/chunks`], { collection_url: url('collection') });
  await check('collection', { action: 'synthesize', collection_id: ids.collection, save_as_report: true, report_title: 'Report' }, ['POST /synthesize'], { collection_url: url('collection'), report_url: url('report') }, value => assert.equal(value.synthesis, markdown));
  await check('collection', { action: 'export', collection_id: ids.collection }, [`GET /collections/${ids.collection}/export`], {}, value => assert.equal(value, markdown));
  await check('report', { action: 'list' }, ['GET /reports'], { 'reports.0.url': url('report') }, value => assert.equal(value.reports[0].origin, 'written'), ['page=1&page_size=20']);
  await check('report', { action: 'list', origin: ['written', 'librarian'] }, ['GET /reports'], {}, value => assert.equal(value.reports[0].origin, 'written'), ['page=1&page_size=20&origin=written&origin=librarian']);
  await check('report', { action: 'get', report_id: ids.report }, [`GET /reports/${ids.report}`], { url: url('report') }, value => { assert.equal(value.content, markdown); assert.deepEqual(value.citations, references); assert.equal(value.origin, 'written'); assert.equal(value.origin_label, report.origin_label); assert.equal(value.sources[0].name, 'Document'); assert.equal(value.sources[0].href, report.sources[0].href); });
  await check('report', { action: 'create', title: 'Report', collection_id: ids.collection }, ['POST /reports'], { 'report.url': url('report') });
  await check('report', { action: 'export', report_id: ids.report }, [`GET /reports/${ids.report}`], {}, value => assert.equal(value, markdown));
  await check('document', { action: 'get_content', document_id: ids.document }, [`GET /documents/${ids.document}`, `GET /documents/${ids.document}/content`], { url: url('document') }, value => { assert.equal(value.content, markdown); assert.deepEqual(value.pagination, { offset: 0, limit: 40000, total_characters: [...markdown].length, next_offset: null, has_more: false }); }, ['', 'offset=0&limit=40000']);
  // The old paging arguments are refused through the installed server, with the replacement named.
  {
    const before = calls.length;
    const refused = await client.callTool({ name: 'tracelab_document', arguments: { action: 'get_content', document_id: ids.document, page: 2 } });
    assert.equal(refused.isError, true);
    assert.match(refused.content[0].text, /^Invalid input: page: get_content no longer pages by passages\. Use offset and limit/);
    assert.equal(calls.length, before, 'A refused get_content makes no request');
    checks.push({ tool: 'document', action: 'get_content_old_paging_refused', links: 0, http: [], queries: [] });
  }
  await check('document', { action: 'upload', project_id: ids.project, name: 'Document', content: Buffer.from(markdown).toString('base64'), content_type: 'text/markdown' }, ['POST /documents/upload'], { 'document.url': url('document') });
  await check('mission', { action: 'list' }, ['GET /missions'], { 'missions.0.url': url('mission') }, value => { assert.deepEqual(value.missions[0].references, references); assert.deepEqual(value.missions[0].expected_output_schema, outputDescriptor); });
  await check('mission', { action: 'get', mission_id: ids.mission }, [`GET /missions/${ids.mission}`], { url: url('mission') }, value => { assert.deepEqual(value.references, references); assert.deepEqual(value.context, mission.context); assert.deepEqual(value.expected_output_schema, outputDescriptor); });
  await check('mission', { action: 'create', mission_id: 'MIGRATION-1', title: 'Mission', objective: mission.objective, success_criteria: mission.success_criteria, project_id: ids.project, context: mission.context, references, expected_output_schema: outputDescriptor }, ['POST /missions'], { 'mission.url': url('mission') }, () => { assert.deepEqual(calls.at(-1).body.expected_output_schema, outputDescriptor); assert.deepEqual(calls.at(-1).body.references, references); if (calls.at(-1).key.startsWith('POST')) assert.deepEqual(calls.at(-1).body.context, mission.context); });
  await check('mission', { action: 'update', mission_id: ids.mission, title: 'Mission', references, expected_output_schema: outputDescriptor }, [`PATCH /missions/${ids.mission}`], { 'mission.url': url('mission') }, () => { assert.deepEqual(calls.at(-1).body.expected_output_schema, outputDescriptor); assert.deepEqual(calls.at(-1).body.references, references); if (calls.at(-1).key.startsWith('POST')) assert.deepEqual(calls.at(-1).body.context, mission.context); });
  // S64: read each complete immutable worker artifact through the installed SDK.
  const fixtureRoot = fileURLToPath(new URL('../../../tests/fixtures/authored_scope_v1/', import.meta.url));
  const fixtureManifest = JSON.parse(readFileSync(path.join(fixtureRoot, 'manifest.json'), 'utf8'));
  const priorMission = { ...mission };
  for (const output of fixtureManifest.outputs) {
    const audit = JSON.parse(readFileSync(path.join(fixtureRoot, output.expected), 'utf8'));
    const fullText = readFileSync(path.join(fixtureRoot, output.persisted), 'utf8');
    const original = readFileSync(path.join(fixtureRoot, output.pre_render), 'utf8');
    Object.assign(mission, { status: output.mission_outcome === 'complete' ? 'completed' : 'validation_failed', result_markdown: fullText, result_protocol: { report_metadata: { forensic: { authored_scope_validation: audit, original_synthesis: { ...audit.pre_render, text: original } } } }, execution_metadata: { final_outcome: { authored_scope_validation: audit, delivery_quality: output.delivery_quality } } });
    await check('mission', { action: 'get', mission_id: ids.mission, include_execution_metadata: true }, [`GET /missions/${ids.mission}`], {}, value => {
      assert.equal(value.status, mission.status);
      assert.equal(value.result_markdown, fullText);
      assert.equal(createHash('sha256').update(value.result_markdown).digest('hex'), audit.persisted.sha256);
      assert.deepEqual(value.result_protocol, mission.result_protocol);
      assert.deepEqual(value.execution_metadata.final_outcome, mission.execution_metadata.final_outcome);
    });
  }
  for (const key of Object.keys(mission)) if (!(key in priorMission)) delete mission[key];
  Object.assign(mission, priorMission);
  await check('mission_execution', { action: 'submit', mission_id: ids.mission }, [`POST /missions/${ids.mission}/submit`], { url: url('mission') }, value => assert.deepEqual(value.warnings, submitWarnings));
  // Older servers omit warnings; the additive client field stays a list.
  route('POST', `/missions/${ids.mission}/submit`, { uuid: ids.mission, mission_id: mission.mission_id, status: 'queued', mode: 'worker' });
  await check('mission_execution', { action: 'submit', mission_id: ids.mission }, [`POST /missions/${ids.mission}/submit`], { url: url('mission') }, value => assert.deepEqual(value.warnings, []));
  await check('mission_execution', { action: 'status', mission_id: ids.mission }, [`GET /missions/${ids.mission}/status`], { url: url('mission') });
  const exactReferences = [{ url: 'https://docs.example.test/page?scope=' + 'x'.repeat(600) }];
  await check('mission', { action: 'create', mission_id: 'EXACT-1', title: 'Exact pages', objective: mission.objective, success_criteria: mission.success_criteria, project_id: ids.project, references: exactReferences, context: { authored_scope: authoredScope, unrelated: 'keep' } }, ['POST /missions'], {}, () => { assert.deepEqual(calls.at(-1).body.references, exactReferences); assert.equal(calls.at(-1).body.context.unrelated, 'keep'); assert.deepEqual(calls.at(-1).body.context.authored_scope, authoredScope); });
  await check('mission', { action: 'update', mission_id: ids.mission, references: [], context: { authored_scope: {} } }, [`PATCH /missions/${ids.mission}`], {}, () => { assert.deepEqual(calls.at(-1).body.references, []); assert.deepEqual(calls.at(-1).body.context, { authored_scope: {} }); });
  await check('mission', { action: 'update', mission_id: ids.mission, references: null, context: null }, [`PATCH /missions/${ids.mission}`], {}, () => { assert.equal(calls.at(-1).body.references, null); assert.equal(calls.at(-1).body.context, null); });
  await check('mission_execution', { action: 'preview', mission_id: ids.mission }, [`GET /missions/${ids.mission}/contract-preview`], { 'preview.url': url('mission') }, value => { assert.deepEqual(value.full, preview); for (const key of ['authored_scope', 'canonical_contract_id', 'canonical_contract_sha256', 'compiler_semantic_revision', 'compiler_source_revision']) assert.deepEqual(value.preview[key], preview[key]); });
  await check('evidence', { action: 'list', project_id: ids.project }, ['GET /evidence'], { 'entries.0.url': url('evidence'), 'notes.0.project_url': url('project') }, value => assert.equal(value.entries[0].source_url, archivedUrl));
  await check('evidence', { action: 'search', project_id: ids.project, q: 'claim' }, ['GET /evidence/search'], { 'entries.0.url': url('evidence') }, value => assert.equal(value.entries[0].source_url, archivedUrl));
  await check('evidence', { action: 'capture', project_id: ids.project, session_key: 'test', entries: [{ claim: 'Claim', source_url: archivedUrl, disposition: 'supporting' }] }, ['POST /evidence/capture'], { 'entries.0.url': url('evidence') });
  await check('evidence', { action: 'note', project_id: ids.project, session_key: 'test', note_key: 'working', content: markdown }, ['PUT /evidence/notes/working'], { project_url: url('project') }, value => assert.equal(value.content, markdown));
  await check('evidence', { action: 'promote', project_id: ids.project, session_key: 'test', target: 'document' }, ['POST /evidence/promote'], { report_url: url('report'), document_url: url('document') });

  await check('home', { action: 'snapshot' }, ['GET /home'], { 'activity.items.0.url': url('mission'), 'activity.items.1.url': url('report'), 'activity.items.2.url': `${web}/evidence?project_id=${ids.project}`, 'recent_reports.items.0.url': url('report'), 'recent_projects.items.0.url': url('project'), 'favorites.items.0.url': url('project'), 'evidence_activity.items.0.url': `${web}/evidence?project_id=${ids.project}` }, value => { assert.equal(value.missions.total, 83); assert.equal(value.activity.new_total, 2); assert.equal(value.activity.items[0].title, markdown); assert.equal(value.activity.items[0].new, true); assert.equal(value.activity.items[0].viewed, false); assert.equal(value.activity.items[1].viewed, true); assert.equal(value.recent_reports.items[0].title, markdown); assert.equal(value.recent_reports.items[0].href, recentReport.href); }, ['']);
  await check('home', { action: 'favorites', page: 2, page_size: 3, project_id: ids.project }, ['GET /home/favorites'], { 'items.0.url': url('project') }, value => assert.equal(value.total, 83), [`page=2&page_size=3&project_id=${ids.project}`]);
  await check('search', { action: 'navigate', q: 'A & B', entity_type: 'document', page: 2, page_size: 3 }, ['GET /navigation/search'], { 'groups.0.items.0.url': url('document') }, value => { assert.equal(value.groups[0].total, 83); assert.equal(value.groups[0].items[0].href, `/documents/${ids.document}`); }, ['q=A+%26+B&entity_type=document&page=2&page_size=3']);
  await check('evidence', { action: 'get', entry_id: ids.evidence }, [`GET /evidence/${ids.evidence}`], { 'entry.url': url('evidence'), 'links.0.url': url('report') }, value => assert.equal(value.entry.source_url, archivedUrl), ['']);
  await check('document', { action: 'list', project_id: ids.project, processed: false, search: 'A & B', page: 2, page_size: 3 }, ['GET /documents'], { 'data.0.url': url('document') }, value => assert.equal(value.total, 83), [`project_id=${ids.project}&processed=false&search=A+%26+B&page=2&page_size=3`]);
  await check('project', { action: 'get', project_id: ids.project }, [`GET /projects/${ids.project}`], { url: url('project') }, undefined, ['']);
  await check('collection', { action: 'documents', collection_id: ids.collection, page: 2, page_size: 3 }, [`GET /collections/${ids.collection}/documents`], { url: url('collection'), 'items.0.url': url('document') }, value => assert.equal(value.total, 83), ['page=2&page_size=3']);
  await check('collection', { action: 'mission_seed', collection_id: ids.collection }, [`GET /collections/${ids.collection}/mission-seed`], { url: url('collection'), project_url: url('project'), 'references.0.document_url': url('document') }, value => { assert.equal(value.background, markdown); assert.deepEqual(value.references, [{ ...seed.references[0], document_url: url('document') }]); assert.deepEqual(value.context, seed.context); }, ['']);
  await check('mission_execution', { action: 'logs', mission_id: ids.mission, limit: 3 }, [`GET /missions/${ids.mission}/logs`], { url: url('mission'), 'logs.0.url': url('mission') }, value => { assert.equal(value.empty, false); assert.equal(value.logs[0].message, markdown); }, ['limit=3']);
  await check('mission_execution', { action: 'events', mission_id: ids.mission, limit: 3 }, ['GET /missions/events/recent'], { 'events.0.url': url('mission') }, value => { assert.equal(value.empty, false); assert.deepEqual(value.events[0].details.references, references); }, [`mission_id=${ids.mission}&limit=3`]);
  await check('mission', { action: 'list', project_id: ids.project, sort: 'updated_desc', page: 2, page_size: 3 }, ['GET /missions'], {}, undefined, [`page=2&page_size=3&project_id=${ids.project}&sort=updated_desc`]);
  await check('collection', { action: 'list', project_id: ids.project, page: 2, page_size: 3 }, ['GET /collections'], {}, undefined, [`project_id=${ids.project}&page=2&page_size=3`]);
  await check('collection', { action: 'get', collection_id: ids.collection }, [`GET /collections/${ids.collection}`], {}, value => assert.equal(value.instructions, markdown), ['']);
  await check('collection', { action: 'create', name: 'Collection', instructions: markdown }, ['POST /collections'], {}, value => { assert.equal(calls.at(-1).body.instructions, markdown); assert.equal(value.collection.instructions, markdown); }, ['']);
  for (const relation of [{ report_id: ids.report }, { document_id: ids.document }]) {
    const filters = { tag: 'A & B', created_from: '2026-09-01', created_until: '2026-09-14', source_id: ids.evidence, ...relation };
    const filterQuery = new URLSearchParams(filters).toString();
    await check('evidence', { action: 'list', project_id: ids.project, ...filters }, ['GET /evidence'], {}, undefined, [`project_id=${ids.project}&${filterQuery}&page=1&page_size=20`]);
    await check('evidence', { action: 'search', project_id: ids.project, q: 'A & B', ...filters }, ['GET /evidence/search'], {}, undefined, [`project_id=${ids.project}&q=A+%26+B&${filterQuery}&page=1&page_size=20`]);
  }
  await check('report', { action: 'export', report_id: ids.report, format: 'md' }, [`GET /reports/${ids.report}/export`], {}, value => assert.equal(value, markdown), ['format=md']);
  await check('report', { action: 'export', report_id: ids.report, format: 'json' }, [`GET /reports/${ids.report}/export`], {}, value => assert.equal(value, jsonExport), ['format=json']);
  await check('report', { action: 'export', report_id: ids.report, format: 'txt' }, [`GET /reports/${ids.report}/export`], {}, value => assert.equal(value, markdown), ['format=txt']);
  for (const enable_graph of [false, true]) {
    const body = { query: 'Research', top_k: 3, project_id: ids.project, source_type: 'report', date_from: '2026-01-01', date_to: '2026-09-14', enable_graph };
    await check('search', { action: 'pedr', ...body }, ['POST /pedr/search'], { 'results.0.document_url': url('document') }, value => { assert.deepEqual(value.metadata, pedrMetadata); assert.equal(value.results[0].content, markdown); assert.deepEqual(calls.at(-1).body, body); }, ['']);
  }
  await check('search', { action: 'knowledge', query: 'Research', source_type: 'report', date_from: '2026-01-01', date_to: '2026-09-14' }, ['POST /retrieval/search'], {}, () => assert.deepEqual(calls.at(-1).body, { query: 'Research', top_k: 10, source_type: 'report', date_from: '2026-01-01', date_to: '2026-09-14' }), ['']);
  // MCP-2 (sprint-52): non-destructive actions (local fake API only) and Sprint 52 reads.
  await check('mission_execution', { action: 'cancel', mission_id: ids.mission }, [`PATCH /missions/${ids.mission}`], { 'mission.url': url('mission') }, () => assert.deepEqual(calls.at(-1).body, { status: 'cancelled' }), ['']);
  await check('mission_execution', { action: 'promote_report', mission_id: ids.mission }, [`POST /missions/${ids.mission}/promote-report`], { url: url('mission'), document_url: url('document') }, value => assert.equal(value.document_name, markdown), ['']);
  await check('document', { action: 'process', document_id: ids.document }, [`POST /documents/${ids.document}/process`], { url: url('document') }, value => assert.equal(value.message, markdown), ['']);
  await check('collection', { action: 'update', collection_id: ids.collection, name: 'Collection', instructions: markdown }, [`PUT /collections/${ids.collection}`], { 'collection.url': url('collection') }, value => { assert.deepEqual(calls.at(-1).body, { name: 'Collection', instructions: markdown }); assert.equal(value.collection.instructions, markdown); }, ['']);
  await check('collection', { action: 'add_document', collection_id: ids.collection, document_id: ids.document }, [`POST /collections/${ids.collection}/documents`], { url: url('document'), collection_url: url('collection') }, value => { assert.deepEqual(calls.at(-1).body, { document_id: ids.document }); assert.equal(value.name, markdown); }, ['']);
  await check('report', { action: 'update', report_id: ids.report, title: 'Report', status: 'final' }, [`PUT /reports/${ids.report}`], { 'report.url': url('report') }, value => { assert.deepEqual(calls.at(-1).body, { title: 'Report', status: 'final' }); assert.equal(value.report.content, markdown); }, ['']);
  await check('project', { action: 'neighborhood', root_type: 'project', root_id: ids.project, depth: 2 }, ['GET /graph/neighborhood'], { 'root.url': url('project'), 'nodes.1.url': url('document'), 'nodes.2.url': url('collection'), 'nodes.3.url': url('mission'), 'nodes.4.url': url('report'), 'nodes.5.url': url('evidence') }, value => { assert.equal(value.groups[0].total, 83); assert.equal(value.nodes[0].title, markdown); assert.equal(value.truncated, true); }, [`root_type=project&root_id=${ids.project}&depth=2&per_relation_limit=12&max_nodes=60`]);
  // ACT-1 (decision #459): recent-activity reads.
  await check('home', { action: 'activity', page: 2, page_size: 3 }, ['GET /activity'], { 'items.0.url': url('mission'), 'items.1.url': url('report'), 'items.2.url': `${web}/evidence?project_id=${ids.project}` }, value => { assert.equal(value.total, 83); assert.equal(value.new_total, 2); assert.equal(value.items[0].title, markdown); assert.equal(value.items[0].href, `/missions/${ids.mission}`); assert.equal(value.items[0].new, true); assert.equal(value.items[0].viewed, false); assert.equal(value.items[1].viewed, true); }, ['page=2&page_size=3']);
  await check('home', { action: 'activity_summary' }, ['GET /activity/summary'], {}, value => { assert.equal(value.new_total, 6); assert.equal(value.completed_missions_new, 1); assert.deepEqual(value.by_type, activitySummary.by_type); }, ['']);
  // S69-READS: the usage review comes back with nothing added or left out, for the weeks and first day asked for.
  await check('home', { action: 'usage' }, ['GET /admin/stats/usage-review'], {}, value => assert.deepEqual(value, usageReview), ['']);
  await check('home', { action: 'usage', weeks: 2, start: '2027-01-02' }, ['GET /admin/stats/usage-review'], {}, value => assert.deepEqual(value, usageReview), ['weeks=2&start=2027-01-02']);
  // MCP-6: ask keeps the answer and each citation's href, and adds the chunk's browser url.
  await check('search', { action: 'ask', project_id: ids.project, question: 'What does the research say?', max_tokens: 600 }, ['POST /search/ask'], { 'citations.0.url': `${web}${askHref}`, project_url: url('project') }, value => { assert.deepEqual(calls.at(-1).body, { project_id: ids.project, question: 'What does the research say?', max_tokens: 600 }); assert.equal(value.answer, markdown); assert.equal(value.citations[0].href, askHref); assert.equal(value.no_evidence, false); }, ['']);
  assert.ok(calls.some(call => call.key === 'POST /documents/upload'), 'The upload, which builds its own headers, was exercised');
  assert.ok(checks.some(row => row.http.length > 1), 'A tool call that makes more than one request was exercised');
  assert.ok(calls.every(call => !call.injected), 'No request carried a header the host agent tried to add through its name');
  // Tool calls that run at the same time keep their own ids: three calls of two requests each.
  const together = calls.length;
  await Promise.all([1, 2, 3].map(() => client.callTool({ name: 'tracelab_document', arguments: { action: 'get_content', document_id: ids.document } })));
  const perCall = new Map();
  for (const call of calls.slice(together)) perCall.set(call.toolCall, (perCall.get(call.toolCall) ?? 0) + 1);
  assert.deepEqual([...perCall.values()], [2, 2, 2], 'Three tool calls at once: three ids, two requests under each');
  for (const id of perCall.keys()) { assert.match(String(id), toolCallId); assert.ok(!toolCallsSeen.has(id), 'A tool call at once reused an earlier id'); toolCallsSeen.add(id); }
  console.log(JSON.stringify({ clientString, toolCalls: toolCallsSeen.size, passed: checks.length, generatedLinks: checks.reduce((sum, row) => sum + row.links, 0), httpRequests: calls.length, checks }, null, 2));
} finally {
  await client.close();
  await transport.close();
  await new Promise(resolve => server.close(resolve));
  rmSync(decoyFolder, { recursive: true, force: true });
}
