import pytest

from app.models import TranscriptResult, TranscriptSegment
from app.summary_import import external_prompt, parse_summary
from app.summary_templates import TEMPLATES

BY_ID = {t.id: t for t in TEMPLATES}
GENERAL = BY_ID["general"]
SPEAKERS = ["Priya", "Speaker 2"]


def parse(text: str, template=GENERAL):
    imported = parse_summary(text, template, SPEAKERS)
    return imported, {s.title: s for s in imported.sections}


def todos(section):
    return [(t.task, t.owner, t.due) for t in section.todos]


def test_reads_the_layout_it_asks_for():
    imported, sections = parse(
        """Here's your summary:

```markdown
# Launch date and partner emails

## Summary
The launch **moved** to 31 March.

## Decisions
- Launch on 31 March

## To-dos
- [ ] Email partners (owner: priya, due: Friday, 5 June)
- [ ] Book a room (owner: not said)
- [x] send the slides (owner: You)

## Open questions
None
```

Let me know if you want it shorter."""
    )
    assert imported.title == "Launch date and partner emails"
    assert list(sections) == ["Summary", "Decisions", "To-dos", "Open questions"]
    assert sections["Summary"].text == "The launch moved to 31 March."
    assert sections["Decisions"].items == ["Launch on 31 March"]
    assert todos(sections["To-dos"]) == [
        ("Email partners", "Priya", "Friday, 5 June"),
        ("Book a room", None, None),
        ("Send the slides", "You", None),
    ]
    assert sections["Open questions"].always_show
    assert not sections["Open questions"].items


def test_reads_a_rendered_answer_that_lost_its_markdown():
    _, sections = parse(
        """Summary
We agreed the date.

Action items:
• Priya: email partners
• Speaker 2 – book a room (due Friday)

Key takeaways
1. Budget is fixed"""
    )
    assert sections["Summary"].text == "We agreed the date."
    assert todos(sections["To-dos"]) == [
        ("Email partners", "Priya", None),
        ("Book a room", "Speaker 2", "Friday"),
    ]
    assert sections["Key points"].items == ["Budget is fixed"]


def test_keeps_text_in_any_shape():
    _, sections = parse("We talked about the launch.\nIt moved.\n\nNothing else.")
    assert sections["Summary"].text == "We talked about the launch.\nIt moved.\n\nNothing else."

    _, sections = parse(
        "## Budget\nStill open.\n\n- Ask finance\n  by Monday\n\n**Mood**\nGood."
    )
    assert sections["Budget"].text == "Still open."
    assert sections["Budget"].items == ["Ask finance by Monday"]
    assert sections["Mood"].text == "Good."


def test_reads_tables():
    _, sections = parse(
        """**Action items**
| Action | Owner | Due date |
|---|:---:|---|
| Email partners | Priya | Friday |
| Book a room | TBD | |

## Figures
| Item | Cost |
|---|---|
| Venue | 500 |"""
    )
    assert todos(sections["To-dos"]) == [
        ("Email partners", "Priya", "Friday"),
        ("Book a room", None, None),
    ]
    assert sections["Figures"].items == ["Item: Venue · Cost: 500"]


def test_to_dos_of_a_template_without_the_other_sections():
    _, sections = parse(
        "## Key takeaways\n- A\n\n## Next steps\n- Ship it (soon)\n- Fix bug - Owner: Sam - Due: today",
        BY_ID["one-on-one"],
    )
    assert sections["Key takeaways"].items == ["A"]
    # Brackets that don't name an owner or a date are part of the task.
    assert todos(sections["To-dos"]) == [
        ("Ship it (soon)", None, None),
        ("Fix bug", "Sam", "today"),
    ]


def test_merges_headings_that_mean_the_same():
    _, sections = parse("## Action items\n- One\n\n## Next steps\n- Two")
    assert [t[0] for t in todos(sections["To-dos"])] == ["One", "Two"]


@pytest.mark.parametrize("text", ["", "  \n\n", "```\n```", "## Summary\n"])
def test_nothing_to_read(text):
    assert parse_summary(text, GENERAL, []).sections == []


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_every_templates_prompt_asks_for_headings_it_can_read(template):
    transcript = TranscriptResult(
        recording_id="a",
        segments=[TranscriptSegment(start=0, end=1, speaker="Priya", text="Hello.")],
    )
    prompt = external_prompt(template, transcript, "Ask about budget")
    assert "Priya: Hello." in prompt and "Ask about budget" in prompt
    layout = prompt.split("nothing to report.\n\n")[1]
    headings = [x.removeprefix("## ") for x in layout.split("\n") if x.startswith("## ")]
    assert headings == [s.title for s in template.sections]
    filled = "\n".join(f"## {h}\n- something" for h in headings)
    read = parse_summary(filled, template, [])
    assert [(s.title, s.kind) for s in read.sections] == [
        (s.title, s.kind) for s in template.sections
    ]
