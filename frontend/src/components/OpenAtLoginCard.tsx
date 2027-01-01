import { useEffect, useState } from "react";
import { Switch } from "@/components/ui/switch";
import type { OpenAtLogin } from "@/lib/capture";

export function OpenAtLoginCard() {
  // Kept by the app itself, not with the other options: it belongs to this Mac.
  const [state, setState] = useState<OpenAtLogin | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    window.scribeNative?.getOpenAtLogin().then(setState, () => setFailed(true));
  }, []);

  const change = (on: boolean) => {
    setFailed(false);
    window.scribeNative?.setOpenAtLogin(on).then(setState, () => setFailed(true));
  };

  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <div className="flex items-center justify-between gap-4 py-2">
        <div>
          <p id="open-at-login-label" className="text-sm">
            Open Scribe at login
          </p>
          <p className="text-xs text-muted-foreground">
            Starts in the menu bar with no window, ready to notice calls.
            {state && !state.available && " Only in the app installed in Applications."}
          </p>
          {failed && (
            <p role="alert" className="text-xs text-destructive">
              Couldn't change this setting.
            </p>
          )}
        </div>
        <Switch
          aria-labelledby="open-at-login-label"
          checked={!!state?.enabled}
          disabled={!state?.available}
          onCheckedChange={change}
        />
      </div>
    </div>
  );
}
