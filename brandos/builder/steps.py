"""Builder dialogues and step status (FR-BB-01). Lane B."""
from pathlib import Path

from ..models import AnyProposal, BuilderDialogue, Core, Decision, Logo, Patterns, Rival, Step
from .contracts import Steps


def load_dialogue(home: Path, step: Step) -> BuilderDialogue:
    """builder/<step>.yaml under the program home, validated (FR-BB-01, ADR-010). A step in DIALOGUE_STEPS only;
    the art step uses art/dialogue.yaml. A missing or invalid file is a BrandError naming it."""
    raise NotImplementedError("lane B: FR-BB-01")


def builder_steps(core: Core, template: Core, proposals: list[AnyProposal], decisions: list[Decision],
                  rivals: list[Rival], logo: Logo | None, patterns: Patterns | None) -> Steps:
    """Every step in STEP_ORDER with its status and the next step (FR-BB-01).

    A step whose STEP_PATHS are touched by an approved decision (single path or change set), or whose values differ
    from the sample `template`, is approved; one with an open proposal on its paths is proposed. rivals also needs a
    rival record; logo, patterns and book come from the logo record, patterns.yaml and the steps before them."""
    raise NotImplementedError("lane B: FR-BB-01")
