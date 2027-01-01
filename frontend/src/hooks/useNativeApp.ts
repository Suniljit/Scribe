import { useEffect } from "react";
import type { RecordingListItem } from "@/lib/api";
import type { Settings } from "@/lib/settings";

interface Options {
  settings: Settings;
  recordings: RecordingListItem[];
  activeRecordingId: string | null;
  recordingStartedAt: number | null;
  recordingPausedAt: number | null;
  quietMinutes: number | null;
  handleStart: (projectId: string | null) => Promise<void>;
  handleStop: () => Promise<void>;
  handleMark: () => Promise<void>;
  handleTogglePause: () => Promise<void>;
  keepRecording: () => void;
  showSearch: () => void;
  toggleNotes: () => void;
  openMeeting: (id: string) => void;
}

/** Talks to the Electron app around the page: its requests in, and what it needs to know out. */
export function useNativeApp({
  settings,
  recordings,
  activeRecordingId,
  recordingStartedAt,
  recordingPausedAt,
  quietMinutes,
  handleStart,
  handleStop,
  handleMark,
  handleTogglePause,
  keepRecording,
  showSearch,
  toggleNotes,
  openMeeting,
}: Options) {
  // What the app asks for from outside the page (electron/src/main.js): the call
  // prompt, the menu bar, the mark shortcut, the app menu and notifications.
  useEffect(() => {
    const onStartRequest = (event: Event) => {
      // The call prompt can name a project.
      if (activeRecordingId === null) void handleStart((event as CustomEvent<string | null>).detail);
    };
    const onStopRequest = () => void handleStop();
    window.addEventListener("scribe:start-recording", onStartRequest);
    window.addEventListener("scribe:stop-recording", onStopRequest);
    window.addEventListener("scribe:keep-recording", keepRecording);
    const onMarkRequest = () => void handleMark();
    window.addEventListener("scribe:mark-moment", onMarkRequest);
    const onPauseRequest = () => void handleTogglePause();
    window.addEventListener("scribe:toggle-pause", onPauseRequest);
    const onSearchRequest = () => showSearch();
    window.addEventListener("scribe:search", onSearchRequest);
    const onNotesRequest = () => toggleNotes();
    window.addEventListener("scribe:toggle-notes", onNotesRequest);
    const onOpenRequest = (event: Event) => {
      const id = (event as CustomEvent<string>).detail;
      if (!recordings.some((r) => r.id === id)) return;
      openMeeting(id);
    };
    window.addEventListener("scribe:open-meeting", onOpenRequest);
    return () => {
      window.removeEventListener("scribe:start-recording", onStartRequest);
      window.removeEventListener("scribe:stop-recording", onStopRequest);
      window.removeEventListener("scribe:keep-recording", keepRecording);
      window.removeEventListener("scribe:mark-moment", onMarkRequest);
      window.removeEventListener("scribe:toggle-pause", onPauseRequest);
      window.removeEventListener("scribe:search", onSearchRequest);
      window.removeEventListener("scribe:toggle-notes", onNotesRequest);
      window.removeEventListener("scribe:open-meeting", onOpenRequest);
    };
  });

  // After the listeners above: the first message tells the app this page is ready for those events.
  useEffect(() => {
    window.scribeNative?.setRecordingState({
      callPrompt: settings.callPrompt,
      markShortcut: settings.markShortcut,
      noteShortcut: settings.noteShortcut,
      recordingId: activeRecordingId,
      recordingStartedAt,
      recordingPausedAt,
    });
  }, [settings.callPrompt, settings.markShortcut, settings.noteShortcut, activeRecordingId, recordingStartedAt, recordingPausedAt]);

  useEffect(() => {
    window.scribeNative?.setQuietReminder(quietMinutes);
  }, [quietMinutes]);
}
