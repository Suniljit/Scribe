import type { RecordingListItem, Todo } from "@/lib/api";
import type { Assignments } from "@/lib/projects";

export interface LastTime {
  meeting: RecordingListItem;
  /** Still open from that meeting and the ones before it in the project. */
  todos: Todo[];
  /** The names of the meetings before it in the project, by id. */
  earlierNames: Map<string, string>;
}

/** What a project's previous meeting left behind: before `current`, or the
 * latest of all without one. Null if there is no such meeting. */
export function findLastTime(
  projectId: string,
  current: RecordingListItem | null,
  recordings: RecordingListItem[],
  assignments: Assignments,
  todos: Todo[],
): LastTime | null {
  // Newest first, like `recordings`.
  const earlier = recordings.filter(
    (r) =>
      assignments[r.id] === projectId &&
      r.status === "stopped" &&
      r.id !== current?.id &&
      (!current || r.created_at < current.created_at),
  );
  if (earlier.length === 0) return null;
  const open = earlier.flatMap((r) => todos.filter((t) => t.recording_id === r.id && t.status === "open"));
  return { meeting: earlier[0], todos: open, earlierNames: new Map(earlier.slice(1).map((r) => [r.id, r.name])) };
}
