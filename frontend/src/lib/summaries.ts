import { useCallback, useEffect, useState } from "react";
import { api, type SummaryJob } from "@/lib/api";

const POLL_MS = 3000;

/** Summary jobs of every meeting, including those the backend starts by itself. */
export function useSummaryJobs() {
  const [jobs, setJobs] = useState<Record<string, SummaryJob>>({});

  const refresh = useCallback(() => api.listSummaryJobs().then(setJobs).catch(() => {}), []);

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

  return { jobs, start };
}
