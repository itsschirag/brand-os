"""Sub-brand inheritance: pure functions, no file access (FR-P0-08, FR-P0-09, ADR-004). Owned by lane C.

The store reads the files and calls these; the resolved Core they return is never written anywhere.
"""
from collections.abc import Callable

from pydantic import ValidationError

from .errors import BrandError
from .models import MAX_EXTENDS_DEPTH, STATUS_ORDER, Core, SubBrand

# How each Core field inherits. tests/test_inherit.py holds the same table against Core.model_fields, so a new
# field fails there until someone decides how it inherits.
CHILDS = ("schema_version", "id", "name", "version")            # always the child's own
PER_KEY = ("strategy", "voice", "colors", "type", "art")         # parent's keys, the child's item wins per key
LISTS = ("pairs", "competitors")                                 # the child's list when set, else the parent's
# extends: the parent's id, set on the resolved view only.     // OQ-P0-04, OQ-P0-08 assumption


def parent_chain(brand: str, extends_of: Callable[[str], str | None]) -> list[str]:
    """The brand and its ancestors, child first, such as ['acme-kids', 'acme'] (FR-P0-08).

    `extends_of(id)` returns a brand's parent id, None for a main brand, and raises BrandError for an unknown brand.
    Raises BrandError naming the brands for an unknown parent, a cycle (naming every brand in it), or more than
    MAX_EXTENDS_DEPTH ancestors. // OQ-P0-06 assumption
    """
    chain = [brand]
    parent = extends_of(brand)
    while parent is not None:
        if parent in chain:
            cycle = [*chain[chain.index(parent):], parent]
            raise BrandError(f"brands extend each other in a cycle: {' -> '.join(cycle)}")
        if len(chain) > MAX_EXTENDS_DEPTH:
            raise BrandError(f"'{brand}' has more than {MAX_EXTENDS_DEPTH} parent brands: "
                             f"{' -> '.join([*chain, parent])}")
        chain.append(parent)
        try:
            parent = extends_of(parent)
        except BrandError as e:
            raise BrandError(f"'{chain[-2]}' extends '{chain[-1]}', which cannot be read: {e}") from None
    return chain


def _strictest(a: str, b: str) -> str:
    return max(a, b, key=STATUS_ORDER.index)


def overlay(parent: Core, child: SubBrand) -> Core:
    """The child's resolved view: the parent overlaid with the child (FR-P0-08, FR-P0-09).

    Per key for strategy, voice, colors, type and art: the child's item wins wherever set. pairs and competitors:
    the child's list when set, else the parent's. id, name and version are the child's; extends is the parent id.
    An inherited key keeps the strictest status found in the chain (models.STATUS_ORDER), so a key locked in the
    parent stays locked in the child even where the child overrides it. // OQ-P0-07 assumption
    The result is validated as a Core, so a child that breaks a Core rule (two lead colors, a pair naming an
    unknown color) is a BrandError.
    """
    data: dict = {field: getattr(child, field) for field in CHILDS}
    for section in PER_KEY:
        theirs, mine = getattr(parent, section), getattr(child, section)
        merged = {key: item.model_dump() for key, item in theirs.items()}
        for key, item in mine.items():
            merged[key] = item.model_dump()
            if key in theirs:
                merged[key]["status"] = _strictest(theirs[key].status, item.status)
        data[section] = merged
    for section in LISTS:
        mine = getattr(child, section)
        data[section] = [x.model_dump() for x in (getattr(parent, section) if mine is None else mine)]
    try:
        view = Core.model_validate(data)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'brand'}: {err['msg'].removeprefix('Value error, ')}"
                             for err in e.errors()[:6])
        raise BrandError(f"sub-brand '{child.id}' over '{parent.id}' is not a complete brand: {problems}") from None
    return view.model_copy(update={"extends": parent.id})
