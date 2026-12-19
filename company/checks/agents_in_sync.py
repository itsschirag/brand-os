"""Gate: agents/*.md must equal what scripts/gen_agents.py renders from studio/agents.yaml. Read-only."""
import importlib.util
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gen_agents", ROOT / "scripts/gen_agents.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

want = {f"{s['id']}.md": gen.render(s) for s in yaml.safe_load((ROOT / "studio/agents.yaml").read_text(encoding="utf-8"))
        if s["id"] != "orchestrator"}
have = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "agents").glob("*.md")}
bad = sorted({n for n in want if have.get(n) != want[n]} | (have.keys() - want.keys()))
if bad:
    print("agents/ out of sync with studio/agents.yaml; run .venv/bin/python scripts/gen_agents.py:", *bad, sep="\n  ")
    sys.exit(1)
print(f"agents/ in sync ({len(want)} files)")
