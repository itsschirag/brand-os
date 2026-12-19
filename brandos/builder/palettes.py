"""The colour step (FR-BB-05). Lane C."""
from ..models import Change, Config, Core
from .contracts import Palette, PaletteAnswers, Palettes


def suggest_palettes(core: Core, answers: PaletteAnswers, config: Config, count: int = 3) -> Palettes:
    """Up to `count` palettes generated in OKLab, deterministic for the same inputs and seed. Every returned palette
    passes: each pair meets config's contrast floor for its use, signal colours stay config.thresholds.cvd_distance
    apart under all three CVD types, and the lead is at least rival_distance from every competitor's lead in
    core.competitors. A palette that fails is never returned; blocked names the constraint (FR-BB-05, BR-BB-02).
    No palette copies a rival's colour (BR-BB-04)."""
    raise NotImplementedError("lane C: FR-BB-05")


def palette_changes(core: Core, palette: Palette) -> list[Change]:
    """The change list that makes the brand's colours exactly the palette: set kept keys, add new ones, remove the
    rest, replace pairs (FR-BB-05, FR-BB-09)."""
    raise NotImplementedError("lane C: FR-BB-05")
