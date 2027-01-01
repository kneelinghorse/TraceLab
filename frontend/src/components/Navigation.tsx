import Link from "next/link";
import { useRouter } from "next/router";

import { useRole } from "@/contexts/RoleContext";
import { useActivitySummary } from "@/lib/hooks/useActivitySummary";
import { useSidebarChoice } from "@/lib/hooks/useSidebarChoice";

export type NavigationItem = { label: string; href: string; icon: string };

/** The five places the sidebar shows (decision #667). */
export const sidebarPlaces: NavigationItem[] = [
  { label: "Home", href: "/", icon: "home" },
  { label: "Librarian", href: "/librarian", icon: "librarian" },
  { label: "Missions", href: "/missions", icon: "mission" },
  { label: "Reports", href: "/reports", icon: "report" },
  { label: "Projects", href: "/projects", icon: "folder" },
];
/** Pages the sidebar lists only when Settings says to. Search and the toolbar title always know them. */
export const otherDestinations: NavigationItem[] = [
  { label: "Documents", href: "/documents", icon: "document" },
  { label: "Evidence", href: "/evidence", icon: "evidence" },
  { label: "Collections", href: "/collections", icon: "collection" },
  { label: "Relationships", href: "/graph", icon: "graph" },
  { label: "Saved searches", href: "/saved-searches", icon: "bookmark" },
];
export const adminDestinations: NavigationItem[] = [
  { label: "Users", href: "/admin/users", icon: "users" },
  { label: "Spaces", href: "/admin/spaces", icon: "spaces" },
  { label: "Observability", href: "/admin/observability", icon: "activity" },
];

/** What the sidebar lists before the admin pages: the five places, or all ten. */
export function sidebarDestinations(showEvery: boolean): NavigationItem[] {
  return showEvery ? [...sidebarPlaces, ...otherDestinations] : sidebarPlaces;
}
/** Every page search can go to and the toolbar can name, whatever the sidebar lists. */
export function allDestinations(isAdmin: boolean): NavigationItem[] {
  return [...sidebarPlaces, ...otherDestinations, ...(isAdmin ? adminDestinations : [])];
}

const iconPaths: Record<string, string> = {
  home: "M3 10 12 3l9 7M5 9v12h5v-7h4v7h5V9",
  folder: "M3 7V5h6l2 2h10v13H3V7Z",
  librarian: "M4 5h6a2 2 0 0 1 2 2v13a3 3 0 0 0-3-3H4V5Zm16 0h-6a2 2 0 0 0-2 2v13a3 3 0 0 1 3-3h5V5Z",
  document: "M5 3h9l5 5v13H5V3Zm9 0v6h5M8 13h8M8 17h6",
  evidence: "m8 8 3-3a4 4 0 0 1 6 6l-3 3M16 16l-3 3a4 4 0 0 1-6-6l3-3M8 16l8-8",
  collection: "m3 7 9-4 9 4-9 4-9-4Zm0 5 9 4 9-4M3 17l9 4 9-4",
  mission: "M12 3a9 9 0 1 0 9 9M12 7a5 5 0 1 0 5 5M12 12l8-8M16 3h5v5",
  queue: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
  report: "M5 3h14v18H5V3Zm4 14v-4m3 4V8m3 9v-6",
  search: "M20 20l-5-5M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13Z",
  graph: "M12 9V5m-2 9-5 4m9-4 5 4M12 3a2 2 0 1 0 0 4 2 2 0 0 0 0-4Zm0 6a3 3 0 1 0 0 6 3 3 0 0 0 0-6ZM4 17a2 2 0 1 0 0 4 2 2 0 0 0 0-4Zm16 0a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z",
  bookmark: "M6 3h12v18l-6-4-6 4V3Z",
  users: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm9-7a4 4 0 0 1 0 7m4 10v-2a4 4 0 0 0-3-4",
  spaces: "M3 3h7v7H3V3Zm11 0h7v7h-7V3ZM3 14h7v7H3v-7Zm11 0h7v7h-7v-7Z",
  activity: "M2 12h5l3-8 4 16 3-8h5",
  menu: "M4 6h16M4 12h16M4 18h16",
  close: "m6 6 12 12M6 18 18 6",
};

export function NavigationIcon({ name }: { name: string }) {
  return <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" className="shrink-0"><path d={iconPaths[name] || iconPaths.document} /></svg>;
}

export function activeNavigationItem(path: string, items: NavigationItem[]) {
  if (path === "/admin/corrections") path = "/admin/observability";
  return [...items].sort((a, b) => b.href.length - a.href.length).find((item) => path === item.href || (item.href !== "/" && path.startsWith(`${item.href}/`)));
}

export function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const { pathname } = useRouter();
  const { isAdmin } = useRole();
  const { showEvery } = useSidebarChoice();
  const { data: summary } = useActivitySummary();
  const newResults = (summary?.completed_missions_new ?? 0) > 0;
  const places = sidebarDestinations(showEvery);
  const active = activeNavigationItem(pathname, isAdmin ? [...places, ...adminDestinations] : places);
  const link = (item: NavigationItem) => (
    <Link key={item.href} href={item.href} className="app-nav-link" aria-current={active?.href === item.href ? "page" : undefined} aria-label={item.href === "/missions" && newResults ? "Missions, new results" : undefined} onClick={onNavigate}>
      <NavigationIcon name={item.icon} /><span>{item.label}</span>{item.href === "/missions" && newResults && <span aria-hidden="true" data-testid="new-results-dot" className="ml-auto h-2 w-2 shrink-0 rounded-full bg-accent" />}
    </Link>
  );
  return (
    <nav aria-label="Main navigation">
      {places.map(link)}
      {/* No printed label: a rule sets the admin pages apart, and the group carries their name. */}
      {isAdmin && <div role="group" aria-label="Admin" className="app-nav-admin">{adminDestinations.map(link)}</div>}
    </nav>
  );
}
