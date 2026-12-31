import { useEffect, useState } from "react";
import { Copy, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { TemplateDialog, type TemplateDraft } from "@/components/TemplateDialog";
import { api, type SummaryTemplate } from "@/lib/api";

const NEW: TemplateDraft = {
  name: "",
  description: "",
  sections: [
    { title: "Summary", kind: "text", guidance: "2 to 4 sentences on what it was about and where it landed.", always_show: true },
    { title: "To-dos", kind: "todos", guidance: "", always_show: true },
  ],
};

/** A name no other template has, for a copy. */
function copyName(name: string, templates: SummaryTemplate[]) {
  const taken = new Set(templates.map((t) => t.name.toLowerCase()));
  for (let n = 1; ; n++) {
    const suffix = n === 1 ? " copy" : ` copy ${n}`;
    const next = `${name.slice(0, 40 - suffix.length)}${suffix}`;
    if (!taken.has(next.toLowerCase())) return next;
  }
}

/** The kinds of summary Scribe can write, to read, change or add to. */
export function TemplatesScreen() {
  const [templates, setTemplates] = useState<SummaryTemplate[] | null>(null);
  const [editing, setEditing] = useState<TemplateDraft | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () =>
    api
      .listSummaryTemplates()
      .then(setTemplates)
      .catch(() => setError("Couldn't load the templates."));

  useEffect(() => {
    void load();
  }, []);

  const remove = async (template: SummaryTemplate) => {
    const question = template.builtin
      ? `Put "${template.name}" back the way it came? Your changes to it will be lost.`
      : `Delete the "${template.name}" template? Summaries already written with it are kept.`;
    if (!window.confirm(question)) return;
    setError(null);
    try {
      setTemplates(await api.deleteSummaryTemplate(template.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold">Summary templates</h1>
          <p className="text-sm text-muted-foreground">
            What a summary contains. Changes apply to summaries written from now on.
          </p>
        </div>
        <Button
          onClick={() => setEditing(NEW)}
          disabled={!templates}
          className="shrink-0 bg-brand text-brand-foreground hover:bg-brand/90"
        >
          <Plus className="size-4" />
          New template
        </Button>
      </div>

      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <ul className="grid gap-3 lg:grid-cols-2">
        {templates?.map((t) => (
          <li key={t.id} className="flex flex-col gap-2 rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
            <div>
              <h2 className="flex items-baseline gap-2 text-sm font-semibold">
                <span className="min-w-0 truncate">{t.name}</span>
                <span className="shrink-0 text-xs font-normal text-muted-foreground">
                  {t.builtin ? (t.changed ? "Built-in, changed" : "Built-in") : "Yours"}
                </span>
              </h2>
              {t.description && <p className="text-xs text-muted-foreground">{t.description}</p>}
            </div>
            <ul className="flex flex-1 flex-wrap content-start gap-1.5" aria-label={`Sections of ${t.name}`}>
              {t.sections.map((s) => (
                <li key={s.title} className="rounded-full bg-muted px-2.5 py-0.5 text-xs">
                  {s.title}
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap gap-1">
              <Button size="sm" variant="outline" aria-label={`Edit ${t.name}`} onClick={() => setEditing(t)}>
                <Pencil />
                Edit
              </Button>
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Duplicate ${t.name}`}
                onClick={() => setEditing({ name: copyName(t.name, templates), description: t.description, sections: t.sections })}
              >
                <Copy />
                Duplicate
              </Button>
              {(!t.builtin || t.changed) && (
                <Button
                  size="sm"
                  variant="ghost"
                  className="ml-auto"
                  aria-label={`${t.builtin ? "Reset" : "Delete"} ${t.name}`}
                  onClick={() => void remove(t)}
                >
                  {t.builtin ? <RotateCcw /> : <Trash2 />}
                  {t.builtin ? "Reset" : "Delete"}
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>

      {editing && (
        <TemplateDialog
          draft={editing}
          onSaved={() => {
            setEditing(null);
            setError(null);
            void load();
          }}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}
