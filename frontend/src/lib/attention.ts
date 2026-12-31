import { useEffect, useState } from "react";
import { api, type RecordingListItem, type SummaryJob, type TranscriptJob } from "@/lib/api";
import { unnamedSpeakers } from "@/lib/unnamedSpeakers";

/** Unnamed speakers stop being asked about after this, or old meetings would
 * stay on Home for good. Failures stay until fixed or dismissed. */
const NAMING_DAYS = 14;

export interface Attention {
  /** Stays the same for as long as it is the same problem, to dismiss it by. */
  key: string;
  meeting: RecordingListItem;
  problem: string;
  /** Where on the meeting page it is dealt with. */
  tab: "summary" | "transcript";
}

/** Speakers without a name in each recently transcribed meeting. */
function useUnnamedCounts(recordings: RecordingListItem[], jobs: Record<string, TranscriptJob>) {
  const [counts, setCounts] = useState<Record<string, number>>({});
  const since = Date.now() - NAMING_DAYS * 24 * 60 * 60 * 1000;
  const ids = recordings
    .filter((r) => jobs[r.id]?.status === "done" && Date.parse(r.created_at) >= since)
    .map((r) => r.id)
    .join();

  useEffect(() => {
    let cancelled = false;
    for (const id of ids ? ids.split(",") : []) {
      api
        .getTranscript(id)
        .then((t) => {
          if (!cancelled) setCounts((prev) => ({ ...prev, [id]: unnamedSpeakers(t.segments).length }));
        })
        .catch(() => {});
    }
    return () => {
      cancelled = true;
    };
  }, [ids]);

  return counts;
}

/** Meetings that are stuck or unfinished, newest first. */
export function useAttention(
  recordings: RecordingListItem[],
  jobs: Record<string, TranscriptJob>,
  summaryJobs: Record<string, SummaryJob>,
): Attention[] {
  const unnamed = useUnnamedCounts(recordings, jobs);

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
    const count = unnamed[meeting.id] ?? 0;
    return [
      ...(summary?.status === "failed" ? item("summary-failed", "Summary failed", "summary") : []),
      ...(summary?.status === "skipped" ? item("summary-skipped", "Not summarized", "summary") : []),
      ...(count > 0 ? item("unnamed", `${count} speaker${count === 1 ? "" : "s"} to name`, "transcript") : []),
    ];
  });
}
