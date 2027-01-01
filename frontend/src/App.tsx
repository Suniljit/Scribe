import { useCallback, useEffect, useRef, useState } from "react";
import { MessageCircle } from "lucide-react";
import { AppNotices } from "@/components/layout/AppNotices";
import { AppSidebar } from "@/components/layout/AppSidebar";
import { AppTopbar } from "@/components/layout/AppTopbar";
import { Spinner } from "@/components/common";
import { RecordingBanner } from "@/components/layout/RecordingBanner";
import { SkippedSummaryNotice } from "@/components/layout/SkippedSummaryNotice";
import { NewRecordingModal } from "@/components/NewRecordingModal";
import { ProjectDialog, type ProjectDraft } from "@/components/ProjectDialog";
import { SetupGuide } from "@/components/SetupGuide";
import { ChatPanel } from "@/components/ChatPanel";
import { ManualNotesPanel } from "@/components/ManualNotesPanel";
import { LastTimeCard } from "@/components/LastTimeCard";
import { HomeScreen } from "@/components/screens/HomeScreen";
import { MeetingListScreen } from "@/components/screens/MeetingListScreen";
import { MeetingScreen } from "@/components/screens/MeetingScreen";
import { RecapScreen } from "@/components/screens/RecapScreen";
import { SearchScreen } from "@/components/screens/SearchScreen";
import { TemplatesScreen } from "@/components/screens/TemplatesScreen";
import { TodosScreen } from "@/components/screens/TodosScreen";
import { SettingsScreen } from "@/components/screens/SettingsScreen";
import { api } from "@/lib/api";
import { useProjects } from "@/lib/projects";
import { useSummaryJobs } from "@/lib/summaries";
import { useTodos } from "@/lib/todos";
import { OwnerContext, type OwnerActions } from "@/lib/owners";
import { useSettings } from "@/lib/settings";
import { useQuietReminder } from "@/lib/quietReminder";
import { discardManualNote } from "@/lib/manualNotes";
import { useMeetingStatuses } from "@/lib/meetingStatus";
import { findLastTime } from "@/lib/lastTime";
import { CHAT_ENABLED, placeholderReply, type ChatMessage } from "@/lib/chat";
import { detectCaptureMode, startBrowserCapture } from "@/lib/capture";
import type { BrowserCapture, TrackLevels } from "@/lib/capture";
import type { AudioDevice, LiveTranscript, RecordingListItem, SearchMatch, TranscriptJob, TranscriptResult, TranscriptSegment, TrimPlan } from "@/lib/api";

type Screen = "home" | "recap" | "todos" | "templates" | "project" | "meeting" | "settings";

function App() {
  const [captureMode] = useState(() => detectCaptureMode());
  const [devices, setDevices] = useState<AudioDevice[]>([]);
  const [micIndex, setMicIndex] = useState<number | null>(null);
  const [speakerIndex, setSpeakerIndex] = useState<number | null>(null);
  const [speakerCaptureNote, setSpeakerCaptureNote] = useState<string | null>(null);
  const browserCaptureRef = useRef<BrowserCapture | null>(null);

  const [recordings, setRecordings] = useState<RecordingListItem[]>([]);
  const [activeRecordingId, setActiveRecordingId] = useState<string | null>(null);
  // Moved later by each pause, so the time since then is the time recorded.
  const [recordingStartedAt, setRecordingStartedAt] = useState<number | null>(null);
  const [recordingPausedAt, setRecordingPausedAt] = useState<number | null>(null);
  const [levels, setLevels] = useState<TrackLevels | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [importingName, setImportingName] = useState<string | null>(null);
  const stoppingRef = useRef(false);
  const startingRef = useRef(false);
  // Recordings this page can no longer send audio to. The backend finishes them.
  const lostRecordingsRef = useRef(new Set<string>());

  const [job, setJob] = useState<TranscriptJob | null>(null);
  const [transcript, setTranscript] = useState<TranscriptResult | null>(null);
  const [liveTranscript, setLiveTranscript] = useState<LiveTranscript | null>(null);

  const [screen, setScreen] = useState<Screen>("home");
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [selectedMeetingId, setSelectedMeetingId] = useState<string | null>(null);
  const [highlightedTodoId, setHighlightedTodoId] = useState<string | null>(null);
  const [tab, setTab] = useState<"summary" | "transcript">("summary");
  // Kept here, so that going back to the recap shows the same week.
  const [recapWeek, setRecapWeek] = useState(0);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [query, setQuery] = useState("");
  // Results cover the current screen, which comes back when the search is cleared.
  const [resultsOpen, setResultsOpen] = useState(false);
  const [openAtLine, setOpenAtLine] = useState<number | null>(null);
  const [newRecordingOpen, setNewRecordingOpen] = useState(false);
  const [projectDialogOpen, setProjectDialogOpen] = useState(false);
  const [projectDialogDraft, setProjectDialogDraft] = useState<ProjectDraft | null>(null);
  const [chatOpen, setChatOpen] = useState(false);
  const [notesOpen, setNotesOpen] = useState(true);
  const [chatMessages, setChatMessages] = useState<Record<string, ChatMessage[]>>({});
  const [dismissedNotices, setDismissedNotices] = useState<Set<string>>(new Set());

  const { projects, assignments, createProject, renameProject, deleteProject, assignMeeting, meetingCount } =
    useProjects();
  const { jobs: summaryJobs, start: startSummary, refresh: refreshSummaryJobs } = useSummaryJobs();
  const { todos, openCount: openTodoCount, refresh: refreshTodos, setStatus: setTodoStatus } = useTodos(summaryJobs);
  const { settings, update: updateSettings } = useSettings();
  const jobs = useMeetingStatuses(recordings);
  const { quietMinutes, keepRecording } = useQuietReminder(
    levels,
    recordingPausedAt !== null,
    settings.quietReminderMinutes,
  );
  // Opens by itself only where there are no meetings yet, so not after an update.
  const [setupGuideOpen, setSetupGuideOpen] = useState(false);
  const setupGuideDoneRef = useRef(settings.setupGuideDone);

  const refreshRecordings = useCallback(async () => {
    const list = await api.listRecordings();
    setRecordings(list);
    // Without a capture of its own, the page follows the backend: a recording may
    // have been running since before a reload, or have been finished without it.
    if (!browserCaptureRef.current) {
      const running = list.find((r) => r.status === "recording" && !lostRecordingsRef.current.has(r.id));
      setActiveRecordingId(running?.id ?? null);
      setRecordingStartedAt(running ? Date.parse(running.created_at) + running.paused_seconds * 1000 : null);
      setRecordingPausedAt(running?.paused_at ? Date.parse(running.paused_at) : null);
    }
    return list;
  }, []);

  const unsettled = activeRecordingId !== null || recordings.some((r) => r.status !== "stopped");
  useEffect(() => {
    if (!unsettled) return;
    const interval = setInterval(() => void refreshRecordings().catch(() => {}), 3000);
    return () => clearInterval(interval);
  }, [unsettled, refreshRecordings]);

  // Reloading would end the capture. A browser asks first; the app just doesn't reload.
  useEffect(() => {
    if (activeRecordingId === null) return;
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      if (browserCaptureRef.current) event.preventDefault();
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [activeRecordingId]);

  useEffect(() => {
    if (captureMode === "coreaudio-manual") {
      api
        .listDevices()
        .then((list) => {
          setDevices(list);
          const mic = settings.defaultMicIndex !== null ? list.find((d) => d.index === settings.defaultMicIndex) : undefined;
          const speaker =
            settings.defaultSpeakerIndex !== null ? list.find((d) => d.index === settings.defaultSpeakerIndex) : undefined;
          setMicIndex(mic ? mic.index : (list.find((d) => !d.is_likely_loopback)?.index ?? null));
          setSpeakerIndex(speaker ? speaker.index : (list.find((d) => d.is_likely_loopback)?.index ?? null));
        })
        .catch((e) => setError(String(e)));
    }
    refreshRecordings()
      .then((list) => {
        if (!setupGuideDoneRef.current && list.length === 0) setSetupGuideOpen(true);
      })
      .catch((e) => setError(String(e)));
  }, [captureMode, refreshRecordings]);

  // A finished summary can name its meeting and adds a line to the lists.
  const finishedSummaries = Object.entries(summaryJobs)
    .filter(([, summaryJob]) => summaryJob.status === "done")
    .map(([id, summaryJob]) => `${id} ${summaryJob.started_at}`)
    .sort()
    .join();
  useEffect(() => {
    refreshRecordings().catch(() => {});
  }, [finishedSummaries, screen, refreshRecordings]);

  const selectedRecording = recordings.find((r) => r.id === selectedMeetingId) ?? null;
  const selectedMeetingIdRef = useRef(selectedMeetingId);
  useEffect(() => {
    selectedMeetingIdRef.current = selectedMeetingId;
  }, [selectedMeetingId]);

  useEffect(() => {
    setJob(null);
    setTranscript(null);
    if (!selectedMeetingId) return;
    api
      .getTranscriptStatus(selectedMeetingId)
      .then(setJob)
      .catch(() => {});
    api
      .getTranscript(selectedMeetingId)
      .then(setTranscript)
      .catch(() => {});
  }, [selectedMeetingId]);

  // A restored recording may start transcribing by itself while its meeting is open.
  const wasInterrupted = selectedRecording?.interrupted ?? false;
  useEffect(() => {
    if (!selectedMeetingId || !wasInterrupted) return;
    api
      .getTranscriptStatus(selectedMeetingId)
      .then(setJob)
      .catch(() => {});
  }, [selectedMeetingId, wasInterrupted]);

  useEffect(() => {
    if (!job || (job.status !== "running" && job.status !== "queued")) return;
    const interval = setInterval(async () => {
      if (!selectedMeetingId) return;
      const status = await api.getTranscriptStatus(selectedMeetingId);
      setJob(status);
      if (status.status === "done") {
        const result = await api.getTranscript(selectedMeetingId);
        setTranscript(result);
      }
    }, 2000);
    return () => clearInterval(interval);
  }, [job, selectedMeetingId]);

  const liveRecordingId =
    selectedRecording?.live_transcription && selectedRecording.id === activeRecordingId ? activeRecordingId : null;

  useEffect(() => {
    setLiveTranscript(null);
    if (!liveRecordingId) return;
    let cancelled = false;
    const refresh = () =>
      api
        .getLiveTranscript(liveRecordingId)
        .then((live) => {
          if (!cancelled) setLiveTranscript(live);
        })
        .catch(() => {});
    refresh();
    const interval = setInterval(refresh, 1500);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [liveRecordingId]);

  const startNewRecording = async (projectId: string | null) => {
    setError(null);
    setQuery("");
    setOpenAtLine(null);
    setSpeakerCaptureNote(null);
    setNotesOpen(true);

    if (captureMode === "coreaudio-manual") {
      if (micIndex === null) return;
      try {
        const meta = await api.startRecording(micIndex, speakerIndex, settings.liveTranscription);
        if (projectId) assignMeeting(meta.id, projectId);
        setActiveRecordingId(meta.id);
        setSelectedMeetingId(meta.id);
        setScreen("meeting");
        setRecordingStartedAt(Date.now());
        await refreshRecordings();
      } catch (e) {
        setError(String(e));
      }
      return;
    }

    try {
      const meta = await api.startBrowserRecording(settings.liveTranscription);
      try {
        const capture = await startBrowserCapture(meta.id, () => handleCaptureLost(meta.id));
        if (lostRecordingsRef.current.has(meta.id)) {
          await capture.stop();
          return;
        }
        browserCaptureRef.current = capture;
        setLevels(capture.levels);
        if (!capture.hasSpeaker) {
          setSpeakerCaptureNote(
            captureMode === "browser-displaymedia"
              ? "System audio capture isn't available in this browser — recording microphone only."
              : "System audio capture wasn't granted — recording microphone only.",
          );
        } else {
          api.setTrackStartOffset(meta.id, capture.speakerStartOffsetMs).catch(() => {});
        }
      } catch (captureError) {
        await api.stopRecording(meta.id).catch(() => {});
        await refreshRecordings();
        throw captureError;
      }
      if (projectId) assignMeeting(meta.id, projectId);
      setActiveRecordingId(meta.id);
      setSelectedMeetingId(meta.id);
      setScreen("meeting");
      setRecordingStartedAt(Date.now());
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
      window.scribeNative?.recordingFailed();
    }
  };

  // A second click, or the menu bar, can ask while the first is still starting.
  const handleStart = async (projectId: string | null = null) => {
    if (startingRef.current) return;
    startingRef.current = true;
    try {
      await startNewRecording(projectId);
    } finally {
      startingRef.current = false;
    }
  };

  // The app captures the call's audio by itself, so there is nothing to choose.
  const handleNewRecording = () => {
    if (captureMode === "electron-loopback") void handleStart();
    else setNewRecordingOpen(true);
  };

  const handleCaptureLost = (id: string) => {
    lostRecordingsRef.current.add(id);
    void browserCaptureRef.current?.stop();
    browserCaptureRef.current = null;
    setActiveRecordingId(null);
    setRecordingStartedAt(null);
    setRecordingPausedAt(null);
    setLevels(null);
    setError("Recording stopped because Scribe's background process went away. The audio so far is safe and will be restored shortly.");
    refreshRecordings().catch(() => {});
  };

  const handleImport = async (file: File) => {
    setError(null);
    setImportingName(file.name);
    try {
      const meta = await api.importFile(file);
      await refreshRecordings();
      openMeeting(meta.id);
      setTab("transcript");
    } catch (e) {
      setError(`Couldn't import ${file.name}. ${e instanceof Error ? e.message : e}`);
    } finally {
      setImportingName(null);
    }
  };

  const handleStop = async () => {
    // The end of a call and the Stop button can both ask at about the same time.
    if (!activeRecordingId || stoppingRef.current) return;
    stoppingRef.current = true;
    try {
      if (browserCaptureRef.current) {
        await browserCaptureRef.current.stop();
        browserCaptureRef.current = null;
      }
      const live = await api.getLiveTranscript(activeRecordingId).catch(() => null);
      const stopped = await api.stopRecording(activeRecordingId);
      if (stopped.live_transcription) {
        const status = await api.getTranscriptStatus(stopped.id);
        if (selectedMeetingIdRef.current === stopped.id) {
          // Keep the live text on screen while the backend finishes the transcript.
          if (live?.segments.length) {
            setTranscript({ recording_id: stopped.id, language: null, segments: live.segments });
          }
          setJob(status);
          setTab("transcript");
        }
      }
    } catch (e) {
      setError(String(e));
    } finally {
      stoppingRef.current = false;
      setActiveRecordingId(null);
      setRecordingStartedAt(null);
      setRecordingPausedAt(null);
      setLevels(null);
      await refreshRecordings();
    }
  };

  const handleTogglePause = async () => {
    const id = activeRecordingId;
    if (!id || stoppingRef.current) return;
    const resuming = recordingPausedAt !== null;
    try {
      const meta = await (resuming ? api.resumeRecording(id) : api.pauseRecording(id));
      if (resuming) {
        levels?.mic.restart();
        levels?.speaker?.restart();
        setRecordingStartedAt((startedAt) => startedAt && startedAt + Date.now() - recordingPausedAt);
        setRecordingPausedAt(null);
      } else {
        setRecordingPausedAt(Date.now());
      }
      setRecordings((list) => list.map((r) => (r.id === id ? { ...r, ...meta } : r)));
    } catch (e) {
      setError(`Couldn't ${resuming ? "resume" : "pause"} the recording. ${e}`);
    }
  };

  const handleMark = async () => {
    const id = activeRecordingId;
    if (!id) return;
    try {
      const { at, marks } = await api.addMark(id);
      setRecordings((list) => list.map((r) => (r.id === id ? { ...r, marks } : r)));
      window.scribeNative?.momentMarked(at);
    } catch (e) {
      setError(`Couldn't mark that moment. ${e}`);
      window.scribeNative?.momentMarked(null);
    }
  };

  const handleDeleteMark = async (id: string, at: number) => {
    try {
      await api.deleteMark(id, at);
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleDelete = async (id: string) => {
    const recording = recordings.find((r) => r.id === id);
    const openTodos = todos?.filter((t) => t.recording_id === id && t.status === "open").length ?? 0;
    const alsoLost = openTodos > 0 ? ` Its ${openTodos} open to-do${openTodos === 1 ? "" : "s"} will be deleted too.` : "";
    if (!window.confirm(`Delete "${recording?.name ?? id}"?${alsoLost} This cannot be undone.`)) return;
    setError(null);
    try {
      await api.deleteRecording(id);
      discardManualNote(id);
      if (id === selectedMeetingId) goToList();
      await Promise.all([refreshRecordings(), refreshTodos()]);
    } catch (e) {
      setError(String(e));
    }
  };

  const handleDeleteAudio = async (id: string) => {
    const recording = recordings.find((r) => r.id === id);
    const what = transcript
      ? "The transcript, summary and notes are kept, but you can't play or transcribe this meeting again."
      : "It hasn't been transcribed, so nothing that was said will be left.";
    if (!window.confirm(`Delete the audio of "${recording?.name ?? id}"? ${what} This cannot be undone.`)) return;
    setError(null);
    try {
      await api.deleteAudio(id);
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleTrim = async (id: string, plan: TrimPlan) => {
    await api.trim(id, plan);
    // All loaded before the meeting is shown again, so nothing that was cut lingers.
    const [result] = await Promise.all([api.getTranscript(id), refreshSummaryJobs(), refreshTodos()]);
    if (selectedMeetingIdRef.current === id) setTranscript(result);
    await refreshRecordings();
  };

  const handleCloseFinishUp = async (id: string) => {
    try {
      await api.closeFinishUp(id);
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleRename = async (id: string, name: string) => {
    try {
      await api.renameRecording(id, name);
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleTranscribe = async () => {
    if (!selectedMeetingId) return;
    try {
      const j = await api.startTranscription(selectedMeetingId);
      setJob(j);
    } catch (e) {
      setError(String(e));
    }
  };

  const handleGenerate = async (templateId: string) => {
    if (!selectedMeetingId) return;
    setError(null);
    try {
      await startSummary(selectedMeetingId, templateId);
    } catch (e) {
      setError(String(e));
    }
  };

  const handleRenameSpeaker = async (oldLabel: string, newName: string) => {
    if (!selectedMeetingId) return;
    try {
      if (selectedMeetingId === liveRecordingId) {
        setLiveTranscript(await api.renameLiveSpeaker(selectedMeetingId, oldLabel, newName));
        return;
      }
      const result = await api.renameSpeaker(selectedMeetingId, oldLabel, newName);
      setTranscript(result);
      await refreshTodos();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleEditLine = async (index: number, expected: TranscriptSegment, changes: { text?: string; speaker?: string }) => {
    const meetingId = selectedMeetingId;
    if (!meetingId) return false;
    setError(null);
    try {
      const result = await api.editLine(meetingId, index, expected, changes);
      if (selectedMeetingIdRef.current === meetingId) setTranscript(result);
      void refreshTodos();
      return true;
    } catch (e) {
      setError(String(e));
      return false;
    }
  };

  const handleNameSpeakers = async (names: Record<string, string>) => {
    if (!selectedMeetingId) return;
    let result: TranscriptResult | null = null;
    try {
      for (const [label, name] of Object.entries(names)) {
        result = await api.renameSpeaker(selectedMeetingId, label, name);
      }
    } finally {
      // Also after a failure, to show the names saved before it.
      if (result) {
        setTranscript(result);
        void refreshTodos();
      }
    }
  };

  const ownerActions: OwnerActions = {
    setOwner: async (todoId, owner) => {
      await api.setTodoOwner(todoId, owner);
      await refreshTodos();
    },
    nameSpeaker: async (recordingId, label, name) => {
      const result = await api.renameSpeaker(recordingId, label, name);
      if (selectedMeetingIdRef.current === recordingId) setTranscript(result);
      await refreshTodos();
    },
  };

  const searching = resultsOpen && query.trim() !== "";
  const showResults = () => {
    setResultsOpen(true);
    setChatOpen(false);
  };

  const goHome = () => {
    setScreen("home");
    setChatOpen(false);
    setQuery("");
  };
  const goRecap = () => {
    setScreen("recap");
    setChatOpen(false);
    setQuery("");
  };
  const goTodos = () => {
    setScreen("todos");
    setChatOpen(false);
    setQuery("");
  };
  const goTemplates = () => {
    setScreen("templates");
    setChatOpen(false);
    setQuery("");
  };
  const goUnassigned = () => {
    setScreen("project");
    setSelectedProjectId(null);
    setChatOpen(false);
    setQuery("");
  };
  const goProject = (id: string) => {
    setScreen("project");
    setSelectedProjectId(id);
    setChatOpen(false);
    setQuery("");
  };
  const goToList = () => {
    if (selectedMeetingId && assignments[selectedMeetingId]) goProject(assignments[selectedMeetingId]);
    else goUnassigned();
  };
  const openMeeting = (id: string, match?: SearchMatch, todoId: string | null = null) => {
    setSelectedMeetingId(id);
    setHighlightedTodoId(todoId);
    setScreen("meeting");
    setTab(match?.source === "transcript" ? "transcript" : "summary");
    if (match?.source === "notes") setNotesOpen(true);
    setOpenAtLine(match?.line ?? null);
    setChatOpen(false);
    setResultsOpen(false);
  };
  const goSettings = () => {
    setScreen("settings");
    setChatOpen(false);
    setQuery("");
  };

  // What the app asks for from outside the page (electron/src/main.js): the call
  // prompt, the menu bar, the mark shortcut, the app menu and notifications.
  useEffect(() => {
    const onStartRequest = () => {
      if (activeRecordingId === null) void handleStart();
    };
    const onStopRequest = () => void handleStop();
    window.addEventListener("scribe:start-recording", onStartRequest);
    window.addEventListener("scribe:stop-recording", onStopRequest);
    window.addEventListener("scribe:keep-recording", keepRecording);
    const onMarkRequest = () => void handleMark();
    window.addEventListener("scribe:mark-moment", onMarkRequest);
    const onPauseRequest = () => void handleTogglePause();
    window.addEventListener("scribe:toggle-pause", onPauseRequest);
    const onSearchRequest = () => {
      setSidebarCollapsed(false);
      showResults();
      // After the sidebar is back, if it was hidden.
      setTimeout(() => document.getElementById("meeting-search")?.focus());
    };
    window.addEventListener("scribe:search", onSearchRequest);
    const onNotesRequest = () => setNotesOpen((v) => !v);
    window.addEventListener("scribe:toggle-notes", onNotesRequest);
    const onOpenRequest = (event: Event) => {
      const id = (event as CustomEvent<string>).detail;
      if (!recordings.some((r) => r.id === id)) return;
      setQuery("");
      openMeeting(id);
    };
    window.addEventListener("scribe:open-meeting", onOpenRequest);
    return () => {
      window.removeEventListener("scribe:start-recording", onStartRequest);
      window.removeEventListener("scribe:stop-recording", onStopRequest);
      window.removeEventListener("scribe:keep-recording", keepRecording);
      window.removeEventListener("scribe:mark-moment", onMarkRequest);
      window.removeEventListener("scribe:toggle-pause", onPauseRequest);
      window.removeEventListener("scribe:search", onSearchRequest);
      window.removeEventListener("scribe:toggle-notes", onNotesRequest);
      window.removeEventListener("scribe:open-meeting", onOpenRequest);
    };
  });

  // After the listeners above: the first message tells the app this page is ready for those events.
  useEffect(() => {
    window.scribeNative?.setRecordingState({
      callPrompt: settings.callPrompt,
      markShortcut: settings.markShortcut,
      noteShortcut: settings.noteShortcut,
      recordingId: activeRecordingId,
      recordingStartedAt,
      recordingPausedAt,
    });
  }, [settings.callPrompt, settings.markShortcut, settings.noteShortcut, activeRecordingId, recordingStartedAt, recordingPausedAt]);

  useEffect(() => {
    window.scribeNative?.setQuietReminder(quietMinutes);
  }, [quietMinutes]);

  const rowActions = {
    jobs,
    summaryJobs,
    projects,
    onOpenMeeting: openMeeting,
    onRename: handleRename,
    onDelete: handleDelete,
    onAssign: assignMeeting,
  };

  const chatScopeKey = screen === "meeting" && selectedMeetingId ? `meeting:${selectedMeetingId}` : `project:${selectedProjectId}`;
  const sendChatMessage = (text: string) => {
    setChatMessages((prev) => {
      const existing = prev[chatScopeKey] ?? [];
      return { ...prev, [chatScopeKey]: [...existing, { role: "user", text }, placeholderReply()] };
    });
  };

  const currentProjectMeetings = recordings.filter((r) =>
    screen === "project" ? (selectedProjectId === null ? !assignments[r.id] : assignments[r.id] === selectedProjectId) : false,
  );

  // The previous meeting of a project, shown on its page and on its later meetings.
  const lastTimeCard = (projectId: string | null | undefined, current: RecordingListItem | null) => {
    const lastTime = projectId ? findLastTime(projectId, current, recordings, assignments, todos ?? []) : null;
    if (!lastTime) return null;
    const recordingNow = current?.status === "recording";
    return (
      <LastTimeCard
        key={`${projectId} ${current?.id}`}
        lastTime={lastTime}
        hasSummary={summaryJobs[lastTime.meeting.id]?.has_summary ?? false}
        // A past meeting is opened for itself, so there it starts closed.
        defaultOpen={!current || recordingNow}
        onSetStatus={setTodoStatus}
        onOpenMeeting={(id) => openMeeting(id)}
        onOpenTodo={(todo) => openMeeting(todo.recording_id, undefined, todo.id)}
      />
    );
  };

  // The meeting's own Summary tab already says this.
  const viewingSummaryOf = !searching && screen === "meeting" && tab === "summary" ? selectedMeetingId : null;
  // Recordings are newest first, so this is the latest one skipped.
  const skippedMeeting = recordings.find((r) => {
    const summaryJob = summaryJobs[r.id];
    return (
      summaryJob?.status === "skipped" && r.id !== viewingSummaryOf && !dismissedNotices.has(summaryJob.started_at)
    );
  });

  const title = searching
    ? "Search"
    : screen === "home"
      ? "Home"
      : screen === "recap"
        ? "Weekly recap"
      : screen === "todos"
        ? "To-dos"
      : screen === "templates"
        ? "Templates"
      : screen === "settings"
        ? "Settings"
        : screen === "project"
          ? selectedProjectId === null
            ? "Unassigned"
            : (projects.find((p) => p.id === selectedProjectId)?.name ?? "Project")
          : (selectedRecording?.name ?? "Meeting");

  return (
    <OwnerContext.Provider value={ownerActions}>
    <div className="flex h-screen w-screen overflow-hidden bg-app-bg text-foreground">
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute -top-24 left-10 size-80 rounded-full bg-blob-a blur-[80px]" />
        <div className="absolute -bottom-20 right-5 size-64 rounded-full bg-blob-b blur-[80px]" />
      </div>

      {!sidebarCollapsed && (
        <AppSidebar
          projects={projects}
          unassignedCount={recordings.filter((r) => !assignments[r.id]).length}
          openTodoCount={openTodoCount}
          screen={searching ? "search" : screen}
          activeProjectId={screen === "project" ? selectedProjectId : undefined}
          query={query}
          onQueryChange={(q) => {
            setQuery(q);
            showResults();
          }}
          onSearch={showResults}
          onHome={goHome}
          onTodos={goTodos}
          onRecap={goRecap}
          onTemplates={goTemplates}
          onUnassigned={goUnassigned}
          onProject={goProject}
          onSettings={goSettings}
          onNewRecording={handleNewRecording}
          onImport={(file) => void handleImport(file)}
          importing={importingName !== null}
          onNewProject={() => {
            setProjectDialogDraft(null);
            setProjectDialogOpen(true);
          }}
          recordingActive={activeRecordingId !== null}
        />
      )}

      <div className="relative flex min-w-0 flex-1 flex-col">
        <AppTopbar title={title} sidebarCollapsed={sidebarCollapsed} onToggleSidebar={() => setSidebarCollapsed((v) => !v)} />
        {recordingStartedAt !== null && (
          <RecordingBanner
            startedAt={recordingStartedAt}
            pausedAt={recordingPausedAt}
            levels={levels}
            marks={recordings.find((r) => r.id === activeRecordingId)?.marks ?? []}
            onMark={handleMark}
            onTogglePause={handleTogglePause}
            onStop={handleStop}
            quietMinutes={quietMinutes}
            onKeepRecording={keepRecording}
          />
        )}
        <AppNotices />
        {importingName !== null && (
          <div role="status" className="flex items-center gap-3 border-b border-hairline bg-brand-soft px-4 py-2 text-sm">
            <Spinner />
            <span className="truncate">Importing {importingName}…</span>
          </div>
        )}
        {skippedMeeting && (
          <SkippedSummaryNotice
            meetingName={skippedMeeting.name}
            reason={summaryJobs[skippedMeeting.id].error ?? ""}
            onOpen={() => openMeeting(skippedMeeting.id)}
            onDismiss={() =>
              setDismissedNotices((prev) => new Set(prev).add(summaryJobs[skippedMeeting.id].started_at))
            }
          />
        )}

        <div className="relative flex-1 overflow-y-auto p-6">
          {error && <p className="mb-3 text-sm text-destructive">{error}</p>}
          {speakerCaptureNote && <p className="mb-3 text-sm text-muted-foreground">{speakerCaptureNote}</p>}

          {searching && (
            <SearchScreen
              query={query.trim()}
              recordings={recordings}
              projects={projects}
              assignments={assignments}
              onOpenProject={goProject}
              onOpenMeeting={openMeeting}
            />
          )}

          {!searching && screen === "templates" && <TemplatesScreen />}

          {!searching && screen === "home" && (
            <HomeScreen
              meetings={recordings}
              assignments={assignments}
              {...rowActions}
              meetingCount={meetingCount}
              unassignedCount={recordings.filter((r) => !assignments[r.id]).length}
              onOpenProject={goProject}
              onOpenUnassigned={goUnassigned}
              todos={todos ?? []}
              onSetTodoStatus={setTodoStatus}
              onOpenTodo={(todo) => openMeeting(todo.recording_id, undefined, todo.id)}
              onOpenTodos={goTodos}
              dismissed={settings.dismissedAttention}
              onDismiss={(keys) => updateSettings({ dismissedAttention: keys })}
              onOpenAttention={(item) => {
                openMeeting(item.meeting.id);
                setTab(item.tab);
              }}
              onNewProject={() => {
                setProjectDialogDraft(null);
                setProjectDialogOpen(true);
              }}
            />
          )}

          {!searching && screen === "recap" && (
            <RecapScreen
              week={recapWeek}
              onWeekChange={setRecapWeek}
              meetings={recordings}
              projects={projects}
              assignments={assignments}
              summaryJobs={summaryJobs}
              todos={todos}
              onSetTodoStatus={setTodoStatus}
              onOpenMeeting={(id) => openMeeting(id)}
              onOpenTodo={(todo) => openMeeting(todo.recording_id, undefined, todo.id)}
            />
          )}

          {!searching && screen === "todos" && (
            <TodosScreen
              todos={todos}
              recordings={recordings}
              projects={projects}
              assignments={assignments}
              onSetStatus={setTodoStatus}
              onOpenMeeting={(todo) => openMeeting(todo.recording_id, undefined, todo.id)}
            />
          )}

          {!searching && screen === "project" && (
            <MeetingListScreen
              title={selectedProjectId === null ? "Unassigned" : (projects.find((p) => p.id === selectedProjectId)?.name ?? "")}
              description={
                selectedProjectId === null
                  ? "Meetings not yet moved into a project"
                  : (projects.find((p) => p.id === selectedProjectId)?.description ?? "")
              }
              meetings={currentProjectMeetings}
              {...rowActions}
              lastTime={lastTimeCard(selectedProjectId, null)}
              onRecord={
                selectedProjectId === null || activeRecordingId !== null
                  ? undefined
                  : // Without a chosen microphone there is nothing to start with yet.
                    captureMode === "coreaudio-manual" && micIndex === null
                    ? undefined
                    : () => void handleStart(selectedProjectId)
              }
              onDeleteProject={
                selectedProjectId === null
                  ? undefined
                  : () => {
                      if (currentProjectMeetings.length > 0) {
                        window.alert(`Move all ${currentProjectMeetings.length} meeting(s) out before deleting this project.`);
                        return;
                      }
                      if (!window.confirm("Delete this project?")) return;
                      deleteProject(selectedProjectId);
                      goHome();
                    }
              }
              onEditProject={
                selectedProjectId === null
                  ? undefined
                  : () => {
                      const p = projects.find((p) => p.id === selectedProjectId);
                      if (!p) return;
                      setProjectDialogDraft({ id: p.id, name: p.name, description: p.description });
                      setProjectDialogOpen(true);
                    }
              }
            />
          )}

          {!searching && screen === "meeting" && selectedRecording && (
            <MeetingScreen
              // Starts over once part is cut, with nothing left of what was there.
              key={`${selectedRecording.id} ${selectedRecording.trimmed_at}`}
              recording={selectedRecording}
              job={job}
              transcript={transcript}
              liveTranscript={liveTranscript}
              summaryJob={summaryJobs[selectedRecording.id]}
              todos={todos?.filter((t) => t.recording_id === selectedRecording.id) ?? []}
              highlightedTodoId={highlightedTodoId}
              tab={tab}
              onTabChange={setTab}
              onTranscribe={handleTranscribe}
              onGenerate={handleGenerate}
              onSetTodoStatus={setTodoStatus}
              onSummaryEdited={() => void refreshTodos()}
              onRenameSpeaker={handleRenameSpeaker}
              onEditLine={handleEditLine}
              onDeleteMark={(at) => handleDeleteMark(selectedRecording.id, at)}
              onDeleteAudio={() => void handleDeleteAudio(selectedRecording.id)}
              onTrim={(plan) => handleTrim(selectedRecording.id, plan)}
              onDelete={() => void handleDelete(selectedRecording.id)}
              onCloseFinishUp={() => void handleCloseFinishUp(selectedRecording.id)}
              onNameSpeakers={handleNameSpeakers}
              onRename={(name) => handleRename(selectedRecording.id, name)}
              projects={projects}
              currentProjectId={assignments[selectedRecording.id] ?? null}
              onAssign={(projectId) => assignMeeting(selectedRecording.id, projectId)}
              openAtLine={openAtLine}
              breadcrumb={query.trim() ? "Search results" : assignments[selectedRecording.id] ? (projects.find((p) => p.id === assignments[selectedRecording.id])?.name ?? "Project") : "Unassigned"}
              onBreadcrumbClick={query.trim() ? showResults : goToList}
              onOpenChat={() => setChatOpen(true)}
              notesOpen={notesOpen}
              onToggleNotes={() => setNotesOpen((v) => !v)}
              lastTime={lastTimeCard(assignments[selectedRecording.id], selectedRecording)}
            />
          )}

          {!searching && screen === "settings" && (
            <SettingsScreen
              settings={settings}
              onUpdate={updateSettings}
              captureMode={captureMode}
              devices={devices}
              onOpenSetupGuide={() => setSetupGuideOpen(true)}
              onAudioDeleted={() => void refreshRecordings().catch(() => {})}
            />
          )}

          {CHAT_ENABLED && chatOpen && (
            <ChatPanel
              title={screen === "meeting" ? `Chat · ${selectedRecording?.name ?? ""}` : `Chat · ${title}`}
              messages={chatMessages[chatScopeKey] ?? []}
              onSend={sendChatMessage}
              onClose={() => setChatOpen(false)}
            />
          )}
        </div>

        {!searching && screen === "project" && selectedProjectId !== null && CHAT_ENABLED && !chatOpen && (
          <button
            title="Chat about this project"
            onClick={() => setChatOpen(true)}
            className="absolute bottom-6 right-6 flex size-11 items-center justify-center rounded-full bg-brand text-brand-foreground shadow-lg shadow-brand/30"
          >
            <MessageCircle className="size-5" />
          </button>
        )}
      </div>

      {!searching && screen === "meeting" && selectedRecording && notesOpen && (
        <ManualNotesPanel
          key={selectedRecording.id}
          recordingId={selectedRecording.id}
          autoFocus={selectedRecording.status === "recording"}
          onClose={() => setNotesOpen(false)}
        />
      )}

      {setupGuideOpen && (
        <SetupGuide
          captureMode={captureMode}
          onClose={() => {
            setSetupGuideOpen(false);
            setupGuideDoneRef.current = true;
            updateSettings({ setupGuideDone: true });
          }}
        />
      )}

      <NewRecordingModal
        open={newRecordingOpen}
        onOpenChange={setNewRecordingOpen}
        captureMode={captureMode}
        devices={devices}
        micIndex={micIndex}
        speakerIndex={speakerIndex}
        onMicChange={setMicIndex}
        onSpeakerChange={setSpeakerIndex}
        onStart={() => void handleStart()}
      />

      <ProjectDialog
        open={projectDialogOpen}
        onOpenChange={setProjectDialogOpen}
        draft={projectDialogDraft}
        onSave={(name, description) => {
          if (projectDialogDraft?.id) renameProject(projectDialogDraft.id, name, description);
          else createProject(name, description);
        }}
      />
    </div>
    </OwnerContext.Provider>
  );
}

export default App;
