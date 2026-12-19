"""Builder step status (FR-BB-01). Lane B. The dialogues are program data read by Store.builder_dialogue."""
from ..models import AnyProposal, Core, Decision, Logo, Patterns, Rival
from .contracts import Steps


def builder_steps(core: Core, template: Core, proposals: list[AnyProposal], decisions: list[Decision],
                  rivals: list[Rival], logo: Logo | None, patterns: Patterns | None) -> Steps:
    """Every step in STEP_ORDER with its status and the next step (FR-BB-01).

    approved: an approved decision (single path or change set) touches one of the step's STEP_PATHS, or, for every
    value step except name, its values differ from the sample `template`. The name step is approved ONLY by a
    decision on `name`: `brandos init` sets the brand's own name, so a name that differs from the template's proves
    nothing (CR-7 Amendment 1). proposed: an open proposal touches the step's paths. rivals also needs a rival
    record; logo comes from the logo record (every required kind and both sizes), patterns from patterns.yaml
    holding patterns, and book from every step before it being approved. Otherwise not_started."""
    raise NotImplementedError("lane B: FR-BB-01")
