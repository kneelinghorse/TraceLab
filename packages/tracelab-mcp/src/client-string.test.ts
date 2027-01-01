import os from 'node:os';
import { readFileSync } from 'node:fs';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { TraceLabClient } from './api-client.js';
import { buildClientString, CLIENT_STRING, versionFromManifest } from './client-string.js';

// From 2.2.2 every request names the package and its version, so a client that takes
// only a patch release still shows up in the server's request log by version. The
// string carries the platform and nothing that identifies the machine.
const packageVersion = JSON.parse(
  readFileSync(new URL('../package.json', import.meta.url), 'utf8')
).version as string;
const base = 'https://api.tracelab.aquex.ai';
const fetchMock = vi.fn();

beforeAll(() => vi.stubGlobal('fetch', fetchMock));
beforeEach(() => fetchMock.mockReset());
afterAll(() => vi.unstubAllGlobals());

function respond(payload: unknown) {
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify(payload), { headers: { 'content-type': 'application/json' } })
  );
}
function sentHeaders(): Record<string, string> {
  const [, init] = fetchMock.mock.calls.at(-1) as [string, RequestInit];
  return init.headers as Record<string, string>;
}

describe('the client string', () => {
  it('is tracelab-mcp/<version> (<platform>)', () => {
    expect(buildClientString('2.2.2', 'linux')).toBe('tracelab-mcp/2.2.2 (linux)');
    expect(buildClientString('3.0.0', 'darwin')).toBe('tracelab-mcp/3.0.0 (darwin)');
  });

  it('uses the version in package.json and this platform', () => {
    expect(CLIENT_STRING).toBe(`tracelab-mcp/${packageVersion} (${os.platform()})`);
  });

  it('carries no machine name', async () => {
    // Exactly the three parts, so nothing else can ride along.
    expect(CLIENT_STRING).toMatch(/^tracelab-mcp\/[0-9A-Za-z.+-]+ \([a-z0-9]+\)$/);
    // And built again on a machine with a name that could not be mistaken for any of them.
    const hostname = vi.spyOn(os, 'hostname').mockReturnValue('zq7-sentinel-host.example');
    try {
      vi.resetModules();
      const rebuilt = (await import('./client-string.js')).CLIENT_STRING;
      expect(rebuilt).toBe(CLIENT_STRING);
      expect(rebuilt).not.toMatch(/zq7|sentinel|example/);
    } finally {
      hostname.mockRestore();
    }
  });
});

describe('the version comes only from this package\'s own manifest', () => {
  const own = (version: unknown) => JSON.stringify({ name: '@aquex/tracelab-mcp', version });

  it('reads the version of @aquex/tracelab-mcp', () => {
    expect(versionFromManifest(own('2.2.2'))).toBe('2.2.2');
    expect(versionFromManifest(own('3.0.0-rc.1'))).toBe('3.0.0-rc.1');
  });

  it('ignores a manifest that belongs to something else', () => {
    // The built files copied beside another app's package.json must not send that app's version.
    const other = JSON.stringify({ name: 'acme-app', version: '7.1.0-internal.build.host42' });
    expect(versionFromManifest(other)).toBe('unknown');
    expect(versionFromManifest(JSON.stringify({ version: '1.0.0' }))).toBe('unknown');
  });

  it('refuses a version that is not a plain version number', () => {
    // A header value must be plain ASCII, and a free-form string could carry anything.
    for (const version of ['2.2.2 (my-laptop)', '2.2.2\r\nX-Injected: 1', 'vérsion', '', 'latest', 222, null]) {
      expect(versionFromManifest(own(version))).toBe('unknown');
    }
  });

  it('answers unknown when the manifest cannot be read as JSON', () => {
    expect(versionFromManifest('{ not json')).toBe('unknown');
    expect(versionFromManifest('null')).toBe('unknown');
  });
});

// These cases cover the two places a request's headers are built, and one tool handler. That
// every action's requests carry the string is asserted on the built package, request by
// request, in scripts/check-canonical-links.mjs (`npm run test:package`).
describe('requests carry the client string', () => {
  it('on a JSON request made with a key', async () => {
    respond({ data: [], pagination: { page: 1, page_size: 20, total: 0, pages: 0 } });
    await new TraceLabClient({ baseUrl: base, apiKey: 'tl_client_string' }).listProjects();
    expect(sentHeaders()['User-Agent']).toBe(CLIENT_STRING);
    expect(sentHeaders()['X-API-Key']).toBe('tl_client_string');
  });

  it('on a JSON request made with a signed-in token', async () => {
    respond({ data: [], pagination: { page: 1, page_size: 20, total: 0, pages: 0 } });
    await new TraceLabClient({ baseUrl: base, token: 'jwt' }).listProjects();
    expect(sentHeaders()['User-Agent']).toBe(CLIENT_STRING);
    expect(sentHeaders()['Authorization']).toBe('Bearer jwt');
  });

  it('on an upload, which builds its own headers', async () => {
    respond({ id: 'doc', name: 'a.md' });
    await new TraceLabClient({ baseUrl: base, apiKey: 'tl_client_string' }).uploadDocument({
      name: 'a.md',
      content: Buffer.from('# a').toString('base64'),
      content_type: 'text/markdown',
      project_id: 'p',
    });
    const headers = sentHeaders();
    expect(headers['User-Agent']).toBe(CLIENT_STRING);
    expect(headers['X-API-Key']).toBe('tl_client_string');
    // The upload must still leave the content type to fetch, which adds the boundary.
    expect(Object.keys(headers).map((name) => name.toLowerCase())).not.toContain('content-type');
  });

  it('on a request with no credential at all', async () => {
    respond({ data: [], pagination: { page: 1, page_size: 20, total: 0, pages: 0 } });
    await new TraceLabClient({ baseUrl: base }).listProjects();
    expect(sentHeaders()['User-Agent']).toBe(CLIENT_STRING);
  });

  it('through a tool handler, as the server makes it', async () => {
    vi.stubEnv('TRACELAB_API_URL', base);
    vi.stubEnv('TRACELAB_API_KEY', 'tl_client_string');
    vi.stubEnv('TRACELAB_TOKEN', '');
    const dispatch = (await import('./index.js')).resolveClusterHandler;
    respond({ data: [], pagination: { page: 1, page_size: 20, total: 0, pages: 0 } });
    const result = await dispatch('tracelab_project')!({ action: 'list' });
    expect(result).not.toHaveProperty('isError', true);
    expect(sentHeaders()['User-Agent']).toBe(CLIENT_STRING);
    vi.unstubAllEnvs();
  });
});
