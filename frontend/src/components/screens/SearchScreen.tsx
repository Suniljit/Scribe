import { useEffect, useState } from "react";
import { Folder, MessageSquareText, NotebookPen, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState, Spinner } from "@/components/common";
import { api, type MeetingMatches, type RecordingMeta, type SearchMatch, type SearchTextPart } from "@/lib/api";
import type { Project } from "@/lib/projects";
import { formatTime } from "@/lib/utils";

const TYPING_PAUSE_MS = 150;
const MATCHES_SHOWN = 3;

const SOURCES = {
  transcript: { label: "Transcript", icon: MessageSquareText },
  summary: { label: "Summary", icon: Sparkles },
  notes: { label: "My notes", icon: NotebookPen },
};

interface Props {
  query: string;
  recordings: RecordingMeta[];
  projects: Project[];
  assignments: Record<string, string>;
  onOpenProject: (id: string) => void;
  /** Without a match, the meeting was found by its name. */
  onOpenMeeting: (id: string, match?: SearchMatch) => void;
}

function Highlighted({ parts }: { parts: SearchTextPart[] }) {
  return parts.map((part, i) =>
    part.match ? (
      <mark key={i} className="rounded-sm bg-brand-soft font-semibold text-brand">
        {part.text}
      </mark>
    ) : (
      part.text
    ),
  );
}

function MatchRow({ match, onOpen }: { match: SearchMatch; onOpen: () => void }) {
  const { label, icon: Icon } = SOURCES[match.source];
  const where =
    match.source === "transcript"
      ? `${match.speaker ?? "Unknown speaker"} · ${formatTime(match.start ?? 0)}`
      : match.section
        ? `${label} · ${match.section}`
        : label;
  return (
    <button onClick={onOpen} className="flex w-full gap-2.5 rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-hairline">
      <Icon className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-label={label} />
      <span className="min-w-0 flex-1">
        <span className="block text-xs text-muted-foreground">{where}</span>
        <span className="block text-sm leading-relaxed break-words">
          <Highlighted parts={match.parts} />
        </span>
      </span>
    </button>
  );
}

function MeetingResult({
  recording,
  project,
  result,
  onOpen,
}: {
  recording: RecordingMeta;
  project: string;
  result: MeetingMatches;
  onOpen: (match?: SearchMatch) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const { matches, total } = result;
  const shown = expanded ? matches : matches.slice(0, MATCHES_SHOWN);

  return (
    <li className="rounded-2xl bg-card p-2 ring-1 ring-foreground/10">
      <button onClick={() => onOpen()} className="w-full rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-hairline">
        <span className="block truncate text-sm font-semibold">
          <Highlighted parts={result.name} />
        </span>
        <span className="block text-xs text-muted-foreground">
          {new Date(recording.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })} · {project}
        </span>
      </button>
      {shown.map((match, i) => (
        <MatchRow key={i} match={match} onOpen={() => onOpen(match)} />
      ))}
      {matches.length > MATCHES_SHOWN && (
        <Button variant="ghost" size="sm" className="text-muted-foreground" aria-expanded={expanded} onClick={() => setExpanded((v) => !v)}>
          {expanded ? "Show fewer" : `Show ${matches.length - MATCHES_SHOWN} more`}
        </Button>
      )}
      {expanded && total > matches.length && (
        <span className="px-2 text-xs text-muted-foreground">
          First {matches.length} of {total}. Add a word to narrow it down.
        </span>
      )}
    </li>
  );
}

export function SearchScreen({ query, recordings, projects, assignments, onOpenProject, onOpenMeeting }: Props) {
  // The last results stay on screen while the next ones load.
  const [found, setFound] = useState<{ query: string; meetings: MeetingMatches[] } | null>(null);
  const [failedQuery, setFailedQuery] = useState<string | null>(null);

  useEffect(() => {
    const abort = new AbortController();
    const timer = setTimeout(() => {
      api
        .search(query, abort.signal)
        .then((meetings) => {
          if (abort.signal.aborted) return;
          setFound({ query, meetings });
          setFailedQuery(null);
        })
        .catch(() => {
          if (!abort.signal.aborted) setFailedQuery(query);
        });
    }, TYPING_PAUSE_MS);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [query]);

  const words = query.toLowerCase().split(/\s+/);
  const matchingProjects = projects.filter((p) => words.every((word) => p.name.toLowerCase().includes(word)));
  const meetings = (found?.meetings ?? []).flatMap((result) => {
    // Absent if it was deleted since.
    const recording = recordings.find((r) => r.id === result.recording_id);
    return recording ? [{ recording, result }] : [];
  });
  const failed = failedQuery === query;
  const loading = !failed && found?.query !== query;

  return (
    <div className="flex flex-col gap-3">
      <div>
        <h1 className="text-xl font-bold">Search</h1>
        <div role="status" className="flex h-5 items-center gap-2 text-sm text-muted-foreground">
          {found && !failed ? `${meetings.length} ${meetings.length === 1 ? "meeting" : "meetings"}` : ""}
          {loading && <Spinner className="size-3" />}
        </div>
      </div>

      {matchingProjects.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {matchingProjects.map((p) => (
            <Button key={p.id} variant="outline" size="sm" onClick={() => onOpenProject(p.id)}>
              <Folder className="size-3.5" /> {p.name}
            </Button>
          ))}
        </div>
      )}

      {failed ? (
        <p role="alert" className="text-sm text-destructive">
          Search isn't working right now. Change a letter to try again.
        </p>
      ) : (
        found &&
        meetings.length === 0 &&
        !loading && (
          <EmptyState
            title={`No meetings match “${query}”`}
            description="Search looks for every word you type, in meeting names, transcripts, summaries and your notes."
          />
        )
      )}

      {!failed && (
        <ul className="flex flex-col gap-3">
          {meetings.map(({ recording, result }) => (
            <MeetingResult
              key={recording.id}
              recording={recording}
              project={projects.find((p) => p.id === assignments[recording.id])?.name ?? "Unassigned"}
              result={result}
              onOpen={(match) => onOpenMeeting(recording.id, match)}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
