const SPEAKER_COLORS = [
  "text-blue-600 dark:text-blue-400",
  "text-emerald-600 dark:text-emerald-400",
  "text-amber-600 dark:text-amber-400",
  "text-rose-600 dark:text-rose-400",
  "text-violet-600 dark:text-violet-400",
];

const SPEAKER_DOT_COLORS = [
  "bg-blue-600 dark:bg-blue-400",
  "bg-emerald-600 dark:bg-emerald-400",
  "bg-amber-600 dark:bg-amber-400",
  "bg-rose-600 dark:bg-rose-400",
  "bg-violet-600 dark:bg-violet-400",
];

function speakerIndex(speaker: string): number {
  let hash = 0;
  for (const ch of speaker) hash = (hash + ch.charCodeAt(0)) % SPEAKER_COLORS.length;
  return hash;
}

export function speakerColor(speaker: string | null): string {
  if (!speaker) return "text-foreground";
  return SPEAKER_COLORS[speakerIndex(speaker)];
}

export function speakerDotColor(speaker: string): string {
  return SPEAKER_DOT_COLORS[speakerIndex(speaker)];
}

/** The lowest "Speaker N" that no line has. */
export function nextSpeakerLabel(speakers: string[]): string {
  let n = 1;
  while (speakers.includes(`Speaker ${n}`)) n++;
  return `Speaker ${n}`;
}
