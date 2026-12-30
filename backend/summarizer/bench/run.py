"""Times the summary worker on two made-up meetings. Not part of the app.

    python run.py MODEL_FOLDER            (with the summarizer environment)
    python3 run.py --ollama gemma4:e4b    (only with a model Ollama already has)
"""

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
REQUESTS = json.loads((HERE / "requests.json").read_text())


def mlx(model: str) -> None:
    worker = subprocess.Popen(
        [sys.executable, str(HERE.parent / "worker.py"), model],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert worker.stdin and worker.stdout
    for name, request in REQUESTS.items():
        started = time.monotonic()
        worker.stdin.write(json.dumps(request) + "\n")
        worker.stdin.flush()
        reply = json.loads(worker.stdout.readline())
        show(name, time.monotonic() - started, reply)
    worker.stdin.close()
    worker.wait()


def ollama(model: str) -> None:
    for name, request in REQUESTS.items():
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": request["system"]},
                {"role": "user", "content": request["prompt"]},
            ],
            "format": request["schema"],
            "stream": False,
            "think": False,
            "options": {"num_ctx": 16384, "num_predict": 4096, "temperature": 0.2},
        }
        started = time.monotonic()
        with urllib.request.urlopen(
            "http://127.0.0.1:11434/api/chat", json.dumps(body).encode()
        ) as response:
            data = json.load(response)
        show(
            name,
            time.monotonic() - started,
            {
                "text": data["message"]["content"],
                "prompt_tokens": data.get("prompt_eval_count"),
                "output_tokens": data.get("eval_count"),
            },
        )


def show(name: str, seconds: float, reply: dict) -> None:
    text = reply.pop("text", None)
    print(f"\n== {name}: {seconds:.1f} s  {reply}")
    if text is not None:
        print(json.dumps(json.loads(text), indent=1))


if sys.argv[1] == "--ollama":
    ollama(sys.argv[2])
else:
    mlx(sys.argv[1])
