import { useEffect, useState } from "react";
import { api, type RecordingListItem, type SummaryJob, type SummaryResult, type Todo } from "@/lib/api";
import { byDue } from "@/lib/todos";

/** Monday to Sunday in the user's time zone. 0 is this week, -1 the one before. */
export function weekOf(offset: number): { start: Date; end: Date } {
  const today = new Date();
  const monday = today.getDate() - ((today.getDay() + 6) % 7) + offset * 7;
  return {
    start: new Date(today.getFullYear(), today.getMonth(), monday),
    end: new Date(today.getFullYear(), today.getMonth(), monday + 7),
  };
}

/** The lines of a summary's Decisions section, under whichever template. */
export function decisionsOf(summary: SummaryResult): string[] {
  return summary.sections
    .filter((s) => s.kind !== "todos" && /decision/i.test(s.title))
    .flatMap((s) => [...s.text.split("\n"), ...s.items])
    .map((line) => line.trim())
    .filter(Boolean);
}

/** The summaries of those meetings that have one, by meeting id. Null until all
 * have been asked for. `failed` counts the ones that couldn't be read. */
export function useSummaries(meetings: RecordingListItem[], jobs: Record<string, SummaryJob>) {
  // Changes when a meeting is added or a summary is written again.
  const wanted = meetings
    .filter((m) => jobs[m.id]?.has_summary)
    .map((m) => `${m.id} ${jobs[m.id].started_at}`)
    .join("\n");
  const [loaded, setLoaded] = useState<{ wanted: string; summaries: Map<string, SummaryResult>; failed: number } | null>(
    null,
  );

  useEffect(() => {
    let cancelled = false;
    const ids = wanted ? wanted.split("\n").map((line) => line.split(" ")[0]) : [];
    void Promise.allSettled(ids.map((id) => api.getSummary(id))).then((results) => {
      if (cancelled) return;
      const summaries = new Map(
        results.flatMap((r, i) => (r.status === "fulfilled" ? [[ids[i], r.value] as const] : [])),
      );
      setLoaded({ wanted, summaries, failed: ids.length - summaries.size });
    });
    return () => {
      cancelled = true;
    };
  }, [wanted]);

  // Never another week's.
  return loaded?.wanted === wanted ? loaded : null;
}

/** The recap as plain text, to paste into a message or a document. */
export function recapText(
  title: string,
  groups: { name: string; decisions: string[]; todos: Todo[] }[],
  earlier: Todo[],
): string {
  const line = (todo: Todo) => {
    // A date alone reads wrongly later, so "Today" isn't used here.
    const due = todo.due_date
      ? new Date(`${todo.due_date}T00:00`).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })
      : todo.due;
    const details = [todo.owner, due && `due ${due}`].filter(Boolean).join(", ");
    return `- ${todo.task}${details ? ` (${details})` : ""}`;
  };
  const list = (heading: string, lines: string[]) => (lines.length ? [[heading, ...lines].join("\n")] : []);
  return [
    title,
    ...groups.flatMap((group) => [
      ...list(`${group.name}: decisions`, group.decisions.map((d) => `- ${d}`)),
      ...list(`${group.name}: open to-dos`, [...group.todos].sort(byDue).map(line)),
    ]),
    ...list("Still open from earlier", [...earlier].sort(byDue).map(line)),
  ].join("\n\n");
}
