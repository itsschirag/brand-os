"""Rival reference sets (FR-BB-11). Lane D. The store reads and writes the records (ADR-009)."""
import unicodedata

from ..models import Core, Rival


def _key(name: str) -> str:
    """Names match case-insensitively and ignore spacing, after NFKC: 'Rival  a' is the competitor 'Rival A', and a
    decomposed 'e' plus accent, a fullwidth letter or a no-break space match their plain forms."""
    return " ".join(unicodedata.normalize("NFKC", name).split()).casefold()


def rival_warnings(core: Core, rivals: list[Rival]) -> list[str]:
    """What `brandos validate` warns: a rival folder whose name matches no competitor, a competitor with no rival
    folder, and a rival whose lead colour differs from its competitor entry (FR-BB-11).

    core.competitors stays the colour check's source, so every warning says which record to fix. Order follows
    the rivals, then the competitors, so the same records always give the same lines."""
    competitors = {_key(c.name): c for c in core.competitors}
    out: list[str] = []
    seen: dict[str, str] = {}
    for rival in rivals:
        key = _key(rival.name)
        if key in seen:
            out.append(f"rival folders '{seen[key]}' and '{rival.id}' both name {rival.name}; keep one")
            continue
        seen[key] = rival.id
        match = competitors.get(key)
        if match is None:
            out.append(f"rival folder '{rival.id}' ({rival.name}) matches no competitor in core.yaml; "
                       "propose a competitors change or fix the rival's name")
        elif match.lead_color != rival.lead_color:
            out.append(f"rival '{rival.id}' ({rival.name}) has lead colour {rival.lead_color}, but core.yaml lists "
                       f"{match.lead_color}; the colour check uses core.yaml")
    for c in core.competitors:
        if _key(c.name) not in seen:
            out.append(f"competitor {c.name} has no rival folder; a person adds one with `brandos rival add`")
    return out
