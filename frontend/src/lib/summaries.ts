import { useCallback, useEffect, useState } from "react";
import { api, type SummaryJob, type SummaryResult } from "@/lib/api";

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

export function summaryToMarkdown(title: string, summary: SummaryResult): string {
  const blocks = summary.sections.flatMap((s) => {
    const lines =
      s.kind === "text"
        ? [s.text]
        : s.kind === "list"
          ? s.items.map((item) => `- ${item}`)
          : s.todos.map((t) => {
              const details = [t.owner, t.due && `due ${t.due}`].filter(Boolean).join(", ");
              return `- [ ] ${t.task}${details ? ` (${details})` : ""}`;
            });
    const content = lines.filter(Boolean);
    if (content.length === 0 && !s.always_show) return [];
    return [`## ${s.title}\n${content.length > 0 ? content.join("\n") : "None recorded"}`];
  });
  return [`# ${title}`, ...blocks].join("\n\n");
}
