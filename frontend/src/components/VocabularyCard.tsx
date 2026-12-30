import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";

/** Words that transcripts should spell the user's way. */
export function VocabularyCard() {
  // Null until loaded, so that adding a word can't replace a list not yet seen.
  const [terms, setTerms] = useState<string[] | null>(null);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getVocabulary()
      .then((v) => setTerms(v.terms))
      .catch(() => setError("Couldn't load your words."));
  }, []);

  const save = async (next: string[]) => {
    setError(null);
    try {
      setTerms((await api.saveVocabulary(next)).terms);
      return true;
    } catch {
      setError("Couldn't save that change. Try again.");
      return false;
    }
  };

  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Vocabulary</p>
      <p id="vocabulary-help" className="text-xs text-muted-foreground">
        Names, acronyms and product terms that transcripts should spell your way. Separate several with commas. Applies to
        new transcripts.
      </p>
      <form
        className="flex gap-2 py-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (!terms) return;
          void save([...terms, ...value.split(",")]).then((saved) => saved && setValue(""));
        }}
      >
        <Input
          aria-label="Words to add"
          aria-describedby="vocabulary-help"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Priya, Databricks, OKR"
          spellCheck={false}
        />
        <Button type="submit" size="sm" disabled={!terms || !value.trim()}>
          Add
        </Button>
      </form>
      {!!terms?.length && (
        <ul className="flex max-h-56 flex-wrap gap-2 overflow-y-auto">
          {terms.map((term) => (
            <li key={term} className="flex items-center gap-1 rounded-full bg-muted py-0.5 pr-1 pl-3 text-sm">
              {term}
              <Button
                variant="ghost"
                size="icon-xs"
                aria-label={`Remove ${term}`}
                onClick={() => void save(terms.filter((t) => t !== term))}
              >
                <X />
              </Button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
