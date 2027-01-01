import { useCallback, useEffect, useState } from "react";
import { ModelPicker } from "@/components/ModelPicker";
import { SecretField } from "@/components/SecretField";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import {
  api,
  type LocalModelStatus,
  type SummaryProvider,
  type SummarySettings,
  type SummarySettingsPatch,
  type SummaryTemplate,
} from "@/lib/api";

const PROVIDERS: Record<SummaryProvider, string> = {
  local: "This computer",
  openai: "OpenAI",
  anthropic: "Anthropic",
  openrouter: "OpenRouter",
};

function LocalModel({ model, onNeeded }: { model: string; onNeeded?: (needed: boolean) => void }) {
  const [status, setStatus] = useState<LocalModelStatus | null>(null);
  const downloading = status?.download?.active ?? false;
  const needed = !!status && status.supported && !status.model_ready && !downloading;

  useEffect(() => onNeeded?.(needed), [needed, onNeeded]);

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      api
        .getLocalModelStatus()
        .then((s) => {
          if (!cancelled) setStatus(s);
        })
        .catch(() => {});
    void load();
    const interval = downloading ? setInterval(load, 1500) : undefined;
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [model, downloading]);

  if (!status) return null;
  if (!status.supported) {
    return <p className="text-sm">Local summaries need a Mac with Apple Silicon.</p>;
  }
  if (downloading) {
    const percent = status.download?.percent ?? 0;
    return (
      <div className="flex flex-col gap-1.5">
        <p className="text-sm">Downloading the model… {percent}%</p>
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
    );
  }
  if (status.model_ready) {
    return (
      <p className="text-sm text-muted-foreground">
        Ready. The model only uses memory while a summary is being written.
      </p>
    );
  }
  return (
    <div className="flex flex-col items-start gap-2">
      <p className="text-sm">
        The model isn't downloaded yet. It's a download of several gigabytes.
      </p>
      {status.download?.error && <p className="text-sm text-destructive">{status.download.error}</p>}
      <Button
        size="sm"
        className="bg-brand text-brand-foreground hover:bg-brand/90"
        onClick={() => api.downloadLocalModel().then(setStatus).catch(() => {})}
      >
        Download model
      </Button>
    </div>
  );
}

/** Remounted per provider (see `key` below), so lists and drafts never cross over. */
function ProviderFields({
  settings,
  onSave,
  onNeeded,
}: {
  settings: SummarySettings;
  onSave: (patch: SummarySettingsPatch) => void;
  onNeeded?: (needed: boolean) => void;
}) {
  const { provider } = settings;
  const info = settings.providers[provider];
  const needsKey = provider !== "local" && !info.key_source;

  // The local model reports for itself, once it knows whether it is downloaded.
  useEffect(() => {
    if (provider !== "local") onNeeded?.(needsKey);
  }, [provider, needsKey, onNeeded]);

  return (
    <>
      <ModelPicker provider={provider} info={info} onSelect={(model) => onSave({ target: provider, model })} />

      {provider === "local" ? (
        <div className="py-2">
          <LocalModel model={info.model} onNeeded={onNeeded} />
        </div>
      ) : (
        <>
          <SecretField
            id="summary-api-key"
            label="API key"
            source={info.key_source}
            onSave={(api_key) => onSave({ target: provider, api_key })}
          />
          <p className="pb-2 text-xs text-muted-foreground">
            The cleaned-up transcript and your notes are sent to {PROVIDERS[provider]}, which charges your account. A key
            saved here is kept in a file on this computer that only your user account can read.
          </p>
        </>
      )}
    </>
  );
}

/** `choosingOnly` leaves out how summaries behave, for the first launch guide.
 * `onNeeded` says whether something is still missing before summaries can run. */
export function SummarySettingsCard({
  choosingOnly = false,
  onNeeded,
}: {
  choosingOnly?: boolean;
  onNeeded?: (needed: boolean) => void;
}) {
  const [settings, setSettings] = useState<SummarySettings | null>(null);
  const [templates, setTemplates] = useState<SummaryTemplate[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getSummarySettings()
      .then(setSettings)
      .catch(() => setError("Couldn't load the summary settings."));
    api.listSummaryTemplates().then(setTemplates).catch(() => {});
  }, []);

  const save = useCallback((patch: SummarySettingsPatch) => {
    setError(null);
    api
      .updateSummarySettings(patch)
      .then(setSettings)
      .catch(() => setError("Couldn't save that change. Try again."));
  }, []);

  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">AI summaries</p>
      {error && <p className="py-2 text-sm text-destructive">{error}</p>}
      {settings && (
        <>
          {!choosingOnly && (
            <>
              <div className="flex items-center justify-between gap-4 py-2">
                <div>
                  <p id="auto-summary-label" className="text-sm">
                    Summarize automatically
                  </p>
                  <p className="text-xs text-muted-foreground">
                    As soon as a transcript is ready, with labels like Speaker 1 for anyone not named yet. Turn off to name
                    speakers first, when you click Generate summary. On this computer, only when enough memory is free.
                  </p>
                </div>
                <Switch
                  aria-labelledby="auto-summary-label"
                  checked={settings.auto}
                  onCheckedChange={(auto) => save({ auto })}
                />
              </div>
              <div className="flex items-center justify-between gap-4 py-2">
                <span className="text-sm">Default template</span>
                <Select value={settings.template_id} onValueChange={(v) => save({ template_id: v as string })}>
                  <SelectTrigger className="w-56" aria-label="Default template">
                    <SelectValue>{templates.find((t) => t.id === settings.template_id)?.name}</SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    {templates.map((t) => (
                      <SelectItem key={t.id} value={t.id}>
                        {t.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </>
          )}
          <div className="flex items-center justify-between gap-4 py-2">
            <span className="text-sm">Run summaries with</span>
            <Select value={settings.provider} onValueChange={(v) => save({ provider: v as SummaryProvider })}>
              <SelectTrigger className="w-56" aria-label="Run summaries with">
                <SelectValue>{PROVIDERS[settings.provider]}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                {Object.entries(PROVIDERS).map(([key, label]) => (
                  <SelectItem key={key} value={key}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <ProviderFields key={settings.provider} settings={settings} onSave={save} onNeeded={onNeeded} />
        </>
      )}
    </div>
  );
}
