"""Runs the local summary model on the Mac's GPU, in a process of its own, so that
quitting it gives all of the model's memory back (ADR 0019).

Run as `python -m app.summary_worker`. Takes the model's folder as its argument. Reads one JSON request a line on stdin,
writes one JSON reply a line on stdout, and exits when stdin closes.
"""

import json
import sys
from typing import Any, cast

import mlx.core as mx
import numpy as np
from llguidance import LLMatcher
from llguidance.hf import from_tokenizer
from llguidance.mlx import apply_token_bitmask
from mlx_lm import load, stream_generate
from mlx_lm.sample_utils import make_sampler


class Grammar:
    """Limits each next token to those that keep the answer matching the schema."""

    def __init__(self, tokenizer: Any, schema: dict) -> None:
        self.matcher = LLMatcher(tokenizer, LLMatcher.grammar_from_json_schema(schema))
        self.started = False

    def __call__(self, tokens: mx.array, logits: mx.array) -> mx.array:
        # The first call holds the prompt. Each later one ends with a new token.
        if self.started:
            self.matcher.consume_token(cast(int, tokens[-1].item()))
        self.started = True
        if self.matcher.is_error():
            raise RuntimeError(self.matcher.get_error())
        # The answer is complete. This step is computed ahead and thrown away.
        if self.matcher.is_stopped():
            return logits
        mask = np.frombuffer(self.matcher.compute_bitmask(), dtype=np.int32)
        return apply_token_bitmask(logits, mask)


class Model:
    def __init__(self, path: str) -> None:
        # load is typed to also return the config, which it only does when asked.
        self.model, self.tokenizer, *_ = load(path)
        with open(f"{path}/config.json") as file:
            config = json.load(file)
        self.grammar_tokenizer = from_tokenizer(
            self.tokenizer._tokenizer,
            n_vocab=config.get("text_config", config)["vocab_size"],
            eos_token=sorted(self.tokenizer.eos_token_ids),
        )

    def answer(self, request: dict) -> dict:
        prompt = self.tokenizer.apply_chat_template(
            [
                {"role": "system", "content": request["system"]},
                {"role": "user", "content": request["prompt"]},
            ],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        mx.reset_peak_memory()
        text = ""
        last = None
        for last in stream_generate(
            self.model,
            self.tokenizer,
            prompt,
            max_tokens=request["max_tokens"],
            sampler=make_sampler(temp=request["temperature"]),
            logits_processors=[Grammar(self.grammar_tokenizer, request["schema"])],
        ):
            text += last.text
        if last is None:
            raise RuntimeError("The model gave no answer.")
        return {
            "text": text,
            "finish_reason": last.finish_reason,
            "prompt_tokens": last.prompt_tokens,
            "output_tokens": last.generation_tokens,
            "prompt_tps": last.prompt_tps,
            "output_tps": last.generation_tps,
            "peak_memory_gb": mx.get_peak_memory() / 1e9,
        }


def main() -> None:
    # Replies only. Anything a library prints goes to stderr instead.
    replies, sys.stdout = sys.stdout, sys.stderr
    model = None
    for line in sys.stdin:
        try:
            model = model or Model(sys.argv[1])
            reply = model.answer(json.loads(line))
        except Exception as exc:  # noqa: BLE001 - reported to the backend
            reply = {"error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(reply), file=replies, flush=True)


if __name__ == "__main__":
    main()
