"""The designer brief (FR-P2-04, PLAN section 7 step 2): what a designer needs before starting project work.

Lane C. Pure: markdown or one offline HTML page; the CLI writes the file (`brandos project brief --out`).
"""
from ..models import BrandRef, Core, MemoryEntry, Project
from .contracts import SourcedPattern


def brief_md(core: Core, lineage: list[BrandRef], project: Project, patterns: list[SourcedPattern],
             work: list[MemoryEntry]) -> str:
    """Goal, channels, strategy, voice, colours, fonts, art direction, the patterns the project uses (its own, and
    the brand's whose channels meet the project's; all of them when it lists none, // OQ-P2-11 assumption), each
    pattern's approved and discouraged examples, and the project's approved work so far (`work`). Every brand string
    is shown as text, never as Markdown that could become a link or an image."""
    raise NotImplementedError("lane C: brief.brief_md")


def brief_html(core: Core, lineage: list[BrandRef], project: Project, patterns: list[SourcedPattern],
               work: list[MemoryEntry]) -> str:
    """The same brief as one self-contained HTML page: every brand string escaped, no script, no external link or
    stylesheet (the book's rules, FR-BB-10)."""
    raise NotImplementedError("lane C: brief.brief_html")
