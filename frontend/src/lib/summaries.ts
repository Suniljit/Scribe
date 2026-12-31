import { useCallback, useEffect, useRef, useState } from "react";
import { api, type SummaryJob } from "@/lib/api";

const POLL_MS = 3000;

/** Has the app show a notification for a summary that just finished. */
async function announce(recordingId: string) {
  // Asked now, as the summary may have just named the meeting.
  const recordings = await api.listRecordings();
  const name = recordings.find((r) => r.id === recordingId)?.name;
  if (name) window.scribeNative?.summaryReady(recordingId, name);
}

/** Summary jobs of every meeting, including those the backend starts by itself. */
export function useSummaryJobs() {
  const [jobs, setJobs] = useState<Record<string, SummaryJob>>({});

  // The finished jobs already seen. `null` until the first answer, whose
  // summaries are old news.
  const finishedRef = useRef<Set<string> | null>(null);

  const refresh = useCallback(
    () =>
      api
        .listSummaryJobs()
        .then((next) => {
          const seen = finishedRef.current;
          const finished = seen ?? new Set<string>();
          for (const [id, job] of Object.entries(next)) {
            const key = `${id} ${job.started_at}`;
            if (job.status !== "done" || finished.has(key)) continue;
            finished.add(key);
            if (seen) void announce(id).catch(() => {});
          }
          finishedRef.current = finished;
          setJobs(next);
        })
        .catch(() => {}),
    [],
  );

  useEffect(() => {
    void refresh();
    const interval = setInterval(refresh, POLL_MS);
    return () => clearInterval(interval);
  }, [refresh]);

  const start = useCallback(
    async (recordingId: string, templateId: string) => {
      const job = await api.startSummary(recordingId, templateId);
      setJobs((prev) => ({ ...prev, [recordingId]: { ...job, has_summary: prev[recordingId]?.has_summary ?? false } }));
    },
    [],
  );

  return { jobs, start, refresh };
}
