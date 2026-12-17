"""A self-contained HTML dashboard for a studio run: agents, tasks, reviews, scores, disagreements, approvals."""
from html import escape
from typing import Any

from .engine import Studio

CSS = """
body{font:15px/1.5 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;margin:0;background:#FAF6EE;color:#1C1B19}
header{background:#10201B;color:#FAF6EE;padding:28px 40px}header h1{margin:0;font:700 30px Georgia,serif}
header p{margin:4px 0 0;color:#D8D2C4}main{padding:24px 40px;max-width:1200px}
h2{font:700 20px Georgia,serif;margin:32px 0 10px;border-bottom:2px solid #1F5C4A;padding-bottom:4px}
.cards{display:flex;gap:12px;flex-wrap:wrap}.card{background:#fff;border:1px solid #e5dfd2;border-radius:12px;padding:14px 18px;min-width:150px}
.card b{display:block;font-size:24px}.card span{color:#6B665C;font-size:13px}
table{border-collapse:collapse;width:100%;background:#fff;border-radius:10px;overflow:hidden;font-size:14px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid #eee;vertical-align:top}th{background:#F1ECE1}
.ok{color:#1F5C4A;font-weight:600}.bad{color:#B3261E;font-weight:600}.warn{color:#9A5B00;font-weight:600}
.bar{background:#eee;border-radius:6px;height:10px;width:140px;display:inline-block;vertical-align:middle}
.bar i{display:block;height:10px;border-radius:6px;background:#1F5C4A}small{color:#6B665C}
"""


def _cell(value: Any) -> str:
    if value is None:
        return "<small>—</small>"
    if isinstance(value, list):
        return escape(", ".join(str(v) for v in value)) or "<small>—</small>"
    return escape(str(value))


def _table(headers: list[str], rows: list[list[Any]], raw: set[int] | None = None) -> str:
    raw = raw or set()
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c if i in raw else _cell(c)}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><tr>{head}</tr>{body or '<tr><td colspan=9><small>none</small></td></tr>'}</table>"


def render(studio: Studio, run: str) -> str:
    report, status, specs = studio.report(run), studio.status(run), studio.agents()
    r = status["run"]
    tasks = status["task_list"]
    q = report["brand_quality"]
    cls = {"done": "ok", "failed": "bad", "claimed": "warn", "ready": "warn"}
    parts = [f"<header><h1>{escape(r['title'])}</h1><p>Brand OS studio run <b>{escape(run)}</b> · scope {escape(r['config']['scope'])}"
             f" · {'finished' if status['finished'] else 'in progress'}</p></header><main>"]
    parts.append('<div class="cards">' + "".join(
        f'<div class="card"><b>{escape(str(v))}</b><span>{escape(k)}</span></div>' for k, v in (
            ("brand quality /100", q["score_out_of_100"] if q["score_out_of_100"] is not None else "—"),
            ("tasks done", f"{status['tasks'].get('done', 0)}/{len(tasks)}"),
            ("open disagreements", len(status["open_disagreements"])),
            ("waiting for a person", len(status["needs_a_person"])),
            ("tokens", status["usage"]["input_tokens"] + status["usage"]["output_tokens"]),
        )) + "</div>")

    parts.append("<h2>Agents</h2>" + _table(["Agent", "Team", "Responsibility", "Tasks", "Status"], [
        [specs[a].name, specs[a].team, specs[a].purpose, len([t for t in tasks if t.get("agent") == a]),
         ", ".join(sorted({t["status"] for t in tasks if t.get("agent") == a}))] for a in r["config"]["agents"]]))

    parts.append("<h2>Tasks and dependencies</h2>" + _table(["Task", "Agent", "Kind", "Round", "Depends on", "Status"], [
        [t["id"], t["agent"], t["kind"], t["round"], t.get("depends_on", []),
         f'<span class="{cls.get(t["status"], "")}">{escape(t["status"])}</span>'] for t in tasks], raw={5}))

    rows = []
    for rv in studio.reviews(run):
        issues = [c for c in rv.content.criticisms if c.category != "correct"]
        high = sum(c.severity in ("high", "critical") for c in issues)
        rows.append([rv.reviewer, rv.deliverable, rv.round, len(issues), high,
                     ", ".join(f"{s.dimension} {s.score}" for s in rv.content.scores), rv.flags])
    parts.append("<h2>Peer reviews</h2>" + _table(["Reviewer", "Deliverable", "Round", "Criticisms", "High", "Scores", "Flags"], rows))

    rows = []
    for rp in studio.responses(run):
        acts = [x.action for x in rp.content.replies]
        rows.append([rp.agent, rp.deliverable, rp.revised_to, acts.count("accept"), acts.count("partial"), acts.count("reject"), rp.flags])
    parts.append("<h2>Responses and revisions</h2>" + _table(["Author", "Answered", "Revised to", "Accepted", "Partial", "Rejected", "Flags"], rows))

    rows = []
    for d in q["by_dimension"]:
        bar = f'<span class="bar"><i style="width:{(d["evaluator"] or 0) * 10}%"></i></span> {d["evaluator"] if d["evaluator"] is not None else "—"}'
        rows.append([d["name"], d["weight"], bar, d["reviewer_mean"], d["confidence"], d["rationale"]])
    parts.append("<h2>Brand quality</h2>" + _table(["Dimension", "Weight", "Evaluator", "Reviewers' mean", "Confidence", "Rationale"], rows, raw={2}))
    rc, pq = report["rule_compliance"], report["process_quality"]
    parts.append("<h2>Rule compliance</h2>" + _table(["Check", "Findings"], [
        ["Accessibility", rc["accessibility_flags"] or "none"], ["Cultural", rc["cultural_flags"] or "none"],
        ["Locked brand values", rc["locked_value_conflicts"] or "none"]]))
    parts.append("<h2>Process quality</h2>" + _table(["Measure", "Value"], [
        ["Claims by kind", ", ".join(f"{k} {v}" for k, v in pq["claims_by_kind"].items())],
        ["Unsupported claims", len(pq["unsupported_claims"])], ["Criticisms / replies", f"{pq['criticisms']} / {pq['replies']}"],
        ["Revisions", pq["revisions"]], ["Disagreements", ", ".join(f"{k} {v}" for k, v in pq["disagreements"].items() if v)],
        ["Over budget", pq["over_budget"]]]))
    parts.append(f"<h2>Market performance</h2><p>{escape(report['market_performance'])}</p>")

    parts.append("<h2>Disagreements</h2>" + _table(["Id", "Kind", "Trigger", "Summary", "Parties", "Status", "Resolution"], [
        [d["id"], d["kind"], d["trigger"], d["summary"], d.get("parties", []), d["status"], d.get("resolution_note")]
        for d in report["disagreements"]]))

    gov = []
    if r.get("brand"):
        try:
            gov = [[p.id, p.path, p.new_value, p.proposed_by, p.status] for p in studio.store.proposals(r["brand"], None)]
        except ValueError as e:
            gov = [["error", str(e), "", "", ""]]
    parts.append("<h2>Governance</h2>" + _table(["Proposal", "Path", "New value", "From", "Status"], gov)
                 + _table(["Item", "Decision", "Note", "By", "Date"],
                          [[a.item, a.decision, a.note, a.decided_by, a.date] for a in studio.approvals(run)]))
    ev = report["evaluation"]
    if ev:
        parts.append("<h2>Final assessment</h2>" + _table(["Part", "Evaluator's text"], [[k, v] for k, v in ev.items()]))
    parts.append("<h2>Audit log</h2>" + _table(["Time", "Actor", "Operation", "Details"], [
        [e["time"], e["actor"], e["op"], ", ".join(f"{k}={v}" for k, v in e.items() if k not in ("time", "actor", "op"))]
        for e in studio.events(run)[-200:]]))
    parts.append("</main>")
    return (f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>{escape(r['title'])} · Brand OS studio</title>"
            f"<style>{CSS}</style></head><body>{''.join(parts)}</body></html>")
