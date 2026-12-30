import { api, type Library } from "@/lib/api";

// Where projects and options were kept before the backend stored them.
const OLD_PROJECTS = "scribe-projects";
const OLD_ASSIGNMENTS = "scribe-meeting-projects";
const OLD_SETTINGS = "scribe-settings";

let library: Library | null = null;
let loading: Promise<void> | null = null;

/** Must finish before the app renders, so that it starts with the user's own
 * projects and options, and can't save defaults over them. */
export function loadLibrary(): Promise<void> {
  loading ??= api
    .getLibrary()
    .then(moveFromBrowser)
    .then((loaded) => {
      library = loaded;
    })
    .catch((e) => {
      loading = null;
      throw e;
    });
  return loading;
}

export function getLibrary(): Library {
  if (!library) throw new Error("The library isn't loaded yet");
  return library;
}

/** Adds what this browser still holds to the backend's copy. Another browser, or
 * the app, may have moved its own projects there already, so nothing is replaced. */
async function moveFromBrowser(saved: Library): Promise<Library> {
  const oldProjects = readOld<Library["projects"]>(OLD_PROJECTS) ?? [];
  const oldAssignments = readOld<Library["assignments"]>(OLD_ASSIGNMENTS) ?? {};
  const oldSettings = readOld<Library["preferences"]>(OLD_SETTINGS) ?? {};
  const merged = {
    projects: [...saved.projects, ...oldProjects.filter((old) => !saved.projects.some((p) => p.id === old.id))],
    assignments: { ...oldAssignments, ...saved.assignments },
    preferences: { ...oldSettings, ...saved.preferences },
  };
  if (oldProjects.length > 0 || Object.keys(oldAssignments).length > 0) {
    await api.saveProjects(merged.projects, merged.assignments);
  }
  if (Object.keys(oldSettings).length > 0) await api.savePreferences(merged.preferences);
  [OLD_PROJECTS, OLD_ASSIGNMENTS, OLD_SETTINGS].forEach(retire);
  return merged;
}

function readOld<T>(key: string): T | null {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null") as T | null;
  } catch {
    return null;
  }
}

/** Renamed instead of removed, as a spare copy. */
function retire(key: string) {
  const value = localStorage.getItem(key);
  if (value === null) return;
  localStorage.setItem(`${key}-moved`, value);
  localStorage.removeItem(key);
}

let lastSave: Promise<unknown> = Promise.resolve();
const listeners = new Set<(failed: boolean) => void>();

/** Runs one save at a time, so an older one can't land after a newer one. */
export function save(send: () => Promise<unknown>) {
  lastSave = lastSave.then(send).then(
    () => notify(false),
    () => notify(true),
  );
}

function notify(failed: boolean) {
  listeners.forEach((listener) => listener(failed));
}

/** Calls back with whether the latest change couldn't be saved. */
export function onSaveResult(listener: (failed: boolean) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
