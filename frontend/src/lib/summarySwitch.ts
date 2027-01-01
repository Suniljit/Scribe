import { useCallback, useEffect, useRef } from "react";
import type { SummaryJob } from "@/lib/api";

/** After a meeting ends, shows its summary once it is written, unless the user
 * has started doing something on the meeting page in the meantime. */
export function useSwitchToSummary(
  meetingId: string | null,
  status: SummaryJob["status"] | undefined,
  showSummary: () => void,
) {
  const waitingFor = useRef<string | null>(null);

  useEffect(() => {
    const stopWaiting = (event: Event) => {
      // Only the meeting itself: typing notes beside it isn't reading the transcript.
      if (event.target instanceof Element && event.target.closest("[data-meeting]")) waitingFor.current = null;
    };
    const inputs = ["pointerdown", "wheel", "keydown"];
    inputs.forEach((type) => window.addEventListener(type, stopWaiting, { capture: true, passive: true }));
    return () => inputs.forEach((type) => window.removeEventListener(type, stopWaiting, { capture: true }));
  }, []);

  const show = useRef(showSummary);
  useEffect(() => {
    show.current = showSummary;
  });

  useEffect(() => {
    if (meetingId === null || waitingFor.current !== meetingId || status !== "done") return;
    waitingFor.current = null;
    show.current();
  }, [meetingId, status]);

  return useCallback((id: string) => {
    waitingFor.current = id;
  }, []);
}
