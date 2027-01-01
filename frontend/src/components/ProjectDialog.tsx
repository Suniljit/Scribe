import { useEffect, useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { api, type SummaryTemplate } from "@/lib/api";

export interface ProjectDraft {
  id?: string;
  name: string;
  description: string;
  templateId?: string;
}

// The select needs a value for "no template of its own".
const USUAL = "usual";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  draft: ProjectDraft | null;
  onSave: (name: string, description: string, templateId?: string) => void;
}

export function ProjectDialog({ open, onOpenChange, draft, onSave }: Props) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [templateId, setTemplateId] = useState(USUAL);
  const [templates, setTemplates] = useState<SummaryTemplate[]>([]);
  // One that has since been deleted shows as the usual one, which is what is used.
  const template = templates.find((t) => t.id === templateId);

  useEffect(() => {
    if (open) {
      setName(draft?.name ?? "");
      setDescription(draft?.description ?? "");
      setTemplateId(draft?.templateId ?? USUAL);
      api.listSummaryTemplates().then(setTemplates, () => {});
    }
  }, [open, draft]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{draft?.id ? "Edit Project" : "New Project"}</DialogTitle>
        </DialogHeader>
        <div className="flex flex-col gap-3">
          <Input autoFocus placeholder="Project name" value={name} onChange={(e) => setName(e.target.value)} />
          <Textarea
            placeholder="Description (optional)"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={3}
          />
          <div className="flex items-center justify-between gap-4">
            <span id="project-template-label" className="text-sm">
              Summary template
            </span>
            <Select value={templateId} onValueChange={(v) => setTemplateId(v as string)}>
              <SelectTrigger aria-labelledby="project-template-label" className="w-48">
                <SelectValue>{template?.name ?? "Same as usual"}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={USUAL}>Same as usual</SelectItem>
                {templates.map((t) => (
                  <SelectItem key={t.id} value={t.id}>
                    {t.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
        <DialogFooter>
          <Button
            className="bg-brand text-brand-foreground hover:bg-brand/90"
            disabled={!name.trim()}
            onClick={() => {
              onSave(name.trim(), description.trim(), templateId === USUAL ? undefined : templateId);
              onOpenChange(false);
            }}
          >
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
