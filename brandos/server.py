"""MCP server. Agents can read, check and propose; none of these tools can approve."""
import os
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .art import Answers, Level, suggest
from .checks import check_core, check_design as run_design_checks
from .models import DesignPair
from .review import review
from .store import Store

INSTRUCTIONS = """Brand OS holds a brand's approved decisions, rules and design values.
Read the brand with get_brand and get_rules before creating anything for it.
Use your own connections (Figma, Canva and so on) to do the work, taking exact values from get_tokens.
Before designing a recurring piece (a post, a page, an ad), call get_patterns and follow the matching pattern.
Afterwards read the real values back from that tool and pass them to check_design, or to review_design for a full review.
To change the brand, call propose_change. Only a person can approve, in a terminal.
To choose the brand's art, ask the questions from get_art_dialogue, then call suggest_art and offer the person 2 or 3 options."""

mcp = MCPServer("brand-os", instructions=INSTRUCTIONS, version="0.1.0")
store = Store()

Stage = Literal["discover", "define", "express", "launch", "grow", "mature"]
Engine = Literal["brand", "ui", "advertising", "product"]


def tool(fn):
    """Register a tool and turn fixable problems into messages the agent can read."""
    from functools import wraps

    @wraps(fn)
    def safe(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as e:  # includes BrandError and pydantic errors
            raise ToolError(str(e)) from e

    return mcp.tool()(safe)


def _report(findings) -> dict[str, Any]:
    return {"passed": not any(f.severity == "error" for f in findings), "findings": [f.model_dump() for f in findings]}


@tool
def list_brands() -> dict[str, Any]:
    """List the available brand ids."""
    return {"brands": store.brands()}


@tool
def get_brand(brand: str, section: Literal["all", "strategy", "voice", "colors", "type", "pairs", "competitors", "art", "decisions"] = "all") -> dict[str, Any]:
    """Get the approved brand, or one section. Every item has a status and a reason."""
    core = store.core(brand)
    if section == "decisions":
        return {"version": core.version, "decisions": [d.model_dump() for d in store.decisions(brand)]}
    data = core.model_dump()
    return data if section == "all" else {"version": core.version, section: data[section]}


@tool
def get_rules(stage: Stage | None = None, engine: Engine | None = None) -> dict[str, Any]:
    """Get design rules, optionally for one stage or engine. If two conflict, show the user the trade-off."""
    return {"rules": [r.model_dump() for r in store.rules(stage, engine)]}


@tool
def get_tokens(brand: str) -> dict[str, Any]:
    """Get approved colors and fonts as design tokens, ready to apply in Figma, code or another tool."""
    core = store.core(brand)
    return {
        "brand": brand,
        "version": core.version,
        "tokens": {
            "color": {k: {"$type": "color", "$value": c.value, "$description": f"{c.role}, {c.status}"} for k, c in core.colors.items()},
            "font": {k: {"$type": "fontFamily", "$value": t.value} for k, t in core.type.items()},
        },
    }


@tool
def check_palette(brand: str) -> dict[str, Any]:
    """Check the brand's own palette for contrast, color-blindness and closeness to competitors."""
    return _report(check_core(store.core(brand)))


@tool
def check_design(brand: str, colors: list[str] = [], pairs: list[DesignPair] = [], fonts: list[str] = []) -> dict[str, Any]:
    """Check values read from a real design. Give hex colors, foreground/background pairs and font families."""
    if not (colors or pairs or fonts):
        raise ToolError("nothing to check: give colors, pairs or fonts read from the design")
    core = store.core(brand)
    report = _report(run_design_checks(core, store.retired_colors(brand), colors, pairs, fonts))
    return {**report, "version": core.version, "not_checked": "layout, imagery, wording and anything you did not pass in"}


@tool
def get_patterns(brand: str, task: str | None = None, channel: str | None = None, engine: Engine | None = None) -> dict[str, Any]:
    """Get the brand's patterns: how it looks for recurring jobs such as a social post or a product page, with what is fixed, what is free and approved examples."""
    found = store.patterns(brand)
    if not found:
        return {"patterns": [], "message": f"brand '{brand}' has no patterns yet; a person writes them in patterns.yaml"}
    keep = [p for p in found.patterns if (not task or task in p.tasks) and (not channel or channel in p.channels)
            and (not engine or p.engine == engine)]
    return {"version": found.version, "patterns": [p.model_dump() for p in keep],
            "available": [{"id": p.id, "tasks": p.tasks, "channels": p.channels} for p in found.patterns] if not keep else []}


@tool
def review_design(brand: str, pattern: str | None = None, colors: list[str] = [], pairs: list[DesignPair] = [],
                  fonts: list[str] = [], size: str | None = None, engine: Engine | None = None,
                  stage: Stage | None = None) -> dict[str, Any]:
    """Review finished work. Give values read from the real design and the pattern it follows. Returns code findings,
    the rules you must judge by looking at the work, approved references to compare with, and how to report.
    It gives no score and approves nothing: a person decides."""
    return review(store, brand, pattern, colors, pairs, fonts, size, engine, stage)


@tool
def get_art_dialogue() -> dict[str, Any]:
    """Get the questions to ask a person before suggesting which art the brand should use, and what to do after."""
    _, dialogue = store.art()
    return dialogue.model_dump()


@tool
def get_art_catalog(kind: Literal["mediums", "styles", "both"] = "both", group: str | None = None) -> dict[str, Any]:
    """List art forms: mediums (photography, illustration, 3D...) and styles (art movements such as Art Deco)."""
    catalog, _ = store.art()
    out = {}
    for k in ("mediums", "styles"):
        if kind in (k, "both"):
            out[k] = [f.model_dump(exclude_defaults=True) for f in getattr(catalog, k) if not group or f.group == group]
    return {**out, "basis": "General art knowledge, not the curated books."}


@tool
def suggest_art(jobs: list[str] = [], feel: list[str] = [], places: list[str] = [], volume: Level | None = None,
                budget: Level | None = None, makers: list[str] = [], region: list[str] = [], rivals: list[str] = [],
                avoid: list[str] = []) -> dict[str, Any]:
    """Rank art mediums and styles from the person's answers to get_art_dialogue. Offer options; the person decides."""
    catalog, dialogue = store.art()
    answers = Answers(jobs=jobs, feel=feel, places=places, volume=volume, budget=budget, makers=makers,
                      region=region, rivals=rivals, avoid=avoid)
    return suggest(catalog, dialogue, answers)


@tool
def propose_change(brand: str, path: str, new_value: str, reason: str, proposed_by: str, evidence: list[str] = []) -> dict[str, Any]:
    """Suggest a change such as path 'colors.lead' or 'art.medium'. Locked items need evidence. The brand does not change until a person approves."""
    p = store.propose(brand, path, new_value, reason, evidence, proposed_by)
    cli = os.environ.get("BRANDOS_CLI", "brandos")
    return {**p.model_dump(), "next_step": f"Ask the user to review it by running, from the project folder: {cli} approve {brand} {p.id}"}


@tool
def list_proposals(brand: str) -> dict[str, Any]:
    """List changes waiting for a person's decision."""
    return {"proposals": [p.model_dump() for p in store.proposals(brand)]}


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
