import { useEffect, useState, type Ref, type RefObject } from "react";
import { ChevronDown, ChevronUp, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Props {
  ref: Ref<HTMLInputElement>;
  query: string;
  count: number;
  current: number;
  /** The audio player is pinned to the top of the page, so this goes under it. */
  belowPlayer: boolean;
  onChange: (query: string) => void;
  onStep: (by: 1 | -1) => void;
  onClose: () => void;
  onOpened: () => void;
  /** How many places "Replace all" would change. */
  replaceable: number;
  onReplace: (replacement: string, remember: boolean) => Promise<boolean>;
}

/** The find box above a transcript. Stays on screen while moving between matches. */
export function FindBar({ ref, query, count, current, belowPlayer, onChange, onStep, onClose, onOpened, replaceable, onReplace }: Props) {
  // Null while only finding.
  const [replacement, setReplacement] = useState<string | null>(null);
  const [remember, setRemember] = useState(false);
  const [busy, setBusy] = useState(false);
  const [replaced, setReplaced] = useState<number | null>(null);

  const openReplace = () => {
    setReplacement("");
    // Anyone who already keeps a vocabulary is likely to want the word in it.
    // Others aren't signed up for the slower transcription it brings.
    api
      .getVocabulary()
      .then((v) => setRemember(v.terms.length > 0))
      .catch(() => {});
  };

  const replaceAll = async () => {
    const words = replacement?.trim();
    if (!words || !replaceable || busy) return;
    setBusy(true);
    const count = replaceable;
    if (await onReplace(words, remember)) setReplaced(count);
    setBusy(false);
  };
  useEffect(() => {
    (ref as RefObject<HTMLInputElement | null>).current?.focus();
    onOpened();
  }, [ref, onOpened]);

  return (
    <div
      role="search"
      className={cn("sticky z-[5] mb-3 rounded-lg border bg-card p-1.5 shadow-sm", belowPlayer ? "top-6" : "-top-6")}
    >
      <div className="flex items-center gap-1">
      <Input
        ref={ref}
        aria-label="Find in transcript"
        placeholder="Find in transcript"
        value={query}
        onChange={(e) => {
          setReplaced(null);
          onChange(e.target.value);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") onClose();
          if (e.key === "Enter" && !e.nativeEvent.isComposing) {
            e.preventDefault();
            onStep(e.shiftKey ? -1 : 1);
          }
        }}
        className="min-w-0 flex-1"
      />
      <span role="status" className="shrink-0 px-1 text-xs tabular-nums text-muted-foreground">
        {query && (count > 0 ? `${current + 1} of ${count}` : "No matches")}
      </span>
      <Button variant="ghost" size="icon-sm" aria-label="Previous match" title="Previous match (Shift + Return)" disabled={count === 0} onClick={() => onStep(-1)}>
        <ChevronUp />
      </Button>
      <Button variant="ghost" size="icon-sm" aria-label="Next match" title="Next match (Return)" disabled={count === 0} onClick={() => onStep(1)}>
        <ChevronDown />
      </Button>
      {replacement === null && (
        <Button variant="ghost" size="sm" onClick={openReplace}>
          Replace
        </Button>
      )}
      <Button variant="ghost" size="icon-sm" aria-label="Close find" title="Close (Esc)" onClick={onClose}>
        <X />
      </Button>
      </div>
      {replacement !== null && (
        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <Input
            autoFocus
            aria-label="Replace with"
            placeholder="Replace with"
            value={replacement}
            spellCheck={false}
            onChange={(e) => {
              setReplaced(null);
              setReplacement(e.target.value);
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") onClose();
              if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void replaceAll();
              }
            }}
            className="min-w-40 flex-1"
          />
          <label className="flex cursor-pointer items-center gap-1.5 text-xs" title="Later transcripts will try to spell it this way. A vocabulary makes transcribing slower.">
            <input type="checkbox" className="size-3.5 accent-brand" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            Add to vocabulary
          </label>
          <Button size="sm" disabled={busy || !replacement.trim() || replaceable === 0} onClick={() => void replaceAll()}>
            Replace all{replaceable > 0 && ` (${replaceable})`}
          </Button>
          <p role="status" className="w-full text-xs text-muted-foreground empty:hidden">
            {replaced !== null
              ? `Replaced ${replaced}.`
              : query.trim() && replaceable === 0 && count > 0
                ? "Only whole words are replaced."
                : ""}
          </p>
        </div>
      )}
    </div>
  );
}
