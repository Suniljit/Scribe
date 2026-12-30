import { useCallback, useEffect, useState } from "react";
import { SecretField } from "@/components/SecretField";
import { Button } from "@/components/ui/button";
import { api, type KeySource } from "@/lib/api";

const GATED_MODELS = [
  "pyannote/speaker-diarization-3.1",
  "pyannote/segmentation-3.0",
  "pyannote/speaker-diarization-community-1",
];

function Link({ href, children }: { href: string; children: string }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="text-brand underline">
      {children}
    </a>
  );
}

type Check = "checking" | "ok" | { problem: string };

/** Mounted again for each saved token (see `key` below), which checks it. */
function TokenCheck() {
  const [check, setCheck] = useState<Check>("checking");

  const run = useCallback(
    () =>
      api
        .checkHuggingFaceToken()
        .then(({ problem }) => setCheck(problem ? { problem } : "ok"))
        .catch(() => setCheck({ problem: "Couldn't check the token." })),
    [],
  );
  useEffect(() => {
    void run();
  }, [run]);

  if (check === "checking") return <p className="py-2 text-sm text-muted-foreground">Checking the token…</p>;
  if (check === "ok") return <p className="py-2 text-sm text-muted-foreground">Ready. The token works.</p>;
  return (
    <div className="flex flex-col items-start gap-2 py-2">
      <p className="text-sm text-destructive">{check.problem}</p>
      <Button
        size="sm"
        variant="outline"
        onClick={() => {
          setCheck("checking");
          void run();
        }}
      >
        Check again
      </Button>
    </div>
  );
}

export function SpeakerSettingsCard() {
  const [source, setSource] = useState<KeySource | null>();
  const [saves, setSaves] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getHuggingFaceToken()
      .then((t) => setSource(t.source))
      .catch(() => setError("Couldn't load the speaker label settings."));
  }, []);

  const save = (token: string) => {
    setError(null);
    api
      .saveHuggingFaceToken(token)
      .then((t) => {
        setSource(t.source);
        setSaves((n) => n + 1);
      })
      .catch(() => setError("Couldn't save that change. Try again."));
  };

  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Speaker labels</p>
      {error && <p className="py-2 text-sm text-destructive">{error}</p>}
      {source !== undefined && (
        <>
          <SecretField id="hugging-face-token" label="Hugging Face token" source={source} onSave={save} />
          {source && <TokenCheck key={saves} />}
          <div className="text-xs text-muted-foreground">
            <p>
              Scribe tells speakers apart with free models that need a Hugging Face account. The token is only used to
              download them. Your audio stays on this computer.
            </p>
            <ol className="mt-1 list-decimal pl-4">
              <li>
                Signed in to Hugging Face, accept the terms of{" "}
                {GATED_MODELS.map((model, i) => (
                  <span key={model}>
                    {i > 0 && (i === GATED_MODELS.length - 1 ? " and " : ", ")}
                    <Link href={`https://huggingface.co/${model}`}>{model.replace("pyannote/", "")}</Link>
                  </span>
                ))}
                .
              </li>
              <li>
                <Link href="https://huggingface.co/settings/tokens/new?tokenType=read">Create a "Read" token</Link> and
                paste it above.
              </li>
            </ol>
          </div>
        </>
      )}
    </div>
  );
}
