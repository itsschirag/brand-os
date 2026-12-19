"""The shape of a Brand Core. Unknown or malformed data is rejected."""
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from .color import normalize

Status = Literal["locked", "flexible", "experimental"]
Use = Literal["text", "large_text", "ui"]
Hex = Annotated[str, AfterValidator(normalize)]
Text = Annotated[str, Field(min_length=1)]
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
Engine = Literal["brand", "ui", "advertising", "product"]
Size = Annotated[str, Field(pattern=r"^\d+x\d+$")]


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
    path: Text
    old_value: Text
    new_value: Text
    reason: Text
    evidence: list[Text] = []
    proposed_by: Text
    created: Text
    status: Literal["open", "approved", "rejected"] = "open"
    findings: list[Finding] = []


class Decision(Strict):
    proposal: Slug
    path: Text
    old_value: Text
    new_value: Text
    reason: Text
    evidence: list[Text] = []
    decided_by: Text
    date: Text
    version: Text


class Reference(Strict):
    """A piece of finished work: a path inside the brand folder, or a link."""
    ref: Text
    note: Text


class Pattern(Strict):
    """How the brand looks for one recurring job, such as a social post or a product page."""
    id: Slug
    name: Text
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
