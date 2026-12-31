import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { api, type StorageUsage } from "@/lib/api";

/** Decimal units, as Finder shows them. */
function formatSize(bytes: number): string {
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} GB`;
  if (bytes >= 1e6) return `${Math.round(bytes / 1e6)} MB`;
  return bytes ? `${Math.max(1, Math.round(bytes / 1e3))} KB` : "0 KB";
}

const count = (n: number) => (n === 1 ? "1 recording" : `${n} recordings`);

function Row({
  name,
  detail,
  size,
  action,
}: {
  name: string;
  detail: string;
  size: number;
  action?: React.ReactNode;
}) {
  return (
    <li className="flex items-center gap-4 py-2">
      <span className="min-w-0 flex-1">
        <span className="block text-sm">{name}</span>
        <span className="block text-xs text-muted-foreground">{detail}</span>
      </span>
      <span className="shrink-0 text-sm tabular-nums text-muted-foreground">{formatSize(size)}</span>
      <span className="flex w-28 shrink-0 justify-end">{action}</span>
    </li>
  );
}

/** What Scribe takes up on disk, to remove models and audio. */
export function StorageCard({
  onModelRemoved,
  onAudioDeleted,
}: {
  onModelRemoved: () => void;
  onAudioDeleted: () => void;
}) {
  const [usage, setUsage] = useState<StorageUsage | null>(null);
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getStorage()
      .then(setUsage)
      .catch(() => setError("Couldn't check how much space Scribe uses."));
  }, []);

  const remove = async (warning: string, request: () => Promise<StorageUsage>, done: () => void) => {
    if (!window.confirm(warning)) return;
    setError(null);
    setRemoving(true);
    try {
      setUsage(await request());
      done();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't remove it. Try again.");
    } finally {
      setRemoving(false);
    }
  };

  const audio = usage?.audio;
  const total = usage ? usage.models.reduce((sum, m) => sum + m.size, usage.audio.size + usage.other_size) : 0;

  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <div className="mb-1 flex items-center justify-between gap-4">
        <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Disk space</p>
        {usage && <p className="text-xs text-muted-foreground">{formatSize(total)} in total</p>}
      </div>
      {!usage && !error && <p className="py-2 text-sm text-muted-foreground">Checking…</p>}
      {usage && audio && (
        <ul className="flex flex-col divide-y divide-hairline">
          {usage.models.map((model) => (
            <Row
              key={model.id}
              name={model.name}
              detail={model.detail}
              size={model.size}
              action={
                <Button
                  size="sm"
                  variant="outline"
                  disabled={removing}
                  aria-label={`Remove ${model.name}`}
                  onClick={() =>
                    void remove(
                      `Remove ${model.name} and free ${formatSize(model.size)}? Other apps on this computer that use the same files would have to download them again.`,
                      () => api.removeModel(model.id),
                      onModelRemoved,
                    )
                  }
                >
                  Remove
                </Button>
              }
            />
          ))}
          <Row
            name="Recording audio"
            detail={
              audio.recordings > audio.deletable_recordings
                ? `${count(audio.recordings)}. Audio that isn't transcribed yet is kept.`
                : count(audio.recordings)
            }
            size={audio.size}
            action={
              audio.deletable_recordings > 0 && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={removing}
                  onClick={() =>
                    void remove(
                      `Delete the audio of ${count(audio.deletable_recordings)} and free ${formatSize(audio.deletable_size)}? Transcripts, summaries and notes are kept. Deleted audio can't be recovered.`,
                      api.deleteAllAudio,
                      onAudioDeleted,
                    )
                  }
                >
                  Delete audio
                </Button>
              )
            }
          />
          <Row
            name="Transcripts and everything else"
            detail="Delete a meeting to remove its transcript, summary and notes."
            size={usage.other_size}
          />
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
