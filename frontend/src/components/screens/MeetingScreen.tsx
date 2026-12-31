import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { MessageCircle, NotebookPen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Spinner } from "@/components/common";
import { AudioPlayer, type AudioPlayerHandle, type Clip } from "@/components/AudioPlayer";
import { FinishUpStrip } from "@/components/FinishUpStrip";
import { LiveTranscriptView } from "@/components/LiveTranscriptView";
import { MarkedMoments } from "@/components/MarkedMoments";
import { MeetingMenu } from "@/components/MeetingMenu";
import { NameSpeakersDialog } from "@/components/NameSpeakersDialog";
import { SummaryView } from "@/components/SummaryView";
import { TranscriptView, type CurrentLine } from "@/components/TranscriptView";
import { TrimDialog } from "@/components/TrimDialog";
import { deriveMeetingState, meetingStatusLabel } from "@/lib/meetingStatus";
import { unnamedSpeakers } from "@/lib/unnamedSpeakers";
import { useSpeakerSuggestions } from "@/lib/speakerSuggestions";
import { api } from "@/lib/api";
import { CHAT_ENABLED } from "@/lib/chat";
import type { LiveTranscript, RecordingMeta, SummaryJob, Todo, TranscriptJob, TranscriptResult, TranscriptSegment, TrimPlan } from "@/lib/api";
import type { Project } from "@/lib/projects";
import { cn } from "@/lib/utils";

interface Props {
  recording: RecordingMeta;
  job: TranscriptJob | null;
  transcript: TranscriptResult | null;
  liveTranscript: LiveTranscript | null;
  summaryJob: SummaryJob | undefined;
  todos: Todo[];
  /** The to-do the user came here from. */
  highlightedTodoId: string | null;
  tab: "summary" | "transcript";
  onTabChange: (tab: "summary" | "transcript") => void;
  onTranscribe: () => void;
  onGenerate: (templateId: string) => void;
  onSetTodoStatus: (ids: string[], status: "open" | "done") => Promise<void>;
  onSummaryEdited: () => void;
  onRenameSpeaker: (oldLabel: string, newName: string) => void;
  onEditLine: (index: number, expected: TranscriptSegment, changes: { text?: string; speaker?: string }) => Promise<boolean>;
  /** Rejects if the names, by current label, couldn't be saved. */
  onNameSpeakers: (names: Record<string, string>) => Promise<void>;
  onRename: (name: string) => void;
  onDeleteMark: (at: number) => void;
  onDeleteAudio: () => void;
  /** Rejects if nothing was cut. */
  onTrim: (plan: TrimPlan) => Promise<void>;
  onDelete: () => void;
  onCloseFinishUp: () => void;
  projects: Project[];
  currentProjectId: string | null;
  onAssign: (projectId: string | null) => void;
  /** The transcript line to show first, when opened from a search result. */
  openAtLine: number | null;
  breadcrumb: string;
  onBreadcrumbClick: () => void;
  onOpenChat: () => void;
  notesOpen: boolean;
  onToggleNotes: () => void;
  /** The project's previous meeting. */
  lastTime?: ReactNode;
}

export function MeetingScreen({
  recording,
  job,
  transcript,
  liveTranscript,
  summaryJob,
  todos,
  highlightedTodoId,
  tab,
  onTabChange,
  onTranscribe,
  onGenerate,
  onSetTodoStatus,
  onSummaryEdited,
  onRenameSpeaker,
  onEditLine,
  onNameSpeakers,
  onRename,
  onDeleteMark,
  onDeleteAudio,
  onTrim,
  onDelete,
  onCloseFinishUp,
  projects,
  currentProjectId,
  onAssign,
  openAtLine,
  breadcrumb,
  onBreadcrumbClick,
  onOpenChat,
  notesOpen,
  onToggleNotes,
  lastTime,
}: Props) {
  // `from` is the name when editing began: a summary can rename the meeting meanwhile.
  const [titleEdit, setTitleEdit] = useState<{ from: string; draft: string } | null>(null);
  const playerRef = useRef<AudioPlayerHandle>(null);
  const [playingClip, setPlayingClip] = useState<Clip | null>(null);
  const [currentLine, setCurrentLine] = useState<CurrentLine | null>(null);

  // The template of a summary that waits for the speakers to be named.
  const [pendingTemplate, setPendingTemplate] = useState<string | null>(null);
  // Naming them from the "Finish up" strip, with no summary to follow.
  const [naming, setNaming] = useState(false);
  const [trimming, setTrimming] = useState(false);
  const [showTodos, setShowTodos] = useState(false);
  const [findRequested, setFindRequested] = useState(false);
  const findOpened = useCallback(() => setFindRequested(false), []);
  const [exportError, setExportError] = useState("");
  const unnamed = unnamedSpeakers(transcript?.segments ?? []);
  const suggestions = useSpeakerSuggestions(transcript, job?.status === "queued" || job?.status === "running");

  const closeNaming = () => {
    setPendingTemplate(null);
    setNaming(false);
    if (playingClip) playerRef.current?.pause();
  };

  const lineToOpenRef = useRef(openAtLine);
  const [startAt, setStartAt] = useState(0);

  useEffect(() => {
    const index = lineToOpenRef.current;
    // Just after switching meetings, this is still the previous one's transcript.
    if (index === null || transcript?.recording_id !== recording.id) return;
    lineToOpenRef.current = null;
    const line = transcript.segments[index];
    if (!line) return;
    setCurrentLine({ index, jumped: true });
    setStartAt(line.start);
  }, [transcript, recording.id]);

  const handleTimeChange = (time: number, jumped: boolean) => {
    const index = transcript?.segments.findLastIndex((seg) => seg.start <= time) ?? -1;
    // Two people can start talking at once. Stay on the line that was opened.
    if (Math.abs(time - startAt) < 0.01 && !jumped) return;
    // The same object while the line is the same, so the transcript only
    // renders again when the line changes.
    setCurrentLine((line) => (line?.index === index && !jumped ? line : { index, jumped }));
  };

  const showLine = (index: number) => {
    setCurrentLine({ index, jumped: true });
    setStartAt(transcript?.segments[index]?.start ?? 0);
    onTabChange("transcript");
  };

  const jobState = deriveMeetingState(recording, job ?? undefined, summaryJob);
  // Keep showing the transcript we have while it is redone, or if that fails.
  const state =
    transcript && (jobState === "transcribing" || jobState === "failed")
      ? summaryJob?.has_summary
        ? "ready"
        : "transcript-only"
      : jobState;
  const showTabs = state === "transcript-only" || state === "summarizing" || state === "ready";
  const chatDisabled = !showTabs;
  const transcribing = jobState === "transcribing";
  const hasSpeakers = !!transcript?.segments.some((seg) => seg.speaker);

  // The summary takes a moment to load after its tab opens.
  useEffect(() => {
    if (!showTodos) return;
    let tries = 0;
    const timer = setInterval(() => {
      const section = document.getElementById("summary-todos");
      section?.scrollIntoView({ block: "center" });
      if (section || ++tries > 30) setShowTodos(false);
    }, 100);
    return () => clearInterval(timer);
  }, [showTodos]);

  // Command + F finds words in the transcript, from either tab.
  useEffect(() => {
    if (!showTabs) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== "f") return;
      // Not while a dialog covers the page.
      if (document.querySelector('[role="dialog"]')) return;
      e.preventDefault();
      onTabChange("transcript");
      setFindRequested(true);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [showTabs, onTabChange]);

  return (
    <div className={cn("relative flex flex-col gap-3", CHAT_ENABLED && "pb-16")}>
      <button onClick={onBreadcrumbClick} className="w-fit text-xs text-muted-foreground hover:text-foreground">
        {breadcrumb} /
      </button>

      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          {titleEdit ? (
            <input
              autoFocus
              value={titleEdit.draft}
              onChange={(e) => setTitleEdit({ ...titleEdit, draft: e.target.value })}
              onBlur={() => {
                const trimmed = titleEdit.draft.trim();
                if (trimmed && trimmed !== titleEdit.from) onRename(trimmed);
                setTitleEdit(null);
              }}
              onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
              className="w-full rounded border border-input bg-background px-1.5 py-0.5 text-lg font-bold outline-none"
            />
          ) : (
            <h1
              className="cursor-text truncate text-lg font-bold"
              onClick={() => setTitleEdit({ from: recording.name, draft: recording.name })}
            >
              {recording.name}
            </h1>
          )}
          <p className="text-xs text-muted-foreground">
            {new Date(recording.created_at).toLocaleString(undefined, {
              month: "short",
              day: "numeric",
              year: "numeric",
              hour: "numeric",
              minute: "2-digit",
            })}
          </p>
        </div>

        <Button variant={notesOpen ? "secondary" : "outline"} size="sm" aria-pressed={notesOpen} onClick={onToggleNotes}>
          <NotebookPen className="size-4" />
          My notes
        </Button>

        <MeetingMenu
          recording={recording}
          projects={projects}
          currentProjectId={currentProjectId}
          hasTranscript={!!transcript && recording.status === "stopped"}
          hasSummary={!!summaryJob?.has_summary}
          onRename={() => setTitleEdit({ from: recording.name, draft: recording.name })}
          onAssign={onAssign}
          onTrim={
            recording.status === "stopped" && transcript?.segments.length && !transcribing && summaryJob?.status !== "running"
              ? () => setTrimming(true)
              : undefined
          }
          onDelete={onDelete}
          onExportError={setExportError}
        />
      </div>

      {exportError && (
        <p role="alert" className="text-sm text-destructive">
          Export failed: {exportError}
        </p>
      )}

      {recording.status === "stopped" && recording.needs_finish_up && showTabs && (
        <FinishUpStrip
          unnamedCount={hasSpeakers ? unnamed.length : null}
          projects={projects}
          currentProjectId={currentProjectId}
          summaryJob={summaryJob}
          todos={todos}
          busy={transcribing}
          onNameSpeakers={() => setNaming(true)}
          onAssign={onAssign}
          onShowSummary={() => onTabChange("summary")}
          onShowTodos={() => {
            onTabChange("summary");
            setShowTodos(true);
          }}
          onDone={onCloseFinishUp}
        />
      )}

      {lastTime}

      {recording.status === "stopped" && recording.interrupted && (
        <p className="text-sm text-muted-foreground">
          {recording.audio_path
            ? "This recording was cut off, so the end of the meeting may be missing."
            : recording.audio_deleted_at
              ? "This recording was cut off, so the end of the meeting may be missing."
              : "This recording was cut off, and its audio couldn't be restored."}
        </p>
      )}

      {recording.status === "stopped" && recording.audio_path && (
        <AudioPlayer
          ref={playerRef}
          startAt={startAt}
          src={api.audioUrl(recording.id, recording.trimmed_at)}
          onClipChange={setPlayingClip}
          onTimeChange={handleTimeChange}
          onDelete={onDeleteAudio}
        />
      )}

      {recording.audio_deleted_at && (
        <p className="text-sm text-muted-foreground">
          The audio was deleted on{" "}
          {new Date(recording.audio_deleted_at).toLocaleDateString(undefined, {
            month: "short",
            day: "numeric",
            year: "numeric",
          })}
          . Everything else from this meeting is kept.
        </p>
      )}

      {recording.status === "stopped" && recording.marks.length > 0 && (
        <MarkedMoments
          marks={recording.marks}
          onPlay={
            recording.audio_path
              ? (time) => {
                  playerRef.current?.playFrom(time);
                  if (showTabs) onTabChange("transcript");
                }
              : undefined
          }
          onDelete={onDeleteMark}
        />
      )}

      {!showTabs ? (
        <div className="rounded-2xl bg-card p-5 ring-1 ring-foreground/10">
          {recording.status === "recording" && recording.live_transcription ? (
            <LiveTranscriptView recordingId={recording.id} live={liveTranscript} paused={recording.paused_at !== null} onRenameSpeaker={onRenameSpeaker} />
          ) : recording.status === "recording" ? (
            <p className="text-sm text-muted-foreground">Stop the recording before transcribing.</p>
          ) : recording.status === "recovering" ? (
            <div className="flex items-center gap-2.5">
              <Spinner />
              <span className="text-sm font-semibold">Restoring the recording…</span>
            </div>
          ) : !recording.audio_path ? (
            <p className="text-sm text-muted-foreground">There is no audio to transcribe.</p>
          ) : state === "none" ? (
            <>
              <p className="mb-1 text-sm font-semibold">No transcript yet</p>
              <p className="mb-3 text-sm text-muted-foreground">
                Transcribe this meeting to get a speaker-labeled transcript, then a summary.
              </p>
              <Button onClick={onTranscribe} className="bg-brand text-brand-foreground hover:bg-brand/90">
                Transcribe
              </Button>
            </>
          ) : state === "transcribing" ? (
            <div className="flex items-center gap-2.5">
              <Spinner />
              <span className="text-sm font-semibold">{meetingStatusLabel(state, job ?? undefined)}</span>
            </div>
          ) : (
            <>
              <p className="mb-1 text-sm font-semibold text-destructive">Transcription failed</p>
              <p className="mb-3 text-sm text-muted-foreground">{job?.error ?? "Something went wrong."}</p>
              <Button onClick={onTranscribe}>Retry</Button>
            </>
          )}
        </div>
      ) : (
        <Tabs value={tab} onValueChange={(v) => onTabChange(v as "summary" | "transcript")}>
          <TabsList>
            <TabsTrigger value="summary">Summary</TabsTrigger>
            <TabsTrigger value="transcript">Transcript</TabsTrigger>
          </TabsList>

          <TabsContent value="summary">
            <SummaryView
              key={recording.id}
              recordingId={recording.id}
              title={recording.name}
              job={summaryJob}
              todos={todos}
              highlightedTodoId={highlightedTodoId}
              transcribing={transcribing}
              onSetTodoStatus={onSetTodoStatus}
              onEdited={onSummaryEdited}
              sources={{
                playingClip,
                onPlayClip: recording.audio_path ? (clip) => playerRef.current?.playClip(clip) : undefined,
                onPauseClip: () => playerRef.current?.pause(),
                onShowLine: showLine,
              }}
              onGenerate={(templateId) => (unnamed.length > 0 ? setPendingTemplate(templateId) : onGenerate(templateId))}
            />
          </TabsContent>

          <TabsContent value="transcript">
            <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
              <TranscriptView
                recording={recording}
                job={job}
                result={transcript}
                onTranscribe={onTranscribe}
                onRenameSpeaker={onRenameSpeaker}
                speakerSuggestions={suggestions}
                onEditLine={onEditLine}
                currentLine={currentLine}
                marks={recording.marks}
                playingClip={playingClip}
                onPlayClip={(clip) => playerRef.current?.playClip(clip)}
                onPauseClip={() => playerRef.current?.pause()}
                findRequested={findRequested}
                onFindOpened={findOpened}
              />
            </div>
          </TabsContent>
        </Tabs>
      )}

      {trimming && transcript && (
        <TrimDialog
          recordingId={recording.id}
          segments={transcript.segments}
          hasAudio={!!recording.audio_path}
          playingClip={playingClip}
          onPlayClip={(clip) => playerRef.current?.playClip(clip)}
          onPauseClip={() => playerRef.current?.pause()}
          onTrim={onTrim}
          onClose={() => {
            setTrimming(false);
            if (playingClip) playerRef.current?.pause();
          }}
        />
      )}

      {(pendingTemplate !== null || naming) && (
        <NameSpeakersDialog
          speakers={unnamed}
          hasAudio={!!recording.audio_path}
          suggestions={suggestions}
          playingClip={playingClip}
          onPlayClip={(clip) => playerRef.current?.playClip(clip)}
          onPauseClip={() => playerRef.current?.pause()}
          onSave={onNameSpeakers}
          onSummarize={
            pendingTemplate === null
              ? undefined
              : () => {
                  closeNaming();
                  onGenerate(pendingTemplate);
                }
          }
          onClose={closeNaming}
        />
      )}

      {CHAT_ENABLED && (
        <button
          title={chatDisabled ? "Needs a transcript first" : "Chat about this meeting"}
          disabled={chatDisabled}
          onClick={onOpenChat}
          className="absolute bottom-0 right-0 flex size-11 items-center justify-center rounded-full bg-brand text-brand-foreground shadow-lg shadow-brand/30 disabled:cursor-default disabled:bg-hairline disabled:text-muted-foreground disabled:shadow-none"
        >
          <MessageCircle className="size-5" />
        </button>
      )}
    </div>
  );
}
