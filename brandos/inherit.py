"""Sub-brand inheritance: pure functions, no file access (FR-P0-08, FR-P0-09, ADR-004). Owned by lane C.

The store reads the files and calls these; the resolved Core they return is never written anywhere.
"""
from collections.abc import Callable

from .models import Core, SubBrand


def parent_chain(brand: str, extends_of: Callable[[str], str | None]) -> list[str]:
    """The brand and its ancestors, child first, such as ['acme-kids', 'acme'] (FR-P0-08).

    `extends_of(id)` returns a brand's parent id, None for a main brand, and raises BrandError for an unknown brand.
    Raises BrandError naming the brands for an unknown parent, a cycle (naming every brand in it), or more than
    MAX_EXTENDS_DEPTH ancestors.

    STUB (lane C).
    """
    raise NotImplementedError("parent_chain: lane C")


def overlay(parent: Core, child: SubBrand) -> Core:
    """The child's resolved view: the parent overlaid with the child (FR-P0-08, FR-P0-09).

    Per key for strategy, voice, colors, type and art: the child's item wins wherever set. pairs and competitors:
    the child's list when set, else the parent's. id, name and version are the child's; extends is the parent id.
    An inherited key keeps the strictest status found in the chain (models.STATUS_ORDER), so a key locked in the
    parent stays locked in the child even where the child overrides it. The result is validated as a Core, so a
    child that breaks a Core rule (two lead colors, a pair naming an unknown color) is a BrandError.

    STUB (lane C).
    """
    raise NotImplementedError("overlay: lane C")
