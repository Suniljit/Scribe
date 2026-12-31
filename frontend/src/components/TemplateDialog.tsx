import { useRef, useState } from "react";
import { ArrowDown, ArrowUp, Plus, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api, type SummaryTemplateInput, type TemplateSection } from "@/lib/api";

/** A template being edited. Without an id it's a new one. */
export type TemplateDraft = SummaryTemplateInput & { id?: string };

// The server's limit, not counting To-dos.
const MAX_SECTIONS = 12;

const FORMATS = { list: "Bullet points", text: "Paragraph" } as const;

interface Props {
  draft: TemplateDraft;
  onSaved: () => void;
  onClose: () => void;
}

export function TemplateDialog({ draft, onSaved, onClose }: Props) {
  const [name, setName] = useState(draft.name);
  const [description, setDescription] = useState(draft.description);
  // Numbered so that a section keeps its fields when others move around it.
  const [sections, setSections] = useState(() => draft.sections.map((s, id) => ({ ...s, id })));
  const nextId = useRef(draft.sections.length);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const current: SummaryTemplateInput = {
    name,
    description,
    sections: sections.map(({ title, kind, guidance, always_show }) => ({ title, kind, guidance, always_show })),
  };
  const [initial] = useState(() => JSON.stringify(current));

  const close = () => {
    if (JSON.stringify(current) !== initial && !window.confirm("Discard your changes to this template?")) return;
    onClose();
  };

  const change = (id: number, patch: Partial<TemplateSection>) =>
    setSections((list) => list.map((s) => (s.id === id ? { ...s, ...patch } : s)));
  const move = (index: number, by: number) =>
    setSections((list) => {
      const next = [...list];
      [next[index], next[index + by]] = [next[index + by], next[index]];
      return next;
    });

  const own = sections.filter((s) => s.kind !== "todos");
  const complete = !!name.trim() && own.length > 0 && own.every((s) => s.title.trim());

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      if (draft.id) await api.updateSummaryTemplate(draft.id, current);
      else await api.createSummaryTemplate(current);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setSaving(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && close()}>
      <DialogContent className="flex max-h-[90vh] flex-col sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{draft.id ? "Edit template" : "New template"}</DialogTitle>
        </DialogHeader>

        <div className="-mx-1 flex min-h-0 flex-col gap-3 overflow-y-auto px-1 py-1">
          <Input aria-label="Template name" placeholder="Name, such as Retro" maxLength={40} value={name} onChange={(e) => setName(e.target.value)} />
          <Input
            aria-label="Description"
            placeholder="When to use it (optional)"
            maxLength={120}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />

          <ol className="flex flex-col gap-2">
            {sections.map((section, i) => {
              const todos = section.kind === "todos";
              const label = section.title.trim() || `section ${i + 1}`;
              return (
                <li key={section.id} className="flex flex-col gap-2 rounded-xl p-3 ring-1 ring-foreground/10">
                  <div className="flex items-center gap-2">
                    {todos ? (
                      <p className="min-w-0 flex-1 text-sm font-semibold">
                        To-dos <span className="text-xs font-normal text-muted-foreground">in every template</span>
                      </p>
                    ) : (
                      <>
                        <Input
                          aria-label="Heading"
                          placeholder="Heading"
                          maxLength={60}
                          value={section.title}
                          onChange={(e) => change(section.id, { title: e.target.value })}
                        />
                        <Select value={section.kind} onValueChange={(v) => change(section.id, { kind: v as "list" | "text" })}>
                          <SelectTrigger className="w-36 shrink-0" aria-label={`Format of ${label}`}>
                            <SelectValue>{FORMATS[section.kind as "list" | "text"]}</SelectValue>
                          </SelectTrigger>
                          <SelectContent>
                            {Object.entries(FORMATS).map(([value, text]) => (
                              <SelectItem key={value} value={value}>
                                {text}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </>
                    )}
                    <div className="flex shrink-0">
                      <Button variant="ghost" size="icon-xs" aria-label={`Move ${label} up`} disabled={i === 0} onClick={() => move(i, -1)}>
                        <ArrowUp />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon-xs"
                        aria-label={`Move ${label} down`}
                        disabled={i === sections.length - 1}
                        onClick={() => move(i, 1)}
                      >
                        <ArrowDown />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon-xs"
                        aria-label={`Remove ${label}`}
                        className={todos ? "invisible" : undefined}
                        disabled={todos}
                        onClick={() => setSections((list) => list.filter((s) => s.id !== section.id))}
                      >
                        <X />
                      </Button>
                    </div>
                  </div>
                  <Textarea
                    aria-label={`What to write under ${label}`}
                    placeholder={todos ? "Which to-dos to pick up (optional)" : "What the summary should put here (optional)"}
                    maxLength={600}
                    rows={2}
                    value={section.guidance}
                    onChange={(e) => change(section.id, { guidance: e.target.value })}
                  />
                </li>
              );
            })}
          </ol>

          <Button
            variant="outline"
            size="sm"
            className="w-fit"
            disabled={own.length >= MAX_SECTIONS}
            onClick={() => {
              const id = nextId.current++;
              setSections((list) => [...list, { id, title: "", kind: "list", guidance: "", always_show: false }]);
            }}
          >
            <Plus />
            Add a section
          </Button>
        </div>

        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={close} disabled={saving}>
            Cancel
          </Button>
          <Button className="bg-brand text-brand-foreground hover:bg-brand/90" disabled={saving || !complete} onClick={() => void save()}>
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
