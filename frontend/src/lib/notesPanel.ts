import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Whether My notes is open beside a meeting. It opens by itself while recording
 * and for meetings that have notes. What the user chooses holds for that meeting. */
export function useNotesPanel(meetingId: string | null, recording: boolean) {
  const [choices, setChoices] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!meetingId) return;
    const openUnlessChosen = () =>
      setChoices((all) => (meetingId in all ? all : { ...all, [meetingId]: true }));
    // Remembered, so the panel doesn't vanish from under the user at Stop.
    if (recording) openUnlessChosen();
    else {
      api
        .getManualNote(meetingId)
        .then((note) => {
          if (note.text.trim()) openUnlessChosen();
        })
        .catch(() => {});
    }
  }, [meetingId, recording]);

  const open = meetingId !== null && (choices[meetingId] ?? recording);

  const setOpen = useCallback((id: string, next: boolean) => setChoices((all) => ({ ...all, [id]: next })), []);

  return { open, setOpen };
}
