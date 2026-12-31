import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

const SAVE_DELAY_MS = 500;
const RETRY_DELAY_MS = 3000;

export type SaveStatus = "saved" | "saving" | "retrying";

// Kept outside React so that text still being saved survives the panel closing
// or the user opening another meeting, and is what they see if they come back.
const unsaved = new Map<string, string>();
const inFlight = new Set<string>();
const failed = new Set<string>();
const timers = new Map<string, ReturnType<typeof setTimeout>>();
const listeners = new Set<() => void>();
// The notes box (NoteBox.tsx) is a second window that can edit the same note.
const otherWindows = new BroadcastChannel("scribe:manual-notes");
type Edit = { id: string; text: string };
const remoteListeners = new Set<(edit: Edit) => void>();

const notify = () => listeners.forEach((listener) => listener());

function scheduleSave(id: string, delay: number) {
  clearTimeout(timers.get(id));
  timers.set(
    id,
    setTimeout(() => void save(id), delay),
  );
}

/** Saves one version at a time, so an older one can't land after a newer one. */
async function save(id: string) {
  if (inFlight.has(id)) return;
  const text = unsaved.get(id);
  if (text === undefined) return;

  inFlight.add(id);
  try {
    await api.saveManualNote(id, text);
    failed.delete(id);
    if (unsaved.get(id) === text) unsaved.delete(id);
  } catch {
    if (unsaved.has(id)) failed.add(id);
  } finally {
    inFlight.delete(id);
  }
  if (unsaved.has(id)) scheduleSave(id, failed.has(id) ? RETRY_DELAY_MS : SAVE_DELAY_MS);
  notify();
}

/** Forgets unsaved text for a meeting that has been deleted. */
export function discardManualNote(id: string) {
  clearTimeout(timers.get(id));
  timers.delete(id);
  unsaved.delete(id);
  failed.delete(id);
}

// Text typed in the other window is saved from here too: that window can close
// before it has saved, and its last request can be lost with it.
otherWindows.onmessage = ({ data }: MessageEvent<Edit>) => {
  unsaved.set(data.id, data.text);
  scheduleSave(data.id, SAVE_DELAY_MS);
  remoteListeners.forEach((listener) => listener(data));
  notify();
};

window.addEventListener("pagehide", () => {
  // keepalive lets the request outlive the page.
  unsaved.forEach((text, id) => void api.saveManualNote(id, text, true).catch(() => {}));
});

function statusOf(id: string): SaveStatus {
  if (failed.has(id)) return "retrying";
  return unsaved.has(id) ? "saving" : "saved";
}

export function useManualNote(id: string) {
  // null until loaded: editing before then could overwrite the stored notes.
  const [text, setText] = useState<string | null>(() => unsaved.get(id) ?? null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [status, setStatus] = useState<SaveStatus>(() => statusOf(id));

  useEffect(() => {
    const listener = () => setStatus(statusOf(id));
    const onRemoteEdit = (edit: Edit) => {
      if (edit.id === id) setText(edit.text);
    };
    listeners.add(listener);
    remoteListeners.add(onRemoteEdit);
    return () => {
      listeners.delete(listener);
      remoteListeners.delete(onRemoteEdit);
    };
  }, [id]);

  const load = useCallback(() => {
    setLoadFailed(false);
    api
      .getManualNote(id)
      .then((note) => setText((current) => current ?? note.text))
      .catch(() => setLoadFailed(true));
  }, [id]);

  useEffect(() => {
    if (!unsaved.has(id)) load();
  }, [id, load]);

  const edit = useCallback(
    (next: string) => {
      setText(next);
      unsaved.set(id, next);
      otherWindows.postMessage({ id, text: next } satisfies Edit);
      scheduleSave(id, SAVE_DELAY_MS);
      notify();
    },
    [id],
  );

  return { text, status, loadFailed, reload: load, edit };
}
