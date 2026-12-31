import { createContext } from "react";

/** How a to-do's owner is changed, wherever the to-do is shown. */
export interface OwnerActions {
  setOwner: (todoId: string, owner: string | null) => Promise<void>;
  /** Renames a speaker of a meeting, on all of their lines and to-dos. */
  nameSpeaker: (recordingId: string, label: string, name: string) => Promise<void>;
}

export const OwnerContext = createContext<OwnerActions | null>(null);

export const isUnnamed = (owner: string | null) => !!owner && /^Speaker \d+$/.test(owner);
