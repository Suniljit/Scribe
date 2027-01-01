import { useEffect, useRef, useState } from "react";
import type { SearchMatch } from "@/lib/api";
import type { Assignments } from "@/lib/projects";

export type Screen = "home" | "all" | "recap" | "todos" | "templates" | "project" | "meeting" | "settings";

/** Which screen is showing, what is selected on it, and how to get elsewhere. */
export function useNavigation(assignments: Assignments, showNotes: (meetingId: string) => void) {
  const [screen, setScreen] = useState<Screen>("home");
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [selectedMeetingId, setSelectedMeetingId] = useState<string | null>(null);
  const [highlightedTodoId, setHighlightedTodoId] = useState<string | null>(null);
  const [tab, setTab] = useState<"summary" | "transcript">("summary");
  const [query, setQuery] = useState("");
  // Results cover the current screen, which comes back when the search is cleared.
  const [resultsOpen, setResultsOpen] = useState(false);
  const [openAtLine, setOpenAtLine] = useState<number | null>(null);
  const [chatOpen, setChatOpen] = useState(false);

  const selectedMeetingIdRef = useRef(selectedMeetingId);
  useEffect(() => {
    selectedMeetingIdRef.current = selectedMeetingId;
  }, [selectedMeetingId]);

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
  const goAll = () => {
    setScreen("all");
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
    if (match?.source === "notes") showNotes(id);
    setOpenAtLine(match?.line ?? null);
    setChatOpen(false);
    setResultsOpen(false);
  };
  const goSettings = () => {
    setScreen("settings");
    setChatOpen(false);
    setQuery("");
  };

  return {
    screen, setScreen,
    selectedProjectId,
    selectedMeetingId, setSelectedMeetingId, selectedMeetingIdRef,
    highlightedTodoId,
    tab, setTab,
    query, setQuery,
    openAtLine, setOpenAtLine,
    chatOpen, setChatOpen,
    searching, showResults,
    goHome, goAll, goRecap, goTodos, goTemplates, goUnassigned, goProject, goToList, goSettings,
    openMeeting,
  };
}
