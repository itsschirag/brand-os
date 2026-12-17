# Evidence notes

One file per book. Each line is one idea: `id`, `kind` (design or psychology), `p` (PDF page; paragraph number for bernays and kandinsky), `note` (the idea in our own words) and `q` (a short exact quote from that page).
`reading-log.txt` lists which parts of each book have been read in full.
In a quote, ` | ` joins pieces from the same page where the PDF text mixes in other lines.

Check every quote against the book text with `python -I ../verify_evidence.py <folder of book text>`. That proves a
quote is on its page, not that it supports a rule. Whether a note supports a rule was checked by an independent auditor: see `../audit/audit.yaml` (one verdict per rule) and `../audit/bad-notes.yaml`.
