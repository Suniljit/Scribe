import { useRef, useState } from "react";
import type { TranscriptSegment } from "@/lib/api";

/** Lines picked in a transcript. Each is kept as it looked when picked, so that
 * one that changes meanwhile isn't moved. */
export function useLineSelection(segments: TranscriptSegment[]) {
  const [active, setActive] = useState(false);
  const [selected, setSelected] = useState<Map<number, TranscriptSegment>>(new Map());
  const last = useRef<number | null>(null);

  const stop = () => {
    setActive(false);
    setSelected(new Map());
    last.current = null;
  };

  /** With `range`, every line from the last one clicked follows this one. */
  const select = (index: number, range: boolean) => {
    const from = range && last.current !== null ? last.current : index;
    const on = !selected.has(index);
    const next = new Map(selected);
    for (let i = Math.min(from, index); i <= Math.max(from, index); i++) {
      if (on && segments[i]) next.set(i, segments[i]);
      else next.delete(i);
    }
    last.current = index;
    setSelected(next);
  };

  return { active, selected, select, stop, toggle: () => (active ? stop() : setActive(true)) };
}
