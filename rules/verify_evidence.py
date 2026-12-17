"""Check that every quoted passage is on the page it cites.

Usage: python -I verify_evidence.py <folder of book text as key.json> [evidence folder]
"""
import json
import pathlib
import sys
import unicodedata

import yaml


def squash(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s).lower() if c.isalnum())

GAP = 450  # two-column pages interleave lines, so a quote may be split with " | "

def found(quote, page):
    """True if every fragment of the quote is on the page, in order and close together."""
    parts = [squash(x) for x in quote.split(" | ")]
    start = page.find(parts[0])
    while start != -1:
        pos, ok = start + len(parts[0]), True
        for part in parts[1:]:
            nxt = page.find(part, pos, pos + GAP + len(part))
            if nxt == -1: ok = False; break
            pos = nxt + len(part)
        if ok: return True
        start = page.find(parts[0], start + 1)
    return False

def main():
    text = pathlib.Path(sys.argv[1])
    ev = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).parent / "evidence"
    bad = n = 0; seen = set()
    for f in sorted(ev.glob("*.yaml")):
        book = json.loads((text / f"{f.stem}.json").read_text())
        pages = [squash(p) for p in book]
        for e in yaml.safe_load(f.read_text()) or []:
            n += 1
            problems = []
            if missing := {"id", "kind", "p", "q"} - e.keys():
                bad += 1; print(e.get("id", "?"), [f"missing {', '.join(sorted(missing))}"]); continue
            if e["id"] in seen: problems.append("duplicate id")
            seen.add(e["id"])
            if e["kind"] not in ("design", "psychology"): problems.append("kind")
            if len(e["q"].split()) > 25: problems.append("quote too long")
            if any(len(squash(x)) < 6 for x in e["q"].split(" | ")) or len(squash(e["q"])) < 12:
                problems.append("quote or fragment too short")
            if not (isinstance(e["p"], int) and 1 <= e["p"] <= len(pages)):
                problems.append(f"page {e['p']} is outside 1-{len(pages)}")
            elif not found(e["q"], pages[e["p"] - 1]):
                problems.append(f"not on p.{e['p']}; found on {[i+1 for i,p in enumerate(pages) if found(e['q'], p)][:5]}")
            if problems: bad += 1; print(e["id"], problems)
    print(f"{n} quotes checked, {bad} failed")
    return bad > 0

if __name__ == "__main__":
    sys.exit(main())
