import type { Assignments, Project } from "@/lib/projects";
import { request } from "./http";

/** Everything the page stores that isn't about one meeting. */
export interface Library {
  projects: Project[];
  assignments: Assignments;
  /** Only what the user changed, by option. See `Settings` for the options. */
  preferences: Record<string, unknown>;
}

export interface AppInfo {
  /** Null when running from the repo. */
  version: string | null;
  data_dir: string;
  /** Meetings left out of the list because their details can't be read. */
  unreadable_recordings: string[];
}

export interface AppUpdate {
  version: string;
  url: string;
}

export const appApi = {
  getLibrary: () => request<Library>("/api/library"),

  saveProjects: (projects: Project[], assignments: Assignments) =>
    request<unknown>("/api/library/projects", { method: "PUT", body: JSON.stringify({ projects, assignments }) }),

  savePreferences: (changes: Record<string, unknown>) =>
    request<unknown>("/api/library/preferences", { method: "PATCH", body: JSON.stringify(changes) }),

  getAppInfo: () => request<AppInfo>("/api/app"),

  findUpdate: () => request<AppUpdate | null>("/api/app/update"),
};
