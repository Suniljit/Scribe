import type { RecordingListItem, SummaryJob, TranscriptJob } from "@/lib/api";

export interface Attention {
  /** Stays the same for as long as it is the same problem, to dismiss it by. */
  key: string;
  meeting: RecordingListItem;
  problem: string;
  /** Where on the meeting page it is dealt with. */
  tab: "summary" | "transcript";
}

/** Meetings that are stuck, newest first. Unnamed speakers are left to the meeting itself. */
export function useAttention(
  recordings: RecordingListItem[],
  jobs: Record<string, TranscriptJob>,
  summaryJobs: Record<string, SummaryJob>,
): Attention[] {
  return recordings.flatMap((meeting): Attention[] => {
    const job = jobs[meeting.id];
    if (meeting.status !== "stopped" || !job) return [];
    const item = (kind: string, problem: string, tab: Attention["tab"]) => [
      { key: `${meeting.id}:${kind}`, meeting, problem, tab },
    ];

    if (job.status === "failed") return item("transcript-failed", "Transcription failed", "transcript");
    if (job.status === "not_started") {
      return meeting.audio_path ? item("not-transcribed", "Not transcribed", "transcript") : [];
    }
    if (job.status !== "done") return [];

    const summary = summaryJobs[meeting.id];
    return [
      ...(summary?.status === "failed" ? item("summary-failed", "Summary failed", "summary") : []),
      ...(summary?.status === "skipped" ? item("summary-skipped", "Not summarized", "summary") : []),
    ];
  });
}
