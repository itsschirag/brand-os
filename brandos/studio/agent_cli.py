"""brandos-studio: the studio operations as a JSON command, for agents without MCP (Codex, scripts, CI).

    brandos-studio <operation> '<json arguments>'      (or the JSON on stdin)

It prints one JSON object: {"ok": true, "result": ...} or {"ok": false, "error": "..."}.
Person-only actions (deciding needs_human items, approving brand changes) are not available here.
"""
import json
import sys

from ..store import Store
from .engine import Studio

OPERATIONS = {
    "start": lambda s, a: s.start(**a).model_dump(exclude_none=True),
    "next": lambda s, a: s.next(**a),
    "claim": lambda s, a: s.claim(**a),
    "context": lambda s, a: s.context(**a),
    "submit": lambda s, a: s.submit(**a).model_dump(exclude_none=True),
    "review": lambda s, a: s.review(**a).model_dump(exclude_none=True),
    "respond": lambda s, a: s.respond(**a),
    "status": lambda s, a: s.status(**a),
    "resolve": lambda s, a: s.resolve(**a).model_dump(exclude_none=True),
    "report": lambda s, a: s.report(**a),
    "propose": lambda s, a: s.propose(**a),
    "runs": lambda s, a: s.runs(),
}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in OPERATIONS:
        print(json.dumps({"ok": False, "error": f"operation must be one of: {', '.join(OPERATIONS)}"}))
        return 2
    raw = argv[1] if len(argv) > 1 else sys.stdin.read()
    try:
        args = json.loads(raw or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
        if "task" in args and argv[0] != "start":  # same argument name as the MCP tools
            args["task_id"] = args.pop("task")
        result = OPERATIONS[argv[0]](Studio(Store()), args)
        print(json.dumps({"ok": True, "result": result}, ensure_ascii=False, default=str))
        return 0
    except (ValueError, TypeError, OSError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
