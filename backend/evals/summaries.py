"""Scores the local summary prompt on made-up meetings. Needs Apple Silicon and
the downloaded summary model.

From backend/:  uv run python -m evals.summaries --group dev --runs 3

Add a way of asking to VARIANTS to try it against the others.
"""

import argparse
import json
import os
import tempfile
import time
from collections.abc import Callable
from typing import Any

# Keeps the run away from real recordings and settings.
os.environ["TRANSCRIBE_DATA_DIR"] = tempfile.mkdtemp()

from app import local_model, summarization
from app.config import LOCAL_SUMMARY_MODEL
from app.errors import LLMError
from app.llm import generate_json
from app.models import SummarySection, TranscriptSegment
from app.summary_templates import (
    TEMPLATES,
    SummaryTemplate,
    output_schema,
)
from app.transcript_cleaning import clean_transcript
from evals.meetings import MEETINGS, Meeting

GENERAL = TEMPLATES[0]


def ask(system: str, prompt: str, template: SummaryTemplate) -> dict[str, Any]:
    schema = output_schema(template)
    return generate_json("local", LOCAL_SUMMARY_MODEL, None, system, prompt, schema)


def app(text: str) -> dict[str, Any]:
    """What the app does now."""
    return summarization._ask_in_parts(
        lambda prompt, asked=GENERAL: ask(summarization._SYSTEM, prompt, asked),
        GENERAL,
        text,
        "",
        [],
    )


TODO_GUIDANCE = (
    "Go through the transcript from start to finish and list every action: what "
    "someone said they will do, what someone was asked to do and didn't refuse, "
    "and work the group said must be done that nobody took. One action an item, "
    "saying what it is about. The owner is the speaker label of the person who "
    'will do it: whoever said "I\'ll", or agreed when asked. Use "" when nobody '
    "took it. Leave out ideas that were turned down or put off, and work that is "
    "already done."
)


def reworded() -> SummaryTemplate:
    sections = [
        s.model_copy(update={"guidance": TODO_GUIDANCE}) if s.key == "todos" else s
        for s in GENERAL.sections
    ]
    return GENERAL.model_copy(update={"sections": sections})


def guidance(text: str) -> dict[str, Any]:
    """The to-do instructions spelled out."""
    template = reworded()
    prompt = summarization._prompt(template, text, "")
    return ask(summarization._SYSTEM, prompt, template)


def second_pass(text: str) -> dict[str, Any]:
    """The same, then the to-dos asked for again on their own."""
    answer = guidance(text)
    only = reworded()
    only = only.model_copy(
        update={"sections": [s for s in only.sections if s.key == "todos"]}
    )
    prompt = summarization._prompt(only, text, "")
    answer["todos"] = ask(summarization._SYSTEM, prompt, only)["todos"]
    return answer


def _asked(
    text: str, template: SummaryTemplate, system: str = summarization._SYSTEM
) -> dict[str, Any]:
    return ask(system, summarization._prompt(template, text, ""), template)


def _with_todo_guidance(guidance: str) -> SummaryTemplate:
    sections = [
        s.model_copy(update={"guidance": guidance}) if s.key == "todos" else s
        for s in GENERAL.sections
    ]
    return GENERAL.model_copy(update={"sections": sections})


def _todos_last() -> SummaryTemplate:
    sections = sorted(GENERAL.sections, key=lambda s: s.key == "todos")
    return GENERAL.model_copy(update={"sections": sections})


UNOWNED_GUIDANCE = (
    GENERAL.sections[2].guidance
    + ' Work that nobody took is still a to-do: list it here with "" as owner, '
    "not only under risks or open questions."
)

UNOWNED_RULE = (
    "\n- Work that someone says has to be done is a to-do even when nobody takes "
    'it on. List it with the to-dos with "" as owner, not as a risk or an open '
    "question."
)


def unowned(text: str) -> dict[str, Any]:
    return _asked(text, _with_todo_guidance(UNOWNED_GUIDANCE))


def rule(text: str) -> dict[str, Any]:
    return _asked(text, GENERAL, summarization._SYSTEM + UNOWNED_RULE)


def last(text: str) -> dict[str, Any]:
    return _asked(text, _todos_last())


def last_unowned(text: str) -> dict[str, Any]:
    sections = _todos_last().sections[:-1]
    todos = _with_todo_guidance(UNOWNED_GUIDANCE).sections[2]
    return _asked(text, GENERAL.model_copy(update={"sections": [*sections, todos]}))


MISSING = (
    "These to-dos were already noted from the transcript:\n{noted}\n\n"
    'Return JSON with one field, "todos": only the actions the transcript has '
    "that are missing from that list. Look for work someone offered or was asked "
    "to do, and work said to be needed that nobody took. Leave out anything "
    "turned down, put off, already done, or already noted in other words. Use an "
    'empty list when nothing is missing. "owner" is the speaker label of the '
    'person who will do it, or "" when nobody took it.'
)


def check(text: str) -> dict[str, Any]:
    """The app's answer, then asked what its to-dos leave out."""
    answer = _asked(text, _with_todo_guidance(UNOWNED_GUIDANCE))
    only = GENERAL.model_copy(
        update={"sections": [s for s in GENERAL.sections if s.key == "todos"]}
    )
    noted = "\n".join(f"- {t['task']} (owner: {t['owner']})" for t in answer["todos"])
    prompt = (
        f"Meeting transcript:\n<transcript>\n{text}\n</transcript>\n\n"
        + MISSING.format(noted=noted or "- none")
    )
    answer["todos"] += ask(summarization._SYSTEM, prompt, only)["todos"]
    return answer


R1 = (
    "\n- Work that someone says has to be done is a to-do even when nobody takes "
    'it on. List it with the to-dos and leave its owner as "", not as a risk or an '
    "open question. Raising it, or putting off the choice of who does it, doesn't "
    "make someone its owner."
)
R2 = (
    '\n- An "I\'ll ..." is a to-do even when it is small or follows a decision, '
    "such as writing something down or telling someone."
)
R3 = "\n- Agreeing not to do something, or not yet, is a decision."


def r1(text: str) -> dict[str, Any]:
    return _asked(text, GENERAL, summarization._SYSTEM + R1)


def r12(text: str) -> dict[str, Any]:
    return _asked(text, GENERAL, summarization._SYSTEM + R1 + R2)


def r123(text: str) -> dict[str, Any]:
    return _asked(text, GENERAL, summarization._SYSTEM + R1 + R2 + R3)


def r123_unowned(text: str) -> dict[str, Any]:
    template = _with_todo_guidance(UNOWNED_GUIDANCE)
    return _asked(text, template, summarization._SYSTEM + R1 + R2 + R3)


def r12_unowned(text: str) -> dict[str, Any]:
    template = _with_todo_guidance(UNOWNED_GUIDANCE)
    return _asked(text, template, summarization._SYSTEM + R1 + R2)


VARIANTS: dict[str, Callable[[str], dict[str, Any]]] = {
    "r12_unowned": r12_unowned,
    "r1": r1,
    "r12": r12,
    "r123": r123,
    "r123_unowned": r123_unowned,
    "unowned": unowned,
    "rule": rule,
    "last": last,
    "last_unowned": last_unowned,
    "check": check,
    "app": app,
    "guidance": guidance,
    "second_pass": second_pass,
}


def segments(meeting: Meeting) -> list[TranscriptSegment]:
    result = []
    for i, line in enumerate(meeting.lines):
        number, text = line.split(": ", 1)
        result.append(
            TranscriptSegment(
                start=i * 5, end=i * 5 + 4, speaker=f"Speaker {number}", text=text
            )
        )
    return result


def found(words: list[list[str]], line: str) -> bool:
    line = line.lower()
    return all(any(word in line for word in group) for group in words)


def score(meeting: Meeting, sections: list[SummarySection]) -> dict[str, Any]:
    by_title = {s.title: s for s in sections}
    todos = by_title["To-dos"].todos
    decisions = by_title["Decisions"].items
    unmatched = list(todos)
    missed, wrong_owner = [], []
    for expected in meeting.todos:
        matches = [t for t in unmatched if found(expected.words, t.task)]
        if not matches:
            missed.append(expected.words[0][0])
            continue
        best = next(
            (t for t in matches if (t.owner or "") == expected.owner), matches[0]
        )
        unmatched.remove(best)
        if (best.owner or "") != expected.owner:
            wrong_owner.append(f"{best.task} -> {best.owner or 'nobody'}")
    traps = [
        line
        for line in decisions
        if any(found(trap, line) for trap in meeting.decision_traps)
    ] + [
        t.task for t in todos if any(found(trap, t.task) for trap in meeting.todo_traps)
    ]
    return {
        "todos_found": len(meeting.todos) - len(missed),
        "todos_expected": len(meeting.todos),
        "owners_right": len(meeting.todos) - len(missed) - len(wrong_owner),
        "decisions_found": sum(
            any(found(d, line) for line in decisions) for d in meeting.decisions
        ),
        "decisions_expected": len(meeting.decisions),
        "extra_todos": [t.task for t in unmatched],
        "missed": missed,
        "wrong_owner": wrong_owner,
        "traps": traps,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--variants", default=",".join(VARIANTS))
    parser.add_argument("--group", choices=["dev", "test", "all"], default="all")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", default="evals/results.json")
    args = parser.parse_args()
    meetings = [m for m in MEETINGS if args.group in (m.group, "all")]
    rows: list[dict[str, Any]] = []
    with local_model.session(LOCAL_SUMMARY_MODEL):
        for name in args.variants.split(","):
            for meeting in meetings:
                text = clean_transcript(segments(meeting))
                for run in range(args.runs):
                    started = time.monotonic()
                    try:
                        answer, error = VARIANTS[name](text), None
                    except LLMError as exc:
                        answer, error = {}, str(exc)
                    seconds = round(time.monotonic() - started, 1)
                    sections = summarization._sections(GENERAL, answer, text.lower())
                    row: dict[str, Any] = {
                        "variant": name,
                        "meeting": meeting.id,
                        "run": run,
                        "seconds": seconds,
                        "error": error,
                        **score(meeting, sections),
                        "sections": [s.model_dump() for s in sections],
                    }
                    rows.append(row)
                    print(
                        f"{name:12} {meeting.id:9} {seconds:6}s  "
                        f"to-dos {row['todos_found']}/{row['todos_expected']} "
                        f"owners {row['owners_right']} "
                        f"decisions {row['decisions_found']}/{row['decisions_expected']} "
                        f"extra {len(row['extra_todos'])} traps {len(row['traps'])}"
                        + (f"  FAILED: {error}" if error else ""),
                        flush=True,
                    )
                    with open(args.out, "w") as file:
                        json.dump(rows, file, indent=1)
    for name in args.variants.split(","):
        mine = [r for r in rows if r["variant"] == name]

        def total(key: str, mine: list[dict[str, Any]] = mine) -> int:
            return sum(
                len(r[key]) if isinstance(r[key], list) else r[key] for r in mine
            )

        print(
            f"\n{name}: to-dos {total('todos_found')}/{total('todos_expected')}, "
            f"owners {total('owners_right')}, "
            f"decisions {total('decisions_found')}/{total('decisions_expected')}, "
            f"extra {total('extra_todos')}, traps {total('traps')}, "
            f"failed {sum(bool(r['error']) for r in mine)}, "
            f"average {sum(r['seconds'] for r in mine) / len(mine):.0f}s"
        )


if __name__ == "__main__":
    main()
