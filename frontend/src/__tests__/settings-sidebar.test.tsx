import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  auth: { isReady: true, isAuthenticated: true, user: { user_id: "owner", email: "owner@example.test", display_name: "Owner" }, logout: vi.fn() },
  role: { isAdmin: false },
  router: { pathname: "/settings", push: vi.fn() },
}));
vi.mock("next/router", () => ({ useRouter: () => mocks.router }));
vi.mock("@/components/AuthGate", () => ({ AuthGate: ({ children }: { children: ReactNode }) => <>{children}</> }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => mocks.auth }));
vi.mock("@/contexts/RoleContext", () => ({ useRole: () => mocks.role }));
vi.mock("@/lib/api/navigation", () => ({ navigationApi: { search: async () => ({ groups: [] }) } }));
vi.mock("@/lib/api/savedSearches", () => ({ savedSearchesApi: { list: async () => ({ items: [] }) } }));
vi.mock("@/lib/api/activity", async original => ({ ...await original<object>(), activityApi: { summary: async () => ({ generated_at: "2026-09-13T00:00:00", new_total: 0, by_type: {}, completed_missions_new: 0 }), markViewed: async () => ({ viewed: 0, new_total: 0 }) } }));
vi.mock("@/lib/api/settings", () => ({
  profileApi: { get: vi.fn().mockResolvedValue({ user_id: "owner", email: "owner@example.test", display_name: "Owner", role: "member", email_notifications_enabled: true }), update: vi.fn() },
  apiKeysApi: { list: vi.fn().mockResolvedValue({ keys: [] }), create: vi.fn(), delete: vi.fn() },
  inviteCodesApi: { list: vi.fn().mockResolvedValue({ codes: [] }), create: vi.fn(), delete: vi.fn() },
}));

import { AppShell } from "@/components/AppShell";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { readShowEveryDestination, sidebarStorageKey } from "@/lib/sidebar";
import SettingsPage from "@/pages/settings";

const FIVE = ["Home", "Librarian", "Missions", "Reports", "Projects"];
const OTHER = ["Documents", "Evidence", "Collections", "Relationships", "Saved searches"];
const LABEL = "Show every destination in the sidebar";

beforeEach(() => {
  localStorage.clear();
  mocks.auth.user.user_id = "owner";
  vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); this.dispatchEvent(new Event("close")); };
});

async function openSettings() {
  await act(async () => {
    render(<SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0, shouldRetryOnError: false }}><ThemeProvider><AppShell><SettingsPage /></AppShell></ThemeProvider></SWRConfig>);
  });
}
const sidebarNames = () => within(screen.getByRole("navigation", { name: "Main navigation" })).getAllByRole("link").map(link => link.textContent);
const choice = () => screen.getByRole("checkbox", { name: LABEL });

describe("the sidebar choice on Settings", () => {
  it("sits in Appearance, off, and says what it brings back and where it is kept", async () => {
    await openSettings();
    const appearance = screen.getByRole("heading", { name: "Appearance" }).closest("section")!;
    const box = within(appearance).getByRole("checkbox", { name: LABEL });
    expect(box).not.toBeChecked();
    expect(box).toHaveAccessibleDescription(/Documents, Evidence, Collections, Relationships and Saved searches/);
    expect(box).toHaveAccessibleDescription(/this browser/);
    // Search finds those five. It does not find every page (Settings itself, for one), so the text does not say so.
    expect(box).toHaveAccessibleDescription(/Search finds them either way/);
    expect(box).not.toHaveAccessibleDescription(/every page|five places/);
    expect(sidebarNames()).toEqual(FIVE);
  });

  it("follows a change made in another tab while the page is open", async () => {
    await openSettings();
    const fromAnotherTab = (stored: string) => act(() => {
      localStorage.setItem(sidebarStorageKey("owner"), stored);
      window.dispatchEvent(new StorageEvent("storage", { key: sidebarStorageKey("owner") }));
    });
    fromAnotherTab("all");
    expect(choice()).toBeChecked();
    expect(sidebarNames()).toEqual([...FIVE, ...OTHER]);
    fromAnotherTab("places");
    expect(choice()).not.toBeChecked();
    expect(sidebarNames()).toEqual(FIVE);
  });

  it("brings the other five back at once, keeps the choice for this account in this browser, and takes them away again", async () => {
    await openSettings();
    fireEvent.click(choice());
    expect(choice()).toBeChecked();
    expect(sidebarNames()).toEqual([...FIVE, ...OTHER]);
    expect(readShowEveryDestination("owner")).toBe(true);
    expect(Object.keys(localStorage)).toEqual([sidebarStorageKey("owner")]);

    // A later visit reads what was kept.
    cleanup();
    await openSettings();
    expect(choice()).toBeChecked();
    expect(sidebarNames()).toEqual([...FIVE, ...OTHER]);

    fireEvent.click(choice());
    expect(choice()).not.toBeChecked();
    expect(sidebarNames()).toEqual(FIVE);
    expect(readShowEveryDestination("owner")).toBe(false);
  });

  it("does not carry one account's choice to the next account in the same browser", async () => {
    await openSettings();
    fireEvent.click(choice());
    cleanup();
    mocks.auth.user.user_id = "next-person";
    await openSettings();
    expect(choice()).not.toBeChecked();
    expect(sidebarNames()).toEqual(FIVE);
  });

  it("is a native checkbox that takes focus and keeps it when it is changed", async () => {
    // The key press itself is checked in a real browser (tests/e2e/app-shell.spec.ts).
    await openSettings();
    expect(choice().tagName).toBe("INPUT");
    choice().focus();
    expect(document.activeElement).toBe(choice());
    fireEvent.click(choice());
    expect(choice()).toBeChecked();
    expect(document.activeElement).toBe(choice());
  });
});
