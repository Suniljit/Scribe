import { useState } from "react";
import { History, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/common";
import { api, type Recap } from "@/lib/api";
import { formatTime } from "@/lib/utils";

/** A recap of the last few minutes of a meeting being recorded. */
export function CatchUp({ recordingId }: { recordingId: string }) {
  const [recap, setRecap] = useState<Recap | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ask = async () => {
    setBusy(true);
    setError(null);
    try {
      setRecap(await api.getRecap(recordingId));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2.5">
        <Button size="sm" variant="outline" disabled={busy} onClick={ask}>
          <History />
          Catch me up
        </Button>
        {busy && (
          <span role="status" className="flex items-center gap-2 text-xs text-muted-foreground">
            <Spinner />
            Writing a recap…
          </span>
        )}
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {recap && (
        <div className="rounded-xl bg-brand-soft p-3">
          <div className="flex items-start justify-between gap-3">
            <p className="text-xs text-muted-foreground">
              Recap of {formatTime(recap.start)} to {formatTime(recap.end)}
            </p>
            <Button size="icon-xs" variant="ghost" aria-label="Close recap" onClick={() => setRecap(null)}>
              <X />
            </Button>
          </div>
          {recap.now && (
            <p className="mb-1.5 text-sm leading-relaxed">
              <span className="font-semibold">Right now: </span>
              {recap.now}
            </p>
          )}
          <ul className="list-disc pl-4 text-sm leading-relaxed">
            {recap.points.map((point, i) => (
              <li key={i}>{point}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
