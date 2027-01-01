import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  auth: { isAuthenticated: true, isReady: true, user: { user_id: "alice", display_name: "Alice", email: "alice@example.test" }, logout: vi.fn() },
  role: { isAdmin: false },
  router: { pathname: "/missions/[id]", push: vi.fn() },
  activity: { mission: 0, evidence: 0, report: 0 },
}));
vi.mock("next/router", () => ({ useRouter: () => mocks.router }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => mocks.auth }));
vi.mock("@/contexts/RoleContext", () => ({ useRole: () => mocks.role }));
vi.mock("@/lib/api/navigation", () => ({ navigationApi: { search: async () => ({ groups: [] }) } }));
vi.mock("@/lib/api/savedSearches", () => ({ savedSearchesApi: { list: async () => ({ items: [] }) } }));
vi.mock("@/lib/api/activity", async original => ({ ...await original<object>(), activityApi: { summary: async () => ({ generated_at: "2026-09-13T00:00:00", new_total: mocks.activity.mission + mocks.activity.evidence + mocks.activity.report, by_type: { ...mocks.activity }, completed_missions_new: mocks.activity.mission }), markViewed: async () => ({ viewed: 0, new_total: 0 }) } }));
vi.mock("@/components/LoginPanel", () => ({ LoginPanel: () => <p>Sign in form</p> }));
vi.mock("@/components/RegisterPanel", () => ({ RegisterPanel: () => <p>Registration form</p> }));

import { SWRConfig } from "swr";
import { AppShell } from "@/components/AppShell";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { openCommandPalette } from "@/lib/command-palette";
import migrations from "@/lib/route-migrations.json";
import { writeShowEveryDestination } from "@/lib/sidebar";

beforeEach(() => {
  localStorage.clear();
  mocks.auth.isAuthenticated = true;
  mocks.role.isAdmin = false;
  mocks.activity.mission = 0; mocks.activity.evidence = 0; mocks.activity.report = 0;
  mocks.router.push.mockReset();
  mocks.router.pathname = "/missions/[id]";
  vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); this.dispatchEvent(new Event("close")); };
});
const fresh = { provider: () => new Map(), dedupingInterval: 0, shouldRetryOnError: false };
function shell() { return render(<SWRConfig value={fresh}><ThemeProvider><AppShell><h1>Queue work</h1></AppShell></ThemeProvider></SWRConfig>); }

describe("the shared shell", () => {
  it.each([true, false])("recovery pages are reachable when authenticated=%s without exposing workspace navigation", authenticated => {
    mocks.auth.isAuthenticated = authenticated;
    mocks.router.pathname = "/reset-password";
    shell();
    expect(screen.getByRole("heading", { name: "Queue work" })).toBeTruthy();
    expect(screen.queryByText("Sign in form")).toBeNull();
    expect(screen.queryByRole("navigation", { name: "Main navigation" })).toBeNull();
  });

  it("opens focused search from the Home entry point", () => {
    shell();
    act(openCommandPalette);
    expect(screen.getByRole("dialog", { name: "Search and navigation" })).toBeTruthy();
    expect(document.activeElement).toBe(screen.getByRole("textbox", { name: "Search research or find a section" }));
  });
  it("provides one main and banner, and marks only the deepest navigation route current", () => {
    shell();
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getAllByRole("banner")).toHaveLength(1);
    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    expect(within(nav).queryByRole("link", { name: "Queue" })).toBeNull();
    expect(within(nav).getByRole("link", { name: "Missions", exact: true }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Skip to content" }).getAttribute("href")).toBe("#main-content");
    expect(within(nav).getByRole("link", { name: "Projects" }).getAttribute("href")).toBe("/projects");
    // A retired or redirecting alias (such as /search since QA-2) is never a navigation target.
    const aliases = migrations.filter((row) => row.kind !== "page").map((row) => row.source);
    expect(within(nav).getAllByRole("link").map((link) => link.getAttribute("href")).filter((href) => aliases.includes(href ?? ""))).toEqual([]);
  });

  it("shows only the Missions completion dot in the sidebar and drawer, never counts", async () => {
    mocks.activity.mission = 2; mocks.activity.evidence = 1;
    shell();
    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    expect((await within(nav).findByRole("link", { name: "Missions, new results" })).getAttribute("href")).toBe("/missions");
    expect(within(nav).queryByRole("link", { name: "Evidence" })).toBeNull();
    expect(within(nav).getByRole("link", { name: "Reports", exact: true })).toBeTruthy();
    expect(within(screen.getByRole("banner")).queryByRole("link", { name: /Inbox/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    expect(within(screen.getByRole("dialog", { name: "Navigation" })).getByRole("link", { name: "Missions, new results" })).toBeTruthy();
    expect(screen.queryAllByTestId("new-count")).toHaveLength(0);
    expect(screen.getAllByTestId("new-results-dot")).toHaveLength(2);
    expect(nav.textContent).not.toMatch(/\d/);
    expect(within(nav).queryByRole("link", { name: "Inbox", exact: true })).toBeNull();
  });

  it("keeps admin destinations out of both navigation and command search for non-admins", () => {
    const view = shell();
    expect(screen.queryByRole("link", { name: "Users" })).toBeNull();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const dialog = screen.getByRole("dialog", { name: "Search and navigation" });
    expect(within(dialog).queryByRole("button", { name: "Users" })).toBeNull();
    mocks.role.isAdmin = true;
    view.rerender(<SWRConfig value={fresh}><ThemeProvider><AppShell><h1>Queue work</h1></AppShell></ThemeProvider></SWRConfig>);
    expect(screen.getByRole("link", { name: "Users" })).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "Users" })).toBeTruthy();
  });

  it.each([{ ctrlKey: true }, { metaKey: true }])("opens focused keyboard search and submits an encoded research query (%j)", (modifier) => {
    shell();
    fireEvent.keyDown(window, { key: "k", ...modifier });
    const input = screen.getByRole("textbox", { name: "Search research or find a section" });
    expect(document.activeElement).toBe(input);
    fireEvent.change(input, { target: { value: "evidence & citations" } });
    fireEvent.submit(input.closest("form")!);
    expect(mocks.router.push).toHaveBeenCalledWith("/librarian?q=evidence%20%26%20citations");
    expect(screen.queryByRole("dialog", { name: "Search and navigation" })).toBeNull();
  });

  it("jumps to a section and restores drawer state on close", () => {
    shell();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    expect(screen.getByRole("button", { name: "Open navigation" }).getAttribute("aria-expanded")).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: "Close navigation" }));
    expect(screen.getByRole("button", { name: "Open navigation" }).getAttribute("aria-expanded")).toBe("false");
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    fireEvent.click(within(screen.getByRole("dialog", { name: "Search and navigation" })).getByRole("button", { name: "Evidence" }));
    expect(mocks.router.push).toHaveBeenCalledWith("/evidence");
  });

  it("keeps login in the same themed landmark shell without exposing workspace controls", () => {
    mocks.auth.isAuthenticated = false;
    shell();
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getAllByRole("banner")).toHaveLength(1);
    expect(screen.getByText("Sign in form")).toBeTruthy();
    expect(screen.queryByRole("navigation")).toBeNull();
    expect(screen.getByRole("combobox", { name: "Color theme" })).toBeTruthy();
  });
});

const FIVE = ["Home", "Librarian", "Missions", "Reports", "Projects"];
const OTHER = ["Documents", "Evidence", "Collections", "Relationships", "Saved searches"];
const ADMIN = ["Users", "Spaces", "Observability"];
const HREFS: Record<string, string> = {
  Home: "/", Librarian: "/librarian", Missions: "/missions", Reports: "/reports", Projects: "/projects",
  Documents: "/documents", Evidence: "/evidence", Collections: "/collections", Relationships: "/graph", "Saved searches": "/saved-searches",
  Users: "/admin/users", Spaces: "/admin/spaces", Observability: "/admin/observability",
};
const sidebar = () => screen.getByRole("navigation", { name: "Main navigation" });
const names = (within_: HTMLElement, role: "link" | "button" = "link") => within(within_).getAllByRole(role).map(node => node.textContent);
const goTo = () => {
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  return within(screen.getByRole("dialog", { name: "Search and navigation" })).getByRole("region", { name: "Go to" });
};

describe("five places in the sidebar", () => {
  it("lists the five places in order and prints nothing else", () => {
    mocks.router.pathname = "/settings";
    shell();
    expect(names(sidebar())).toEqual(FIVE);
    expect(within(sidebar()).getAllByRole("link").map(link => link.getAttribute("href"))).toEqual(FIVE.map(name => HREFS[name]));
    // No group label is printed: the only text in the sidebar is the five names.
    expect(sidebar().textContent).toBe(FIVE.join(""));
    expect(sidebar().querySelectorAll(".app-nav-group")).toHaveLength(0);
    expect(within(sidebar()).queryByRole("group")).toBeNull();
  });

  it("puts the admin pages after the five, grouped by name for a screen reader and by a rule for the eye", () => {
    mocks.role.isAdmin = true;
    mocks.router.pathname = "/settings";
    shell();
    expect(names(sidebar())).toEqual([...FIVE, ...ADMIN]);
    const group = within(sidebar()).getByRole("group", { name: "Admin" });
    expect(names(group)).toEqual(ADMIN);
    expect(sidebar().textContent).toBe([...FIVE, ...ADMIN].join(""));
    expect(sidebar().querySelectorAll(".app-nav-group")).toHaveLength(0);
  });

  it("brings all ten back, in the sidebar and the drawer, when the choice is on for this account", () => {
    writeShowEveryDestination(true, "alice");
    mocks.role.isAdmin = true;
    shell();
    expect(names(sidebar())).toEqual([...FIVE, ...OTHER, ...ADMIN]);
    expect(within(sidebar()).getAllByRole("link").map(link => link.getAttribute("href"))).toEqual([...FIVE, ...OTHER, ...ADMIN].map(name => HREFS[name]));
    expect(sidebar().textContent).toBe([...FIVE, ...OTHER, ...ADMIN].join(""));
    expect(names(within(sidebar()).getByRole("group", { name: "Admin" }))).toEqual(ADMIN);
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    const drawer = within(screen.getByRole("dialog", { name: "Navigation" })).getByRole("navigation", { name: "Main navigation" });
    expect(names(drawer)).toEqual([...FIVE, ...OTHER, ...ADMIN]);
    expect(names(within(drawer).getByRole("group", { name: "Admin" }))).toEqual(ADMIN);
  });

  it("prints no count and draws no second dot when the other five are listed and have new entries", async () => {
    mocks.activity.mission = 2; mocks.activity.evidence = 1; mocks.activity.report = 1;
    writeShowEveryDestination(true, "alice");
    shell();
    expect((await within(sidebar()).findByRole("link", { name: "Missions, new results" })).getAttribute("href")).toBe("/missions");
    expect(within(sidebar()).getByRole("link", { name: "Evidence", exact: true }).getAttribute("href")).toBe("/evidence");
    expect(within(sidebar()).getByRole("link", { name: "Reports", exact: true }).getAttribute("href")).toBe("/reports");
    expect(sidebar().textContent).toBe([...FIVE, ...OTHER].join(""));
    expect(within(sidebar()).getAllByTestId("new-results-dot")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    const drawer = within(screen.getByRole("dialog", { name: "Navigation" })).getByRole("navigation", { name: "Main navigation" });
    expect(drawer.textContent).toBe([...FIVE, ...OTHER].join(""));
    expect(within(drawer).getAllByTestId("new-results-dot")).toHaveLength(1);
    // One dot in the sidebar and one in the drawer, both on Missions, and no count anywhere.
    const dots = screen.getAllByTestId("new-results-dot");
    expect(dots.map(dot => dot.closest("a")?.getAttribute("href"))).toEqual(["/missions", "/missions"]);
    expect(screen.queryAllByTestId("new-count")).toHaveLength(0);
  });

  it("leaves another account in the same browser at five", () => {
    writeShowEveryDestination(true, "bob");
    shell();
    expect(names(sidebar())).toEqual(FIVE);
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    expect(names(within(screen.getByRole("dialog", { name: "Navigation" })).getByRole("navigation", { name: "Main navigation" }))).toEqual(FIVE);
  });

  it("follows the choice while the page is open, and a change made in another tab", () => {
    shell();
    expect(names(sidebar())).toEqual(FIVE);
    act(() => writeShowEveryDestination(true, "alice"));
    expect(names(sidebar())).toEqual([...FIVE, ...OTHER]);
    act(() => writeShowEveryDestination(false, "alice"));
    expect(names(sidebar())).toEqual(FIVE);
    // Another tab writes the same browser storage; this tab hears a storage event.
    act(() => { localStorage.setItem("tracelab.sidebar.v1:alice", "all"); window.dispatchEvent(new StorageEvent("storage", { key: "tracelab.sidebar.v1:alice" })); });
    expect(names(sidebar())).toEqual([...FIVE, ...OTHER]);
  });

  it.each([
    ["/", "Home"], ["/librarian", "Librarian"], ["/missions", "Missions"], ["/missions/[id]", "Missions"], ["/reports", "Reports"], ["/reports/[id]", "Reports"],
    ["/projects", "Projects"], ["/projects/[id]", "Projects"], ["/documents", "Documents"], ["/documents/[id]", "Documents"], ["/documents/upload", "Documents"],
    ["/evidence", "Evidence"], ["/evidence/[id]", "Evidence"], ["/collections", "Collections"], ["/collections/[id]", "Collections"], ["/collections/new", "Collections"],
    ["/graph", "Relationships"], ["/saved-searches", "Saved searches"],
  ])("names the page at %s as %s in the toolbar, whether or not the sidebar lists it", (pathname, title) => {
    mocks.router.pathname = pathname;
    shell();
    expect(within(screen.getByRole("banner")).getByText(title, { exact: true })).toBeTruthy();
    expect(within(screen.getByRole("banner")).queryByText("Workspace")).toBeNull();
  });

  it.each([["/admin/users", "Users"], ["/admin/spaces", "Spaces"], ["/admin/observability", "Observability"], ["/admin/corrections", "Observability"]])(
    "names the admin page at %s as %s for an admin, and not for anyone else", (pathname, title) => {
      mocks.router.pathname = pathname;
      mocks.role.isAdmin = true;
      const view = shell();
      const current = () => within(sidebar()).getAllByRole("link").filter(link => link.getAttribute("aria-current") === "page").map(link => link.textContent);
      expect(within(screen.getByRole("banner")).getByText(title, { exact: true })).toBeTruthy();
      expect(current()).toEqual([title]);
      view.unmount();
      mocks.role.isAdmin = false;
      shell();
      expect(within(screen.getByRole("banner")).queryByText(title, { exact: true })).toBeNull();
      expect(within(screen.getByRole("banner")).getByText("Workspace")).toBeTruthy();
      expect(current()).toEqual([]);
    });

  it("marks no sidebar entry current on a page that left the sidebar, and marks it once the page is back", () => {
    mocks.router.pathname = "/evidence/[id]";
    shell();
    const current = () => within(sidebar()).getAllByRole("link").filter(link => link.hasAttribute("aria-current")).map(link => link.textContent);
    expect(current()).toEqual([]);
    act(() => writeShowEveryDestination(true, "alice"));
    expect(current()).toEqual(["Evidence"]);
    expect(within(sidebar()).getByRole("link", { name: "Evidence" }).getAttribute("aria-current")).toBe("page");
  });

  it("offers all ten destinations in search whatever the sidebar shows, and the admin pages only to an admin", () => {
    const view = shell();
    expect(names(sidebar())).toEqual(FIVE);
    const list = goTo();
    expect(names(list, "button")).toEqual([...FIVE, ...OTHER]);
    act(() => writeShowEveryDestination(true, "alice"));
    expect(names(list, "button")).toEqual([...FIVE, ...OTHER]);
    mocks.role.isAdmin = true;
    view.rerender(<SWRConfig value={fresh}><ThemeProvider><AppShell><h1>Queue work</h1></AppShell></ThemeProvider></SWRConfig>);
    expect(names(within(screen.getByRole("dialog", { name: "Search and navigation" })).getByRole("region", { name: "Go to" }), "button")).toEqual([...FIVE, ...OTHER, ...ADMIN]);
  });

  it.each(OTHER)("finds %s by part of its name and goes to its page, though the sidebar does not list it", (name) => {
    shell();
    expect(within(sidebar()).queryByRole("link", { name })).toBeNull();
    const list = goTo();
    fireEvent.change(screen.getByRole("textbox", { name: "Search research or find a section" }), { target: { value: name.slice(1, 6).toUpperCase() } });
    expect(names(list, "button")).toContain(name);
    fireEvent.click(within(list).getByRole("button", { name, exact: true }));
    expect(mocks.router.push).toHaveBeenCalledWith(HREFS[name]);
  });
});
