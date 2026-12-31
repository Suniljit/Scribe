import { useEffect, useState } from "react";
import { Check, Copy, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Spinner } from "@/components/common";
import { DownloadMenu } from "@/components/DownloadMenu";
import { ExternalAiDialog } from "@/components/ExternalAiDialog";
import { SummarySectionCard, type SectionChange } from "@/components/SummarySectionCard";
import type { SourceControls } from "@/components/SummarySources";
import { api, type SummaryJob, type SummaryResult, type SummarySection, type SummaryTemplate, type Todo } from "@/lib/api";

interface Props {
  recordingId: string;
  title: string;
  job: SummaryJob | undefined;
  /** This meeting's to-dos, for what the user did to each. */
  todos: Todo[];
  highlightedTodoId: string | null;
  /** The transcript is being redone, so summarizing it now would be wasted. */
  transcribing: boolean;
  onGenerate: (templateId: string) => void;
  sources: SourceControls;
  onSetTodoStatus: (ids: string[], status: "open" | "done") => Promise<void>;
  /** The user changed the summary, which can change its to-dos. */
  onEdited: () => void;
}

/** To-dos and decisions first, since they are what people come back for. */
function inReadingOrder(sections: SummarySection[]) {
  const rank = (s: SummarySection) => (s.kind === "todos" ? 0 : s.title === "Decisions" ? 1 : 2);
  // A pasted summary can lack to-dos, and the user may want to add one.
  const all = sections.some((s) => s.kind === "todos") ? sections : [...sections, NO_TODOS];
  return [...all].sort((a, b) => rank(a) - rank(b));
}

const NO_TODOS: SummarySection = { title: "To-dos", kind: "todos", always_show: true, text: "", items: [], todos: [] };

export function SummaryView({ recordingId, title, job, todos, highlightedTodoId, transcribing, onGenerate, sources, onSetTodoStatus, onEdited }: Props) {
  const [summary, setSummary] = useState<SummaryResult | null>(null);
  const [templates, setTemplates] = useState<SummaryTemplate[]>([]);
  const [chosen, setChosen] = useState<string | null>(null);
  const [defaultTemplate, setDefaultTemplate] = useState("general");
  const [copied, setCopied] = useState(false);
  const [usingOtherAi, setUsingOtherAi] = useState(false);
  const [tickError, setTickError] = useState<string | null>(null);

  useEffect(() => {
    api.listSummaryTemplates().then(setTemplates).catch(() => {});
    api
      .getSummarySettings()
      .then((s) => setDefaultTemplate(s.template_id))
      .catch(() => {});
  }, []);

  const hasSummary = job?.has_summary ?? false;
  const running = job?.status === "running";

  useEffect(() => {
    if (!hasSummary || running) return;
    let cancelled = false;
    const load = () =>
      api
        .getSummary(recordingId)
        .then((s) => {
          if (!cancelled) setSummary(s);
        })
        .catch(() => {});
    void load();
    // Picks up "outdated" when the user edits their notes next to the summary.
    const interval = setInterval(load, 5000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [recordingId, hasSummary, running]);

  const templateId = chosen ?? summary?.template_id ?? defaultTemplate;
  const template = templates.find((t) => t.id === templateId);

  if (running) {
    return (
      <div className="rounded-2xl bg-card p-5 ring-1 ring-foreground/10" role="status">
        <div className="flex items-center gap-2.5">
          <Spinner />
          <span className="text-sm font-semibold">Summarizing…</span>
        </div>
        <p className="mt-2 text-sm text-muted-foreground">
          This can take a few minutes on your computer. You can leave this page.
        </p>
      </div>
    );
  }

  const copy = async () => {
    const markdown = await api.exportSummary(recordingId, "md");
    await navigator.clipboard.writeText(await markdown.text());
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const imported = summary?.provider === "imported";
  const generate = () => {
    // It can't be written again, unlike one of Scribe's own.
    if (imported && !window.confirm("Replace the summary you pasted in with one written by Scribe?")) return;
    const losing = "Regenerate? Your edits to this summary will be replaced. To-dos you added or reworded stay on the To-dos page.";
    if (!imported && summary?.edited && !window.confirm(losing)) return;
    onGenerate(templateId);
  };

  const controls = (
    <div className="flex flex-wrap items-center gap-2">
      <Select value={templateId} onValueChange={(v) => setChosen(v as string)}>
        <SelectTrigger className="w-40" aria-label="Summary template">
          <SelectValue>{template?.name ?? "Template"}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {templates.map((t) => (
            <SelectItem key={t.id} value={t.id}>
              {t.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Button
        onClick={generate}
        disabled={transcribing}
        variant={summary ? "outline" : "default"}
        className={summary ? undefined : "bg-brand text-brand-foreground hover:bg-brand/90"}
      >
        {imported ? "Generate with Scribe" : summary ? "Regenerate" : "Generate summary"}
      </Button>
      <Button variant="outline" onClick={() => setUsingOtherAi(true)} disabled={transcribing || !template}>
        <Sparkles className="size-4" />
        Use another AI
      </Button>
      {summary && (
        <>
          <DownloadMenu
            options={[
              { label: "Word (.docx)", hint: "Best for sharing and editing", recommended: true, filename: `${title} - summary.docx`, load: () => api.exportSummary(recordingId, "docx") },
              { label: "Markdown (.md)", hint: "For Notion, Obsidian or GitHub", filename: `${title} - summary.md`, load: () => api.exportSummary(recordingId, "md") },
              { label: "Plain text (.txt)", hint: "Opens anywhere", filename: `${title} - summary.txt`, load: () => api.exportSummary(recordingId, "txt") },
            ]}
          />
          <Button variant="ghost" onClick={copy}>
            {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
            {copied ? "Copied" : "Copy"}
          </Button>
        </>
      )}
    </div>
  );

  const otherAi = usingOtherAi && template && (
    <ExternalAiDialog
      recordingId={recordingId}
      title={title}
      template={template}
      replaces={summary ? (summary.edited ? "edited" : "summary") : null}
      onSaved={(saved) => {
        setSummary(saved);
        setChosen(null);
        setUsingOtherAi(false);
      }}
      onClose={() => setUsingOtherAi(false)}
    />
  );

  const problem =
    job?.error && (job.status === "failed" || job.status === "skipped") ? (
      <p role="alert" className={job.status === "failed" ? "text-sm text-destructive" : "text-sm"}>
        {job.status === "failed" ? "The summary failed. " : "Not summarized automatically. "}
        {job.error}
      </p>
    ) : null;

  if (!summary) {
    // Loading an existing summary takes a moment; don't offer to make one yet.
    if (hasSummary) return null;
    return (
      <div className="flex flex-col gap-3 rounded-2xl bg-card p-5 ring-1 ring-foreground/10">
        <div>
          <p className="mb-1 text-sm font-semibold">No summary yet</p>
          <p className="text-sm text-muted-foreground">
            {template ? `${template.description}. ` : ""}Uses the transcript and your notes.
          </p>
        </div>
        {problem}
        {controls}
        {otherAi}
      </div>
    );
  }

  const saveSection = async (from: SummarySection, { section, todoOrigins }: SectionChange) => {
    const expected = summary.sections.some((s) => s.title === from.title) ? from : null;
    setSummary(await api.editSummarySection(recordingId, { expected, section, todo_origins: todoOrigins }));
    onEdited();
  };

  const tick = (id: string, done: boolean) => {
    setTickError(null);
    onSetTodoStatus([id], done ? "done" : "open").catch((e) => setTickError(String(e)));
  };

  // To-dos are counted across sections in the order they are saved.
  const firstPosition = (title: string) => {
    const index = summary.sections.findIndex((s) => s.title === title);
    return summary.sections.slice(0, Math.max(index, 0)).reduce((n, s) => n + s.todos.length, 0);
  };

  return (
    <div className="flex flex-col gap-3">
      {controls}
      {otherAi}
      {problem}
      {summary.outdated && !problem && (
        <p role="status" className="text-sm text-muted-foreground">
          {imported
            ? "The transcript or your notes changed after you pasted this summary."
            : "The transcript or your notes changed after this summary. Regenerate to include the changes."}
        </p>
      )}
      {tickError && (
        <p role="alert" className="text-sm text-destructive">
          {tickError}
        </p>
      )}
      {inReadingOrder(summary.sections).map((s) => (
        <SummarySectionCard
          key={s.title}
          recordingId={recordingId}
          section={s}
          todos={todos}
          firstPosition={firstPosition(s.title)}
          highlightedTodoId={highlightedTodoId}
          sources={sources}
          onTick={tick}
          onSave={saveSection}
        />
      ))}
      <p className="text-xs text-muted-foreground">
        {imported
          ? "Pasted in from another AI tool."
          : `${summary.template_name} template, written by ${summary.model}${summary.provider === "local" ? " on this computer" : ""}.`}{" "}
        Check anything important against the transcript.
      </p>
    </div>
  );
}
