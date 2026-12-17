"""Schemas for every message in the studio. All agent output is validated here before it is stored."""
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..models import Line, Slug, Strict, Text

AgentId = Slug
Confidence = Literal["low", "medium", "high"]
Severity = Literal["low", "medium", "high", "critical"]
ClaimKind = Literal["fact", "research", "assumption", "opinion", "prediction", "recommendation"]
IssueKind = Literal["factual", "strategic", "creative", "subjective"]
Resolution = Literal["resolved", "accepted", "rejected_with_justification", "needs_research", "needs_human"]
TaskKind = Literal["create", "review", "respond", "audit", "challenge", "evaluate"]
TaskStatus = Literal["blocked", "ready", "claimed", "done", "failed"]


class AgentSpec(Strict):
    """One agent's specification (studio/agents.yaml)."""
    id: AgentId
    name: Text
    team: Literal["orchestration", "strategy", "creative", "business", "quality"]
    phase: Literal["research", "strategy", "creative", "identity", "audit", "challenge", "evaluate"] | None
    purpose: Text
    responsibilities: list[Text]
    authority: list[Text]
    outside_authority: list[Text]
    inputs: list[Text]
    outputs: list[Text]
    sections: list[Slug]
    tools: list[Slug]
    criteria: list[Text]
    reviews: list[Slug]
    escalate_when: list[Text]
    done_when: Text


class Dimension(Strict):
    id: Slug
    name: Text
    weight: int = Field(ge=1, le=100)
    criteria: Text
    evidence: Text


class Rubric(Strict):
    anchors: dict[int, Text]
    dimensions: list[Dimension]

    @model_validator(mode="after")
    def _weights(self):
        if sum(d.weight for d in self.dimensions) != 100:
            raise ValueError("rubric weights must add up to 100")
        return self


# --- what agents send ------------------------------------------------------------------------

class Claim(Strict):
    """A statement in a deliverable, labelled so nobody mistakes an assumption for a fact."""
    id: Slug
    section: Slug
    text: Text
    kind: ClaimKind
    evidence: list[Text] = Field(default=[], max_length=20)  # sources, rule ids, or deliverable ids
    confidence: Confidence


class Usage(Strict):
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    seconds: float = Field(default=0, ge=0)


class PaletteColor(Strict):
    value: Text
    role: Literal["lead", "support", "neutral", "functional"]


class PalettePair(Strict):
    foreground: Slug
    background: Slug
    use: Literal["text", "large_text", "ui"] = "text"


class Palette(Strict):
    """The identity's colours in a form Brand OS can check."""
    colors: dict[Slug, PaletteColor]
    pairs: list[PalettePair] = Field(min_length=1)
    fonts: dict[Slug, Text] = {}


class Submission(Strict):
    """A deliverable as an agent submits it."""
    sections: dict[Slug, Text]
    claims: list[Claim] = Field(default=[], max_length=200)
    decisions: dict[Slug, Line] = {}  # key choices, e.g. price_tier: premium; compared across agents
    palette: Palette | None = None
    art: dict[Literal["medium", "style"], Slug] = {}
    scores: list["DimensionScore"] = Field(default=[], max_length=10)  # the Independent Evaluator's rubric scores
    usage: Usage = Usage()


class Criticism(Strict):
    id: Slug = "c0"
    target: Line  # a section name or claim id in the deliverable under review
    category: Literal["correct", "incorrect", "missing", "contradictory", "unsupported", "improve"]
    issue: Text
    severity: Severity
    kind: IssueKind
    evidence: list[Text] = Field(default=[], max_length=20)


class DimensionScore(Strict):
    dimension: Slug
    score: int = Field(ge=0, le=10)
    confidence: Confidence
    rationale: Text
    evidence: list[Text] = Field(default=[], max_length=20)


Submission.model_rebuild()


class ReviewSubmission(Strict):
    criticisms: list[Criticism] = Field(default=[], max_length=100)
    scores: list[DimensionScore] = Field(default=[], max_length=10)
    summary: Text
    usage: Usage = Usage()


class Reply(Strict):
    criticism: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*:c[0-9]+$", max_length=200)]  # "<review id>:<criticism id>"
    action: Literal["accept", "reject", "partial"]
    justification: Text
    evidence: list[Text] = Field(default=[], max_length=20)


class ResponseSubmission(Strict):
    replies: list[Reply]
    revision: Submission | None = None  # the revised deliverable; the original is kept
    unresolved: list[Text] = []
    usage: Usage = Usage()


# --- what the engine stores ------------------------------------------------------------------

class Task(Strict):
    id: Line
    run: Slug
    kind: TaskKind
    agent: AgentId
    target: Line | None = None  # deliverable id under review or response
    round: int = 1
    depends_on: list[Line] = []
    status: TaskStatus = "blocked"
    claimed_by: AgentId | None = None
    token: str | None = None
    lease_until: Line | None = None
    attempts: int = 0
    result: Line | None = None  # id of what the task produced
    note: Line | None = None


class Deliverable(Strict):
    id: Line  # "<agent>-v<n>"
    run: Slug
    agent: AgentId
    task: Line
    version: int = Field(ge=1)
    previous: Line | None = None
    created: Line
    content: Submission
    flags: list[Text] = []  # problems the engine found (unsupported claims, failed checks)


class Review(Strict):
    id: Line
    run: Slug
    task: Line
    reviewer: AgentId
    deliverable: Line
    round: int
    created: Line
    content: ReviewSubmission
    flags: list[Text] = []


class Response(Strict):
    id: Line
    run: Slug
    task: Line
    agent: AgentId
    deliverable: Line
    revised_to: Line | None = None
    created: Line
    content: ResponseSubmission
    flags: list[Text] = []


class Disagreement(Strict):
    id: Line
    run: Slug
    kind: IssueKind | Literal["process"]
    trigger: Literal["score_gap", "rejected_criticism", "contradiction", "unsupported_claim", "locked_value",
                     "accessibility", "cultural", "unresolved_after_rounds", "unjustified_agreement", "task_failed",
                     "scoring_inconsistency", "escalated"]
    summary: Text
    parties: list[AgentId] = []
    positions: list[Text] = []
    evidence: list[Text] = []
    refs: list[Line] = []
    status: Literal["open"] | Resolution = "open"
    resolution_note: Text | None = None
    resolved_by: Line | None = None


class Approval(Strict):
    """A person's decision on an item that needed one, recorded from the terminal only."""
    run: Slug
    item: Line
    decision: Literal["approve", "reject"]
    note: Line
    decided_by: Line
    date: Line


class RunConfig(Strict):
    scope: Literal["check", "focused", "complex", "full"]
    agents: list[AgentId]
    max_rounds: int = Field(default=2, ge=1, le=5)
    lease_minutes: int = Field(default=30, ge=1, le=600)
    max_attempts: int = Field(default=3, ge=1, le=10)
    budget_tokens: int | None = Field(default=None, ge=1)


class Run(Strict):
    id: Slug
    title: Line
    brief: Text
    brand: Slug | None = None
    created: Line
    config: RunConfig
    status: Literal["running", "finished"] = "running"
