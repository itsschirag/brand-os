"""The shape of a Brand Core. Unknown or malformed data is rejected."""
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from .color import normalize

Status = Literal["locked", "flexible", "experimental"]
Use = Literal["text", "large_text", "ui"]

# Control characters (C0, DEL, C1 including NEL), and Unicode line separators and bidi overrides,
# can rewrite or hide text on a terminal or in a file, so no stored text may contain them.
_UNSAFE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")
_NEWLINE = re.compile(r"[\n\t]")


def _text(value: str) -> str:
    if _UNSAFE.search(value):
        raise ValueError("contains control or invisible formatting characters")
    if not value.strip():
        raise ValueError("must not be empty or only spaces")
    return value


def _line(value: str) -> str:
    if _NEWLINE.search(value):
        raise ValueError("must be a single line")
    return _text(value)


Hex = Annotated[str, AfterValidator(normalize)]
Text = Annotated[str, Field(min_length=1, max_length=4000), AfterValidator(_text)]
Line = Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_line)]  # agent-supplied, shown to approvers
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$", max_length=80)]
Engine = Literal["brand", "ui", "advertising", "product"]
Size = Annotated[str, Field(pattern=r"^[0-9]+x[0-9]+$", max_length=20)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Item(Strict):
    value: Text
    status: Status
    reason: Text


class Color(Item):
    value: Hex
    role: Literal["lead", "support", "neutral", "functional"]


class Pair(Strict):
    """Two brand colors approved for use together."""
    foreground: Slug
    background: Slug
    use: Use


class Competitor(Strict):
    name: Text
    lead_color: Hex


class Core(Strict):
    schema_version: Literal[1]
    id: Slug
    name: Text
    version: str = Field(pattern=r"^\d+\.\d+$")
    strategy: dict[Slug, Item]
    voice: dict[Slug, Item]
    colors: dict[Slug, Color]
    type: dict[Slug, Item]
    pairs: list[Pair] = Field(min_length=1)
    competitors: list[Competitor] = []
    art: dict[Slug, Item] = {}

    @model_validator(mode="after")
    def _complete(self):
        missing = {"audience", "positioning", "promise"} - self.strategy.keys()
        if missing:
            raise ValueError(f"strategy is missing: {', '.join(sorted(missing))}")
        if sum(c.role == "lead" for c in self.colors.values()) != 1:
            raise ValueError("colors needs exactly one color with role 'lead'")
        for p in self.pairs:
            for ref in (p.foreground, p.background):
                if ref not in self.colors:
                    raise ValueError(f"pairs refers to unknown color '{ref}'")
        return self


class Rule(Strict):
    id: Slug
    kind: Literal["design", "psychology"] = "design"
    level: Literal["must_pass", "scored", "advisory"]
    judge: Literal["code", "ai", "human"]
    stages: list[Literal["discover", "define", "express", "launch", "grow", "mature"]] = Field(min_length=1)
    engines: list[Engine] = Field(min_length=1)
    rule: Text
    check: Text
    why: Text | None = None
    applies_when: Text | None = None
    evidence: Literal["standard", "research", "expert_opinion", "house_rule"]
    informed_by: Text
    sources: list[Slug] = []
    conflicts_with: list[Slug] = []


class DesignPair(Strict):
    foreground: Hex
    background: Hex
    use: Use = "text"


class Finding(Strict):
    severity: Literal["error", "warning"]
    rule: Slug
    message: Text


class Proposal(Strict):
    id: Slug
    path: Line
    old_value: Line
    new_value: Line
    reason: Line
    evidence: list[Line] = Field(default=[], max_length=20)
    proposed_by: Line
    created: Line
    base_version: Line | None = None  # the brand version the proposal was made against
    status: Literal["open", "approved", "rejected"] = "open"
    findings: list[Finding] = []


class Decision(Strict):
    """One person's decision: an approval, a rejection or a rollback."""
    proposal: Slug
    outcome: Literal["approved", "rejected", "rolled_back"] = "approved"
    path: Line
    old_value: Line
    new_value: Line
    reason: Line
    evidence: list[Line] = []
    proposed_by: Line | None = None  # as the agent claimed it; not verified
    decided_by: Line  # the terminal's login name; a record, not proof of identity
    date: Line
    version: Line  # the brand version after the decision (unchanged for a rejection)
    core_sha256: str | None = None  # hash of core.yaml as written, to notice later hand edits


class Reference(Strict):
    """A piece of finished work: a path inside the brand folder, or a link."""
    ref: Line
    note: Line


class Pattern(Strict):
    """How the brand looks for one recurring job, such as a social post or a product page."""
    id: Slug
    name: Line
    engine: Engine
    tasks: list[Slug] = Field(min_length=1)
    channels: list[Slug] = Field(min_length=1)
    sizes: list[Size] = []
    status: Status
    reason: Text
    colors: list[Slug] = Field(min_length=1)   # keys in core.colors
    fonts: list[Slug] = Field(min_length=1)    # keys in core.type
    must: list[Text] = []                      # fixed: every piece does this
    free: list[Text] = []                      # where makers may choose
    avoid: list[Text] = []
    approved: list[Reference] = []
    discouraged: list[Reference] = []
    rules: list[Slug] = []                     # rules that matter most for this pattern


class Patterns(Strict):
    schema_version: Literal[1]
    version: str = Field(pattern=r"^\d+\.\d+$")
    patterns: list[Pattern]
