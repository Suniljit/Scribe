import type { RestoreResult } from "@/lib/api";

const KEY = "scribe-restored";
const meetings = (n: number) => (n === 1 ? "1 meeting" : `${n} meetings`);

let taken: string | null | undefined;

/** Reloads, so that projects and options are read again and can't be saved over
 * with the ones from before the restore. The result is shown afterwards. */
export function reloadAfterRestore(result: RestoreResult) {
  const parts = [`Restored ${meetings(result.added)}.`];
  if (result.already_here) {
    parts.push(`${meetings(result.already_here)} already on this Mac ${result.already_here === 1 ? "was" : "were"} left unchanged.`);
  }
  if (result.audio_added) parts.push(`Added audio to ${meetings(result.audio_added)}.`);
  if (result.unreadable) parts.push(`${meetings(result.unreadable)} in the backup couldn't be read.`);
  sessionStorage.setItem(KEY, parts.join(" "));
  window.location.reload();
}

/** What the restore before this page load did, once. */
export function takeRestoreNotice(): string | null {
  if (taken === undefined) {
    taken = sessionStorage.getItem(KEY);
    sessionStorage.removeItem(KEY);
  }
  return taken;
}
