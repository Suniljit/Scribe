import { useSyncExternalStore } from "react";

// Too narrow for the sidebar, a meeting and My notes side by side.
const query = window.matchMedia("(max-width: 1023px)");
const subscribe = (onChange: () => void) => {
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
};

export const useNarrowWindow = () => useSyncExternalStore(subscribe, () => query.matches);
