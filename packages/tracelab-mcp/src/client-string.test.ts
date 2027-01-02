import os from 'node:os';
import path from 'node:path';
import { mkdirSync, mkdtempSync, promises as fsPromises, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { TraceLabClient } from './api-client.js';
import { readPackageVersion } from './auth/device-code.js';
import {
  buildClientString,
  CLIENT_STRING,
  hostAgentToken,
  PACKAGE_VERSION,
  versionFromManifest,
  versionFromManifestFile,
} from './client-string.js';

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

describe('the host agent\'s name', () => {
  // The MCP handshake tells this server who is calling it. From 3.0.0 that name follows the
  // package's own, so the server's record can tell one agent from another on the same key.
  it('follows the package and the platform', () => {
    expect(buildClientString('3.0.0', 'darwin', { name: 'claude-code', version: '2.1.0' })).toBe(
      'tracelab-mcp/3.0.0 (darwin) claude-code/2.1.0'
    );
  });

  it('is left out when no host is known', () => {
    expect(buildClientString('3.0.0', 'darwin', undefined)).toBe('tracelab-mcp/3.0.0 (darwin)');
    expect(buildClientString('3.0.0', 'darwin', null)).toBe('tracelab-mcp/3.0.0 (darwin)');
  });

  it('stands alone when the host gives no version', () => {
    expect(hostAgentToken({ name: 'claude-code' })).toBe('claude-code');
    expect(hostAgentToken({ name: 'claude-code', version: '' })).toBe('claude-code');
    expect(hostAgentToken({ name: 'claude-code', version: 7 })).toBe('claude-code');
  });

  it('keeps letters, digits, dot, dash and underscore, and turns anything else into one dash', () => {
    expect(hostAgentToken({ name: 'Claude Code (beta)', version: '2.1.0 build#7' })).toBe(
      'Claude-Code-beta/2.1.0-build-7'
    );
    expect(hostAgentToken({ name: 'agent_one.v2', version: '1.0.0-rc.1+sha.abc' })).toBe(
      'agent_one.v2/1.0.0-rc.1+sha.abc'
    );
  });

  it('leaves one dash where several would meet, and none at either end', () => {
    // A name that already has dashes beside the characters that are replaced.
    expect(hostAgentToken({ name: 'Visual Studio Code - Insiders', version: '1.96 -- nightly' })).toBe(
      'Visual-Studio-Code-Insiders/1.96-nightly'
    );
    expect(hostAgentToken({ name: '@scope/agent', version: ' 1.0' })).toBe('scope-agent/1.0');
    expect(hostAgentToken({ name: 'agent (beta)', version: '2.0 ' })).toBe('agent-beta/2.0');
  });

  it('is cleaned before it is cut, so what cannot be sent does not use up the length', () => {
    expect(hostAgentToken({ name: `${'!'.repeat(50)}agent`, version: `${' '.repeat(30)}7.1` })).toBe('agent/7.1');
  });

  it('keeps only unaccented Latin letters', () => {
    expect(hostAgentToken({ name: 'Ünïcödé', version: '1.0' })).toBe('n-c-d/1.0');
    expect(hostAgentToken({ name: '代理', version: '1.0' })).toBeNull();
  });

  it('cannot carry a line break, a slash or a header of its own into the request', () => {
    const token = hostAgentToken({ name: 'evil\r\nX-API-Key: stolen', version: '1/../2\n' });
    expect(token).toBe('evil-X-API-Key-stolen/1-..-2');
    expect(token).not.toMatch(/[\r\n:]/);
    // Exactly one slash: the one between the name and the version.
    expect(token!.split('/')).toHaveLength(2);
  });

  it('is cut to a length that fits a header comfortably', () => {
    const token = hostAgentToken({ name: 'n'.repeat(200), version: '9'.repeat(200) })!;
    const [name, version] = token.split('/');
    expect(name).toBe('n'.repeat(40));
    expect(version).toBe('9'.repeat(24));
  });

  it('is left out when nothing usable remains of the name', () => {
    for (const name of ['', '   ', '!!!', '\u{1F4A5}', '---', '...', '_', '-._-']) {
      expect(hostAgentToken({ name, version: '1.0' })).toBeNull();
    }
  });

  it('is left out when the host is not an object with a name in words', () => {
    for (const host of [null, undefined, 'claude-code', 42, [], {}, { name: 42 }, { name: null }, { version: '1.0' }]) {
      expect(hostAgentToken(host)).toBeNull();
    }
  });

  it('never makes the whole string longer than the API keeps', () => {
    // The API stores 200 characters of the header (CLIENT_MAX_LENGTH in app/core/attribution.py).
    const longest = buildClientString('3.0.0-rc.1', 'darwin', { name: 'n'.repeat(200), version: '9'.repeat(200) });
    expect(longest.length).toBeLessThanOrEqual(200);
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

  it('takes the name whole, not a name that merely ends or starts like it', () => {
    for (const name of ['@evil/tracelab-mcp', 'tracelab-mcp', '@aquex/tracelab-mcp ', '@AQUEX/tracelab-mcp', '@aquex/tracelab-mcp-fork']) {
      expect(versionFromManifest(JSON.stringify({ name, version: '2.2.2' }))).toBe('unknown');
    }
  });

  it('refuses a version that is not a plain version number', () => {
    // A header value must be plain ASCII, and a free-form string could carry anything.
    for (const version of ['2.2.2 (my-laptop)', '2.2.2\r\nX-Injected: 1', 'vérsion', '', 'latest', 222, null]) {
      expect(versionFromManifest(own(version))).toBe('unknown');
    }
  });

  it('checks the whole version, from its first character to its last', () => {
    // Each of these has a plain version somewhere inside it.
    for (const version of ['x2.2.2', 'v2.2.2', ' 2.2.2', '2.2.2 ', '2.2.2-rc (my-laptop)', '2.2.2-ü', '2.2.2-rc\n', '2.2']) {
      expect(versionFromManifest(own(version))).toBe('unknown');
    }
  });

  it('answers unknown when the manifest cannot be read as JSON', () => {
    expect(versionFromManifest('{ not json')).toBe('unknown');
    expect(versionFromManifest('null')).toBe('unknown');
  });
});

describe('the manifest is read from one named file and nowhere else', () => {
  let folder: string;
  const manifestIn = (dir: string) => pathToFileURL(path.join(dir, 'package.json'));

  beforeEach(() => {
    folder = mkdtempSync(path.join(os.tmpdir(), 'tracelab-mcp-manifest-'));
    // npm sets this for whatever project a command was started from.
    vi.stubEnv('npm_package_version', '9.9.9');
    vi.stubEnv('npm_package_name', '@aquex/tracelab-mcp');
  });
  afterEach(() => {
    vi.unstubAllEnvs();
    rmSync(folder, { recursive: true, force: true });
  });

  it('reads this package\'s version from its manifest file', () => {
    writeFileSync(path.join(folder, 'package.json'), JSON.stringify({ name: '@aquex/tracelab-mcp', version: '2.2.2' }));
    expect(versionFromManifestFile(manifestIn(folder))).toBe('2.2.2');
  });

  it('answers unknown beside another project\'s manifest, whatever npm says the version is', () => {
    writeFileSync(path.join(folder, 'package.json'), JSON.stringify({ name: 'acme-app', version: '7.1.0' }));
    expect(versionFromManifestFile(manifestIn(folder))).toBe('unknown');
  });

  it('answers unknown when there is no manifest, and does not throw', () => {
    expect(versionFromManifestFile(manifestIn(folder))).toBe('unknown');
  });

  it('does not look in the folders above for one', () => {
    writeFileSync(path.join(folder, 'package.json'), JSON.stringify({ name: '@aquex/tracelab-mcp', version: '2.2.2' }));
    const inner = path.join(folder, 'vendor', 'tracelab');
    mkdirSync(inner, { recursive: true });
    expect(versionFromManifestFile(manifestIn(inner))).toBe('unknown');
  });
});

describe('sign-in and the server\'s own name use the same version', () => {
  it('is the version the client string carries', async () => {
    expect(PACKAGE_VERSION).toBe(packageVersion);
    expect(await readPackageVersion()).toBe(PACKAGE_VERSION);
  });

  it('is not read a second time, without the checks', async () => {
    // Before 2.2.2 the sign-in helper read any package.json it found beside the built files.
    const read = vi
      .spyOn(fsPromises, 'readFile')
      .mockResolvedValue(JSON.stringify({ name: 'acme-app', version: '7.1.0-internal.build.host42' }));
    try {
      expect(await readPackageVersion()).toBe(PACKAGE_VERSION);
    } finally {
      read.mockRestore();
    }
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
