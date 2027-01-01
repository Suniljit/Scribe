import { useRef } from "react";
import { CalendarDays, FileUp, Home, List, Inbox, LayoutTemplate, ListTodo, Plus, Search, Settings } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Project } from "@/lib/projects";

interface Props {
  projects: Project[];
  unassignedCount: number;
  openTodoCount: number;
  screen: "home" | "all" | "recap" | "todos" | "templates" | "project" | "meeting" | "settings" | "search";
  activeProjectId: string | null | undefined;
  query: string;
  onQueryChange: (q: string) => void;
  /** Goes back to the results of the current query. */
  onSearch: () => void;
  onHome: () => void;
  onAllMeetings?: () => void;
  onTodos: () => void;
  onRecap: () => void;
  onTemplates: () => void;
  onUnassigned: () => void;
  onProject: (id: string) => void;
  onSettings: () => void;
  onNewRecording: () => void;
  onImport: (file: File) => void;
  importing: boolean;
  onNewProject: () => void;
  recordingActive: boolean;
}

function NavItem({
  active,
  onClick,
  icon,
  children,
  badge,
}: {
  active: boolean;
  onClick: () => void;
  icon?: React.ReactNode;
  children: React.ReactNode;
  badge?: number;
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm font-medium transition-colors",
        active ? "bg-brand-soft text-brand" : "text-foreground hover:bg-hairline",
      )}
    >
      {icon}
      <span className="flex-1 truncate">{children}</span>
      {!!badge && (
        <Badge variant="secondary" className="h-4.5 px-1.5">
          {badge}
        </Badge>
      )}
    </button>
  );
}

export function AppSidebar({
  projects,
  unassignedCount,
  openTodoCount,
  screen,
  activeProjectId,
  query,
  onQueryChange,
  onSearch,
  onHome,
  onAllMeetings,
  onTodos,
  onRecap,
  onTemplates,
  onUnassigned,
  onProject,
  onSettings,
  onNewRecording,
  onImport,
  importing,
  onNewProject,
  recordingActive,
}: Props) {
  const fileInput = useRef<HTMLInputElement>(null);

  return (
    <div className="flex h-full w-56 shrink-0 flex-col gap-1 border-r border-hairline bg-glass p-3 backdrop-blur-xl">
      <div className="relative mb-1">
        <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <input
          id="meeting-search"
          type="search"
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") onSearch();
          }}
          placeholder="Search all meetings"
          title={window.scribeNative ? "Search all meetings (⌘K)" : undefined}
          aria-label="Search all meetings"
          className="w-full rounded-lg border border-hairline bg-card/60 py-1.5 pl-8 pr-2.5 text-xs outline-none placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
        />
      </div>

      <Button
        onClick={onNewRecording}
        disabled={recordingActive}
        title={window.scribeNative ? "New Recording (⌘N)" : undefined}
        className="h-8 w-full justify-center bg-brand text-brand-foreground hover:bg-brand/90"
      >
        <Plus className="size-4" />
        New Recording
      </Button>
      {/* Not while recording: transcribing a file would hold up the live transcript. */}
      <Button
        variant="outline"
        onClick={() => fileInput.current?.click()}
        disabled={recordingActive || importing}
        className="mb-2 h-8 w-full justify-center"
      >
        <FileUp className="size-4" />
        Import File
      </Button>
      <input
        ref={fileInput}
        type="file"
        accept="audio/*,video/*,.m4a,.mkv,.webm,.ogg,.opus"
        aria-label="Audio or video file to import"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          // Cleared so that picking the same file again counts as a change.
          e.target.value = "";
          if (file) onImport(file);
        }}
      />

      <NavItem active={screen === "home"} onClick={onHome} icon={<Home className="size-4" />}>
        Home
      </NavItem>
      {onAllMeetings && (
        <NavItem active={screen === "all"} onClick={onAllMeetings} icon={<List className="size-4" />}>
          All meetings
        </NavItem>
      )}
      <NavItem active={screen === "recap"} onClick={onRecap} icon={<CalendarDays className="size-4" />}>
        Weekly recap
      </NavItem>
      <NavItem
        active={screen === "todos"}
        onClick={onTodos}
        icon={<ListTodo className="size-4" />}
        badge={openTodoCount}
      >
        To-dos
      </NavItem>
      <NavItem active={screen === "templates"} onClick={onTemplates} icon={<LayoutTemplate className="size-4" />}>
        Templates
      </NavItem>
      <NavItem
        active={screen === "project" && activeProjectId === null}
        onClick={onUnassigned}
        icon={<Inbox className="size-4" />}
        badge={unassignedCount}
      >
        Unassigned
      </NavItem>

      <div className="mt-3 mb-1 flex items-center justify-between px-2.5">
        <span className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
          Projects
        </span>
        <Button
          onClick={onNewProject}
          variant="ghost"
          size="icon-xs"
          aria-label="New project"
        >
          <Plus className="size-3.5" />
        </Button>
      </div>
      <div className="flex-1 overflow-y-auto">
        {projects.length === 0 ? (
          <p className="px-2.5 text-xs text-muted-foreground">No projects yet.</p>
        ) : (
          projects.map((p) => (
            <NavItem
              key={p.id}
              active={screen === "project" && activeProjectId === p.id}
              onClick={() => onProject(p.id)}
            >
              {p.name}
            </NavItem>
          ))
        )}
      </div>

      <NavItem active={screen === "settings"} onClick={onSettings} icon={<Settings className="size-4" />}>
        Settings
      </NavItem>
    </div>
  );
}
