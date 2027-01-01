import type { TranscriptSegment } from "@/lib/api";

/** One place the words were found: the line, and which match within it. */
export interface LineMatch {
  line: number;
  index: number;
}

/** Splits text around the words, ignoring case. The matches are at odd places. */
export function splitOnMatches(text: string, query: string): string[] {
  if (!query) return [text];
  return text.split(new RegExp(`(${query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi"));
}

export function findMatches(segments: TranscriptSegment[], query: string): LineMatch[] {
  if (!query) return [];
  return segments.flatMap((segment, line) => {
    const count = (splitOnMatches(segment.text, query).length - 1) / 2;
    return Array.from({ length: count }, (_, index) => ({ line, index }));
  });
}

/** How many times the words come up as whole words, which is what replacing changes. */
export function countWholeWords(segments: TranscriptSegment[], query: string): number {
  const words = query.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  if (!words) return 0;
  const whole = new RegExp(`(?<![\\p{L}\\p{N}_])${words}(?![\\p{L}\\p{N}_])`, "giu");
  return segments.reduce((n, segment) => n + (segment.text.match(whole)?.length ?? 0), 0);
}
