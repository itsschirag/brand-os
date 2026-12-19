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
ONE_SCRIPT = "name-one-script"
FAR_FROM_RIVALS = "name-far-from-rivals"
RIVAL_STEM = "name-no-rival-stem"
NOT_A_BRAND = "name-not-a-brand"

MIN_LETTERS, MAX_LETTERS = 2, 14
TOO_CLOSE = 2        # at most this edit distance is too close to a rival's name; less for short names (_too_close)
STEM = 4             # letters at the start of a word that make a stem
CONSONANT_RUN = 5    # this many consonants in a row is hard to say
MAX_MARKS = 2        # accent marks one letter may carry
SHOWN = 80           # longest name echoed back in a finding
VOWELS = set("aeiouy")
LOOK_ALIKE_SCRIPTS = {"LATIN", "CYRILLIC", "GREEK"}  # scripts whose letters pass for each other

# Cyrillic and Greek letters, and Latin small capitals and variants, that look like plain Latin letters, mapped to
# the letter a reader sees. A small built-in subset of the Unicode confusables idea: enough that 'Асме' (Cyrillic)
# or 'ᴀᴄᴍᴇ' (small capitals) meets 'Acme'. Other scripts (Cherokee, Lisu, Canadian Syllabics, Coptic and more)
# are not mapped: their look-alikes are left to the person's check (BR-BB-03). voice.py folds with it too.
LOOK_ALIKES = str.maketrans({
    "А": "A", "а": "a", "В": "B", "Е": "E", "е": "e", "К": "K", "к": "k", "М": "M", "м": "m", "Н": "H", "н": "h",
    "О": "O", "о": "o", "Р": "P", "р": "p", "С": "C", "с": "c", "Т": "T", "т": "t", "У": "Y", "у": "y", "Х": "X",
    "х": "x", "І": "I", "і": "i", "Ј": "J", "ј": "j", "Ѕ": "S", "ѕ": "s", "ԁ": "d", "Ԛ": "Q", "ԛ": "q", "Ԝ": "W",
    "ԝ": "w", "Ӏ": "I", "ӏ": "l", "ѵ": "v", "Ү": "Y", "ү": "y",
    "Α": "A", "α": "a", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "ι": "i", "Κ": "K", "κ": "k", "Μ": "M",
    "Ν": "N", "ν": "v", "Ο": "O", "ο": "o", "Ρ": "P", "ρ": "p", "Τ": "T", "Υ": "Y", "υ": "u", "Χ": "X", "χ": "x",
    "γ": "y", "Ϲ": "C", "ϲ": "c", "Ϳ": "J", "ϳ": "j",
    "ᴀ": "a", "ʙ": "b", "ᴄ": "c", "ᴅ": "d", "ᴇ": "e", "ꜰ": "f", "ɢ": "g", "ʜ": "h", "ɪ": "i", "ᴊ": "j", "ᴋ": "k",
    "ʟ": "l", "ᴍ": "m", "ɴ": "n", "ᴏ": "o", "ᴘ": "p", "ꞯ": "q", "ʀ": "r", "ꜱ": "s", "ᴛ": "t", "ᴜ": "u", "ᴠ": "v",
    "ᴡ": "w", "ʏ": "y", "ᴢ": "z", "ɑ": "a", "ɡ": "g",
})
_HIDDEN = {"Cc", "Cf", "Cs", "Zl", "Zp"}  # control, invisible formatting and lone surrogate characters
_FILLERS = {"\u115f", "\u1160", "\u3164", "\uffa0"}  # Hangul fillers: letters (Lo) that show nothing


def check_names(names: list[str], rivals: list[str], brand_ids: list[str]) -> NameReport:
    """Each name against the house naming rules: 2 to 14 letters, pronounceable letters only, no digits or symbols,
    not within edit distance 2 of a rival name and sharing no 4-letter stem with one, not an existing brand id.
    Every name carries PERSON_NAME_CHECK (FR-BB-03, BR-BB-03). The rules are kind house_rule (no evidence quotes).

    Comparisons ignore case, accents, spaces and punctuation, and read Cyrillic, Greek and small-capital look-alike
    letters as the Latin letters they resemble, so 'Rivala' meets 'Rival A', 'Асме' meets 'Acme' and 'Acme Kids'
    meets the brand id 'acme-kids'. Look-alikes from other scripts are not mapped; the person's check covers them.
    A hidden character, tab or line break is a finding, never an exception. A name that fails the length rule is
    not compared with rivals by edit distance, which keeps a huge name fast (audit F1)."""
    if blank := [n for n in names if not n.strip()]:
        raise ValueError(f"{len(blank)} name(s) are empty; give each name some letters")
    rival_keys = [(r, k) for r in rivals if (k := _key(r))]
    brand_keys = {k: b for b in brand_ids if (k := _key(b))}
    report = []
    for name in names:
        shown = _shown(name)
        form = _form(name, shown)
        findings = form + _rivals(name, shown, rival_keys, by_distance=not any(f.rule == LENGTH for f in form))
        if (brand := brand_keys.get(_key(name))) is not None:
            findings.append(_error(NOT_A_BRAND, f"'{shown}' is the id of an existing brand, '{_shown(brand)}'."))
        report.append(NameCheck(name=shown, passed=not any(f.severity == "error" for f in findings), findings=findings,
                                person=[PERSON_NAME_CHECK]))
    return NameReport(names=report)


def _form(name: str, shown: str) -> list[Finding]:
    """Length, letters, marks, special forms, scripts and how easy the name is to say."""
    text = unicodedata.normalize("NFC", name)
    found = []
    letters = sum(ch.isalpha() and not _is_hidden(ch) for ch in text)
    if not MIN_LETTERS <= letters <= MAX_LETTERS:
        found.append(_error(LENGTH, f"'{shown}' has {letters} letter{'' if letters == 1 else 's'}; a name needs "
                                    f"{MIN_LETTERS} to {MAX_LETTERS}."))
    if hidden := sorted({ch for ch in text if _is_hidden(ch)}):
        found.append(_error(LETTERS, f"'{shown}' has hidden characters, tabs or line breaks: {_codes(hidden)}. Type "
                                     "the name again with letters only."))
    visible = "".join(ch for ch in text if not _is_hidden(ch))
    if others := sorted({ch for ch in visible if not (ch.isalpha() or ch == " " or unicodedata.combining(ch))}):
        found.append(_error(LETTERS, f"'{shown}' has characters that are not letters: {_codes(others)}. Use letters "
                                     "only, with no digits or symbols."))
    elif "" in visible.split(" "):
        found.append(_error(LETTERS, f"'{shown}' has a space at the start or end, or two in a row. Use one space "
                                     "between words."))
    if unicodedata.normalize("NFKC", visible) != visible:
        found.append(_error(LETTERS, f"'{shown}' uses special forms of letters, such as fullwidth, mathematical or "
                                     "joined letters. Type plain letters."))
    if _too_many_marks(unicodedata.normalize("NFD", visible)):
        found.append(_error(LETTERS, f"'{shown}' stacks accent marks: a letter may carry at most {MAX_MARKS}, and a "
                                     "mark needs a letter before it."))
    if len(scripts := _scripts(visible) & LOOK_ALIKE_SCRIPTS) > 1:
        found.append(Finding(severity="warning", rule=ONE_SCRIPT,
                             message=f"'{shown}' mixes {' and '.join(sorted(s.title() for s in scripts))} letters, "
                                     "which can look alike. Use one alphabet."))
    if hard := _hard_to_say("".join(ch for ch in _plain(name) if ch.isalpha())):
        found.append(Finding(severity="warning", rule=SAYABLE, message=f"'{shown}' may be hard to say: {hard}."))
    return found


def _too_many_marks(text: str) -> bool:
    """True when a letter carries more than MAX_MARKS marks, or a mark has no letter. text is decomposed (NFD), so
    a precomposed letter such as 'ó' counts its own mark."""
    marks = None  # None until the first letter: a mark with no letter before it is one too many
    for ch in text:
        if unicodedata.combining(ch):
            if marks is None or marks == MAX_MARKS:
                return True
            marks += 1
        else:
            marks = 0 if ch.isalpha() else None
    return False


def _scripts(text: str) -> set[str]:
    """The scripts of the letters in text, from their Unicode names (LATIN, CYRILLIC, GREEK, ...)."""
    return {unicodedata.name(ch, "?").split(" ")[0] for ch in text if ch.isalpha()}


def _hard_to_say(letters: str) -> str | None:
    """A reason the name is hard to say aloud, for names written in plain Latin letters only."""
    if not letters or not letters.isascii():
        return None  # other scripts are left to the person's language check
    if not VOWELS & set(letters):
        return "it has no vowel"
    run = 0
    for ch in letters:
        run = 0 if ch in VOWELS else run + 1
        if run >= CONSONANT_RUN:
            return f"it has {CONSONANT_RUN} consonants in a row"
    return None


def _rivals(name: str, shown: str, rival_keys: list[tuple[str, str]], by_distance: bool) -> list[Finding]:
    """Too close to a rival's name, or starting a word the way one of its words starts. The edit distance is only
    worked out when it can be within the limit (by_distance, and lengths no further apart than the limit)."""
    key, stems = _key(name), _stems(name)
    found = []
    for rival, rival_key in rival_keys:
        limit = _too_close(key, rival_key)
        near = by_distance and key and abs(len(key) - len(rival_key)) <= limit
        if near and (d := _distance(key, rival_key)) <= limit:
            found.append(_error(FAR_FROM_RIVALS, f"'{shown}' is too close to the rival name '{_shown(rival)}': {d} "
                                                 f"change{'' if d == 1 else 's'} apart, and it needs at least {limit + 1}."))
        if shared := sorted(stems & _stems(rival)):
            found.append(_error(RIVAL_STEM, f"'{shown}' starts a word with '{shared[0]}', as the rival name "
                                            f"'{_shown(rival)}' does."))
    return found


def _too_close(a: str, b: str) -> int:
    """The largest edit distance that is too close: TOO_CLOSE, but at most a third of the shorter name and at least
    1, so two short names are not 'close' just for being short."""
    return max(1, min(TOO_CLOSE, min(len(a), len(b)) // 3))


def _plain(text: str) -> str:
    """Lower case, accents removed, compatibility forms folded (fullwidth, ligatures) and Cyrillic and Greek
    look-alikes read as Latin."""
    # Mapped before and after NFKD: some look-alikes (the lunate sigma) decompose into letters that do not.
    decomposed = unicodedata.normalize("NFKD", text.translate(LOOK_ALIKES))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).translate(LOOK_ALIKES).casefold()


def _key(text: str) -> str:
    """Letters and digits only, from _plain: what a reader compares."""
    return "".join(ch for ch in _plain(text) if ch.isalnum())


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


def _is_hidden(ch: str) -> bool:
    category = unicodedata.category(ch)
    return category in _HIDDEN or (category == "Zs" and ch != " ") or ch in _FILLERS


def _shown(text: str) -> str:
    """The text as a finding may echo it: hidden characters written as U+XXXX, cut to SHOWN characters."""
    out = "".join(f"<U+{ord(ch):04X}>" if _is_hidden(ch) else ch for ch in text)
    return out if len(out) <= SHOWN else out[:SHOWN - 3] + "..."


def _codes(chars: list[str]) -> str:
    return " ".join(f"U+{ord(ch):04X}" if _is_hidden(ch) or not ch.isprintable() else ch for ch in chars)


def _error(rule: str, message: str) -> Finding:
    return Finding(severity="error", rule=rule, message=message)
