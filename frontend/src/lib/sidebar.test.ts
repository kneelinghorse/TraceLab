import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SIDEBAR_EVENT, readShowEveryDestination, sidebarStorageKey, writeShowEveryDestination } from "./sidebar";

beforeEach(() => { localStorage.clear(); });
afterEach(() => { vi.restoreAllMocks(); });

describe("the choice to show every destination in the sidebar", () => {
  it("is off until someone turns it on", () => {
    expect(readShowEveryDestination("alice")).toBe(false);
    expect(readShowEveryDestination(undefined)).toBe(false);
    expect(readShowEveryDestination(null)).toBe(false);
  });

  it("is kept in this browser for one account, and another account keeps its own", () => {
    writeShowEveryDestination(true, "alice");
    expect(readShowEveryDestination("alice")).toBe(true);
    expect(readShowEveryDestination("bob")).toBe(false);
    expect(readShowEveryDestination(undefined)).toBe(false);
    // What is stored is what a later visit reads: one key per account, as the theme has.
    expect(sidebarStorageKey("alice")).toBe("tracelab.sidebar.v1:alice");
    expect(sidebarStorageKey(undefined)).toBe("tracelab.sidebar.v1:guest");
    expect(Object.keys(localStorage)).toEqual(["tracelab.sidebar.v1:alice"]);
    writeShowEveryDestination(true, "bob");
    writeShowEveryDestination(false, "alice");
    expect(readShowEveryDestination("alice")).toBe(false);
    expect(readShowEveryDestination("bob")).toBe(true);
  });

  it("does not hand a signed-in account the choice kept for no account", () => {
    writeShowEveryDestination(true, null);
    expect(Object.keys(localStorage)).toEqual(["tracelab.sidebar.v1:guest"]);
    expect(readShowEveryDestination(null)).toBe(true);
    expect(readShowEveryDestination("alice")).toBe(false);
    // And an account's own choice is written under its own key only.
    writeShowEveryDestination(false, null);
    writeShowEveryDestination(true, "alice");
    expect(readShowEveryDestination(null)).toBe(false);
    expect(localStorage.getItem("tracelab.sidebar.v1:guest")).toBe("places");
  });

  it("reads a value it did not write as off", () => {
    for (const stored of ["", "true", "1", "ALL", "all ", "{}"]) {
      localStorage.setItem(sidebarStorageKey("carol"), stored);
      expect(readShowEveryDestination("carol"), JSON.stringify(stored)).toBe(false);
    }
  });

  it("tells the open page every time it is set", () => {
    const heard = vi.fn();
    window.addEventListener(SIDEBAR_EVENT, heard);
    try {
      writeShowEveryDestination(true, "dora");
      writeShowEveryDestination(false, "dora");
    } finally { window.removeEventListener(SIDEBAR_EVENT, heard); }
    expect(heard).toHaveBeenCalledTimes(2);
  });

  it("holds the choice for the visit when the browser refuses to store it", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new DOMException("denied", "SecurityError"); });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new DOMException("denied", "SecurityError"); });
    expect(readShowEveryDestination("erin")).toBe(false);
    expect(() => writeShowEveryDestination(true, "erin")).not.toThrow();
    expect(readShowEveryDestination("erin")).toBe(true);
    expect(readShowEveryDestination("frank")).toBe(false);
    writeShowEveryDestination(false, "erin");
    expect(readShowEveryDestination("erin")).toBe(false);
  });

  it("holds the choice for the visit when only the write is refused, and stores it once writes work again", () => {
    const write = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new DOMException("full", "QuotaExceededError"); });
    writeShowEveryDestination(true, "gina");
    expect(readShowEveryDestination("gina")).toBe(true);
    expect(localStorage.getItem(sidebarStorageKey("gina"))).toBeNull();
    write.mockRestore();
    writeShowEveryDestination(true, "gina");
    expect(localStorage.getItem(sidebarStorageKey("gina"))).toBe("all");
    // Once it is stored, the stored value is the one that counts, so another tab's change is seen.
    localStorage.setItem(sidebarStorageKey("gina"), "places");
    expect(readShowEveryDestination("gina")).toBe(false);
  });
});
