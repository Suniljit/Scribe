import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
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

function LocalModel({ model }: { model: string }) {
  const [status, setStatus] = useState<LocalModelStatus | null>(null);
  const installed = status?.installed ?? false;
  const downloading = status?.download?.active ?? false;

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
    // Once Ollama is installed, checking the model starts it for a moment, so
    // that's only repeated to follow a download.
    const interval = installed && !downloading ? undefined : setInterval(load, 1500);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [model, installed, downloading]);

  if (!status) return null;
  if (!status.installed) {
    return (
      <p className="text-sm">
        Local summaries need Ollama, a free app that runs the model.{" "}
        <a href="https://ollama.com/download" target="_blank" rel="noreferrer" className="text-brand underline">
          Download Ollama
        </a>
        , then come back here.
      </p>
    );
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
      <p className="text-sm">The model isn't downloaded yet. The default one is about 7 GB.</p>
      {status.download?.error && <p className="text-sm text-destructive">{status.download.error}</p>}
      <Button size="sm" onClick={() => api.downloadLocalModel().then(setStatus).catch(() => {})}>
        Download model
      </Button>
    </div>
  );
}

/** Remounted per provider (see `key` below), so drafts never cross over. */
function ProviderFields({
  settings,
  onSave,
}: {
  settings: SummarySettings;
  onSave: (patch: SummarySettingsPatch) => void;
}) {
  const { provider } = settings;
  const info = settings.providers[provider];
  const [model, setModel] = useState(info.model);
  const [key, setKey] = useState("");

  const saveModel = () => {
    const next = model.trim();
    if (next !== info.model) onSave({ target: provider, model: next });
    if (!next) setModel(info.default_model);
  };

  return (
    <>
      <label className="flex items-center justify-between gap-4 py-2">
        <span className="text-sm">Model name</span>
        <Input
          value={model}
          onChange={(e) => setModel(e.target.value)}
          onBlur={saveModel}
          onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
          placeholder={info.default_model}
          spellCheck={false}
          className="w-56"
        />
      </label>

      {provider === "local" ? (
        <div className="py-2">
          <LocalModel model={info.model} />
        </div>
      ) : (
        <>
          <form
            className="flex items-center justify-between gap-4 py-2"
            onSubmit={(e) => {
              e.preventDefault();
              onSave({ target: provider, api_key: key });
              setKey("");
            }}
          >
            <label htmlFor="summary-api-key" className="text-sm">
              API key
            </label>
            {info.has_key ? (
              <span className="flex items-center gap-2 text-sm text-muted-foreground">
                Saved
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => onSave({ target: provider, api_key: "" })}
                >
                  Remove
                </Button>
              </span>
            ) : (
              <span className="flex w-56 items-center gap-2">
                <Input
                  id="summary-api-key"
                  type="password"
                  autoComplete="off"
                  value={key}
                  onChange={(e) => setKey(e.target.value)}
                />
                <Button type="submit" size="sm" disabled={!key.trim()}>
                  Save
                </Button>
              </span>
            )}
          </form>
          <p className="pb-2 text-xs text-muted-foreground">
            The cleaned-up transcript and your notes are sent to {PROVIDERS[provider]}, which charges your account. The
            key is kept in a file on this computer that only your user account can read.
          </p>
        </>
      )}
    </>
  );
}

export function SummarySettingsCard() {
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
      <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Summaries</p>
      {error && <p className="py-2 text-sm text-destructive">{error}</p>}
      {settings && (
        <>
          <div className="flex items-center justify-between gap-4 py-2">
            <div>
              <p id="auto-summary-label" className="text-sm">
                Summarize automatically
              </p>
              <p className="text-xs text-muted-foreground">
                As soon as a transcript is ready. On this computer, only when enough memory is free.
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
          <ProviderFields key={settings.provider} settings={settings} onSave={save} />
        </>
      )}
    </div>
  );
}
