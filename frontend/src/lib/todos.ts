import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type SummaryJob, type Todo } from "@/lib/api";

/** Soonest due first, then the ones with no date in the order they were. */
export const byDue = (a: Todo, b: Todo) => (a.due_date ?? "9999").localeCompare(b.due_date ?? "9999");

/** To-dos of every meeting. Pass the summary jobs, so that a new summary's
 * to-dos show up as soon as it's written. */
export function useTodos(summaryJobs: Record<string, SummaryJob>) {
  const [todos, setTodos] = useState<Todo[] | null>(null);

  const refresh = useCallback(() => api.listTodos().then(setTodos).catch(() => {}), []);

  const summaries = Object.entries(summaryJobs)
    .filter(([, job]) => job.has_summary && job.status !== "running")
    .map(([id, job]) => `${id}:${job.started_at}`)
    .join();
  useEffect(() => {
    void refresh();
  }, [refresh, summaries]);

  const setStatus = useCallback(async (ids: string[], status: "open" | "done" | "deleted") => {
    const updated = new Map((await api.updateTodos(ids, status)).map((t) => [t.id, t]));
    setTodos((prev) => prev?.map((t) => updated.get(t.id) ?? t) ?? null);
  }, []);

  const openCount = useMemo(() => todos?.filter((t) => t.status === "open").length ?? 0, [todos]);

  return { todos, openCount, refresh, setStatus };
}
