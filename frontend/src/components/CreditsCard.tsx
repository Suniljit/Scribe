const CC_BY = { licence: "CC BY 4.0", licenceUrl: "https://creativecommons.org/licenses/by/4.0/" };

// The models Scribe uses. Keep in step with Credits in the README.
const CREDITS = [
  {
    name: "WeSpeaker ResNet34 voice model",
    url: "https://huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM",
    by: "WeSpeaker, packaged by pyannoteAI",
    use: "Telling voices apart while you record, and remembering named voices. Comes with Scribe, converted to ONNX.",
    ...CC_BY,
  },
  {
    name: "Parakeet TDT 0.6B v2",
    url: "https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2",
    by: "NVIDIA",
    use: "Transcription. Converted to MLX by mlx-community.",
    ...CC_BY,
  },
  {
    name: "Nemotron 3 Diarization",
    url: "https://huggingface.co/nvidia/Nemotron-3-Diarization",
    by: "NVIDIA",
    use: "Speaker labels after a recording. Converted to MLX by mlx-community. The code that runs it is adapted from mlx-audio by Prince Canuma (MIT).",
    licence: "OpenMDW 1.1",
    licenceUrl: "https://openmdw.ai/license/1-1/",
  },
  {
    name: "Gemma 4 E4B",
    url: "https://huggingface.co/google/gemma-4-E4B-it",
    by: "Google DeepMind",
    use: "Summaries on your Mac. Quantized and converted to MLX by mlx-community.",
    licence: "Apache 2.0",
    licenceUrl: "https://ai.google.dev/gemma/docs/gemma_4_license",
  },
];

function ExternalLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-foreground">
      {children}
    </a>
  );
}

export function CreditsCard() {
  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Credits</p>
      <ul className="text-sm">
        {CREDITS.map((c) => (
          <li key={c.name} className="py-2">
            <p>
              <ExternalLink href={c.url}>{c.name}</ExternalLink> by {c.by}
            </p>
            <p className="text-xs text-muted-foreground">
              {c.use} Licence: <ExternalLink href={c.licenceUrl}>{c.licence}</ExternalLink>.
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}
