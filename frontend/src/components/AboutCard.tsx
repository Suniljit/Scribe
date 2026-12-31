import { useEffect, useState } from "react";
import { api, type AppInfo } from "@/lib/api";

export function AboutCard() {
  const [info, setInfo] = useState<AppInfo | null>(null);

  useEffect(() => {
    api.getAppInfo().then(setInfo).catch(() => {});
  }, []);

  if (!info) return null;
  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">This install</p>
      <dl className="text-sm">
        <div className="flex items-center justify-between gap-4 py-2">
          <dt>Version</dt>
          <dd className="text-muted-foreground">{info.version ?? "Running from the repo"}</dd>
        </div>
        <div className="flex items-center justify-between gap-4 py-2">
          <dt className="shrink-0">Your data</dt>
          <dd className="min-w-0 select-text break-all text-right text-muted-foreground">{info.data_dir}</dd>
        </div>
      </dl>
      {info.version && (
        <p className="text-xs text-muted-foreground">
          Scribe checks GitHub for a newer version when it opens and once a day. Nothing about you or your meetings is sent.
        </p>
      )}
    </div>
  );
}
