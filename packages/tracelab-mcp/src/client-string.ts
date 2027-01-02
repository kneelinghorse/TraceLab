/**
 * The client string every request carries: `tracelab-mcp/<version> (<platform>)`, and
 * from 3.0.0 the host agent after it: `tracelab-mcp/3.0.0 (darwin) claude-code/2.1.0`.
 *
 * It is the only thing in a request that says which package version a session runs,
 * so it is sent on every request, uploads included. It names the package, its version,
 * the platform and the agent that is calling. The package adds nothing about the
 * machine: the device sign-in helper builds its own string with a host name in it, for
 * the key's label, and is deliberately not reused here. The agent's name and version are
 * whatever the agent calls itself, cleaned and cut short below.
 */
import os from 'node:os';
import { readFileSync } from 'node:fs';

const HOST_NAME_LENGTH = 40;
const HOST_VERSION_LENGTH = 24;

/**
 * `raw` with every character matching `unsafe` turned into a dash, then cut to `length`.
 * Dashes that meet become one, and none is left at either end. It is cleaned before it is
 * cut, so characters that cannot be sent do not use up the length.
 */
function safePart(raw: unknown, unsafe: RegExp, length: number): string {
  if (typeof raw !== 'string') return '';
  return raw
    .replace(unsafe, '-')
    .replace(/-{2,}/g, '-')
    .replace(/^-/, '')
    .slice(0, length)
    .replace(/-$/, '');
}

/**
 * The host agent as `name/version`, from what the MCP handshake said about it, or null.
 *
 * The host writes these two values, so nothing of them is trusted: only the letters A to
 * Z in either case, digits, dot, dash and underscore are kept (and `+` in the version),
 * anything else becomes a dash, and both are cut short. A name with no letter or digit
 * left is not sent at all.
 */
export function hostAgentToken(host: unknown): string | null {
  if (typeof host !== 'object' || host === null) return null;
  const { name, version } = host as { name?: unknown; version?: unknown };
  const safeName = safePart(name, /[^A-Za-z0-9._-]+/g, HOST_NAME_LENGTH);
  if (!/[A-Za-z0-9]/.test(safeName)) return null;
  const safeVersion = safePart(version, /[^A-Za-z0-9._+-]+/g, HOST_VERSION_LENGTH);
  return safeVersion ? `${safeName}/${safeVersion}` : safeName;
}

export function buildClientString(
  version: string,
  platform: string = os.platform(),
  host?: unknown
): string {
  const agent = hostAgentToken(host);
  return `tracelab-mcp/${version} (${platform})${agent ? ` ${agent}` : ''}`;
}

const PACKAGE_NAME = '@aquex/tracelab-mcp';

/** Digits and dots, with an optional pre-release or build suffix: `2.2.2`, `3.0.0-rc.1`. */
const PLAIN_VERSION = /^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.+-]+)?$/;

/**
 * The version a package.json's text declares, or `unknown`.
 *
 * Only this package's own manifest counts, and only a plain version number. The built
 * files copied beside another project's package.json would otherwise send that
 * project's version, and whatever its author wrote there, to the API in a header.
 */
export function versionFromManifest(raw: string): string {
  try {
    const manifest = JSON.parse(raw) as { name?: unknown; version?: unknown } | null;
    if (!manifest || manifest.name !== PACKAGE_NAME) return 'unknown';
    const { version } = manifest;
    return typeof version === 'string' && PLAIN_VERSION.test(version) ? version : 'unknown';
  } catch {
    return 'unknown';
  }
}

/**
 * The version declared by the package.json at `file`, or `unknown`.
 *
 * That one file is the only place looked: not the folders above it, and not the
 * `npm_package_version` npm sets for whichever project a command was started from.
 */
export function versionFromManifestFile(file: URL | string): string {
  try {
    return versionFromManifest(readFileSync(file, 'utf8'));
  } catch {
    return 'unknown';
  }
}

/**
 * This package's version. The shipped package.json sits one folder above both `src/`
 * and `dist/`. Everything that names a version uses this: the client string, the
 * device sign-in string and the server's own name.
 */
export const PACKAGE_VERSION = versionFromManifestFile(new URL('../package.json', import.meta.url));

export const CLIENT_STRING = buildClientString(PACKAGE_VERSION);

// One process serves one MCP connection, so there is one host agent to remember.
let hostAgent: string | null = null;
let notedHost: unknown;

/**
 * Remembers which agent this server is talking to, as the MCP handshake named it.
 * The API client is built before the handshake, so requests ask for the string each time.
 * It is called before every tool call and does its work once for each handshake.
 */
export function noteHostAgent(host: unknown): void {
  if (host === notedHost) return;
  notedHost = host;
  hostAgent = hostAgentToken(host);
}

/** The client string to send now: the package's own, then the host agent once it is known. */
export function currentClientString(): string {
  return hostAgent ? `${CLIENT_STRING} ${hostAgent}` : CLIENT_STRING;
}
