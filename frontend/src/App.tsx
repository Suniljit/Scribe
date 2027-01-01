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
import { useMeetingActions } from "@/hooks/useMeetingActions";
import { useNativeApp } from "@/hooks/useNativeApp";
import { useNavigation } from "@/hooks/useNavigation";
import { useRecorder } from "@/hooks/useRecorder";
import { useTranscript } from "@/hooks/useTranscript";
import { api } from "@/lib/api";
import { useProjects } from "@/lib/projects";
import { useSummaryJobs } from "@/lib/summaries";
import { useTodos } from "@/lib/todos";
import { OwnerContext, type OwnerActions } from "@/lib/owners";
import { useSettings } from "@/lib/settings";
import { useQuietReminder } from "@/lib/quietReminder";
import { useMeetingStatuses } from "@/lib/meetingStatus";
import { useNotesChoices, useNotesOpen } from "@/lib/notesPanel";
import { useSwitchToSummary } from "@/lib/summarySwitch";
import { findLastTime } from "@/lib/lastTime";
import { CHAT_ENABLED, placeholderReply, type ChatMessage } from "@/lib/chat";
import type { RecordingListItem } from "@/lib/api";

function App() {
  const [error, setError] = useState<string | null>(null);
  // Kept here, so that going back to the recap shows the same week.
  const [recapWeek, setRecapWeek] = useState(0);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [projectDialogOpen, setProjectDialogOpen] = useState(false);
  const [projectDialogDraft, setProjectDialogDraft] = useState<ProjectDraft | null>(null);
  const [chatMessages, setChatMessages] = useState<Record<string, ChatMessage[]>>({});
  const [dismissedNotices, setDismissedNotices] = useState<Set<string>>(new Set());

  const { projects, assignments, createProject, renameProject, deleteProject, assignMeeting, meetingCount } =
    useProjects();
  const { jobs: summaryJobs, start: startSummary, refresh: refreshSummaryJobs } = useSummaryJobs();
  const { todos, openCount: openTodoCount, refresh: refreshTodos, setStatus: setTodoStatus } = useTodos(summaryJobs);
  const { settings, update: updateSettings } = useSettings();
  // Opens by itself only where there are no meetings yet, so not after an update.
  const [setupGuideOpen, setSetupGuideOpen] = useState(false);
  const setupGuideDoneRef = useRef(settings.setupGuideDone);
  const offerSetupGuide = useCallback(() => {
    if (!setupGuideDoneRef.current) setSetupGuideOpen(true);
  }, []);

  const notes = useNotesChoices();

  const {
    screen, setScreen, selectedProjectId, selectedMeetingId, setSelectedMeetingId, selectedMeetingIdRef,
    highlightedTodoId, tab, setTab, query, setQuery, openAtLine, setOpenAtLine, chatOpen, setChatOpen,
    searching, showResults, goHome, goAll, goRecap, goTodos, goTemplates,
    goUnassigned, goProject, goToList, goSettings, openMeeting,
  } = useNavigation(assignments, (id) => notes.setOpen(id, true));
  const expectSummary = useSwitchToSummary(
    selectedMeetingId,
    selectedMeetingId ? summaryJobs[selectedMeetingId]?.status : undefined,
    () => setTab("summary"),
  );

  const {
    captureMode, devices, micIndex, setMicIndex, speakerIndex, setSpeakerIndex, speakerCaptureNote,
    recordings, refreshRecordings, activeRecordingId, recordingStartedAt, recordingPausedAt,
    levels, newRecordingOpen, setNewRecordingOpen, handleStart, handleNewRecording, handleStop,
    handleTogglePause, handleMark,
  } = useRecorder({
    settings,
    setError,
    assignMeeting,
    onNoMeetings: offerSetupGuide,
    onStarting: () => {
      setQuery("");
      setOpenAtLine(null);
    },
    onStarted: (id) => {
      setSelectedMeetingId(id);
      setScreen("meeting");
    },
    onStopped: (stopped, live) => {
      expectSummary(stopped.id);
      return showStopped(stopped, live);
    },
  });
  const jobs = useMeetingStatuses(recordings);
  const { quietMinutes, keepRecording } = useQuietReminder(
    levels,
    recordingPausedAt !== null,
    settings.quietReminderMinutes,
  );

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
  const notesOpen = useNotesOpen(notes, selectedMeetingId, selectedRecording?.status === "recording");
  const toggleNotes = () => {
    if (selectedMeetingId) notes.setOpen(selectedMeetingId, !notesOpen);
  };

  const {
    job, transcript, setTranscript, liveTranscript, showStopped,
    handleTranscribe, handleRenameSpeaker, handleEditLine, handleNameSpeakers,
  } = useTranscript({
    selectedMeetingId,
    selectedMeetingIdRef,
    selectedRecording,
    activeRecordingId,
    setError,
    setTab,
    refreshTodos,
  });

  const {
    importingName, handleImport, handleDelete, handleDeleteAudio, handleDeleteMark,
    handleTrim, handleCloseFinishUp, handleRename, handleGenerate,
  } = useMeetingActions({
    recordings,
    refreshRecordings,
    todos,
    refreshTodos,
    startSummary,
    refreshSummaryJobs,
    transcript,
    setTranscript,
    selectedMeetingId,
    selectedMeetingIdRef,
    openMeeting,
    goToList,
    setTab,
    onImported: expectSummary,
    setError,
  });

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

  useNativeApp({
    settings,
    recordings,
    activeRecordingId,
    recordingStartedAt,
    recordingPausedAt,
    quietMinutes,
    handleStart,
    handleStop,
    handleMark,
    handleTogglePause,
    keepRecording,
    showSearch: () => {
      setSidebarCollapsed(false);
      showResults();
      // After the sidebar is back, if it was hidden.
      setTimeout(() => document.getElementById("meeting-search")?.focus());
    },
    toggleNotes,
    openMeeting: (id) => {
      setQuery("");
      openMeeting(id);
    },
  });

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

  const dismissNotice = (startedAt: string) => setDismissedNotices((prev) => new Set(prev).add(startedAt));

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

  const openSummarySettings = () => {
    goSettings();
    // Once the page is there.
    setTimeout(() => document.getElementById("settings-summaries")?.scrollIntoView());
  };

  // The meeting's own Summary tab already says this.
  const viewingSummaryOf = !searching && screen === "meeting" && tab === "summary" ? selectedMeetingId : null;
  // Recordings are newest first, so this is the latest one skipped.
  const skippedMeeting = recordings.find((r) => {
    const summaryJob = summaryJobs[r.id];
    return (
      summaryJob?.status === "skipped" &&
      // Where the fix is in Settings, the notice is also the way there.
      (r.id !== viewingSummaryOf || !!summaryJob.error?.includes("Settings")) && !dismissedNotices.has(summaryJob.started_at)
    );
  });

  const title = searching
    ? "Search"
    : screen === "home"
      ? "Home"
      : screen === "all"
        ? "All meetings"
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
          onAllMeetings={goAll}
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
            onOpen={
              !searching && screen === "meeting" && selectedMeetingId === skippedMeeting.id
                ? undefined
                : () => openMeeting(skippedMeeting.id)
            }
            onOpenSettings={() => {
              // What it says stops being true once the model is downloaded.
              dismissNotice(summaryJobs[skippedMeeting.id].started_at);
              openSummarySettings();
            }}
            onDismiss={() => dismissNotice(summaryJobs[skippedMeeting.id].started_at)}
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
              onOpenAll={goAll}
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

          {!searching && screen === "all" && (
            <MeetingListScreen
              title="All meetings"
              description="Every meeting, newest first"
              meetings={recordings}
              assignments={assignments}
              {...rowActions}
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
              onToggleNotes={toggleNotes}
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
          onClose={() => notes.setOpen(selectedRecording.id, false)}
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
