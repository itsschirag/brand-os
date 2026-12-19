"""The logo step (FR-BB-07). Lane D. Logo files change only through a person (ADR-009)."""
from pathlib import Path

from ..models import Core, Logo, Rival
from .contracts import Check


def logo_brief(core: Core, rivals: list[Rival]) -> str:
    """A Markdown brief from the approved core for a designer or AI tool: name, positioning, voice, colours, art,
    rivals to stand apart from, required versions (REQUIRED_LOGO_KINDS), minimum size and clear space (FR-BB-07).
    Rival work is named as evidence to stand apart from, never as a template (BR-BB-04)."""
    raise NotImplementedError("lane D: FR-BB-07")


def check_logo(core: Core, logo: Logo | None, folder: Path | None) -> Check:
    """Every listed file exists in `folder` and is SVG or PNG; SVG fill and stroke colours are brand colours; every
    kind in REQUIRED_LOGO_KINDS has a version; min_size_px and clear_space are set. Reads, never writes (FR-BB-07)."""
    raise NotImplementedError("lane D: FR-BB-07")
