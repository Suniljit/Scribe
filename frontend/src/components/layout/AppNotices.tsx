import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { api, type AppInfo, type AppUpdate } from "@/lib/api";
import { takeRestoreNotice } from "@/lib/restoreNotice";
import { onSaveResult } from "@/lib/library";

const UPDATE_CHECK_MS = 24 * 60 * 60 * 1000;
const BAR = "flex items-center gap-3 border-b border-hairline bg-brand-soft px-4 py-2 text-sm";

/** What the user should know about Scribe itself, on whatever screen they are on. */
export function AppNotices() {
  const [info, setInfo] = useState<AppInfo | null>(null);
  const [update, setUpdate] = useState<AppUpdate | null>(null);
  const [dismissedVersion, setDismissedVersion] = useState<string | null>(null);
  const [unreadableDismissed, setUnreadableDismissed] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);

  const [restored, setRestored] = useState(takeRestoreNotice);

  useEffect(() => onSaveResult(setSaveFailed), []);

  useEffect(() => {
    api.getAppInfo().then(setInfo).catch(() => {});
    const check = () => api.findUpdate().then(setUpdate).catch(() => {});
    void check();
    // Scribe can stay open for days, waiting for calls.
    const interval = setInterval(check, UPDATE_CHECK_MS);
    return () => clearInterval(interval);
  }, []);

  const unreadable = info?.unreadable_recordings.length ?? 0;
  return (
    <>
      {restored && (
        <div role="status" className={BAR}>
          <p className="min-w-0 flex-1">{restored}</p>
          <Button variant="ghost" size="icon-sm" onClick={() => setRestored(null)} title="Dismiss">
            <X className="size-4" />
          </Button>
        </div>
      )}
      {saveFailed && (
        <div role="alert" className={BAR}>
          <p>Your last change to projects or settings couldn't be saved. Try it again.</p>
        </div>
      )}
      {info && unreadable > 0 && !unreadableDismissed && (
        <div role="status" className={BAR}>
          <p className="min-w-0 flex-1">
            <span className="font-semibold">
              {unreadable === 1 ? "1 meeting can't be read, so it isn't listed." : `${unreadable} meetings can't be read, so they aren't listed.`}
            </span>{" "}
            Nothing was deleted. The files are in {info.data_dir}/recordings.
          </p>
          <Button variant="ghost" size="icon-sm" onClick={() => setUnreadableDismissed(true)} title="Dismiss">
            <X className="size-4" />
          </Button>
        </div>
      )}
      {update && update.version !== dismissedVersion && (
        <div role="status" className={BAR}>
          <p className="min-w-0 flex-1">
            <span className="font-semibold">Scribe {update.version} is available.</span> You have {info?.version}. Your
            meetings stay when you update.
          </p>
          <a href={update.url} target="_blank" rel="noreferrer" className={buttonVariants({ variant: "outline", size: "sm" })}>
            Get the update
          </a>
          <Button variant="ghost" size="icon-sm" onClick={() => setDismissedVersion(update.version)} title="Dismiss">
            <X className="size-4" />
          </Button>
        </div>
      )}
    </>
  );
}
