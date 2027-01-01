import { useCallback, useSyncExternalStore } from "react";

import { useAuth } from "@/contexts/AuthContext";
import { SIDEBAR_EVENT, readShowEveryDestination, writeShowEveryDestination } from "@/lib/sidebar";

function subscribe(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener(SIDEBAR_EVENT, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(SIDEBAR_EVENT, callback);
  };
}
const serverSnapshot = () => false;

/** The signed-in account's choice to list every destination in the sidebar, and a way to set it. */
export function useSidebarChoice() {
  const { user } = useAuth();
  const userId = user?.user_id;
  const getSnapshot = useCallback(() => readShowEveryDestination(userId), [userId]);
  const showEvery = useSyncExternalStore(subscribe, getSnapshot, serverSnapshot);
  const setShowEvery = useCallback((show: boolean) => writeShowEveryDestination(show, userId), [userId]);
  return { showEvery, setShowEvery };
}
