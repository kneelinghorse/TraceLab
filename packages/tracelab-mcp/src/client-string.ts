/**
 * The client string every request carries: `tracelab-mcp/<version> (<platform>)`.
 *
 * The server's request log is the only place that shows which package version a
 * session runs, so the string is sent on every request, uploads included. It names
 * the package, its version and the platform, and nothing about the machine: the
 * device sign-in helper builds its own string with a host name in it, for the key's
 * label, and is deliberately not reused here.
 */
import os from 'node:os';
import { readFileSync } from 'node:fs';

export function buildClientString(version: string, platform: string = os.platform()): string {
  return `tracelab-mcp/${version} (${platform})`;
}

/** The shipped package.json sits one folder above both `src/` and `dist/`. */
function packageVersion(): string {
  try {
    const raw = readFileSync(new URL('../package.json', import.meta.url), 'utf8');
    return (JSON.parse(raw) as { version?: string }).version ?? 'unknown';
  } catch {
    return 'unknown';
  }
}

export const CLIENT_STRING = buildClientString(packageVersion());
