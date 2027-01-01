import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { api, type BackupContents, type BackupResult } from "@/lib/api";
import { formatSize } from "@/lib/format";
import { reloadAfterRestore } from "@/lib/restoreNotice";

const meetings = (n: number) => (n === 1 ? "1 meeting" : `${n} meetings`);

function Option({
  name,
  detail,
  checked,
  onChange,
}: {
  name: string;
  detail: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between gap-4 py-2">
      <span>
        <span className="block text-sm">{name}</span>
        <span className="block text-xs text-muted-foreground">{detail}</span>
      </span>
      <Switch checked={checked} onCheckedChange={onChange} />
    </label>
  );
}

/** Saves every meeting to one file, and brings such a file's meetings in. */
export function BackupCard() {
  const [contents, setContents] = useState<BackupContents | null>(null);
  const [audio, setAudio] = useState(true);
  const [voices, setVoices] = useState(false);
  const [busy, setBusy] = useState<"backup" | "restore" | null>(null);
  const [saved, setSaved] = useState<BackupResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.getBackupContents().then(setContents).catch(() => {});
  }, []);

  const backUp = async () => {
    setError(null);
    setSaved(null);
    setBusy("backup");
    try {
      setSaved(await api.backUp(audio, voices));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save the backup. Try again.");
    } finally {
      setBusy(null);
    }
  };

  const restore = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    // So that choosing the same file again is noticed.
    event.target.value = "";
    if (!file) return;
    setError(null);
    setBusy("restore");
    try {
      reloadAfterRestore(await api.restoreBackup(file));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't restore the backup. Try again.");
      setBusy(null);
    }
  };

  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Back up and move</p>
      <p className="py-1 text-xs text-muted-foreground">
        Saves your meetings, projects, templates, vocabulary and options to one file in Downloads, to keep or to restore on
        another Mac. API keys are never included: enter them again there. The file isn't encrypted, so keep it somewhere
        private.
      </p>
      <Option
        name="Include audio"
        detail={contents ? `About ${formatSize(contents.audio_size)}. Without it, meetings can't be played there.` : "Without it, meetings can't be played there."}
        checked={audio}
        onChange={setAudio}
      />
      {contents !== null && contents.voices > 0 && (
        <Option
          name="Include saved voices"
          detail="The voiceprints used to suggest speaker names. Anyone with the file has them too."
          checked={voices}
          onChange={setVoices}
        />
      )}
      <div className="flex flex-wrap items-center gap-2 py-2">
        <Button size="sm" disabled={busy !== null} onClick={() => void backUp()}>
          {busy === "backup" ? "Backing up…" : contents ? `Back up ${meetings(contents.meetings)}` : "Back up"}
        </Button>
        <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => fileInput.current?.click()}>
          Restore from a backup…
        </Button>
        <input ref={fileInput} type="file" accept=".zip" className="hidden" onChange={(e) => void restore(e)} />
      </div>
      <p className="text-xs text-muted-foreground">
        Restoring only adds. Meetings and options already on this Mac stay as they are.
      </p>
      {saved && (
        <p role="status" className="mt-2 select-text break-all text-sm">
          Saved {meetings(saved.meetings)} ({formatSize(saved.size)}) to {saved.path}
          {saved.left_out > 0 &&
            `. Left out ${meetings(saved.left_out)} still recording, not fully cut or unreadable.`}
        </p>
      )}
      {error && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {error}
        </p>
      )}
      {/* Keeps the rest of the app still, so nothing is changed halfway through. */}
      <Dialog open={busy === "restore"}>
        <DialogContent showCloseButton={false}>
          <DialogHeader>
            <DialogTitle>Restoring your meetings</DialogTitle>
            <DialogDescription>This can take a few minutes with audio. Keep Scribe open.</DialogDescription>
          </DialogHeader>
          <Spinner />
        </DialogContent>
      </Dialog>
    </div>
  );
}
