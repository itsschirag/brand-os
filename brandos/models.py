"""The shape of every file Brand OS reads: brand cores, sub-brands, patterns, proposals, decisions, rules,
brandos.toml and company.yaml. Unknown or malformed data is rejected.

This module is the one schema (ADR-002). It holds shapes and closed vocabularies only: no file access.
"""
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from .color import normalize

SCHEMA_VERSION = 1  # the file format version this program writes (FR-P0-14)
Status = Literal["locked", "flexible", "experimental"]
# Inheritance strictness, weakest first: a sub-brand item takes the strictest status in its chain (FR-P0-09, ADR-004).
STATUS_ORDER: tuple[Status, ...] = ("experimental", "flexible", "locked")
MAX_EXTENDS_DEPTH = 3  # most ancestors a sub-brand may have (FR-P0-08). // OQ-P0-06 assumption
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
    """A complete brand: the core.yaml of a main brand, or the resolved read-time view of a sub-brand.

    `extends` is never read from input: a core.yaml with an `extends` key is a SubBrand, and validating it as a Core
    is an error. The resolver sets it on the resolved view only, with model_copy(update={"extends": parent}). It is
    never written to disk (exclude=True), so dumping a Core can never turn a main brand into a sub-brand, or add
    `extends: null` to an existing file (BR-P0-03). A resolved view is never written back: store write paths start
    from Store.own() (FR-P0-08, ADR-004).
    """
    schema_version: Literal[1]
    id: Slug
    name: Text
    version: str = Field(pattern=r"^\d+\.\d+$")
    extends: Slug | None = Field(default=None, exclude=True)
    strategy: dict[Slug, Item]
    voice: dict[Slug, Item]
    colors: dict[Slug, Color]
    type: dict[Slug, Item]
    pairs: list[Pair] = Field(min_length=1)
    competitors: list[Competitor] = []
    art: dict[Slug, Item] = {}

    @model_validator(mode="before")
    @classmethod
    def _no_extends_on_input(cls, data):
        if isinstance(data, dict) and "extends" in data:
            raise ValueError("a core.yaml with 'extends' is a sub-brand, not a complete brand")
        return data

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


class SubBrand(Strict):
    """The core.yaml of a sub-brand on disk: its parent and only what differs from it (FR-P0-08, ADR-004).

    Dict sections overlay the parent per key, the child's item replacing the parent's item whole. List sections
    (pairs, competitors) replace the parent's list when set and inherit it when absent. // OQ-P0-04, OQ-P0-08 assumption
    A file with an `extends` key is read as a SubBrand, any other core.yaml as a Core. The resolved view is a Core.
    Write it with model_dump(exclude_defaults=True) so absent sections stay absent.
    """
    schema_version: Literal[1]
    id: Slug
    name: Text
    version: str = Field(pattern=r"^\d+\.\d+$")
    extends: Slug
    strategy: dict[Slug, Item] = {}
    voice: dict[Slug, Item] = {}
    colors: dict[Slug, Color] = {}
    type: dict[Slug, Item] = {}
    art: dict[Slug, Item] = {}
    pairs: list[Pair] | None = None
    competitors: list[Competitor] | None = None

    @model_validator(mode="after")
    def _not_itself(self):
        if self.extends == self.id:
            raise ValueError(f"brand '{self.id}' cannot extend itself")
        return self


class BrandRef(Strict):
    """One brand in a resolved view's lineage: which brand and which of its versions was read (FR-P0-10)."""
    id: Slug
    version: str = Field(pattern=r"^\d+\.\d+$")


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


# --- company level: brandos.toml and company.yaml (FR-P0-03, FR-P0-05, ADR-002) -----------------------------

class ContrastLimits(Strict):
    """Minimum contrast ratio per use. Defaults are WCAG 2.2 AA, the same values as checks.MIN_CONTRAST."""
    text: float = Field(default=4.5, ge=1, le=21)
    large_text: float = Field(default=3.0, ge=1, le=21)
    ui: float = Field(default=3.0, ge=1, le=21)


class Thresholds(Strict):
    """Check thresholds on the 0-100 OKLab scale. Defaults equal checks.MIN_CVD_DISTANCE and MIN_COMPETITOR_DISTANCE."""
    contrast: ContrastLimits = ContrastLimits()
    cvd_distance: float = Field(default=8.0, ge=0, le=100)
    rival_distance: float = Field(default=10.0, ge=0, le=100)


class RuleSettings(Strict):
    """[rules] in brandos.toml: rule ids turned off, and the company's own rule folders, relative to the company root."""
    off: list[Slug] = []
    folders: list[Line] = []


class Reviewer(Strict):
    """[reviewer] in brandos.toml. Only 'none' exists in this wave (FR-P0-03)."""
    ai: Literal["none"] = "none"


class Config(Strict):
    """brandos.toml at the company root (FR-P0-03). Unknown keys are errors. Config() is today's behaviour exactly,
    which is what a missing file means (BR-P0-03). Unknown rule ids in rules.off are checked by config.py against
    the loaded rules, since the schema cannot see them."""
    schema_version: Literal[1] = 1
    rules: RuleSettings = RuleSettings()
    thresholds: Thresholds = Thresholds()
    reviewer: Reviewer = Reviewer()


# Recorded, not enforced, in this wave (FR-P0-05). // OQ-P0-03 assumption
Role = Literal["founder", "creative-director", "brand-manager", "designer", "agency", "ai-agent"]
PersonType = Literal["in-house", "freelance", "agency"]


class Person(Strict):
    """One person in company.yaml. Brand ids are checked against the brands folder by config.py (FR-P0-05)."""
    id: Slug
    name: Line
    role: Role
    type: PersonType | None = None
    brands: list[Slug] = []
    projects: list[Slug] = []


class Company(Strict):
    """company.yaml at the company root (FR-P0-05). Written only by store.py (BR-P0-04, ADR-006)."""
    schema_version: Literal[1]
    name: Line
    people: list[Person] = []

    @model_validator(mode="after")
    def _unique_people(self):
        seen: set[str] = set()
        for p in self.people:
            if p.id in seen:
                raise ValueError(f"people has the id '{p.id}' twice")
            seen.add(p.id)
        return self
