"""Builds the test set's sample company, Larkspur, into an empty folder (FR-T1-02, FR-T1-03).

Larkspur is an invented refill shop for household cleaning products. Its two rivals, Sudsworth and Clarimop, are
invented too, with their own made-up example work (BR-T1-03).

Everything goes through `scaffold.init` and `Store` methods, as a person's terminal would: brand values are proposed
as change sets and approved; rivals, their examples and the logo use the person-only writers; the patterns are
written with `start_patterns`. No brand file is written here, and the bundled brands/ folder is only read, as the
template `brandos init` copies (BR-T1-04).

The store's clock is pinned while building, and proposal ids are sequential, so two builds give byte-identical
brand folders.
"""
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import brandos.store as store_module
from brandos import scaffold
from brandos.builder.starter import starter_patterns
from brandos.models import LogoVersion, Pattern, Patterns, Rival, RivalExample
from brandos.store import Store

BRAND = "larkspur"
NAME = "Larkspur"
ASSETS = Path(__file__).resolve().parent / "assets"
CLOCK_START = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
AGENT, PERSON = "testset-agent", "testset-person"
EVIDENCE = ["Founder workshop notes, 2026-11-28 (invented for the test set)"]

STRATEGY = {  # key: (value, reason)
    "audience": ("Households who want to cut plastic without paying more", "Price is why most people stop refilling"),
    "positioning": ("The refill shop that makes bringing your own bottle as quick as buying a new one",
                    "Both rivals sell on delivery or on ingredients, not on speed at the counter"),
    "promise": ("Every refill costs less than the same product in a new bottle", "Makes the positioning provable"),
}
VOICE = {
    "tone": ("Plain, cheerful and direct", "Refilling should feel easy, not worthy"),
    "avoid": ("Guilt, hype and green jargon", "Customers came for a fair price and a quick refill"),
}
COLORS = {  # key: (value, reason); keys and roles stay those of the template, whose alert is kept as it is
    "lead": ("#4A3B8F", "Larkspur violet; neither rival leads with violet"),
    "glow": ("#F4B942", "A warm highlight for prices and savings"),
    "ink": ("#1D1A2B", "Soft near-black with a violet cast"),
    "paper": ("#FBF8F2", "Warm off-white background"),
}
TYPE = {"display": ("Young Serif", "Friendly headings with some character"),
        "body": ("Work Sans", "Clear at small sizes on screen and print")}

RIVALS = [
    Rival(schema_version=1, id="sudsworth", name="Sudsworth", lead_color="#1F6FEB", site="https://sudsworth.example",
          positioning="Refills delivered to your door, 20% cheaper than the supermarket"),
    Rival(schema_version=1, id="clarimop", name="Clarimop", lead_color="#0F8B8D", site="https://clarimop.example",
          positioning="Plant-based cleaners in glass bottles you keep"),
]
RIVAL_EXAMPLES = {
    "sudsworth": [("refill-offer-post.svg", "post", "https://sudsworth.example/posts/refill-week", "2026-11-20",
                   "Square post: offer in the headline, one button with where to order")],
    "clarimop": [("home-page.svg", "page", "https://clarimop.example/", "2026-11-21",
                  "Home page hero: product photo on the right, one main button")],
}
LOGO = [("full-color", "full-color.svg", ["lead"], "paper"), ("one-color", "one-color.svg", ["ink"], "paper"),
        ("reversed", "reversed.svg", ["paper"], "lead")]

OFFER_POST = Pattern(  # the one pattern a person wrote beside the three starters
    id="offer-post", name="Offer post", engine="advertising", tasks=["offer"], channels=["instagram", "facebook"],
    sizes=["1080x1080"], status="flexible",
    reason="Refill offers are the posts that bring people into the shop; each one must make the offer and the next step plain",
    colors=["lead", "glow", "ink", "paper"], fonts=["display", "body"],
    must=["The offer and its saving are in the headline, in display type",
          "One next step that says where and how to get it: the shop address or the web address",
          "The wordmark sits in the bottom-left corner, as on every post",
          "Text uses approved pairs only: ink on paper, lead on paper, paper on lead, ink on glow"],
    free=["Illustration or photograph of the product being refilled", "lead or paper as the main background"],
    avoid=["A deadline that is not real", "A saving without the price it is compared with"],
    rules=["headline-tells-offer", "say-how-to-buy", "ask-one-clear-action", "specific-benefit", "no-false-scarcity"])


@contextmanager
def pinned_clock() -> Iterator[None]:
    """The store's timestamps, one minute apart from CLOCK_START, so a build is repeatable."""
    ticks = (CLOCK_START + timedelta(minutes=n) for n in range(10_000))
    with mock.patch.object(store_module, "_now", lambda: next(ticks).isoformat(timespec="microseconds")):
        yield


def _approve(store: Store, changes: list[dict], reason: str) -> None:
    """Propose a change set as the agent would, then approve it as the person would."""
    cs = store.propose_changes(BRAND, changes, reason, [], AGENT)
    store.approve(BRAND, cs.id, PERSON)


def _brand_values(store: Store) -> None:
    _approve(store, [{"op": "set", "path": f"strategy.{k}", "value": v, "reason": why, "evidence": EVIDENCE}
                     for k, (v, why) in STRATEGY.items()],
             "Strategy agreed in the founder workshop")
    _approve(store, [{"op": "replace", "path": "competitors",
                      "value": [{"name": r.name, "lead_color": r.lead_color} for r in RIVALS]}], "The two rivals in town")
    changes = [{"op": "set", "path": f"voice.{k}", "value": v, "reason": why} for k, (v, why) in VOICE.items()]
    changes.append({"op": "add", "path": "voice.use", "item": {"value": "refill, bottle, save, bring", "status": "flexible",
                                                               "reason": "The words customers use at the counter"}})
    _approve(store, changes, "Voice from the founder workshop")
    _approve(store, [{"op": "set", "path": f"colors.{k}", "value": v, "reason": why,
                      **({"evidence": EVIDENCE} if k == "lead" else {})} for k, (v, why) in COLORS.items()],
             "Larkspur palette")
    _approve(store, [{"op": "set", "path": f"type.{k}", "value": v, "reason": why} for k, (v, why) in TYPE.items()],
             "Larkspur type")


def _rivals(store: Store) -> None:
    for rival in RIVALS:
        store.add_rival(BRAND, rival)
        for file, kind, source, seen, note in RIVAL_EXAMPLES[rival.id]:
            example = RivalExample(file=file, kind=kind, source=source, seen=seen, added_by=PERSON, note=note)
            store.add_rival_example(BRAND, rival.id, example, ASSETS / "rivals" / rival.id / file)


def _logo(store: Store) -> None:
    for kind, file, colors, background in LOGO:
        store.add_logo_version(BRAND, LogoVersion(id=kind, kind=kind, file=file, colors=colors, background=background),
                               ASSETS / "logo" / file)
    store.set_logo_size(BRAND, 32, 0.25)


def _patterns(store: Store) -> None:
    starters = starter_patterns(store.core(BRAND))
    store.start_patterns(BRAND, Patterns(schema_version=1, version=starters.version,
                                         patterns=[*starters.patterns, OFFER_POST]))


def build(target: Path) -> Store:
    """Lay out the sample company in the existing empty folder `target` and return a store on it."""
    target = Path(target)
    with pinned_clock():
        scaffold.init(target, BRAND, NAME)
        store = Store(company=target)
        _brand_values(store)
        _rivals(store)
        _logo(store)
        _patterns(store)
    return store
