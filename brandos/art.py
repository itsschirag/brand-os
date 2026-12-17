"""The art catalog and the dialogue that suggests which art a brand should use.

The catalog (art/forms.yaml) is general art knowledge, not the books; its tags are our judgment.
Suggestions are a ranked starting point for a conversation with a person, never a decision.
"""
from typing import Literal

from pydantic import field_validator, model_validator

from .models import Slug, Strict, Text

Level = Literal["low", "medium", "high"]
LEVEL = {"low": 0, "medium": 1, "high": 2}
TAGS = {"feel": "feel", "jobs": "jobs", "places": "places", "flags": "flags"}

# Rules that apply to any art choice, and rules that a form's flags or a dialogue answer add.
ALWAYS = ["art-chosen-from-brief", "one-art-system", "sketch-before-commission", "show-in-real-use", "art-rights-clear",
          "use-approved-values"]
FLAG_RULES = {
    "people": ["people-in-art-consent", "no-stereotypes"],
    "cultural": ["work-with-tradition-makers", "respect-sacred-symbols", "no-stereotypes"],
    "ai": ["ai-art-recorded"],
    "motion": ["motion-can-be-stopped", "calm-near-reading"],
    "fine_detail": ["art-production-ready"],
}
JOB_RULES = {"show_product": ["true-product-images"], "explain": ["picture-explains", "art-text-alternatives"],
             "data": ["art-text-alternatives", "not-color-alone"]}
MAKER_RULES = {"stock": ["art-rights-clear", "people-in-art-consent"], "ai": ["ai-art-recorded"],
               "freelance": ["art-brief-written"], "agency": ["art-brief-written"]}
BASIS = "Catalog and tags are general art knowledge and our judgment, not the curated books; the rules cite the books."


class Form(Strict):
    id: Slug
    name: Text
    traits: Text
    feel: list[str]
    group: str | None = None
    era: str | None = None
    jobs: list[str] = []
    places: list[str] = []
    cost: Level | None = None
    scales: Level | None = None
    flags: list[str] = []
    region: list[str] = []

    @field_validator("region", mode="before")
    @classmethod
    def _one_or_many(cls, v):
        return [v] if isinstance(v, str) else (v or [])


class Catalog(Strict):
    vocabulary: dict[str, list[str]]
    mediums: list[Form]
    styles: list[Form]

    @model_validator(mode="after")
    def _known_tags(self):
        ids = [f.id for f in self.mediums + self.styles]
        if dupes := {i for i in ids if ids.count(i) > 1}:
            raise ValueError(f"art forms have duplicate ids: {', '.join(sorted(dupes))}")
        for f in self.mediums + self.styles:
            for field in ("feel", "jobs", "places", "flags"):
                if bad := set(getattr(f, field)) - set(self.vocabulary[field]):
                    raise ValueError(f"art form '{f.id}' has unknown {field}: {', '.join(sorted(bad))}")
            if bad := set(f.region) - set(self.vocabulary["regions"]):
                raise ValueError(f"art form '{f.id}' has unknown region: {', '.join(sorted(bad))}")
        for f in self.mediums:
            if not (f.group and f.cost and f.scales and f.jobs and f.places):
                raise ValueError(f"medium '{f.id}' needs group, cost, scales, jobs and places")
        for f in self.styles:
            if not f.era:
                raise ValueError(f"style '{f.id}' needs an era")
        return self


class Question(Strict):
    id: Slug
    ask: Text
    why: Text
    rules: list[Slug] = []
    multi: int | None = None
    options: dict[str, str] = {}
    free: bool = False


class Dialogue(Strict):
    questions: list[Question]
    after: Text


class Answers(Strict):
    jobs: list[str] = []
    feel: list[str] = []
    places: list[str] = []
    volume: Level | None = None
    budget: Level | None = None
    makers: list[str] = []
    region: list[str] = []
    rivals: list[str] = []
    avoid: list[str] = []

    @field_validator("jobs", "feel", "places", "makers", "region", "rivals", "avoid")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        """The same answer twice counts once."""
        return list(dict.fromkeys(x.strip() for x in v if x.strip()))

    @model_validator(mode="after")
    def _none_alone(self):
        if "none" in self.region and len(self.region) > 1:
            raise ValueError("region: 'none' cannot be combined with a named culture")
        return self


def check_answers(catalog: Catalog, dialogue: Dialogue, a: Answers) -> None:
    """Reject answers the dialogue does not offer, with the allowed values in the message."""
    ids = {f.id for f in catalog.mediums + catalog.styles}
    for q in dialogue.questions:
        given = getattr(a, q.id)
        values = given if isinstance(given, list) else ([given] if given else [])
        allowed = ids if q.free else set(q.options)
        if bad := [v for v in values if v not in allowed]:
            hint = "art form ids from the catalog" if q.free else ", ".join(q.options)
            raise ValueError(f"{q.id}: unknown {', '.join(bad)}; use {hint}")
        if q.multi and len(values) > q.multi:
            raise ValueError(f"{q.id}: pick at most {q.multi}")


REGION_RULES = ["respect-sacred-symbols", "no-stereotypes"]


def _rules(form: Form) -> list[str]:
    out = [r for flag in form.flags for r in FLAG_RULES.get(flag, [])]
    if form.region:
        out += REGION_RULES
    out += [r for job in form.jobs for r in JOB_RULES.get(job, [])]
    if form.era:
        out.append("borrow-with-understanding")
    return list(dict.fromkeys(out))


def _culture(f: Form, a: Answers) -> tuple[int, list[str], list[str]]:
    """Score a form's cultural roots against the cultures the person named."""
    if named := [r for r in f.region if r in a.region]:
        watch = ["a living tradition: work with, pay and credit artists from it"] if "cultural" in f.flags else []
        return 4, [f"draws on {', '.join(named)}, the culture you named"], watch
    if "cultural" not in f.flags:
        return 0, [], []
    if "other" in a.region:
        return -3, [], ["a living tradition from a different culture than the one you named; use only with its artists"]
    return -3, [], ["a living tradition from a culture you did not name; use only with its artists"]


def _excluded(f: Form, a: Answers) -> bool:
    """Living traditions are left out when the person said no particular culture."""
    return f.id in a.avoid or ("none" in a.region and "cultural" in f.flags)


def _medium(f: Form, a: Answers) -> tuple[int, list[str], list[str]]:
    score, why, watch = _culture(f, a)
    if jobs := [j for j in a.jobs if j in f.jobs]:
        score += 3 * len(jobs); why.append("does: " + ", ".join(jobs))
    if feel := [x for x in a.feel if x in f.feel]:
        score += 2 * len(feel); why.append("feels: " + ", ".join(feel))
    if places := [p for p in a.places if p in f.places]:
        score += len(places); why.append("works in: " + ", ".join(places))
    if missing := [p for p in a.places if p not in f.places]:
        watch.append("less suited to: " + ", ".join(missing))
    cost, scales = LEVEL[f.cost or "low"], LEVEL[f.scales or "high"]  # mediums always have both (Catalog checks)
    if a.budget and cost > LEVEL[a.budget]:
        score -= 3 * (cost - LEVEL[a.budget]); watch.append(f"usually costs more than a {a.budget} budget")
    if a.volume and scales < LEVEL[a.volume]:
        score -= 3 * (LEVEL[a.volume] - scales); watch.append("hard to keep consistent at the volume you need")
    return score, why, watch


def _style(f: Form, a: Answers) -> tuple[int, list[str], list[str]]:
    score, why, watch = _culture(f, a)
    if feel := [x for x in a.feel if x in f.feel]:
        score += 2 * len(feel); why.append("feels: " + ", ".join(feel))
    return score, why, watch


def suggest(catalog: Catalog, dialogue: Dialogue, a: Answers, top: int = 5) -> dict:
    """Rank mediums and styles against the answers. The person chooses; this only orders the options."""
    check_answers(catalog, dialogue, a)

    def rank(forms, scorer):
        out = []
        for f in forms:
            if _excluded(f, a):
                continue
            score, why, watch = scorer(f, a)
            if f.id in a.rivals:
                score -= 5; watch.append("a main rival already uses this (study-rivals-first)")
            out.append({"id": f.id, "name": f.name, "score": score, "traits": f.traits, "why": why,
                        "watch_out": watch, "rules": _rules(f), **({"era": f.era} if f.era else {})})
        out.sort(key=lambda x: (-x["score"], x["name"]))
        if len(out) > top:  # never hide options that tie with the last one shown
            cut = out[top - 1]["score"]
            out = [x for x in out if x["score"] >= cut]
        return out

    always = ALWAYS + [r for m in a.makers for r in MAKER_RULES.get(m, [])]
    return {"mediums": rank(catalog.mediums, _medium), "styles": rank(catalog.styles, _style),
            "rules_for_every_choice": list(dict.fromkeys(always)), "next": dialogue.after, "basis": BASIS}


def rule_ids_used(dialogue: Dialogue) -> set[str]:
    """Every rule id the art code or dialogue points to, so tests can check they exist."""
    ids = set(ALWAYS) | {r for d in (FLAG_RULES, JOB_RULES, MAKER_RULES) for rs in d.values() for r in rs}
    return ids | {"borrow-with-understanding"} | set(REGION_RULES) | {r for q in dialogue.questions for r in q.rules}
