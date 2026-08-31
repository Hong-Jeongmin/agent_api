import { useEffect, useState } from "react";

/** Developer mode = the "개발자" group in the sidebar is expanded. Shared
 *  between Sidebar (the toggle) and RightPanel (Run tab, token counter) via
 *  localStorage + a window event so both update in the same render pass. */
const KEY = "sidebar.devOpen";
const EVENT = "wati:devmode";

export function readDevMode(): boolean {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function writeDevMode(on: boolean): void {
  try {
    localStorage.setItem(KEY, on ? "1" : "0");
  } catch {
    // storage unavailable — listeners still get the event for this session
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: on }));
}

export function useDevMode(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState<boolean>(readDevMode);
  useEffect(() => {
    const handler = (e: Event) => setOn((e as CustomEvent<boolean>).detail);
    window.addEventListener(EVENT, handler);
    return () => window.removeEventListener(EVENT, handler);
  }, []);
  return [on, writeDevMode];
}
