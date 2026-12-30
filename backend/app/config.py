import os
import platform
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
# The packaged app keeps its settings outside the app bundle (ADR 0003).
load_dotenv(os.environ.get("SCRIBE_ENV_FILE", BACKEND_DIR / ".env"))
# pyannote reports usage to its maker by default, but nothing should leave the machine.
os.environ.setdefault("PYANNOTE_METRICS_ENABLED", "0")
# pyannote's community-1. Loaded from disk, so it needs no Hugging Face account
# (ADR 0015).
SPEAKER_MODEL_DIR = BACKEND_DIR / "speaker-model"
DATA_DIR = Path(os.environ.get("TRANSCRIBE_DATA_DIR", BACKEND_DIR / "data")).resolve()
RECORDINGS_DIR = DATA_DIR / "recordings"
TRANSCRIPTS_DIR = DATA_DIR / "transcripts"
SUMMARIES_DIR = DATA_DIR / "summaries"
TODOS_DIR = DATA_DIR / "todos"

RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
SUMMARIES_DIR.mkdir(parents=True, exist_ok=True)
TODOS_DIR.mkdir(parents=True, exist_ok=True)

SAMPLE_RATE = 16000
CHANNELS = 1

# How often to re-estimate mic/speaker clock drift during a recording, for
# aligning per-track transcript timestamps before merging (ADR 0005).
DRIFT_RESYNC_WINDOW_SECONDS = 60

PARAKEET = "parakeet"
PARAKEET_REPO = "mlx-community/parakeet-tdt-0.6b-v2"


def _has_mlx() -> bool:
    # Parakeet and Nemotron run through MLX, which needs Apple Silicon.
    return sys.platform == "darwin" and platform.machine() == "arm64"


def _default_transcription_model() -> str:
    # Other machines fall back to Whisper turbo on CPU (ADR 0009).
    if _has_mlx():
        return PARAKEET
    return "large-v3-turbo"


# "parakeet", or any faster-whisper model name (e.g. "large-v3"). Used when a
# transcription request doesn't name a model.
TRANSCRIPTION_MODEL = (
    os.environ.get("TRANSCRIBE_MODEL") or _default_transcription_model()
)

NEMOTRON = "nemotron"
NEMOTRON_REPO = "mlx-community/Nemotron-3-Diarization"
# Pinned, because app/nemotron.py is written for these exact files.
NEMOTRON_REVISION = "59ed2dbfc1346dcea9d423c71306a3a2499c568f"
NEMOTRON_MAX_SPEAKERS = 8

# Tells speakers apart after a recording: "nemotron" or "community-1" (ADR 0016).
SPEAKER_MODEL = os.environ.get("TRANSCRIBE_SPEAKER_MODEL") or (
    NEMOTRON if _has_mlx() else "community-1"
)

# Whisper models only. This stage runs on CTranslate2, which has no MPS backend
# on macOS, so it always runs on CPU; int8 keeps peak RAM well under the 10GB
# budget there (ADR 0002).
WHISPER_COMPUTE_TYPE = os.environ.get("TRANSCRIBE_WHISPER_COMPUTE", "int8")
WHISPER_DEVICE = os.environ.get("TRANSCRIBE_WHISPER_DEVICE", "cpu")


def _default_aux_device() -> str:
    import torch

    return "mps" if torch.backends.mps.is_available() else "cpu"


# Device for word alignment (wav2vec2) and speaker diarization (pyannote.audio),
# which run on plain PyTorch and support MPS, unlike the whisper stage above
# (ADR 0007). Defaults to MPS when available, else CPU; override to force a
# specific device (e.g. "cpu" to work around an MPS op gap).
AUX_DEVICE = os.environ.get("TRANSCRIBE_AUX_DEVICE") or _default_aux_device()

# Earlier versions of .env.example set this placeholder. The Hugging Face library
# reads HF_TOKEN by itself and would send it, failing downloads that need no token.
if os.environ.get("HF_TOKEN") == "hf_xxx":
    del os.environ["HF_TOKEN"]

# The model that summarizes on this Mac unless Settings names another: any MLX
# model on Hugging Face (ADR 0019). Pinned, so that every Mac runs the same files.
LOCAL_SUMMARY_MODEL = (
    os.environ.get("SCRIBE_SUMMARY_MODEL") or "mlx-community/gemma-4-E4B-it-qat-4bit"
)
LOCAL_SUMMARY_REVISION = (
    None
    if os.environ.get("SCRIBE_SUMMARY_MODEL")
    else "0f35c6f6d386f7f74e628bd7c6526ce531212300"
)
