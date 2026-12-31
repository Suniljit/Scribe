"""What each kind of meeting summary contains. A template is a list of
sections, and both the prompt and the JSON schema the model must fill are
built from it, so adding a template needs no other change."""

from typing import Literal

from pydantic import BaseModel


class TemplateSection(BaseModel):
    key: str
    title: str
    kind: Literal["text", "list", "todos"]
    guidance: str
    # Shown even when empty, because "none" is worth knowing.
    always_show: bool = False


class SummaryTemplate(BaseModel):
    id: str
    name: str
    description: str
    sections: list[TemplateSection]


# Asked for with every template, after its sections, once the model has worked
# out what the meeting was about.
TITLE_KEY = "title"
TITLE_GUIDANCE = (
    "A name for this meeting that tells it apart from others in a list: its main "
    "topic in 3 to 7 words, in sentence case. No date, no speaker labels such as "
    '"Speaker 1", and not a generic name such as "Team meeting".'
)

_TODOS = TemplateSection(
    key="todos",
    title="To-dos",
    kind="todos",
    guidance=(
        "Every action someone agreed to do or was asked to do. Someone saying "
        "\"I'll do X\" owns X, so use their speaker label as owner. Include work "
        "the group said must be done but nobody took on."
    ),
    always_show=True,
)
_DECISIONS = TemplateSection(
    key="decisions",
    title="Decisions",
    kind="list",
    guidance=(
        "Only what the group settled on, with the reason if given. A suggestion "
        "nobody confirmed is not a decision."
    ),
    always_show=True,
)
_OPEN_QUESTIONS = TemplateSection(
    key="open_questions",
    title="Open questions",
    kind="list",
    guidance="Raised and left unresolved, or explicitly put off.",
)
_RISKS = TemplateSection(
    key="risks",
    title="Risks and blockers",
    kind="list",
    guidance="Anything said to threaten or hold up the work, and its impact.",
)


def _overview(guidance: str) -> TemplateSection:
    return TemplateSection(
        key="overview",
        title="Summary",
        kind="text",
        guidance=guidance,
        always_show=True,
    )


TEMPLATES = [
    SummaryTemplate(
        id="general",
        name="General",
        description="Works for most meetings",
        sections=[
            _overview(
                "2 to 5 sentences: what it was about, where it landed, what happens next."
            ),
            _DECISIONS,
            _TODOS,
            TemplateSection(
                key="key_points",
                title="Key points",
                kind="list",
                guidance="What matters about each topic, including figures and dates.",
            ),
            _OPEN_QUESTIONS,
            _RISKS,
        ],
    ),
    SummaryTemplate(
        id="one-on-one",
        name="1:1",
        description="Progress, feedback and support",
        sections=[
            _overview("2 to 3 sentences on the main themes."),
            TemplateSection(
                key="updates",
                title="Updates",
                kind="list",
                guidance="Progress and news shared by either person.",
            ),
            TemplateSection(
                key="feedback",
                title="Feedback",
                kind="list",
                guidance="Feedback given, and who gave it to whom.",
            ),
            TemplateSection(
                key="support",
                title="Challenges and support needed",
                kind="list",
                guidance="What is difficult, and any help asked for.",
            ),
            TemplateSection(
                key="growth",
                title="Goals and growth",
                kind="list",
                guidance="Career, learning and goals.",
            ),
            _TODOS,
        ],
    ),
    SummaryTemplate(
        id="standup",
        name="Stand-up",
        description="Done, next and blocked, by person",
        sections=[
            _overview("1 to 2 sentences on overall status."),
            TemplateSection(
                key="done",
                title="Done",
                kind="list",
                guidance='Finished work, each starting with the person, as in "Speaker 1: ...".',
            ),
            TemplateSection(
                key="next",
                title="Next",
                kind="list",
                guidance="Planned work, each starting with the person.",
            ),
            TemplateSection(
                key="blockers",
                title="Blockers",
                kind="list",
                guidance="What is stuck, who is stuck and what they need.",
                always_show=True,
            ),
            _TODOS,
        ],
    ),
    SummaryTemplate(
        id="client-call",
        name="Client call",
        description="Needs, concerns and commitments",
        sections=[
            _overview("2 to 4 sentences: purpose, outcome and next step."),
            TemplateSection(
                key="needs",
                title="Client needs",
                kind="list",
                guidance="Goals, problems and requirements the client described.",
            ),
            TemplateSection(
                key="concerns",
                title="Concerns",
                kind="list",
                guidance="Objections or worries, and how each was answered.",
            ),
            TemplateSection(
                key="commercials",
                title="Budget and timeline",
                kind="list",
                guidance="Prices, budget, dates and who decides, exactly as stated.",
            ),
            _DECISIONS,
            _TODOS,
            _OPEN_QUESTIONS,
        ],
    ),
    SummaryTemplate(
        id="interview",
        name="Interview",
        description="Answers and evidence, without a verdict",
        sections=[
            _overview(
                "2 to 4 sentences on the background and topics covered. Give no hiring verdict."
            ),
            TemplateSection(
                key="experience",
                title="Experience discussed",
                kind="list",
                guidance="Roles, projects and results the candidate described.",
            ),
            TemplateSection(
                key="answers",
                title="Notable answers",
                kind="list",
                guidance="The question's topic and the substance of the answer.",
            ),
            TemplateSection(
                key="candidate_questions",
                title="Candidate's questions",
                kind="list",
                guidance="What the candidate asked, and the reply.",
            ),
            _TODOS,
        ],
    ),
]

# Added to a template when the user flagged moments during the meeting.
_MARKED = TemplateSection(
    key="marked",
    title="Marked moments",
    kind="list",
    guidance=(
        "One short sentence for each moment in <marked>, in order: what was said "
        "or settled then."
    ),
)


def with_marked_moments(template: SummaryTemplate) -> SummaryTemplate:
    return template.model_copy(update={"sections": [*template.sections, _MARKED]})


_BY_ID = {template.id: template for template in TEMPLATES}


def get_template(template_id: str) -> SummaryTemplate | None:
    return _BY_ID.get(template_id)


def output_schema(template: SummaryTemplate) -> dict:
    """Every field is required and "" stands for unknown, because that subset
    of JSON Schema is accepted by every provider's strict mode."""

    def obj(properties: dict) -> dict:
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }

    string = {"type": "string"}
    kinds = {
        "text": string,
        "list": {"type": "array", "items": string},
        "todos": {
            "type": "array",
            "items": obj({"task": string, "owner": string, "due": string}),
        },
    }
    sections = {section.key: kinds[section.kind] for section in template.sections}
    return obj({**sections, TITLE_KEY: string})
