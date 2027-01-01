import { test, expect } from "@playwright/test";
import path from "node:path";

// Browser-level focus, hydration, and command integration. API responses are
// deterministic here; scripts/ui-shell-smoke.mjs covers real deployed data.
test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.addInitScript(() => {
    localStorage.setItem("tracelab.auth.v2", JSON.stringify({ token: "shell-test", user_id: "alice", email: "alice@example.test", display_name: "Alice" }));
  });
  await page.route("**/api/v1/**", async route => {
    const pathname = new URL(route.request().url()).pathname;
    let body: unknown = {};
    if (pathname.endsWith("/auth/me")) body = { user_id: "alice", email: "alice@example.test", display_name: "Alice", role: "admin" };
    else if (pathname.endsWith("/auth/api-keys")) body = { keys: [] };
    else if (pathname.endsWith("/auth/invite-codes")) body = { codes: [] };
    else if (pathname.endsWith("/home")) body = {
      generated_at: "2026-09-13T00:00:00Z", refresh_seconds: 30,
      missions: { total: 433, by_status: { completed: 424 } },
      activity: { generated_at: "2026-09-13T00:00:00Z", refresh_seconds: 30, page: 1, page_size: 10, total: 0, new_total: 0, items: [] }, active_runs: { total: 0, items: [] },
      recent_reports: { total: 0, items: [] }, recent_projects: { total: 0, items: [] },
      evidence_activity: { total: 0, items: [] },
    };
    else if (pathname.endsWith("/activity/summary")) body = { generated_at: "2026-09-13T00:00:00Z", completed_missions_new: 0, new_total: 0, by_type: { mission: 0, report: 0, evidence: 0 } };
    else if (pathname.endsWith("/projects") || pathname.endsWith("/missions") || pathname.endsWith("/documents")) body = { data: [], pagination: { page: 1, page_size: 20, total: 0, pages: 1 } };
    else if (pathname.endsWith("/saved-searches")) body = { items: [] };
    else if (pathname.endsWith("/navigation/search")) body = { query: new URL(route.request().url()).searchParams.get("q"), groups: [] };
    else if (pathname.endsWith("/spaces")) body = [];
    else if (pathname.endsWith("/pedr/search")) body = { results: [], metadata: null };
    await route.fulfill({ json: body });
  });
});

test("Home stays at the root and its search opens the shell palette", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Home", exact: true })).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("link", { name: "433 missions" })).toBeVisible();
  await expect(page.getByText("Nothing has happened yet.")).toBeVisible();
  const search = page.getByRole("button", { name: /Search research or jump to a section/ });
  await search.click();
  await expect(page.getByRole("textbox", { name: "Search research or find a section" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(search).toBeFocused();
  await expect(page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Missions", exact: true })).toHaveAttribute("href", "/missions");
});

test("Home keeps viewed activity rows at AA contrast in the light theme", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  const row = (id: string, isNew: boolean) => ({
    type: "evidence", id, title: `Evidence batch ${id}`, subtitle: "research-session-2026-09-15", status: null,
    href: `/evidence?session_key=${id}`, occurred_at: "2026-09-15T15:57:27.375860", new: isNew, viewed: !isNew,
  });
  // Viewed rows sit next to new ones; dimming them pushed their small muted text below the 4.5:1 floor.
  await page.route("**/api/v1/home", async route => route.fulfill({ json: {
    generated_at: "2026-09-15T16:00:00Z", refresh_seconds: 30, missions: { total: 2, by_status: { completed: 2 } },
    activity: { generated_at: "2026-09-15T16:00:00Z", refresh_seconds: 30, page: 1, page_size: 10, total: 2, new_total: 1, items: [row("viewed", false), row("fresh", true)] },
    active_runs: { total: 0, items: [] }, recent_reports: { total: 0, items: [] }, recent_projects: { total: 0, items: [] }, evidence_activity: { total: 0, items: [] },
  } }));
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Evidence batch viewed" })).toBeVisible();
  await expect(page.locator("li[data-new]")).toHaveCount(1);
  await page.addScriptTag({ path: path.resolve("node_modules/axe-core/axe.min.js") });
  const violations = await page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: (node: Document) => Promise<{ violations: { id: string; impact: string }[] }> } }).axe;
    return (await axe.run(document)).violations.filter(v => ["critical", "serious"].includes(v.impact)).map(v => v.id);
  });
  expect(violations).toEqual([]);
});

test("document tables scroll sideways on a phone instead of breaking words apart", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 900 });
  const table = [
    "| Entity | What it records | Rationale / alternatives | Applicability conditions | Evidence behind decision | Revision history |",
    "| --- | --- | --- | --- | --- | --- |",
    "| design rationale | Arguments behind design decisions | Yes, in QOC forms | Partial criteria | Data unavailable in primary sources | Data unavailable in primary sources |",
  ].join("\n");
  const record = { id: "doc-table", project_id: "project-1", name: "comparison_report.md", mime_type: "text/markdown", source_origin: "synthesized", processed: true, chunked: true, embedded: true, links: [] };
  await page.route("**/api/v1/documents/doc-table**", async route => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.endsWith("/content")) await route.fulfill({ json: { ...record, content: `# Comparison\n\n${table}\n` } });
    else if (pathname.endsWith("/chunks")) await route.fulfill({ json: { data: [], pagination: { page: 1, page_size: 10, total: 0, pages: 1 } } });
    else await route.fulfill({ json: record });
  });
  await page.goto("/documents/doc-table");
  const region = page.getByRole("region", { name: "Scrollable table" });
  await expect(region).toBeVisible();
  // The shell's overflow-wrap:anywhere let every column shrink to a letter or two at 390 px.
  const header = region.locator("th", { hasText: "Applicability conditions" });
  expect((await header.boundingBox())?.width ?? 0).toBeGreaterThan(90);
  expect(await region.evaluate(el => el.scrollWidth > el.clientWidth)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("markdown table headers are exposed as column headers to assistive technology", async ({ page }) => {
  // A screen reader announces a data cell by its column header. Without scope, a table
  // whose first column is also a header is ambiguous and the association is guesswork,
  // so the header is asserted against Chromium's real accessibility tree rather than
  // against the DOM (next-step #339).
  const table = [
    "| Metric | Baseline | Result |",
    "| --- | --- | --- |",
    "| Latency | 120 ms | 90 ms |",
  ].join("\n");
  const record = { id: "doc-scope", project_id: "project-1", name: "metrics.md", mime_type: "text/markdown", source_origin: "synthesized", processed: true, chunked: true, embedded: true, links: [] };
  await page.route("**/api/v1/documents/doc-scope**", async route => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.endsWith("/content")) await route.fulfill({ json: { ...record, content: `# Metrics\n\n${table}\n` } });
    else if (pathname.endsWith("/chunks")) await route.fulfill({ json: { data: [], pagination: { page: 1, page_size: 10, total: 0, pages: 1 } } });
    else await route.fulfill({ json: record });
  });
  await page.goto("/documents/doc-scope");
  await expect(page.getByRole("region", { name: "Scrollable table" })).toBeVisible();

  const snapshot = await page.accessibility.snapshot({ interestingOnly: false });
  const roles: string[] = [];
  const walk = (node: { role?: string; name?: string; children?: unknown[] } | null) => {
    if (!node) return;
    if (node.role === "columnheader" && node.name) roles.push(node.name);
    for (const child of (node.children ?? []) as typeof node[]) walk(child);
  };
  walk(snapshot as never);
  expect(roles).toEqual(expect.arrayContaining(["Metric", "Baseline", "Result"]));
});

test("theme persists through hydration and OS changes without a wrong-color frame", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.addInitScript(() => {
    (window as unknown as { paintedThemes: string[] }).paintedThemes = [];
    function sample() {
      if (document.body?.innerText) (window as unknown as { paintedThemes: string[] }).paintedThemes.push(document.documentElement.dataset.theme || "missing");
      if (performance.now() < 3000) requestAnimationFrame(sample);
    }
    requestAnimationFrame(sample);
  });
  await page.goto("/missions");
  await expect(page.getByRole("heading", { name: "Missions", exact: true })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const paints = await page.evaluate(() => (window as unknown as { paintedThemes: string[] }).paintedThemes);
  expect(paints.length).toBeGreaterThan(0);
  expect(paints.every(theme => theme === "dark")).toBe(true);
  // The switcher lives in Settings; the authenticated shell no longer carries one (NAV-2).
  await expect(page.getByRole("combobox", { name: "Color theme" })).toHaveCount(0);
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Appearance", exact: true })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Color theme" }).locator("option:checked")).toHaveText("System (Dark)");
  const darkBackground = await page.locator("body").evaluate(node => getComputedStyle(node).backgroundColor);
  await page.getByRole("combobox", { name: "Color theme" }).selectOption("light");
  await page.reload();
  await expect(page.getByRole("combobox", { name: "Color theme" })).toHaveValue("light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.getByRole("combobox", { name: "Color theme" }).selectOption("system");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.getByRole("combobox", { name: "Color theme" }).locator("option:checked")).toHaveText("System (Light)");
  expect(await page.locator("body").evaluate(node => getComputedStyle(node).backgroundColor)).not.toBe(darkBackground);
  expect(errors).toEqual([]);
});

for (const storedChoice of ["system", "hc"]) {
  test(`the head bootstrap resolves stored ${storedChoice} to System dark before delayed hydration`, async ({ page }) => {
    await page.addInitScript(choice => localStorage.setItem("tracelab.theme.v1:alice", choice), storedChoice);
    let releaseHydration!: () => void;
    const hydration = new Promise<void>(resolve => { releaseHydration = resolve; });
    await page.route("**/_next/**/*.js", async route => { await hydration; await route.continue(); });
    try {
      await page.goto("/missions", { waitUntil: "commit" });
      await expect(page.getByText("Loading workspace…")).toBeVisible();
      await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
      expect(await page.locator("body").evaluate(node => getComputedStyle(node).backgroundColor)).not.toBe("rgba(0, 0, 0, 0)");
    } finally {
      releaseHydration();
    }
    await expect(page.getByRole("heading", { name: "Missions", exact: true })).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await page.goto("/settings");
    await expect(page.getByRole("combobox", { name: "Color theme" })).toHaveValue("system");
    await expect(page.getByRole("option", { name: "High contrast" })).toHaveCount(0);
  });
}

test("Light persists across reload and OS changes with native keyboard focus", async ({ page }) => {
  await page.goto("/settings");
  const selector = page.getByRole("combobox", { name: "Color theme" });
  await selector.focus();
  // Native type-ahead selects Light, then Enter commits it.
  await selector.press("l");
  await selector.press("Enter");
  await expect(selector).toHaveValue("light");
  await expect(selector).toBeFocused();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(selector).toHaveValue("light");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  expect(await page.locator("html").evaluate(node => ({ dark: node.classList.contains("dark"), scheme: node.style.colorScheme }))).toEqual({ dark: false, scheme: "light" });
});

test("mobile drawer traps focus, closes with Escape, and returns focus to its trigger", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/missions");
  const trigger = page.getByRole("button", { name: "Open navigation" });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Navigation", exact: true });
  await expect(dialog).toBeVisible();
  for (let i = 0; i < 22; i++) {
    await page.keyboard.press("Tab");
    expect(await dialog.evaluate(node => node.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(trigger).toBeFocused();
  await trigger.click();
  await dialog.getByRole("link", { name: "Projects", exact: true }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(dialog).not.toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("command palette submits a real search request and supports keyboard dismissal", async ({ page }) => {
  await page.goto("/missions");
  await page.getByRole("heading", { name: "Missions", exact: true }).waitFor();
  await page.keyboard.press("Control+k");
  const query = page.getByRole("textbox", { name: "Search research or find a section" });
  await expect(query).toBeFocused();
  await query.fill("source & provenance");
  const request = page.waitForRequest(r => r.url().endsWith("/pedr/search") && r.method() === "POST");
  await query.press("Enter");
  expect((await request).postDataJSON().query).toBe("source & provenance");
  // The Search page retired into the Librarian's chunk list (QA-2).
  await expect(page).toHaveURL(/\/librarian\?q=source%20%26%20provenance/);
  await expect(page.getByText("No chunks match", { exact: true })).toBeVisible();
  for (const theme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: theme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await page.addScriptTag({ path: path.resolve("node_modules/axe-core/axe.min.js") });
    const violations = await page.evaluate(async () => {
      const axe = (window as unknown as { axe: { run: (node: Document) => Promise<{ violations: { id: string; impact: string }[] }> } }).axe;
      return (await axe.run(document)).violations.filter(v => ["critical", "serious"].includes(v.impact));
    });
    expect(violations).toEqual([]);
  }
  await page.keyboard.press("Meta+k");
  await expect(query).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Search and navigation" })).not.toBeVisible();
});

test("open modal surfaces meet the same axe severity and landmark gates", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/missions");
  for (const name of ["Open navigation", "Search"]) {
    await page.getByRole("button", { name, exact: true }).click();
    await page.addScriptTag({ path: path.resolve("node_modules/axe-core/axe.min.js") });
    const violations = await page.evaluate(async () => {
      const axe = (window as unknown as { axe: { run: (node: Document) => Promise<{ violations: { id: string; impact: string }[] }> } }).axe;
      return (await axe.run(document)).violations.filter(v => ["critical", "serious"].includes(v.impact) || ["html-has-lang", "region", "landmark-one-main", "landmark-no-duplicate-banner"].includes(v.id));
    });
    expect(violations).toEqual([]);
    await page.keyboard.press("Escape");
  }
});

for (const theme of ["light", "dark"] as const) {
  for (const width of [390, 1440]) {
    test(`login and registration share accessible ${theme} surfaces at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 1000 });
      await page.emulateMedia({ colorScheme: theme });
      await page.goto("/missions");
      await page.getByRole("heading", { name: "Missions", exact: true }).waitFor();
      await page.evaluate(() => window.dispatchEvent(new Event("tracelab:auth-expired")));
      await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
      for (const view of ["login", "register"]) {
        if (view === "register") await page.getByRole("button", { name: "Create one" }).click();
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await expect(page.getByRole("main")).toHaveCount(1);
        await page.addScriptTag({ path: path.resolve("node_modules/axe-core/axe.min.js") });
        const result = await page.evaluate(async () => {
          const axe = (window as unknown as { axe: { run: (node: Document) => Promise<{ violations: { id: string; impact: string }[] }> } }).axe;
          return { overflow: document.documentElement.scrollWidth > innerWidth, violations: (await axe.run(document)).violations.filter(v => ["critical", "serious"].includes(v.impact)) };
        });
        expect(result).toEqual({ overflow: false, violations: [] });
      }
    });
  }
}

// S69-PLACES: the sidebar lists five places; the five that left it stay reachable from search, by
// their address and through one Settings choice. The fixture account is an admin, so the three
// admin pages follow the places.
const FIVE = ["Home", "Librarian", "Missions", "Reports", "Projects"];
const OTHER = ["Documents", "Evidence", "Collections", "Relationships", "Saved searches"];
const ADMIN = ["Users", "Spaces", "Observability"];
const HREF: Record<string, string> = {
  Home: "/", Librarian: "/librarian", Missions: "/missions", Reports: "/reports", Projects: "/projects",
  Documents: "/documents", Evidence: "/evidence", Collections: "/collections", Relationships: "/graph", "Saved searches": "/saved-searches",
};
const CHOICE = "Show every destination in the sidebar";

async function seriousViolations(page: import("@playwright/test").Page) {
  await page.addScriptTag({ path: path.resolve("node_modules/axe-core/axe.min.js") });
  return page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: (node: Document) => Promise<{ violations: { id: string; impact: string; nodes: { target: string[] }[] }[] }> } }).axe;
    return (await axe.run(document)).violations.filter(v => ["critical", "serious"].includes(v.impact)).map(v => ({ id: v.id, where: v.nodes.map(node => node.target.join(" ")) }));
  });
}

/** How strongly the rule above the admin pages stands out from what is painted behind it (WCAG contrast ratio). */
async function ruleContrast(group: import("@playwright/test").Locator) {
  return group.evaluate(element => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 1;
    const context = canvas.getContext("2d", { willReadFrequently: true })!;
    // The tokens are not authored in sRGB, so the browser is asked for the pixel it would paint.
    const painted = (color: string) => {
      context.fillStyle = "#010203";
      context.fillStyle = color;
      if (context.fillStyle === "#010203") throw new Error(`the browser could not paint ${color}`);
      context.clearRect(0, 0, 1, 1);
      context.fillRect(0, 0, 1, 1);
      const [red, green, blue, alpha] = context.getImageData(0, 0, 1, 1).data;
      return { channels: [red, green, blue], alpha };
    };
    let behind: Element | null = element;
    while (behind && painted(getComputedStyle(behind).backgroundColor).alpha === 0) behind = behind.parentElement;
    if (!behind) throw new Error("nothing is painted behind the rule");
    const luminance = (color: { channels: number[] }) => {
      const [red, green, blue] = color.channels.map(value => { const c = value / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
      return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
    };
    const rule = luminance(painted(getComputedStyle(element).borderTopColor));
    const surface = luminance(painted(getComputedStyle(behind).backgroundColor));
    return (Math.max(rule, surface) + 0.05) / (Math.min(rule, surface) + 0.05);
  });
}

for (const theme of ["light", "dark"] as const) {
  test(`the sidebar lists five places and Settings brings all ten back, in ${theme}`, async ({ page }, info) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.emulateMedia({ colorScheme: theme });
    await page.goto("/settings");
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    const nav = page.getByRole("navigation", { name: "Main navigation" });
    await expect(nav.getByRole("link")).toHaveText([...FIVE, ...ADMIN]);
    await expect(nav.getByRole("group", { name: "Admin" }).getByRole("link")).toHaveText(ADMIN);
    // With no printed label, the rule is what sets the admin pages apart for the eye, so it has to
    // be there and be seen: a solid line at 3:1 or better against the sidebar.
    await expect(nav.getByRole("group", { name: "Admin" })).toHaveCSS("border-top-width", "1px");
    await expect(nav.getByRole("group", { name: "Admin" })).toHaveCSS("border-top-style", "solid");
    expect(await ruleContrast(nav.getByRole("group", { name: "Admin" }))).toBeGreaterThanOrEqual(3);
    // No group label is printed: the sidebar's text is the entries' names and nothing else.
    expect((await nav.innerText()).split("\n").map(line => line.trim()).filter(Boolean)).toEqual([...FIVE, ...ADMIN]);
    expect(await seriousViolations(page)).toEqual([]);
    await page.screenshot({ path: info.outputPath(`sidebar-five-${theme}.png`), fullPage: true });

    const choice = page.getByRole("checkbox", { name: CHOICE });
    await expect(choice).not.toBeChecked();
    await choice.focus();
    await page.keyboard.press("Space");
    await expect(choice).toBeChecked();
    await expect(choice).toBeFocused();
    await expect(nav.getByRole("link")).toHaveText([...FIVE, ...OTHER, ...ADMIN]);
    expect((await nav.innerText()).split("\n").map(line => line.trim()).filter(Boolean)).toEqual([...FIVE, ...OTHER, ...ADMIN]);
    expect(await seriousViolations(page)).toEqual([]);
    await page.screenshot({ path: info.outputPath(`sidebar-ten-${theme}.png`), fullPage: true });

    // The choice is kept in this browser: a reload reads it back.
    await page.reload();
    await expect(page.getByRole("checkbox", { name: CHOICE })).toBeChecked();
    await expect(nav.getByRole("link")).toHaveText([...FIVE, ...OTHER, ...ADMIN]);

    // The phone drawer lists the same entries.
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Open navigation" }).click();
    const drawer = page.getByRole("dialog", { name: "Navigation", exact: true });
    await expect(drawer.getByRole("navigation", { name: "Main navigation" }).getByRole("link")).toHaveText([...FIVE, ...OTHER, ...ADMIN]);
    await expect(drawer.getByRole("group", { name: "Admin" }).getByRole("link")).toHaveText(ADMIN);
    await expect(drawer.getByRole("group", { name: "Admin" })).toHaveCSS("border-top-width", "1px");
    expect(await ruleContrast(drawer.getByRole("group", { name: "Admin" }))).toBeGreaterThanOrEqual(3);
    expect(await seriousViolations(page)).toEqual([]);
    await page.screenshot({ path: info.outputPath(`drawer-ten-${theme}.png`) });
    await page.keyboard.press("Escape");
    await page.getByRole("checkbox", { name: CHOICE }).uncheck();
    await page.getByRole("button", { name: "Open navigation" }).click();
    await expect(drawer.getByRole("navigation", { name: "Main navigation" }).getByRole("link")).toHaveText([...FIVE, ...ADMIN]);
    expect(await seriousViolations(page)).toEqual([]);
    await page.screenshot({ path: info.outputPath(`drawer-five-${theme}.png`) });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });
}

test("search finds all ten destinations and the toolbar names each page, in or out of the sidebar", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/missions");
  await page.getByRole("heading", { name: "Missions", exact: true }).waitFor();
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  const dialog = page.getByRole("dialog", { name: "Search and navigation" });
  await page.keyboard.press("Control+k");
  await expect(dialog.getByRole("region", { name: "Go to" }).getByRole("button")).toHaveText([...FIVE, ...OTHER, ...ADMIN]);
  await page.keyboard.press("Escape");
  for (const name of [...OTHER, ...FIVE]) {
    await page.keyboard.press("Control+k");
    await dialog.getByRole("textbox", { name: "Search research or find a section" }).fill(name.slice(0, 6));
    await dialog.getByRole("region", { name: "Go to" }).getByRole("button", { name, exact: true }).click();
    await expect(dialog).not.toBeVisible();
    await expect.poll(() => new URL(page.url()).pathname, { message: name }).toBe(HREF[name]);
    await expect(page.locator(".app-toolbar > span"), name).toHaveText(name);
    // An entry the sidebar lists is marked as the current page; a page it does not list marks none.
    await expect(nav.locator('[aria-current="page"]'), name).toHaveText(FIVE.includes(name) ? [name] : []);
  }
});

test("each page that left the sidebar still opens at its own address", async ({ page }) => {
  for (const name of OTHER) {
    const response = await page.goto(HREF[name]);
    expect(response?.status(), name).toBe(200);
    expect(new URL(page.url()).pathname, name).toBe(HREF[name]);
    await expect(page.locator(".app-toolbar > span"), name).toHaveText(name);
    await expect(page.getByRole("main"), name).toHaveCount(1);
  }
});
