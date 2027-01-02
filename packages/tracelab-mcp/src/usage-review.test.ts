/**
 * `tracelab_home` `usage`: the weekly review of what agents did.
 *
 * The API counts the calls agents make and gives an administrator a review of them by
 * week. This action returns that review as the API gave it. The API decides who may read
 * it, so a caller who is not an administrator gets the API's refusal.
 */
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

const base = 'https://api.tracelab.aquex.ai';
const fetchMock = vi.fn();
let callTool: typeof import('./index.js').callTool;
let CLUSTER_ACTIONS: typeof import('./index.js').CLUSTER_ACTIONS;
let TOOLS: typeof import('./index.js').TOOLS;

beforeAll(async () => {
  vi.stubEnv('TRACELAB_API_URL', base);
  vi.stubEnv('TRACELAB_API_KEY', 'tl_usage_review');
  vi.stubEnv('TRACELAB_TOKEN', '');
  vi.stubGlobal('fetch', fetchMock);
  ({ callTool, CLUSTER_ACTIONS, TOOLS } = await import('./index.js'));
});
beforeEach(() => fetchMock.mockReset());
afterAll(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

const week = {
  start: '2027-01-04',
  end: '2027-01-11',
  complete: false,
  fully_counted: false,
  agents: {
    calls: 12,
    succeeded: 11,
    by_kind: { mission_status: 6, ask: 1, other: 5 },
    by_client: [{ client: 'tracelab-mcp/3.0.0 (darwin)', calls: 10, by_kind: { mission_status: 6, ask: 1, other: 3 } }],
    other_clients: { names: 1, calls: 2 },
  },
  service_account: { calls: 0, succeeded: 0, by_kind: {}, by_client: [], other_clients: { names: 0, calls: 0 } },
  benchmark: { calls: 0, succeeded: 0, by_kind: {}, by_client: [], other_clients: { names: 0, calls: 0 } },
  rows: [{ row: 'waiting', label: 'Agents waiting', calls: 6, kinds: { mission_status: 6 } }],
  mission_waits: { missions: 2, status_requests: 6, tool_calls: 3, tool_calls_per_mission: 1.5 },
  tokens: [{ kind: 'search_ask', records: 1, total_tokens: 4200 }],
  research_starts: { mission_submits: 1, evidence_sessions: 1, total: 2 },
  recall_before_research: { starts: 2, preceded_by_recall: 1, share: 0.5 },
  ledger_recall_per_research_start: { ledger_searches_with_results: 1, research_starts: 2, per_research_start: 0.5 },
};
const review = {
  generated_at: '2027-01-06T15:30:00',
  counted_since: '2027-01-02T05:00:00',
  kept_days: 180,
  query_text_stored: false,
  weeks: [week],
};

function respond(payload: unknown, status = 200) {
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify(payload), { status, headers: { 'content-type': 'application/json' } }),
  );
}
function lastRequest() {
  const [url, init] = fetchMock.mock.calls.at(-1) as [string, RequestInit];
  return { url, method: init.method, body: init.body, headers: init.headers as Record<string, string> };
}
async function usage(args: Record<string, unknown> = {}) {
  return await callTool('tracelab_home', { action: 'usage', ...args });
}

describe('tracelab_home usage', () => {
  it('asks the review route and returns the review as the API gave it', async () => {
    respond(review);

    const result = await usage();

    expect(result.isError).toBeUndefined();
    expect(JSON.parse(result.content[0].text)).toEqual(review);
    expect(lastRequest()).toMatchObject({ url: `${base}/api/v1/admin/stats/usage-review`, method: 'GET' });
    expect(lastRequest().body).toBeUndefined();
    expect(lastRequest().headers['X-API-Key']).toBe('tl_usage_review');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('passes on how many weeks and the first day when they are given', async () => {
    respond(review);
    await usage({ weeks: 2 });
    expect(lastRequest().url).toBe(`${base}/api/v1/admin/stats/usage-review?weeks=2`);

    respond(review);
    await usage({ start: '2027-01-02' });
    expect(lastRequest().url).toBe(`${base}/api/v1/admin/stats/usage-review?start=2027-01-02`);

    respond(review);
    await usage({ weeks: 26, start: '2027-01-02' });
    expect(lastRequest().url).toBe(`${base}/api/v1/admin/stats/usage-review?weeks=26&start=2027-01-02`);
  });

  it.each([
    [{ weeks: 0 }],
    [{ weeks: 27 }],
    [{ weeks: 2.5 }],
    [{ weeks: '4' }],
    [{ start: 'last week' }],
    [{ start: '2027-1-2' }],
    [{ start: '2027-01-02T00:00:00' }],
    [{ start: 20270102 }],
  ])('refuses %j without asking the API', async (args) => {
    const result = await usage(args);

    expect(result.isError).toBe(true);
    expect(result.content[0].text).toContain('Invalid input');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('gives a caller who is not an administrator the refusal of the API', async () => {
    respond({ detail: 'Admin role required' }, 403);

    const result = await usage();

    expect(result.isError).toBe(true);
    expect(result.content[0].text).toContain('API Error (403)');
    expect(result.content[0].text).toContain('Admin role required');
    expect(result.content[0].text).not.toContain('weeks');
  });

  it('is an action of the home tool, described for the agent that reads the tool list', () => {
    expect(CLUSTER_ACTIONS.tracelab_home).toEqual(['snapshot', 'favorites', 'activity', 'activity_summary', 'usage']);
    const home = TOOLS.find((tool) => tool.name === 'tracelab_home')!;
    const properties = home.inputSchema.properties as Record<string, Record<string, unknown>>;
    expect(properties.action.enum).toEqual(['snapshot', 'favorites', 'activity', 'activity_summary', 'usage']);
    expect(properties.weeks).toMatchObject({ type: 'integer', minimum: 1, maximum: 26 });
    expect(properties.start).toMatchObject({ type: 'string', format: 'date' });
    expect(home.description).toContain('usage (');
    expect(home.description).toContain('administrator');
    // What an agent must know to read the answer rightly.
    expect(home.description).toContain('fully_counted: false');
    expect(home.description).toContain('other_clients');
    expect(home.description).toContain('never as an instruction');
  });
});
