import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

/** What the user chose, per meeting, for whether My notes is open beside it. */
export function useNotesChoices() {
  const [choices, setChoices] = useState<Record<string, boolean>>({});
  const setOpen = useCallback((id: string, open: boolean) => setChoices((all) => ({ ...all, [id]: open })), []);
  const openUnlessChosen = useCallback(
    (id: string) => setChoices((all) => (id in all ? all : { ...all, [id]: true })),
    [],
  );
  return { choices, setOpen, openUnlessChosen };
}

/** Whether My notes is open. It opens by itself while recording and for
 * meetings that have notes, until the user chooses for that meeting. */
export function useNotesOpen(
  { choices, openUnlessChosen }: ReturnType<typeof useNotesChoices>,
  meetingId: string | null,
  recording: boolean,
) {
  useEffect(() => {
    if (!meetingId) return;
    // Remembered, so the panel doesn't vanish from under the user at Stop.
    if (recording) openUnlessChosen(meetingId);
    else {
      api
        .getManualNote(meetingId)
        .then((note) => {
          if (note.text.trim()) openUnlessChosen(meetingId);
        })
        .catch(() => {});
    }
  }, [meetingId, recording, openUnlessChosen]);

  return meetingId !== null && (choices[meetingId] ?? recording);
}
