import os
import platform
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
# The packaged app keeps its settings outside the app bundle (ADR 0003).
load_dotenv(os.environ.get("SCRIBE_ENV_FILE", BACKEND_DIR / ".env"))
# Nothing should leave the machine. The ONNX Runtime version installed has no usage
# reports, and this keeps them off if a newer one gets in.
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
# The voice model, shipped with Scribe so it needs no download (ADR 0028).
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

PARAKEET_REPO = "mlx-community/parakeet-tdt-0.6b-v2"


def _has_mlx() -> bool:
    # Parakeet and Nemotron run through MLX, which needs Apple Silicon.
    return sys.platform == "darwin" and platform.machine() == "arm64"


# Transcription only works where this is true (ADR 0021).
HAS_MLX = _has_mlx()

# Tells speakers apart after a recording, on the Mac's GPU (ADR 0016).
NEMOTRON_REPO = "mlx-community/Nemotron-3-Diarization"
# Pinned, because app/nemotron.py is written for these exact files.
NEMOTRON_REVISION = "59ed2dbfc1346dcea9d423c71306a3a2499c568f"
NEMOTRON_MAX_SPEAKERS = 8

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
