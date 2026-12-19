"""The logo step (FR-BB-07). Lane D. Logo files change only through a person (ADR-009); the store reads them."""
from ..models import Core, Logo, Rival
from .contracts import Check


def logo_brief(core: Core, rivals: list[Rival]) -> str:
    """A Markdown brief from the approved core for a designer or AI tool: name, positioning, voice, colours, art,
    rivals to stand apart from, required versions (REQUIRED_LOGO_KINDS), minimum size and clear space (FR-BB-07).
    Rival work is named as evidence to stand apart from, never as a template (BR-BB-04)."""
    raise NotImplementedError("lane D: FR-BB-07")


def check_logo(core: Core, logo: Logo | None, files: dict[str, bytes]) -> Check:
    """`files` maps each file name logo.yaml lists to its bytes, as Store.logo_files read them; a listed name absent
    from it is a missing file. Checks: every file is SVG or PNG by content; SVG fill and stroke colours are brand
    colours; every kind in REQUIRED_LOGO_KINDS has a version; min_size_px and clear_space are set (FR-BB-07)."""
    raise NotImplementedError("lane D: FR-BB-07")
