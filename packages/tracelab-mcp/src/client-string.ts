/**
 * The client string every request carries: `tracelab-mcp/<version> (<platform>)`.
 *
 * It is the only thing in a request that says which package version a session runs,
 * so it is sent on every request, uploads included. It names the package, its version
 * and the platform, and nothing about the machine: the device sign-in helper builds
 * its own string with a host name in it, for the key's label, and is deliberately not
 * reused here.
 */
import os from 'node:os';
import { readFileSync } from 'node:fs';

export function buildClientString(version: string, platform: string = os.platform()): string {
  return `tracelab-mcp/${version} (${platform})`;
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
