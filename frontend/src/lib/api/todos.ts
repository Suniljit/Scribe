import { request } from "./http";

export interface Todo {
  id: string;
  recording_id: string;
  task: string;
  owner: string | null;
  /** The words used in the meeting, or a date the user set. */
  due: string | null;
  /** The day `due` means, as YYYY-MM-DD, when it can be told. */
  due_date: string | null;
  /** "replaced" was open, but a newer summary of the meeting leaves it out. */
  status: "open" | "done" | "deleted" | "replaced";
  changed_at: string | null;
  /** Its place among the to-dos of the meeting's current summary, if it's there. */
  position: number | null;
}

export interface TodoPeople {
  /** The meeting's speakers, each with something they said. */
  speakers: { label: string; line: string }[];
  /** Names used elsewhere in its project. */
  names: string[];
}

export const todosApi = {
  listTodos: () => request<Todo[]>("/api/todos"),

  getTodoPeople: (recordingId: string) => request<TodoPeople>(`/api/todos/people/${recordingId}`),

  setTodoOwner: (todoId: string, owner: string | null) =>
    request<Todo>(`/api/todos/${todoId}/owner`, { method: "PATCH", body: JSON.stringify({ owner }) }),

  setTodoDue: (todoId: string, due: string | null) =>
    request<Todo>(`/api/todos/${todoId}/due`, { method: "PATCH", body: JSON.stringify({ due }) }),

  /** Returns the to-dos that changed. */
  updateTodos: (ids: string[], status: "open" | "done" | "deleted") =>
    request<Todo[]>("/api/todos", { method: "PATCH", body: JSON.stringify({ ids, status }) }),
};
