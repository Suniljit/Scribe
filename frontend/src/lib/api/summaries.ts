import { request, send } from "./http";

export interface SummaryJob {
  status: "running" | "done" | "failed" | "skipped";
  /** Why it failed, or why it wasn't run automatically. */
  error: string | null;
  started_at: string;
  has_summary: boolean;
}

export interface SummarySection {
  title: string;
  kind: "text" | "list" | "todos";
  always_show: boolean;
  text: string;
  items: string[];
  todos: { task: string; owner: string | null; due: string | null }[];
}

/** Where a key comes from: Settings, or an environment variable. */
export type KeySource = "saved" | "environment";

export type SummaryProvider = "local" | "openai" | "anthropic" | "openrouter";

export interface SummaryResult {
  template_id: string;
  template_name: string;
  /** "imported" was pasted in from another AI tool, and has no model. */
  provider: SummaryProvider | "imported";
  model: string;
  created_at: string;
  sections: SummarySection[];
  outdated: boolean;
  /** The user changed some of it, which writing it again would undo. */
  edited: boolean;
}

/** A line of the transcript that a line of the summary seems to come from. */
export interface SourceLine {
  /** Its place in the transcript. */
  line: number;
  start: number;
  end: number;
  speaker: string | null;
  text: string;
}

export interface TemplateSection {
  title: string;
  kind: "text" | "list" | "todos";
  /** Tells the model what to write under the heading. */
  guidance: string;
  always_show: boolean;
}

export interface SummaryTemplateInput {
  name: string;
  description: string;
  sections: TemplateSection[];
}

export interface SummaryTemplate extends SummaryTemplateInput {
  id: string;
  builtin: boolean;
  /** A built-in one the user changed, which can be put back. */
  changed: boolean;
}

export interface SummarySettings {
  provider: SummaryProvider;
  auto: boolean;
  template_id: string;
  providers: Record<SummaryProvider, { model: string; default_model: string; key_source: KeySource | null }>;
}

export interface ModelChoice {
  id: string;
  name: string;
}

export interface SummarySettingsPatch {
  provider?: SummaryProvider;
  auto?: boolean;
  template_id?: string;
  /** The provider `model` and `api_key` belong to. */
  target?: SummaryProvider;
  model?: string;
  api_key?: string;
}

export interface LocalModelStatus {
  /** False on a Mac without Apple Silicon. */
  supported: boolean;
  model_ready: boolean;
  download: { active: boolean; percent: number; error: string | null } | null;
}

export type SummaryFormat = "docx" | "md" | "txt";

export const summariesApi = {

  /** `notes` adds My notes after the summary. */
  exportSummary: (id: string, format: SummaryFormat, notes = false) =>
    send(`/api/recordings/${id}/summary/download?format=${format}&notes=${notes}`),
  listSummaryTemplates: () => request<SummaryTemplate[]>("/api/summary/templates"),

  createSummaryTemplate: (template: SummaryTemplateInput) =>
    request<SummaryTemplate>("/api/summary/templates", { method: "POST", body: JSON.stringify(template) }),

  updateSummaryTemplate: (id: string, template: SummaryTemplateInput) =>
    request<SummaryTemplate>(`/api/summary/templates/${id}`, { method: "PUT", body: JSON.stringify(template) }),

  /** Deletes a template the user made, or puts a built-in one back. Returns the ones left. */
  deleteSummaryTemplate: (id: string) =>
    request<SummaryTemplate[]>(`/api/summary/templates/${id}`, { method: "DELETE" }),

  getSummarySettings: () => request<SummarySettings>("/api/summary/settings"),

  listSummaryModels: (provider: SummaryProvider) =>
    request<ModelChoice[]>(`/api/summary/models?provider=${provider}`),

  updateSummarySettings: (patch: SummarySettingsPatch) =>
    request<SummarySettings>("/api/summary/settings", { method: "PATCH", body: JSON.stringify(patch) }),

  getLocalModelStatus: () => request<LocalModelStatus>("/api/summary/local"),

  downloadLocalModel: () => request<LocalModelStatus>("/api/summary/local/download", { method: "POST" }),

  listSummaryJobs: () => request<Record<string, SummaryJob>>("/api/summary/jobs"),

  startSummary: (id: string, templateId: string) =>
    request<SummaryJob>(`/api/recordings/${id}/summary`, {
      method: "POST",
      body: JSON.stringify({ template_id: templateId }),
    }),

  getSummary: (id: string) => request<SummaryResult>(`/api/recordings/${id}/summary`),

  /** Saves one section as the user left it. `expected` is what they started from. */
  editSummarySection: (
    id: string,
    body: { expected: SummarySection | null; section: SummarySection; todo_origins: (number | null)[] },
  ) =>
    request<SummaryResult>(`/api/recordings/${id}/summary/sections/${encodeURIComponent(body.section.title)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  getSummarySources: (id: string, text: string) =>
    request<SourceLine[][]>(`/api/recordings/${id}/summary/sources?text=${encodeURIComponent(text)}`),

  /** Everything to paste into another AI tool, so it writes the summary. */
  getSummaryPrompt: (id: string, templateId: string) =>
    send(`/api/recordings/${id}/summary/prompt?template_id=${encodeURIComponent(templateId)}`),

  importSummary: (id: string, templateId: string, text: string) =>
    request<SummaryResult>(`/api/recordings/${id}/summary`, {
      method: "PUT",
      body: JSON.stringify({ template_id: templateId, text }),
    }),
};
