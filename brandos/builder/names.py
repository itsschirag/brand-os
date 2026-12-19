"""The name step (FR-BB-03). Lane B. The agent drafts names; this only checks them.

The checks are Brand OS house rules (rules/naming.yaml, evidence: house_rule, no sources). Whether a name is free to
use is never decided here: trademark, domain and language checks are work for a person (BR-BB-03).
"""
import unicodedata

from ..models import Finding
from .contracts import PERSON_NAME_CHECK, NameCheck, NameReport

LENGTH = "name-length"
LETTERS = "name-letters-only"
SAYABLE = "name-sayable"
FAR_FROM_RIVALS = "name-far-from-rivals"
RIVAL_STEM = "name-no-rival-stem"
NOT_A_BRAND = "name-not-a-brand"

MIN_LETTERS, MAX_LETTERS = 2, 14
TOO_CLOSE = 2        # an edit distance this small or smaller is too close to a rival's name
STEM = 4             # letters at the start of a word that make a stem
CONSONANT_RUN = 5    # this many consonants in a row is hard to say
VOWELS = set("aeiouy")


def check_names(names: list[str], rivals: list[str], brand_ids: list[str]) -> NameReport:
    """Each name against the house naming rules: 2 to 14 letters, pronounceable letters only, no digits or symbols,
    not within edit distance 2 of a rival name and sharing no 4-letter stem with one, not an existing brand id.
    Every name carries PERSON_NAME_CHECK (FR-BB-03, BR-BB-03). The rules are kind house_rule (no evidence quotes).

    Comparisons ignore case, accents, spaces and punctuation, so 'Rivala' meets 'Rival A' and 'Acme Kids' meets the
    brand id 'acme-kids'."""
    if blank := [n for n in names if not n.strip()]:
        raise ValueError(f"{len(blank)} name(s) are empty; give each name some letters")
    rival_keys = [(r, _key(r)) for r in rivals if _key(r)]
    brand_keys = {_key(b): b for b in brand_ids}
    report = []
    for name in names:
        findings = _form(name) + _rivals(name, rival_keys)
        if (brand := brand_keys.get(_key(name))) is not None:
            findings.append(_error(NOT_A_BRAND, f"'{name}' is the id of an existing brand, '{brand}'."))
        report.append(NameCheck(name=name, passed=not any(f.severity == "error" for f in findings), findings=findings,
                                person=[PERSON_NAME_CHECK]))
    return NameReport(names=report)


def _form(name: str) -> list[Finding]:
    """Length, letters and how easy the name is to say."""
    text = unicodedata.normalize("NFC", name)
    found = []
    letters = sum(ch.isalpha() for ch in text)
    if not MIN_LETTERS <= letters <= MAX_LETTERS:
        found.append(_error(LENGTH, f"'{name}' has {letters} letter{'' if letters == 1 else 's'}; a name needs "
                                    f"{MIN_LETTERS} to {MAX_LETTERS}."))
    others = sorted({ch for ch in text if not (ch.isalpha() or ch == " " or unicodedata.category(ch).startswith("M"))})
    if others:
        found.append(_error(LETTERS, f"'{name}' has characters that are not letters: {' '.join(others)}. Use letters only, "
                                     "with no digits or symbols."))
    elif "" in text.split(" "):
        found.append(_error(LETTERS, f"'{name}' has a space at the start or end, or two in a row. Use one space "
                                     "between words."))
    if hard := _hard_to_say(_key(name)):
        found.append(Finding(severity="warning", rule=SAYABLE, message=f"'{name}' may be hard to say: {hard}."))
    return found


def _hard_to_say(key: str) -> str | None:
    """A reason the name is hard to say aloud, for names written in plain Latin letters only."""
    if not key or not key.isascii():
        return None  # other scripts are left to the person's language check
    if not VOWELS & set(key):
        return "it has no vowel"
    run = 0
    for ch in key:
        run = 0 if ch in VOWELS else run + 1
        if run >= CONSONANT_RUN:
            return f"it has {CONSONANT_RUN} consonants in a row"
    return None


def _rivals(name: str, rival_keys: list[tuple[str, str]]) -> list[Finding]:
    """Too close to a rival's name, or starting a word the way one of its words starts."""
    key, stems = _key(name), _stems(name)
    found = []
    for rival, rival_key in rival_keys:
        if (d := _distance(key, rival_key)) <= TOO_CLOSE:
            found.append(_error(FAR_FROM_RIVALS, f"'{name}' is too close to the rival name '{rival}': {d} letter "
                                                 f"change{'' if d == 1 else 's'} apart, and it needs at least {TOO_CLOSE + 1}."))
        if shared := sorted(stems & _stems(rival)):
            found.append(_error(RIVAL_STEM, f"'{name}' starts a word with '{shared[0]}', as the rival name '{rival}' "
                                            "does."))
    return found


def _plain(text: str) -> str:
    """Lower case with accents removed."""
    return "".join(ch for ch in unicodedata.normalize("NFKD", text).casefold() if not unicodedata.combining(ch))


def _key(text: str) -> str:
    """Letters only, lower case, accents removed: what a reader compares."""
    return "".join(ch for ch in _plain(text) if ch.isalpha())


def _stems(text: str) -> set[str]:
    """The first STEM letters of each word that has that many."""
    words = "".join(ch if ch.isalpha() else " " for ch in _plain(text)).split()
    return {w[:STEM] for w in words if len(w) >= STEM}


def _distance(a: str, b: str) -> int:
    """Levenshtein edit distance: inserts, deletes and substitutions."""
    if len(a) < len(b):
        a, b = b, a
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


def _error(rule: str, message: str) -> Finding:
    return Finding(severity="error", rule=rule, message=message)
