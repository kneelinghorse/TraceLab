import "@testing-library/jest-dom/vitest";
import { act, render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";

const HOUR = 60 * 60 * 1000;
const iso = (msAgo: number) => new Date(Date.now() - msAgo).toISOString().replace("Z", "");

const mocks = vi.hoisted(() => ({
  auth: { isReady: true, isAuthenticated: true, user: { user_id: "owner", email: "owner@example.test", display_name: "Owner" }, logout: vi.fn() },
  role: { isAdmin: false },
  router: { pathname: "/settings", push: vi.fn() },
  keys: [] as unknown[],
}));
vi.mock("next/router", () => ({ useRouter: () => mocks.router }));
vi.mock("@/components/AuthGate", () => ({ AuthGate: ({ children }: { children: ReactNode }) => <>{children}</> }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => mocks.auth }));
vi.mock("@/contexts/RoleContext", () => ({ useRole: () => mocks.role }));
vi.mock("@/lib/api/navigation", () => ({ navigationApi: { search: async () => ({ groups: [] }) } }));
vi.mock("@/lib/api/savedSearches", () => ({ savedSearchesApi: { list: async () => ({ items: [] }) } }));
vi.mock("@/lib/api/activity", async original => ({ ...await original<object>(), activityApi: { summary: async () => ({ generated_at: "2026-09-13T00:00:00Z", completed_missions_new: 0, new_total: 0, by_type: { mission: 0, report: 0, evidence: 0 } }) } }));
vi.mock("@/lib/api/settings", () => ({
  profileApi: { get: vi.fn().mockResolvedValue({ user_id: "owner", email: "owner@example.test", display_name: "Owner", role: "member", email_notifications_enabled: true }), update: vi.fn() },
  apiKeysApi: { list: vi.fn(async () => ({ keys: mocks.keys })), create: vi.fn(), delete: vi.fn() },
  inviteCodesApi: { list: vi.fn().mockResolvedValue({ codes: [] }), create: vi.fn(), delete: vi.fn() },
}));

import { AppShell } from "@/components/AppShell";
import { ThemeProvider } from "@/contexts/ThemeContext";
import SettingsPage from "@/pages/settings";

const key = (name: string, fields: Record<string, unknown>) => ({
  id: name, name, key_prefix: "tl_fixture", created_at: iso(48 * HOUR), last_used_at: null, last_client: null, expires_at: null, ...fields,
});

beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); this.dispatchEvent(new Event("close")); };
});

async function openSettings() {
  await act(async () => {
    render(<SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0, shouldRetryOnError: false }}><ThemeProvider><AppShell><SettingsPage /></AppShell></ThemeProvider></SWRConfig>);
  });
}
const row = async (name: string) => (await screen.findByText(name)).closest("li")!;

describe("the key list on Settings", () => {
  it("says which client last used a key", async () => {
    mocks.keys = [key("Research agent", { last_used_at: iso(HOUR), last_client: "tracelab-mcp/2.2.2 (darwin)" })];
    await openSettings();
    const entry = await row("Research agent");
    expect(entry).toHaveTextContent(/Last used about 1 hour ago by tracelab-mcp\/2\.2\.2 \(darwin\)/);
    expect(within(entry).getByText("tracelab-mcp/2.2.2 (darwin)").tagName).toBe("CODE");
  });

  it("says only when a key was last used if the caller named no client", async () => {
    mocks.keys = [key("Quiet script", { last_used_at: iso(HOUR) })];
    await openSettings();
    const entry = await row("Quiet script");
    expect(entry).toHaveTextContent(/Last used about 1 hour ago/);
    expect(entry).not.toHaveTextContent(/ ago by/);
  });

  it("says nothing about use for a key that was never used", async () => {
    mocks.keys = [key("Spare key", {})];
    await openSettings();
    const entry = await row("Spare key");
    expect(entry).toHaveTextContent(/Created 2 days ago/);
    expect(entry).not.toHaveTextContent(/Last used/);
  });

  it("keeps a long client string inside the row", async () => {
    const long = `Mozilla/5.0 (${"X".repeat(180)})`;
    mocks.keys = [key("Browser key", { last_used_at: iso(HOUR), last_client: long })];
    await openSettings();
    const entry = await row("Browser key");
    expect(within(entry).getByText(long)).toHaveClass("[overflow-wrap:anywhere]");
  });
});
