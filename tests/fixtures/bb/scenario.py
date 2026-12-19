"""The scenario that wrote tests/fixtures/bb/records: Store.propose / approve / reject / rollback on the sample and a
sub-brand, with a pinned clock. It runs unchanged on main at 4c48ac5 (which wrote the records) and on any later
store, which must write the same bytes (BR-BB-05, tests/test_bb_waist.py). Integrator-owned and frozen (CR-7).

It imports nothing from brandos: the caller passes the store module, so it runs against whichever code is loaded.
"""
import shutil
from pathlib import Path


def clock():
    """Deterministic timestamps in the store's own format, one per call."""
    ticks = iter(range(3600))

    def now() -> str:
        n = next(ticks)
        return f"2026-12-19T12:{n // 60:02d}:{n % 60:02d}.000000+00:00"
    return now


def interrupted(st, step) -> None:
    """Run step with core.yaml's write failing once, as a crash between the decision and the core would."""
    real = st._write
    armed = [True]

    def write(path, data, text=None):
        if armed[0] and Path(path).name == "core.yaml":
            armed[0] = False
            raise OSError("simulated crash before core.yaml was written")
        return real(path, data, text)

    st._write = write
    try:
        step()
    except OSError:
        pass
    finally:
        st._write = real
    assert not armed[0], "the crash was never reached"


def run(st, start: Path, brands: Path, program_root: Path) -> None:
    """Copy the starting brands into `brands` and play the scenario with st.Store. Restores st._now afterwards."""
    shutil.copytree(start, brands)
    real_now, st._now = st._now, clock()
    try:
        s = st.Store(root=program_root, brands=brands)
        person, agent = "fixture-person", "fixture-agent"
        s.approve("sample", s.propose("sample", "colors.glow", "#E9A43E", "Warmer lamplight", [], agent).id, person)
        s.reject("sample", s.propose("sample", "colors.ink", "#000000", "Pure black", [], agent).id, person, "too harsh")
        s.propose("sample", "colors.lead", "#1F5C4B", "A shade lighter", ["Print proofs looked darker than screen"], agent)
        s.rollback("sample", "1.0", person, "back to the first lamp colour")
        # a non-colour item the brand owns: the stored reason must stay the item's own
        s.approve("sample", s.propose("sample", "voice.tone", "Plain and kind", "Kinder", [], agent).id, person)
        # an art key the brand does not have yet: added as a new flexible item
        catalog, _ = s.art()
        s.approve("sample", s.propose("sample", "art.medium", catalog.mediums[0].id, "Show the lamp", [], agent).id, person)
        # an approval interrupted after its decision, then finished by running it again
        paper = s.propose("sample", "colors.paper", "#FBF7EF", "A touch lighter", [], agent)
        interrupted(st, lambda: s.approve("sample", paper.id, person))
        s.approve("sample", paper.id, person)
        # a sub-brand: first an inherited key (copied into the child), then a key the child already owns
        s.approve("kids", s.propose("kids", "colors.glow", "#F2C14E", "Brighter for kids", [], agent).id, person)
        s.approve("kids", s.propose("kids", "voice.tone", "Bright and kind", "For kids", [], agent).id, person)
        s.approve("kids", s.propose("kids", "voice.tone", "Bright, kind and short", "Shorter", [], agent).id, person)
    finally:
        st._now = real_now
