"""The shape of every file Brand OS reads: brand cores, sub-brands, patterns, proposals, decisions, rules,
brandos.toml and company.yaml. Unknown or malformed data is rejected.

This module is the one schema (ADR-002). It holds shapes and closed vocabularies only: no file access.
"""
import ipaddress
import re
import unicodedata
from datetime import date
from typing import Annotated, Literal, get_args
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Discriminator, Field, Tag, model_validator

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
    # A change set's changes with their old values; absent (None, so never dumped) for a single path (ADR-007).
    changes: "list[Change] | None" = None

    @model_validator(mode="after")
    def _change_set_shape(self):
        """path "+" exactly when changes is a non-empty list (ADR-007, CR-7 Amendment 1)."""
        if self.changes is not None and not self.changes:
            raise ValueError("changes, when present, lists at least one change")
        if (self.path == CHANGE_SET_PATH) != bool(self.changes):
            raise ValueError(f"path '{CHANGE_SET_PATH}' goes with a list of changes, and a list of changes with path "
                             f"'{CHANGE_SET_PATH}'")
        return self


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


# --- Phase 0.5: shared field types (ADR-009) --------------------------------------------------------------

_LOOPBACK_NAMES = {"localhost", "localhost.localdomain"}


def _http_url(value: str) -> str:
    """An http or https link to a public host. Refused: any other scheme (file:, javascript:, data:), spaces,
    backslashes, control or invisible formatting characters, a user name or password, a port outside 1-65535, and
    the local hosts localhost, 127.0.0.0/8, ::1 and 0.0.0.0 (CR-7 Amendment 1)."""
    if _UNSAFE.search(value) or any(c.isspace() or unicodedata.category(c) in ("Cc", "Cf") for c in value):
        raise ValueError("must be a link without spaces, control or invisible formatting characters")
    if "\\" in value:
        raise ValueError("must not contain a backslash")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("must be an http:// or https:// link with a host")
    if "@" in parts.netloc:
        raise ValueError("must not carry a user name or password")
    try:
        port = parts.port
    except ValueError:
        port = -1
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("must use a port from 1 to 65535")
    host = parts.hostname.rstrip(".")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if host in _LOOPBACK_NAMES or (ip is not None and (ip.is_loopback or ip.is_unspecified)):
        raise ValueError("must not point at this computer (localhost, 127.0.0.0/8, ::1, 0.0.0.0)")
    return value


def _day(value: str) -> str:
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError("must be a real date written YYYY-MM-DD") from None
    return value


Url = Annotated[str, Field(min_length=10, max_length=2000), AfterValidator(_http_url)]
Day = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$"), AfterValidator(_day)]
_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")


def FileName(types: tuple[str, ...]):  # noqa: N802 - a type factory, used like a type
    """A plain file name inside the record's own folder: no folder part, no '..', no leading dot, and one of the
    given extensions (lower case). The store copies a person's file in under this name (ADR-009)."""
    def check(value: str) -> str:
        if not _FILE.fullmatch(value) or ".." in value:
            raise ValueError("must be a plain file name (letters, digits, '.', '_' and '-', no folders)")
        if value.rsplit(".", 1)[-1] not in types or "." not in value:
            raise ValueError(f"must end in one of: {', '.join('.' + t for t in types)}")
        return value
    return Annotated[str, AfterValidator(check)]


# --- Phase 0.5: change sets (FR-BB-09, ADR-007, ADR-008) --------------------------------------------------

ITEM_SECTIONS = ("strategy", "voice", "colors", "type", "art")  # sections whose keys a change sets, adds or removes
NAME_PATH = "name"            # the brand's name: settable only in a change set (FR-BB-03)
CHANGE_SET_PATH = "+"         # Decision.path and ChangeSet.path of a change set; its paths are in `changes`
MAX_CHANGES = 60              # most changes in one set: a full palette, pairs and type fit comfortably
_ITEM_PATH = re.compile(rf"^({'|'.join(ITEM_SECTIONS)})\.[a-z][a-z0-9_-]*$")
Evidence = Annotated[list[Line], Field(max_length=20)]


def _item_path(value: str) -> str:
    if not _ITEM_PATH.fullmatch(value) or len(value) > 120:
        raise ValueError(f"'{value}' is not an item path such as colors.lead; sections: {', '.join(ITEM_SECTIONS)}")
    return value


def _set_path(value: str) -> str:
    return value if value == NAME_PATH else _item_path(value)


ItemPath = Annotated[str, AfterValidator(_item_path)]
SetPath = Annotated[str, AfterValidator(_set_path)]


class SetValue(Strict):
    """Change one value: an item's value at 'section.key', exactly as propose_change does (the item keeps its status
    and role), or the brand's name at 'name'. A locked item needs evidence on this change (OQ-BB-04). `reason`, when
    given, replaces the item's reason (CR-9); the old reason is not stored, a rollback restores it from history."""
    op: Literal["set"]
    path: SetPath
    value: Text
    reason: Text | None = None  # the item's new reason; None keeps the current one. Not allowed on path 'name' (CR-9)
    old: Text | None = None  # the value when proposed, filled by the store and compared again at approval
    evidence: Evidence = []

    @model_validator(mode="after")
    def _no_reason_on_name(self):
        if self.reason is not None and self.path == NAME_PATH:
            raise ValueError("the name has no reason to set")
        return self


class AddItem(Strict):
    """Add a key the resolved brand does not have: a Color under colors, an Item in any other section."""
    op: Literal["add"]
    path: ItemPath
    item: Color | Item
    evidence: Evidence = []

    @model_validator(mode="after")
    def _color_under_colors(self):
        if self.path.startswith("colors.") != isinstance(self.item, Color):
            raise ValueError("a color (with a role) is added under colors, an item without a role anywhere else")
        return self


class RemoveItem(Strict):
    """Remove a key from the brand's own record. A sub-brand cannot remove a key only its parent holds (OQ-P0-08)."""
    op: Literal["remove"]
    path: ItemPath
    old: Color | Item | None = None  # the removed item, filled by the store
    evidence: Evidence = []

    @model_validator(mode="after")
    def _old_matches_section(self):
        if self.old is not None and self.path.startswith("colors.") != isinstance(self.old, Color):
            raise ValueError("the removed item is a color (with a role) under colors, an item without a role elsewhere")
        return self


class ReplacePairs(Strict):
    """Replace the brand's pairs list whole (on a sub-brand: the child's own list, which replaces the parent's)."""
    op: Literal["replace"]
    path: Literal["pairs"]
    value: list[Pair] = Field(min_length=1)
    old: list[Pair] | None = None


class ReplaceCompetitors(Strict):
    """Replace the brand's competitors list whole (the colour check's source, FR-BB-11)."""
    op: Literal["replace"]
    path: Literal["competitors"]
    value: list[Competitor] = Field(max_length=50)
    old: list[Competitor] | None = None


def _change_tag(value) -> str | None:
    get = value.get if isinstance(value, dict) else lambda k: getattr(value, k, None)
    op = get("op")
    return f"replace-{get('path')}" if op == "replace" else op


Change = Annotated[
    Annotated[SetValue, Tag("set")] | Annotated[AddItem, Tag("add")] | Annotated[RemoveItem, Tag("remove")]
    | Annotated[ReplacePairs, Tag("replace-pairs")] | Annotated[ReplaceCompetitors, Tag("replace-competitors")],
    Discriminator(_change_tag, custom_error_type="change",
                  custom_error_message="a change needs op set, add or remove, or op replace with path pairs or competitors"),
]


def change_summary(changes: list) -> str:
    """One line naming every change, such as '3 changes: set colors.lead, remove colors.glow, replace pairs'.
    Decision.new_value of a change set (ADR-007); cut to fit a Line."""
    head = f"{len(changes)} change{'' if len(changes) == 1 else 's'}: "
    text = head + ", ".join(f"{c.op} {c.path}" for c in changes)
    return text if len(text) <= 500 else text[:496] + " ..."


class ChangeSet(Strict):
    """Several changes proposed, approved, rejected and rolled back as one decision (FR-BB-09, ADR-007, ADR-008).

    Stored in proposals/ as p<n>.yaml in the same id sequence as Proposal and told apart by `kind`: a proposal file
    with a `kind` key is a ChangeSet, any other a Proposal. Written with model_dump(exclude_none=True). The
    properties path, old_value and new_value let readers that only know Proposal show it as one line.
    """
    kind: Literal["change_set"]
    id: str = Field(pattern=r"^p\d+$", max_length=12)  # p<n>, the proposals' sequence; never "rollback"
    changes: list[Change] = Field(min_length=1, max_length=MAX_CHANGES)
    reason: Line
    evidence: Evidence = []  # context for the person; a locked change needs its own (OQ-BB-04)
    proposed_by: Line
    created: Line
    base_version: Line  # the brand version the set was made against
    status: Literal["open", "approved", "rejected"] = "open"
    findings: list[Finding] = []

    @model_validator(mode="after")
    def _one_change_per_path(self):
        seen: set[str] = set()
        for c in self.changes:
            if c.path in seen:
                raise ValueError(f"'{c.path}' is changed twice; one change per path")
            seen.add(c.path)
        return self

    @property
    def path(self) -> str:
        return CHANGE_SET_PATH

    @property
    def old_value(self) -> str:
        return self.base_version

    @property
    def new_value(self) -> str:
        return change_summary(self.changes)


AnyProposal = Proposal | ChangeSet  # what Store.proposals() returns from Phase 0.5 on
Decision.model_rebuild()


# --- Phase 0.5: rival reference sets (FR-BB-11, FR-BB-12, ADR-009) ----------------------------------------

RIVAL_FILE_TYPES = ("png", "jpg", "jpeg", "webp", "gif", "svg", "pdf")
LOGO_FILE_TYPES = ("svg", "png")
MAX_ASSET_BYTES = 20 * 1024 * 1024  # the largest file the store copies into a brand folder
ExampleKind = Literal["ad", "page", "post", "packaging", "other"]


class RivalExample(Strict):
    """One piece of a rival's real work: a file kept beside rival.yaml, or a link (http/https only). Evidence for
    review, never a template (BR-BB-04). Added by a person (OQ-BB-03)."""
    file: FileName(RIVAL_FILE_TYPES) | None = None
    link: Url | None = None
    kind: ExampleKind
    source: Url      # where the person found it
    seen: Day        # when they saw it there
    added_by: Line
    note: Line | None = None

    @model_validator(mode="after")
    def _file_or_link(self):
        if (self.file is None) == (self.link is None):
            raise ValueError("an example is either a file or a link")
        return self


class Rival(Strict):
    """brands/<id>/rivals/<rival-id>/rival.yaml (FR-BB-11). core.competitors stays the colour check's source."""
    schema_version: Literal[1]
    id: Slug
    name: Line
    lead_color: Hex
    site: Url | None = None
    positioning: Text | None = None  # in the rival's own words
    notes: Text | None = None
    examples: list[RivalExample] = []

    @model_validator(mode="after")
    def _unique_files(self):
        files = [e.file for e in self.examples if e.file]
        if len(files) != len(set(files)):
            raise ValueError("two examples name the same file")
        return self


# --- Phase 0.5: logo (FR-BB-07, ADR-009) -------------------------------------------------------------------

LogoKind = Literal["full-color", "one-color", "reversed"]
REQUIRED_LOGO_KINDS: tuple[str, ...] = get_args(LogoKind)  # each needs at least one version (check_logo)


class LogoVersion(Strict):
    """One logo file in brands/<id>/logo/."""
    id: Slug
    kind: LogoKind
    file: FileName(LOGO_FILE_TYPES)
    colors: list[Slug] = []           # keys in core.colors this version uses
    background: Slug | None = None    # key in core.colors it is shown on
    note: Line | None = None


class Logo(Strict):
    """brands/<id>/logo/logo.yaml. Sizes stay unset until a person sets them; check_logo reports what is missing."""
    schema_version: Literal[1]
    versions: list[LogoVersion] = []
    min_size_px: int | None = Field(default=None, ge=8, le=4096)
    clear_space: float | None = Field(default=None, gt=0, le=2)  # a fraction of the logo's height

    @model_validator(mode="after")
    def _unique(self):
        for what in ("id", "file"):
            values = [getattr(v, what) for v in self.versions]
            if len(values) != len(set(values)):
                raise ValueError(f"two logo versions have the same {what}")
        return self


# --- Phase 0.5: builder program data (FR-BB-01, FR-BB-06, ADR-010) ----------------------------------------

Step = Literal["strategy", "rivals", "name", "voice", "colors", "type", "art", "logo", "patterns", "book"]
STEP_ORDER: tuple[str, ...] = get_args(Step)  # the order the builder runs (FR-BB-01)
DIALOGUE_STEPS: tuple[str, ...] = ("strategy", "name", "voice", "colors", "type", "logo")  # builder/<step>.yaml
QuestionKind = Literal["text", "one", "many", "color", "list"]


class BuilderQuestion(Strict):
    id: Slug
    ask: Text                     # in plain words
    why: Text
    kind: QuestionKind            # one/many: pick from options; text, color (a hex), list (several lines): free
    options: dict[Slug, Line] = {}
    multi: int | None = Field(default=None, ge=2, le=10)  # most answers for kind many
    fills: Line | None = None     # the core path the answer fills, such as strategy.audience: prefill and confirm

    @model_validator(mode="after")
    def _options_when_closed(self):
        if (self.kind in ("one", "many")) != bool(self.options):
            raise ValueError("options are given exactly when kind is one or many")
        if self.multi is not None and self.kind != "many":
            raise ValueError("multi is only for kind many")
        return self


class BuilderDialogue(Strict):
    """builder/<step>.yaml: the questions for one builder step and the rule ids the step applies (FR-BB-01)."""
    schema_version: Literal[1]
    step: Step
    rules: list[Slug] = Field(min_length=1)
    questions: list[BuilderQuestion] = Field(min_length=1)
    after: Text                   # what the agent does with the answers

    @model_validator(mode="after")
    def _valid(self):
        if self.step not in DIALOGUE_STEPS:
            raise ValueError(f"step '{self.step}' has no builder dialogue; dialogues: {', '.join(DIALOGUE_STEPS)}")
        ids = [q.id for q in self.questions]
        if len(ids) != len(set(ids)):
            raise ValueError("two questions have the same id")
        return self


FontCategory = Literal["serif", "sans", "slab", "mono", "display", "script", "handwriting"]
# SPDX ids accepted as open font licences. Adding one is a CR (ADR-010).
FontLicense = Literal["OFL-1.1", "OFL-1.1-RFN", "OFL-1.1-no-RFN", "Apache-2.0", "MIT", "CC0-1.0"]


class Font(Strict):
    """One family in builder/fonts.yaml. Listed only when a developer read its licence at license_source on
    `checked` (FR-BB-06, ADR-010). Brand OS never says a font is clear to use (BR-BB-03)."""
    family: Line
    category: FontCategory
    voice: list[Slug] = Field(min_length=1)    # voice tags it suits, such as warm or technical
    scripts: list[Slug] = Field(min_length=1)  # writing systems covered, such as latin or cyrillic
    license: FontLicense
    license_source: Url
    checked: Day
    checked_by: Line


class FontCatalog(Strict):
    schema_version: Literal[1]
    fonts: list[Font] = []

    @model_validator(mode="after")
    def _unique_families(self):
        names = [f.family.casefold() for f in self.fonts]
        if len(names) != len(set(names)):
            raise ValueError("a font family is listed twice")
        return self


# --- Phase 2: projects, submissions, decisions, memory and exceptions (FR-P2-01 to FR-P2-21, ADR-012 to ADR-023) --
# Every file below carries schema_version 1 (FR-P2-21). Layout (ADR-012), under a brand's own folder:
#   projects/<project>/project.yaml            Project: a copy of the last history entry's record (ADR-014)
#   projects/<project>/history.yaml            ProjectHistory: append-only (ADR-013)
#   projects/<project>/patterns.yaml           Patterns: extra patterns a person writes (FR-P2-03)
#   projects/<project>/exceptions.yaml         ExceptionLog: append-only (FR-P2-17)
#   projects/<project>/submissions/s<n>/submission.yaml           Submission: written once
#   projects/<project>/submissions/s<n>/r<k>/revision.yaml        Revision: written once, its files beside it
#   projects/<project>/submissions/s<n>/decisions.yaml            SubmissionDecisions: append-only
#   memory/index.yaml                          MemoryIndex: append-only, one entry per final decision (FR-P2-15)

ProjectStatus = Literal["active", "paused", "done"]
ProjectField = Literal["name", "goal", "channels", "lead", "team", "start", "due", "status"]  # what a change may set
SubmissionState = Literal["open", "changes-requested", "approved", "rejected", "withdrawn"]
SubmissionOutcome = Literal["approved", "changes-requested", "rejected", "withdrawn"]  # what a decision records
MemoryOutcome = Literal["approved", "rejected"]  # final decisions that enter memory (FR-P2-15)
FINAL_STATES: tuple[str, ...] = ("approved", "rejected", "withdrawn")  # no action leaves these (FR-P2-09)
SUBMISSION_FILE_TYPES = ("svg", "png", "jpg", "jpeg", "pdf", "webp")
MAX_SUBMISSION_FILES = 20                       # files in one revision (FR-P2-06)
MAX_SUBMISSION_FILE_BYTES = 25 * 1024 * 1024    # one submitted file (FR-P2-06)
MAX_EXCEPTION_DAYS = 365                        # the latest --until, counted from the day it is added (FR-P2-17)
PROJECT_REF = r"^(?P<brand>[a-z][a-z0-9_-]*)/(?P<project>[a-z][a-z0-9_-]*)$"                     # acme/spring
SUBMISSION_REF = r"^(?P<brand>[a-z][a-z0-9_-]*)/(?P<project>[a-z][a-z0-9_-]*)/(?P<submission>s[1-9][0-9]{0,5})$"
# What a person types to confirm a decision: the revision they saw, in full (ADR-017).
REVISION_REF = (r"^(?P<brand>[a-z][a-z0-9_-]*)/(?P<project>[a-z][a-z0-9_-]*)/(?P<submission>s[1-9][0-9]{0,5})"
                r"/(?P<revision>r[1-9][0-9]{0,3})$")
PatternSource = Literal["brand", "project"]  # where a reviewed pattern comes from: the brand's chain or the project

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
SubmissionId = Annotated[str, Field(pattern=r"^s[1-9][0-9]{0,5}$")]   # s1, s2, ... per project (ADR-015)
RevisionId = Annotated[str, Field(pattern=r"^r[1-9][0-9]{0,3}$")]     # r1, r2, ... per submission
ExceptionId = Annotated[str, Field(pattern=r"^e[1-9][0-9]{0,3}$")]    # e1, e2, ... per project
Feedback = Annotated[str, Field(min_length=1, max_length=20000), AfterValidator(_text)]  # a person's feedback file


def _unique(values: list, what: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{what} lists the same value twice")


class Project(Strict):
    """projects/<id>/project.yaml (FR-P2-01). Person ids are checked against company.yaml by the store, which the
    schema cannot see. `version` rises by one on every change (FR-P2-05)."""
    schema_version: Literal[1]
    id: Slug
    name: Line
    goal: Text | None = None
    channels: list[Slug] = Field(default=[], max_length=50)  # pattern channel ids, such as instagram (Part 1 correction)
    lead: Slug
    team: list[Slug] = Field(default=[], max_length=200)
    start: Day | None = None
    due: Day | None = None
    status: ProjectStatus = "active"
    version: int = Field(ge=1)

    @model_validator(mode="after")
    def _valid(self):
        _unique(self.team, "team")
        _unique(self.channels, "channels")
        if self.start and self.due and self.due < self.start:
            raise ValueError("due is before start")
        return self


class ProjectChange(Strict):
    """One entry of projects/<id>/history.yaml: who changed the project, why, and the whole record after the change.
    project.yaml is a copy of the last entry's record (ADR-014)."""
    version: int = Field(ge=1)                   # equals project.version
    action: Literal["created", "changed"]
    changed: list[ProjectField] = []             # the fields a change set; empty for created
    changed_by: Line                             # the person id given with --as, else the terminal login; a record
    login: Line                                  # the terminal's login name; a record, not proof of identity
    reason: Line
    date: Line
    project: Project

    @model_validator(mode="after")
    def _consistent(self):
        if self.project.version != self.version:
            raise ValueError("the record's version differs from the entry's version")
        if (self.action == "created") != (self.version == 1) or (self.action == "changed") != bool(self.changed):
            raise ValueError("created is version 1 with no changed fields; a change names what it changed")
        _unique(self.changed, "changed")
        return self


class ProjectHistory(Strict):
    """projects/<id>/history.yaml: append-only (ADR-013). Versions run 1, 2, 3 ... with no gap."""
    schema_version: Literal[1]
    entries: list[ProjectChange] = Field(min_length=1)

    @model_validator(mode="after")
    def _in_order(self):
        if [e.version for e in self.entries] != list(range(1, len(self.entries) + 1)):
            raise ValueError("history versions must run 1, 2, 3 ... in order")
        if len({e.project.id for e in self.entries}) != 1:
            raise ValueError("every history entry is about the same project")
        return self


class SubmittedFile(Strict):
    """One file of a revision, copied into r<k>/ under this name (FR-P2-06, ADR-016)."""
    name: FileName(SUBMISSION_FILE_TYPES)
    sha256: Sha256
    bytes: int = Field(ge=1, le=MAX_SUBMISSION_FILE_BYTES)


class SubmittedValues(Strict):
    """The values read back from the design (`--values values.yaml`, submit_work's `values`): what the stored review
    checked. Same meaning as review_design's arguments."""
    colors: list[Hex] = Field(default=[], max_length=200)
    pairs: list[DesignPair] = Field(default=[], max_length=200)
    fonts: list[Line] = Field(default=[], max_length=50)
    size: Size | None = None


class PatternsRef(Strict):
    """A patterns.yaml a review read: the brand (or, for project patterns, the project) holding it, its stated
    version, and the sha256 of its bytes. Staleness compares the hash: the version is typed by hand (ADR-018)."""
    holder: Slug
    version: str = Field(pattern=r"^\d+\.\d+$")
    sha256: Sha256


class Basis(Strict):
    """What a review or a decision was made against (FR-P2-07, FR-P2-13, BR-P2-05, ADR-018). A decision is stale
    when any field in brandos.projects.contracts.STALE_FIELDS differs from the current basis."""
    brand: Slug
    lineage: list[BrandRef] = Field(min_length=1)    # the brand and each ancestor with its version, child first
    patterns: list[PatternsRef] = []                 # each patterns.yaml in the brand's chain, child first
    project: Slug
    project_version: int = Field(ge=1)
    project_patterns: PatternsRef | None = None
    brandos_version: Line                            # recorded, not compared
    rules_sha256: Sha256                             # the switched-on rule set and its settings; recorded, not compared


class ExceptedFinding(Strict):
    """A code finding an active exception covers (FR-P2-18, ADR-020): it keeps its rule, message and old severity,
    shows the exception, and never fails passed_code_checks. Finding itself is unchanged."""
    severity: Literal["excepted"]
    rule: Slug
    message: Text
    was: Literal["warning"]   # only a warning can be excepted: errors come from must_pass rules (FR-P2-19, ADR-020)
    exception: ExceptionId
    owner: Slug
    reason: Text
    until: Day


def _finding_tag(value) -> str:
    severity = value.get("severity") if isinstance(value, dict) else getattr(value, "severity", None)
    return "excepted" if severity == "excepted" else "finding"


CodeFinding = Annotated[
    Annotated[Finding, Tag("finding")] | Annotated[ExceptedFinding, Tag("excepted")],
    Discriminator(_finding_tag),
]


class ReferenceRef(Strict):
    """An earlier submission a review lists as approved or discouraged work (FR-P2-16, ADR-019)."""
    project: Slug
    submission: SubmissionId
    revision: RevisionId
    pattern_source: PatternSource   # a project pattern's references come only from that project
    outcome: MemoryOutcome
    reason: Text
    date: Line


class StoredReview(Strict):
    """The review stored with a revision (FR-P2-07, ADR-022): the code findings with exceptions applied, which rules
    were left to judge, the references listed, and the basis. A review never approves anything."""
    basis: Basis
    pattern: Slug
    passed_code_checks: bool
    code_findings: list[CodeFinding] = []
    expired_exceptions: list[ExceptionId] = []       # exceptions that matched but are past their date (FR-P2-18)
    exceptions_not_applied: list[Line] = []          # "exception e<n> not applied: <why>" (a must_pass rule, a locked pattern)
    references_withheld: list[Line] = []             # "<project>/s<n> withheld: <why>" (two memory entries, ADR-015)
    judge_now: list[Slug] = []                       # rule ids left to an AI judge
    for_people: list[Slug] = []                      # rule ids a person judges
    not_checked: list[Text] = []
    references: list[ReferenceRef] = Field(default=[], max_length=5)
    discouraged: list[ReferenceRef] = Field(default=[], max_length=3)

    @model_validator(mode="after")
    def _passed(self):
        if self.passed_code_checks == any(f.severity == "error" for f in self.code_findings):
            raise ValueError("passed_code_checks is true exactly when no code finding is an error")
        if any(r.outcome != "approved" for r in self.references) or any(r.outcome != "rejected" for r in self.discouraged):
            raise ValueError("references are approved work and discouraged ones rejected work")
        return self


class Submission(Strict):
    """projects/<project>/submissions/s<n>/submission.yaml: written once when the submission is made (FR-P2-06). Its
    state is not stored: it is read from its decisions with the transition table (ADR-014)."""
    schema_version: Literal[1]
    id: SubmissionId
    brand: Slug
    project: Slug
    pattern: Slug
    submitted_by: Slug       # a person on the project team, or its lead (FR-P2-06)
    created: Line
    note: Line | None = None


class Revision(Strict):
    """s<n>/r<k>/revision.yaml: written once, with its files beside it (FR-P2-06 to FR-P2-08). Never changed."""
    schema_version: Literal[1]
    id: RevisionId
    submission: SubmissionId
    submitted_by: Slug
    created: Line
    files: list[SubmittedFile] = Field(min_length=1, max_length=MAX_SUBMISSION_FILES)
    values: SubmittedValues | None = None
    note: Line | None = None
    review: StoredReview

    @model_validator(mode="after")
    def _unique_files(self):
        _unique([f.name.casefold() for f in self.files], "files")  # two names that differ only in case clash on some disks
        return self


class SubmissionDecision(Strict):
    """One entry of s<n>/decisions.yaml (FR-P2-11 to FR-P2-13): a person's decision on the latest revision, or a
    withdrawal. The reason is stored word for word."""
    submission: SubmissionId
    revision: RevisionId
    outcome: SubmissionOutcome
    decided_by: Slug          # the person id given with --as: self-declared before logins (BR-P2-01)
    decider_role: Role | None = None  # their role in company.yaml at decision time; the kernel always writes it.
                              # Optional only so a hand-written entry still loads; validate reports it missing (ADR-017)
    login: Line               # the terminal's login name; a record, not proof of identity
    reason: Text
    feedback: Feedback | None = None  # request-changes only (FR-P2-11)
    date: Line
    reviewed: Basis           # the basis of the revision's stored review
    current: Basis | None = None  # the basis at decision time, recorded only when it differed (--accept-stale)

    @model_validator(mode="after")
    def _shape(self):
        if self.feedback is not None and self.outcome != "changes-requested":
            raise ValueError("feedback goes only with changes-requested")
        if self.current is not None and self.current == self.reviewed:
            raise ValueError("current is recorded only when it differs from reviewed")
        return self


class SubmissionDecisions(Strict):
    """s<n>/decisions.yaml: append-only (ADR-013)."""
    schema_version: Literal[1]
    entries: list[SubmissionDecision] = Field(min_length=1)

    @model_validator(mode="after")
    def _one_submission(self):
        if len({e.submission for e in self.entries}) != 1:
            raise ValueError("every entry is about the same submission")
        return self


class MemoryEntry(Strict):
    """One entry of <brand>/memory/index.yaml: a final decision and what it was made against (FR-P2-15). The files
    stay in the submission folder; the entry points to them by name and hash (OQ-P2-03)."""
    project: Slug
    submission: SubmissionId
    revision: RevisionId
    pattern: Slug
    pattern_source: PatternSource   # "project" means the pattern is this entry's project's own (ADR-019)
    submitted_by: Slug
    decided_by: Slug
    outcome: MemoryOutcome
    reason: Text
    date: Line
    basis: Basis              # the reviewed basis of the decided revision (FR-P2-07)
    files: list[SubmittedFile] = Field(min_length=1, max_length=MAX_SUBMISSION_FILES)


class MemoryIndex(Strict):
    """<brand>/memory/index.yaml: append-only (ADR-013). One entry per submission is written; a duplicate (two clones
    merged, ADR-015) still loads and fails closed: no entry of that (project, submission) is used as a reference,
    and the review and validate report it. No rule across entries lives here, so a merge never makes the brand
    unreadable."""
    schema_version: Literal[1]
    entries: list[MemoryEntry] = Field(min_length=1)


class RuleException(Strict):
    """An exception added to projects/<id>/exceptions.yaml (FR-P2-17). The store refuses a must_pass rule, a locked
    pattern and an `until` more than MAX_EXCEPTION_DAYS ahead (FR-P2-19); the schema cannot see those."""
    kind: Literal["exception"]
    id: ExceptionId
    rule: Slug
    pattern: Slug | None = None   # only reviews of this pattern, when set
    owner: Slug                   # a person in company.yaml who answers for it
    reason: Text
    until: Day                    # last day it applies
    added_by: Slug                # the person who added it (--as), holding a role in contracts.MANAGE_BY
    login: Line                   # the terminal's login name; a record, not proof of identity
    added: Line


class ExceptionEnd(Strict):
    """An entry that ends an exception early (`brandos exception end`). The exception's own entry is never changed."""
    kind: Literal["end"]
    exception: ExceptionId
    ended_by: Slug
    login: Line
    reason: Text
    date: Line


ExceptionEntry = Annotated[RuleException | ExceptionEnd, Discriminator("kind")]


class ExceptionLog(Strict):
    """projects/<id>/exceptions.yaml: append-only (ADR-013). No rule across entries lives here: a duplicate id or an
    end without its exception (two clones merged, ADR-015) still loads. The store keeps the first entry for an id and
    validate reports the rest; an exception without a matching rule state is never applied (ADR-020)."""
    schema_version: Literal[1]
    entries: list[ExceptionEntry] = Field(min_length=1)
