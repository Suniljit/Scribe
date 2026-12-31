import { useState, type FormEvent } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { api, type SummaryResult, type SummaryTemplate } from "@/lib/api";

interface Props {
  recordingId: string;
  title: string;
  template: SummaryTemplate;
  /** What saving would replace: a summary, one the user edited, or nothing. */
  replaces: "summary" | "edited" | null;
  onSaved: (summary: SummaryResult) => void;
  onClose: () => void;
}

/** Gets a summary from an AI tool outside Scribe, by copy and paste. Mounted while open. */
export function ExternalAiDialog({ recordingId, title, template, replaces, onSaved, onClose }: Props) {
  const [text, setText] = useState("");
  const [copied, setCopied] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const prompt = async () => (await api.getSummaryPrompt(recordingId, template.id)).text();

  const copy = async () => {
    setError(null);
    try {
      await navigator.clipboard.writeText(await prompt());
      setCopied(true);
    } catch {
      setError("Couldn't copy. Download it as a file instead.");
    }
  };

  const download = async () => {
    setError(null);
    try {
      const url = URL.createObjectURL(new Blob([await prompt()], { type: "text/plain" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `${title} - for AI.txt`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      setError(`Download failed: ${(e as Error).message}`);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim() || saving) return;
    setSaving(true);
    setError(null);
    try {
      onSaved(await api.importSummary(recordingId, template.id, text));
    } catch (e) {
      setError(`Couldn't save the summary. ${(e as Error).message}`);
      setSaving(false);
    }
  };

  return (
    // A click outside would throw away what was pasted.
    <Dialog open disablePointerDismissal onOpenChange={(open) => !open && !saving && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <form onSubmit={submit} className="grid min-w-0 gap-4">
          <DialogHeader>
            <DialogTitle>Summarize with another AI</DialogTitle>
            <DialogDescription>
              Use ChatGPT, Copilot or any other tool you're allowed to share this meeting with.
            </DialogDescription>
          </DialogHeader>

          <div className="flex flex-col items-start gap-2">
            <p className="font-semibold">1. Copy this meeting and paste it there</p>
            <p className="text-muted-foreground">
              Includes the transcript, your notes and the {template.name} template's instructions.
            </p>
            <Button type="button" variant="outline" onClick={copy}>
              {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
              {copied ? "Copied" : "Copy for AI"}
            </Button>
            <button type="button" onClick={download} className="text-xs text-muted-foreground underline">
              Too long to paste? Download it as a file to attach.
            </button>
          </div>

          <div className="flex flex-col gap-2">
            <label htmlFor="ai-summary" className="font-semibold">
              2. Paste its answer here
            </label>
            <Textarea
              id="ai-summary"
              value={text}
              disabled={saving}
              onChange={(e) => setText(e.target.value)}
              placeholder="Use the tool's Copy button so headings and to-dos come through."
              className="field-sizing-fixed h-44 resize-none"
            />
            {replaces && <p className="text-xs text-muted-foreground">Saving replaces the current summary{replaces === "edited" && " and your edits to it"}.</p>}
          </div>

          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={saving} onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!text.trim() || saving} className="bg-brand text-brand-foreground hover:bg-brand/90">
              Save summary
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
