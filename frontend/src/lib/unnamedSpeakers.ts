import type { TranscriptSegment } from "@/lib/api";

/** Long enough to recognize a voice, unlike a "yeah". */
const SAMPLE_SECONDS = 2;

export interface UnnamedSpeaker {
  label: string;
  /** A line of theirs to recognize them by. */
  sample: TranscriptSegment;
}

/** Speakers who still have the label Scribe gave them, in order of appearance. */
export function unnamedSpeakers(segments: TranscriptSegment[]): UnnamedSpeaker[] {
  const lines = new Map<string, TranscriptSegment[]>();
  for (const seg of segments) {
    if (!seg.speaker || !/^Speaker \d+$/.test(seg.speaker)) continue;
    lines.set(seg.speaker, [...(lines.get(seg.speaker) ?? []), seg]);
  }
  const seconds = (seg: TranscriptSegment) => seg.end - seg.start;
  return Array.from(lines, ([label, segs]) => ({
    label,
    sample:
      segs.find((seg) => seconds(seg) >= SAMPLE_SECONDS) ??
      segs.reduce((longest, seg) => (seconds(seg) > seconds(longest) ? seg : longest)),
  }));
}
