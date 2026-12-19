"""The type step (FR-BB-06). Lane C."""
from pathlib import Path

from ..models import Change, Core, FontCatalog
from .contracts import TypeAnswers, TypePair, TypeSuggestions


def load_fonts(home: Path) -> FontCatalog:
    """builder/fonts.yaml under the program home, validated (FR-BB-06, ADR-010)."""
    raise NotImplementedError("lane C: FR-BB-06")


def suggest_type(core: Core, answers: TypeAnswers, catalog: FontCatalog) -> TypeSuggestions:
    """2 to 4 display/body pairs from the catalogue that cover the answers' scripts and fit the voice, each with
    reasons and a licence note per family; always PERSON_FONT_CHECK (FR-BB-06, BR-BB-03). Fewer when the catalogue
    cannot make more; none from an empty catalogue."""
    raise NotImplementedError("lane C: FR-BB-06")


def type_changes(core: Core, pair: TypePair) -> list[Change]:
    """The change list that records the pair as type.display and type.body (FR-BB-06, FR-BB-09)."""
    raise NotImplementedError("lane C: FR-BB-06")
