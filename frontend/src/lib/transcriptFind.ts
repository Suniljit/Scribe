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
