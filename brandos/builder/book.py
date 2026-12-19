"""The brand book (FR-BB-10). Lane D."""
from ..models import AnyProposal, BrandRef, Core, Logo, Patterns, Rule


def book_html(core: Core, lineage: list[BrandRef], pending: list[AnyProposal], patterns: Patterns | None,
              logo: Logo | None, logo_files: dict[str, bytes], rules: list[Rule]) -> str:
    """One self-contained HTML page: no network URL, no external font or script; logo files (from
    Store.logo_files) inlined. Name, strategy, voice with examples, colours with approved pairs and contrast numbers,
    type, art, logo versions with clear space and minimum size, patterns, and the rules a designer must know. Every
    value from the approved core; pending proposals listed apart. All brand text HTML-escaped (FR-BB-10)."""
    raise NotImplementedError("lane D: FR-BB-10")
