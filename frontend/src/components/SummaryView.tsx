import { useEffect, useRef, useState } from "react";
import { Check, Copy, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Spinner } from "@/components/common";
import { DownloadMenu } from "@/components/DownloadMenu";
import { ExternalAiDialog } from "@/components/ExternalAiDialog";
import { cn } from "@/lib/utils";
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
}

function TodoItem({
  todo,
  state,
  highlighted,
}: {
  todo: SummarySection["todos"][number];
  state: Todo | undefined;
  highlighted: boolean;
}) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (highlighted) ref.current?.scrollIntoView({ block: "center" });
  }, [highlighted]);

  return (
    <li
      ref={ref}
      aria-current={highlighted || undefined}
      className={cn(
        "flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 py-1.5",
        highlighted && "-mx-2 rounded-lg bg-brand-soft px-2",
      )}
    >
      <span className={cn("min-w-0 flex-1 basis-60", state?.status === "done" && "text-muted-foreground line-through")}>
        {todo.task}
      </span>
      <span className="text-xs text-muted-foreground">
        <span className={todo.owner ? "font-semibold text-foreground" : "italic"}>{todo.owner ?? "No owner"}</span>
        {todo.due && ` · ${todo.due}`}
        {state?.status === "done" && " · Done"}
        {state?.status === "deleted" && " · Deleted from To-dos"}
      </span>
    </li>
  );
}

function Section({
  section,
  todos,
  highlightedTodoId,
}: {
  section: SummarySection;
  todos: Todo[];
  highlightedTodoId: string | null;
}) {
  const empty = !section.text && section.items.length + section.todos.length === 0;
  if (empty && !section.always_show) return null;
  return (
    <section className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <h2 className="mb-1.5 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">{section.title}</h2>
      {empty ? (
        <p className="text-sm text-muted-foreground">None recorded.</p>
      ) : section.kind !== "todos" ? (
        // A pasted summary can have both paragraphs and a list under one heading.
        <div className="flex flex-col gap-2 text-sm leading-relaxed">
          {section.text && <p className="whitespace-pre-line">{section.text}</p>}
          {section.items.length > 0 && (
            <ul className="flex list-disc flex-col gap-1 pl-4 marker:text-muted-foreground">
              {section.items.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <ul className="flex flex-col divide-y divide-hairline text-sm">
          {section.todos.map((todo, i) => {
            const state = todos.find((t) => t.position === i);
            return (
              <TodoItem key={i} todo={todo} state={state} highlighted={!!state && state.id === highlightedTodoId} />
            );
          })}
        </ul>
      )}
    </section>
  );
}

export function SummaryView({ recordingId, title, job, todos, highlightedTodoId, transcribing, onGenerate }: Props) {
  const [summary, setSummary] = useState<SummaryResult | null>(null);
  const [templates, setTemplates] = useState<SummaryTemplate[]>([]);
  const [chosen, setChosen] = useState<string | null>(null);
  const [defaultTemplate, setDefaultTemplate] = useState("general");
  const [copied, setCopied] = useState(false);
  const [usingOtherAi, setUsingOtherAi] = useState(false);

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
      replaces={!!summary}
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
      {summary.sections.map((s) => (
        <Section key={s.title} section={s} todos={todos} highlightedTodoId={highlightedTodoId} />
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
