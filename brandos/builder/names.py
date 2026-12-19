"""The name step (FR-BB-03). Lane B. The agent drafts names; this only checks them."""
from .contracts import NameReport


def check_names(names: list[str], rivals: list[str], brand_ids: list[str]) -> NameReport:
    """Each name against the house naming rules: 2 to 14 letters, pronounceable letters only, no digits or symbols,
    not within edit distance 2 of a rival name and sharing no 4-letter stem with one, not an existing brand id.
    Every name carries PERSON_NAME_CHECK (FR-BB-03, BR-BB-03). The rules are kind house_rule (no evidence quotes)."""
    raise NotImplementedError("lane B: FR-BB-03")
