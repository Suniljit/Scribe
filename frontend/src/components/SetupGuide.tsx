import { useCallback, useEffect, useRef, useState } from "react";
import { Check } from "lucide-react";
import { SummarySettingsCard } from "@/components/SummarySettingsCard";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { api, type SetupModels } from "@/lib/api";
import { getSystemAudioStream, LevelMeter, type CaptureMode, type Permission } from "@/lib/capture";

const LEVEL_MS = 100;

type Test = { state: "idle" } | { state: "asking" } | { state: "listening"; heard: boolean } | { state: "failed" };

/** Opens one audio source, which makes macOS ask for permission, and shows
 * whether sound arrives. macOS doesn't say whether system audio was allowed, and
 * a refused source can come back silent, so hearing something is the only proof. */
function AudioCheck({
  permission,
  title,
  hint,
  open,
}: {
  permission: Permission;
  title: string;
  hint: string;
  open: () => Promise<MediaStream>;
}) {
  const [test, setTest] = useState<Test>({ state: "idle" });
  const bar = useRef<HTMLDivElement>(null);
  const closeRef = useRef<() => void>(() => {});
  const gone = useRef(false);

  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      closeRef.current();
    };
  }, []);

  const start = async () => {
    closeRef.current();
    setTest({ state: "asking" });
    try {
      const stream = await open();
      if (gone.current || stream.getAudioTracks().length === 0) {
        stream.getTracks().forEach((t) => t.stop());
        if (!gone.current) setTest({ state: "failed" });
        return;
      }
      const context = new AudioContext();
      const analyser = context.createAnalyser();
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      const meter = new LevelMeter();
      const timer = setInterval(() => {
        analyser.getFloatTimeDomainData(samples);
        meter.push(samples);
        // Speech peaks far below full scale, so stretch the quiet end.
        if (bar.current) bar.current.style.transform = `scaleX(${Math.min(1, Math.sqrt(meter.takePeak()) * 1.5)})`;
        if (meter.lastSoundAt !== null) setTest({ state: "listening", heard: true });
      }, LEVEL_MS);
      closeRef.current = () => {
        clearInterval(timer);
        stream.getTracks().forEach((t) => t.stop());
        void context.close();
      };
      setTest({ state: "listening", heard: false });
    } catch {
      if (!gone.current) setTest({ state: "failed" });
    }
  };

  const listening = test.state === "listening";
  return (
    <div className="rounded-xl p-3 ring-1 ring-foreground/10">
      <div className="flex items-center justify-between gap-3">
        <p className="font-medium">{title}</p>
        {listening && test.heard ? (
          <span className="flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
            <Check className="size-4" /> Working
          </span>
        ) : (
          <Button size="sm" onClick={() => void start()} disabled={test.state === "asking"}>
            {test.state === "idle" ? "Allow and test" : "Try again"}
          </Button>
        )}
      </div>
      <div className={listening ? "mt-2 h-1.5 overflow-hidden rounded-full bg-foreground/10" : "hidden"}>
        <div ref={bar} className="h-full origin-left scale-x-0 rounded-full bg-emerald-500" />
      </div>
      {listening && !test.heard && <p className="mt-2 text-xs text-muted-foreground">{hint}</p>}
      {(test.state === "failed" || (listening && !test.heard)) && window.scribeNative && (
        <p className="mt-2 text-xs text-muted-foreground">
          {test.state === "failed" ? "Scribe couldn't get the audio. " : "Nothing moving? "}
          <button className="text-brand underline" onClick={() => window.scribeNative?.openPrivacySettings(permission)}>
            Open System Settings
          </button>
          , turn Scribe on, then quit and reopen it. When running from the repo, it's listed as Electron.
        </p>
      )}
      {test.state === "failed" && !window.scribeNative && (
        <p className="mt-2 text-xs text-destructive">
          No audio was shared. Allow it in your browser, and include audio when sharing.
        </p>
      )}
    </div>
  );
}

const openMicrophone = () => navigator.mediaDevices.getUserMedia({ audio: true });

function Permissions() {
  return (
    <>
      <p className="text-muted-foreground">
        Scribe records your microphone for your side of a call, and your Mac's audio for everyone else. macOS asks you
        to allow each one once.
      </p>
      <AudioCheck permission="microphone" title="Microphone" hint="Say something." open={openMicrophone} />
      <AudioCheck
        permission="systemAudio"
        title="Call audio"
        hint="Play a video or some music."
        open={getSystemAudioStream}
      />
    </>
  );
}

function ModelDownload() {
  const [status, setStatus] = useState<SetupModels | null>(null);
  const [error, setError] = useState<string | null>(null);
  const downloading = status?.download?.active ?? false;

  const load = useCallback(() => {
    api
      .getSetupModels()
      .then((s) => {
        setStatus(s);
        setError(null);
      })
      .catch(() => setError("Couldn't check the models."));
  }, []);

  useEffect(() => {
    load();
    if (!downloading) return;
    const interval = setInterval(load, 1000);
    return () => clearInterval(interval);
  }, [load, downloading]);

  const ready = status?.models.every((m) => m.ready) ?? false;
  const percent = status?.download?.percent ?? 0;
  return (
    <>
      <p className="text-muted-foreground">
        Transcription runs on your Mac. Download its models now, so your first meeting doesn't wait for them.
      </p>
      {error && <p className="text-destructive">{error}</p>}
      {status && (
        <>
          <ul className="divide-y divide-hairline rounded-xl px-3 ring-1 ring-foreground/10">
            {status.models.map((m) => (
              <li key={m.label} className="flex items-center justify-between gap-3 py-2">
                <span>{m.label}</span>
                <span className="flex items-center gap-1 text-muted-foreground">
                  {m.ready ? (
                    <>
                      <Check className="size-4 text-emerald-600 dark:text-emerald-400" /> Downloaded
                    </>
                  ) : (
                    m.size
                  )}
                </span>
              </li>
            ))}
          </ul>
          {downloading ? (
            <div className="flex flex-col gap-1.5">
              <p>Downloading… {percent}%. You can carry on; it continues in the background.</p>
              <div
                role="progressbar"
                aria-label="Model download"
                aria-valuenow={percent}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-1.5 overflow-hidden rounded-full bg-hairline"
              >
                <div className="h-full bg-brand transition-[width]" style={{ width: `${percent}%` }} />
              </div>
            </div>
          ) : (
            !ready && (
              <div className="flex flex-col items-start gap-2">
                {status.download?.error && <p className="text-destructive">{status.download.error}</p>}
                <Button size="sm" onClick={() => api.downloadSetupModels().then(setStatus).catch(load)}>
                  Download
                </Button>
              </div>
            )
          )}
        </>
      )}
    </>
  );
}

function Summaries({ onNeeded }: { onNeeded: (needed: boolean) => void }) {
  return (
    <>
      <p className="text-muted-foreground">
        Optional. Scribe can summarize meetings on your Mac, or with your own API key. You can change this in Settings.
      </p>
      <SummarySettingsCard choosingOnly onNeeded={onNeeded} />
    </>
  );
}

const STEPS = [
  { title: "Allow audio", Body: Permissions },
  { title: "Download the models", Body: ModelDownload },
  { title: "Choose how to summarize", Body: Summaries },
];

/** Walks through what a new Mac needs before its first meeting. */
export function SetupGuide({ captureMode, onClose }: { captureMode: CaptureMode; onClose: () => void }) {
  // Where the backend records by itself, there's nothing to allow in the page.
  const steps = captureMode === "coreaudio-manual" ? STEPS.slice(1) : STEPS;
  const [index, setIndex] = useState(0);
  const { title, Body } = steps[index];
  const last = index === steps.length - 1;
  // Set by the summaries step while it has no model or key to work with.
  const [summariesMissing, setSummariesMissing] = useState(false);
  const withoutSummaries = last && summariesMissing;

  return (
    // A stray click outside shouldn't end it for good.
    <Dialog open disablePointerDismissal onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-md">
        <div className="flex flex-col gap-1">
          <DialogDescription className="text-xs">
            Set up Scribe · Step {index + 1} of {steps.length}
          </DialogDescription>
          <DialogTitle>{title}</DialogTitle>
        </div>
        <div className="flex flex-col gap-3">
          <Body onNeeded={setSummariesMissing} />
        </div>
        <div className="flex items-center justify-between gap-2">
          {index > 0 ? (
            <Button variant="ghost" onClick={() => setIndex(index - 1)}>
              Back
            </Button>
          ) : (
            <Button variant="ghost" onClick={onClose}>
              Skip setup
            </Button>
          )}
          <Button variant={withoutSummaries ? "outline" : "default"} onClick={() => (last ? onClose() : setIndex(index + 1))}>
            {withoutSummaries ? "Finish without summaries" : last ? "Done" : "Next"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
