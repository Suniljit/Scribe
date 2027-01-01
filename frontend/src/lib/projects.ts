import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { getLibrary, save } from "@/lib/library";

export interface Project {
  id: string;
  name: string;
  description: string;
  createdAt: string;
  /** The summary template for its meetings, if not the usual one. */
  templateId?: string;
}

/** Meeting id -> project id. Absent entry means unassigned. */
export type Assignments = Record<string, string>;

export function useProjects() {
  const [projects, setProjects] = useState<Project[]>(() => getLibrary().projects);
  const [assignments, setAssignments] = useState<Assignments>(() => getLibrary().assignments);

  const saved = useRef({ projects, assignments });
  useEffect(() => {
    if (saved.current.projects === projects && saved.current.assignments === assignments) return;
    saved.current = { projects, assignments };
    save(() => api.saveProjects(projects, assignments));
  }, [projects, assignments]);

  const createProject = useCallback((name: string, description: string, templateId?: string) => {
    const project: Project = {
      id: crypto.randomUUID(),
      name,
      description,
      createdAt: new Date().toISOString(),
      templateId,
    };
    setProjects((prev) => [project, ...prev]);
    return project;
  }, []);

  const editProject = useCallback((id: string, name: string, description: string, templateId?: string) => {
    setProjects((prev) => prev.map((p) => (p.id === id ? { ...p, name, description, templateId } : p)));
  }, []);

  const deleteProject = useCallback((id: string) => {
    setProjects((prev) => prev.filter((p) => p.id !== id));
    setAssignments((prev) => {
      const next = { ...prev };
      for (const meetingId of Object.keys(next)) {
        if (next[meetingId] === id) delete next[meetingId];
      }
      return next;
    });
  }, []);

  const assignMeeting = useCallback((meetingId: string, projectId: string | null) => {
    setAssignments((prev) => {
      const next = { ...prev };
      if (projectId === null) delete next[meetingId];
      else next[meetingId] = projectId;
      return next;
    });
  }, []);

  const meetingCount = useCallback(
    (projectId: string) => Object.values(assignments).filter((id) => id === projectId).length,
    [assignments],
  );

  return { projects, assignments, createProject, editProject, deleteProject, assignMeeting, meetingCount };
}
