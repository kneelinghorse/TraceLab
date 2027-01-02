/**
 * From 3.0.0 every request says which tool call it belongs to and which agent is calling.
 *
 * One tool call can make several requests to the API. Each carries the same random id in
 * `X-TraceLab-Tool-Call`, so the server can count the call once. Once the MCP handshake
 * has told this server the host agent's name, that name follows the package's own in
 * `User-Agent`.
 */
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { CLIENT_STRING, noteHostAgent } from './client-string.js';

const ID = '00000000-0000-4000-8000-000000000001';
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const mockFetch = vi.fn();
const saved = { ...process.env };
type Sent = { path: string; headers: Record<string, string> };
const sent: Sent[] = [];

beforeAll(() => {
  vi.stubGlobal('fetch', mockFetch);
  delete process.env.TRACELAB_TOKEN;
  process.env.TRACELAB_API_KEY = 'tl_tool-call-test';
  process.env.TRACELAB_API_URL = 'http://localhost:8000';
});
afterAll(() => {
  vi.unstubAllGlobals();
  process.env = saved;
});
beforeEach(() => {
  mockFetch.mockReset();
  sent.length = 0;
});

const json = (payload: unknown) =>
  new Response(JSON.stringify(payload), { headers: { 'content-type': 'application/json' } });

/** An API that answers a document and its text, after `delay` milliseconds, and records what it was sent. */
function api(delay = 0) {
  mockFetch.mockImplementation(async (url: string, init: RequestInit) => {
    // Copied at once: a later request must not be able to change what this one is seen to have sent.
    sent.push({ path: new URL(url).pathname, headers: { ...(init.headers as Record<string, string>) } });
    if (delay) await new Promise((resolve) => setTimeout(resolve, delay));
    if (url.includes('/content')) {
      return json({ document_id: ID, content: 'The stored text.', total_characters: 16, offset: 0, next_offset: null });
    }
    if (url.includes('/documents/upload')) return json({ id: ID, name: 'a.md' });
    return json({ id: ID, name: 'a.md', file_type: 'md' });
  });
}
const ids = () => sent.map((request) => request.headers['X-TraceLab-Tool-Call']);

async function tools() {
  return await import('./index.js');
}
const readContent = { action: 'get_content', document_id: ID };

describe('one id per tool call', () => {
  it('is on every request the tool call makes, and is the same on each', async () => {
    api();
    const result = await (await tools()).callTool('tracelab_document', readContent);
    expect(result.isError).toBeFalsy();
    // Reading a document's text asks for the document, then for its text.
    expect(sent.map((request) => request.path)).toEqual([
      `/api/v1/documents/${ID}`,
      `/api/v1/documents/${ID}/content`,
    ]);
    expect(ids()[0]).toMatch(UUID);
    expect(new Set(ids()).size).toBe(1);
  });

  it('is a new one for the next tool call', async () => {
    api();
    const { callTool } = await tools();
    await callTool('tracelab_document', readContent);
    await callTool('tracelab_document', readContent);
    expect(ids()).toHaveLength(4);
    expect(ids()[0]).toBe(ids()[1]);
    expect(ids()[2]).toBe(ids()[3]);
    expect(ids()[2]).not.toBe(ids()[0]);
    expect(ids()[2]).toMatch(UUID);
  });

  it('keeps two tool calls that run at the same time apart', async () => {
    api(5);
    const { callTool } = await tools();
    await Promise.all([
      callTool('tracelab_document', readContent),
      callTool('tracelab_document', readContent),
      callTool('tracelab_document', readContent),
    ]);
    expect(ids()).toHaveLength(6);
    const perCall = new Map<string, number>();
    for (const id of ids()) perCall.set(id, (perCall.get(id) ?? 0) + 1);
    // Three calls, three ids, two requests under each.
    expect([...perCall.values()]).toEqual([2, 2, 2]);
  });

  it('is on an upload, which builds its own headers', async () => {
    api();
    const result = await (await tools()).callTool('tracelab_document', {
      action: 'upload',
      project_id: ID,
      name: 'a.md',
      content: Buffer.from('# a').toString('base64'),
      content_type: 'text/markdown',
    });
    expect(result.isError).toBeFalsy();
    const upload = sent.find((request) => request.path.endsWith('/documents/upload'))!;
    expect(upload.headers['X-TraceLab-Tool-Call']).toMatch(UUID);
    expect(Object.keys(upload.headers).map((name) => name.toLowerCase())).not.toContain('content-type');
  });

  it('is on the request of a tool call that the API refuses', async () => {
    mockFetch.mockImplementation(async (url: string, init: RequestInit) => {
      sent.push({ path: new URL(url).pathname, headers: { ...(init.headers as Record<string, string>) } });
      return new Response(JSON.stringify({ detail: 'Document not found' }), { status: 404 });
    });
    const result = await (await tools()).callTool('tracelab_document', readContent);
    expect(result.isError).toBe(true);
    // The answer is worded as it was before the call was given an id.
    expect(result.content[0].text).toBe(
      'API Error (404): API request failed: 404 \nDetails: {"detail":"Document not found"}'
    );
    expect(ids()[0]).toMatch(UUID);
  });

  it('is on the request of a tool call whose request never gets an answer', async () => {
    mockFetch.mockImplementation(async (url: string, init: RequestInit) => {
      sent.push({ path: new URL(url).pathname, headers: { ...(init.headers as Record<string, string>) } });
      throw new TypeError('fetch failed');
    });
    const result = await (await tools()).callTool('tracelab_document', readContent);
    expect(result.isError).toBe(true);
    expect(result.content[0].text).toBe('Error: fetch failed');
    expect(ids()).toHaveLength(1);
    expect(ids()[0]).toMatch(UUID);
  });

  it('is not sent by a request made outside any tool call', async () => {
    api();
    const { TraceLabClient } = await import('./api-client.js');
    await new TraceLabClient({ baseUrl: 'http://localhost:8000', apiKey: 'tl_x' }).getDocument(ID);
    expect(sent).toHaveLength(1);
    expect(Object.keys(sent[0].headers)).not.toContain('X-TraceLab-Tool-Call');
  });

  it('does not leak from a finished tool call into what follows', async () => {
    api();
    const { callTool } = await tools();
    await callTool('tracelab_document', readContent);
    const { TraceLabClient } = await import('./api-client.js');
    await new TraceLabClient({ baseUrl: 'http://localhost:8000', apiKey: 'tl_x' }).getDocument(ID);
    expect(Object.keys(sent.at(-1)!.headers)).not.toContain('X-TraceLab-Tool-Call');
  });

  it('answers an unknown tool and a renamed one as before, without calling the API', async () => {
    api();
    const { callTool } = await tools();
    const unknown = await callTool('no_such_tool', {});
    expect(unknown.isError).toBe(true);
    expect(unknown.content[0].text).toBe('Unknown tool: no_such_tool');
    const renamed = await callTool('get_document_content', { document_id: ID });
    expect(renamed.isError).toBe(true);
    expect(renamed.content[0].text).toContain('tracelab_document(action="get_content"');
    expect(sent).toHaveLength(0);
  });

  it('answers invalid input as before', async () => {
    api();
    const result = await (await tools()).callTool('tracelab_document', { action: 'get_content' });
    expect(result.isError).toBe(true);
    expect(result.content[0].text).toMatch(/^Invalid input: /);
    expect(sent).toHaveLength(0);
  });
});

describe('the host agent on requests', () => {
  it('is named after the package once the handshake has supplied it', async () => {
    api();
    const { callTool } = await tools();
    noteHostAgent({ name: 'claude-code', version: '2.1.0' });
    try {
      await callTool('tracelab_document', readContent);
      expect(sent.map((request) => request.headers['User-Agent'])).toEqual([
        `${CLIENT_STRING} claude-code/2.1.0`,
        `${CLIENT_STRING} claude-code/2.1.0`,
      ]);
    } finally {
      noteHostAgent(undefined);
    }
  });

  it('is left out until then', async () => {
    api();
    const { callTool } = await tools();
    noteHostAgent(undefined);
    await callTool('tracelab_document', readContent);
    expect(sent.map((request) => request.headers['User-Agent'])).toEqual([CLIENT_STRING, CLIENT_STRING]);
  });

  it('is replaced, not added to, when it is supplied again', async () => {
    api();
    const { callTool } = await tools();
    noteHostAgent({ name: 'claude-code', version: '2.1.0' });
    noteHostAgent({ name: 'codex', version: '0.9' });
    try {
      await callTool('tracelab_document', readContent);
      expect(sent[0].headers['User-Agent']).toBe(`${CLIENT_STRING} codex/0.9`);
    } finally {
      noteHostAgent(undefined);
    }
  });

  it('is worked out once for the same handshake, however many calls follow', async () => {
    api();
    const { callTool } = await tools();
    let reads = 0;
    const host = {
      get name() {
        reads += 1;
        return 'claude-code';
      },
      version: '2.1.0',
    };
    noteHostAgent(host);
    noteHostAgent(host);
    noteHostAgent(host);
    try {
      await callTool('tracelab_document', readContent);
      expect(sent[0].headers['User-Agent']).toBe(`${CLIENT_STRING} claude-code/2.1.0`);
      expect(reads).toBe(1);
    } finally {
      noteHostAgent(undefined);
    }
  });

  it('is on an upload too', async () => {
    api();
    const { callTool } = await tools();
    noteHostAgent({ name: 'claude-code', version: '2.1.0' });
    try {
      await callTool('tracelab_document', {
        action: 'upload',
        project_id: ID,
        name: 'a.md',
        content: Buffer.from('# a').toString('base64'),
        content_type: 'text/markdown',
      });
      const upload = sent.find((request) => request.path.endsWith('/documents/upload'))!;
      expect(upload.headers['User-Agent']).toBe(`${CLIENT_STRING} claude-code/2.1.0`);
    } finally {
      noteHostAgent(undefined);
    }
  });
});
