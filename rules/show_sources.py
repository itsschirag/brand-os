"""Print rules with their cited notes and the full text of each cited page.

Usage: python -I show_sources.py <folder of book text> <rule file> <start> <end>
"""
import json
import pathlib
import sys

import yaml

here = pathlib.Path(__file__).parent
text, name, start, end = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
notes, books = {}, {}
for f in (here / "evidence").glob("*.yaml"):
    for n in yaml.safe_load(f.read_text()):
        notes[n["id"]] = n
for r in yaml.safe_load((here / name).read_text())[start:end]:
    print("=" * 30, r["id"], "\n" + yaml.safe_dump(r, sort_keys=False, allow_unicode=True, width=1000))
    for s in r.get("sources", []):
        key = s.rsplit("-", 1)[0]
        pages = books.setdefault(key, json.loads((text / f"{key}.json").read_text()))
        n = notes[s]
        print(f"--- {s} [{n['kind']}] page {n['p']}\nNOTE: {n['note']}\nQUOTE: {n['q']}\nPAGE: {' '.join(pages[n['p'] - 1].split())}\n")
