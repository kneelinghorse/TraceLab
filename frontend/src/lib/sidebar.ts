// Whether the sidebar lists every destination or only the five places. Kept in this
// browser for one account, the way the theme choice is (src/lib/theme.ts).
export const SIDEBAR_EVENT = "tracelab:sidebar-change";
export const sidebarStorageKey = (userId?: string | null) => `tracelab.sidebar.v1:${userId || "guest"}`;

const EVERY = "all";
const PLACES = "places";
// A choice the browser would not store. It lasts until the page is closed.
const unsaved = new Map<string, boolean>();

export function readShowEveryDestination(userId?: string | null): boolean {
  const key = sidebarStorageKey(userId);
  const held = unsaved.get(key);
  if (held !== undefined) return held;
  try {
    return window.localStorage.getItem(key) === EVERY;
  } catch {
    return false;
  }
}

export function writeShowEveryDestination(show: boolean, userId?: string | null) {
  const key = sidebarStorageKey(userId);
  try {
    window.localStorage.setItem(key, show ? EVERY : PLACES);
    unsaved.delete(key);
  } catch {
    unsaved.set(key, show);
  }
  window.dispatchEvent(new Event(SIDEBAR_EVENT));
}
