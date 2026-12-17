"""The studio engine, driven by scripted fake agents. Covers the behaviours in the studio's TESTING_STRATEGY.md."""
import json
import shutil
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from brandos.store import Store, _read, _write
from brandos.studio import Studio, StudioError
from brandos.studio.agent_cli import main as agent_cli
from brandos.studio.dashboard import render

PROJECT = Path(__file__).resolve().parent.parent
BRIEF = "A Pune bakery chain wants a brand for affordable, healthy kids' snacks sold in school canteens."


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path_factory):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))


@pytest.fixture
def home(tmp_path):
    (tmp_path / "brands/sample").mkdir(parents=True)
    shutil.copy(PROJECT / "tests/core.yaml", tmp_path / "brands/sample/core.yaml")
    for folder in ("rules", "art", "studio"):
        shutil.copytree(PROJECT / folder, tmp_path / folder)
    return tmp_path


@pytest.fixture
def studio(home):
    return Studio(Store(home, brands=home / "brands"))


# --- scripted agents ----------------------------------------------------------------------------

def deliverable(studio, agent, decisions=None, unsupported=False, palette=None, art=None, scores=None, tweak=""):
    spec = studio.agents()[agent]
    sections = {s: f"{agent} on {s}{tweak}" for s in spec.sections}
    claims = [{"id": f"k-{s}", "section": s, "text": f"{s} claim", "kind": "recommendation", "confidence": "medium"}
              for s in spec.sections]
    if unsupported:
        claims[0] = {**claims[0], "kind": "fact", "evidence": []}
    out = {"sections": sections, "claims": claims, "decisions": decisions or {},
           "usage": {"input_tokens": 1000, "output_tokens": 500, "seconds": 3}}
    if agent == "visual-identity":
        out["palette"] = palette or {"colors": {"lead": {"value": "#1F5C4A", "role": "lead"},
                                                "paper": {"value": "#FAF6EE", "role": "neutral"},
                                                "ink": {"value": "#1C1B19", "role": "neutral"}},
                                     "pairs": [{"foreground": "ink", "background": "paper"}],
                                     "fonts": {"body": "Inter"}}
    if art:
        out["art"] = art
    if spec.phase == "evaluate":
        out["scores"] = scores or [{"dimension": d.id, "score": 7, "confidence": "medium", "rationale": "solid",
                                    "evidence": ["deliverables"]} for d in studio.rubric().dimensions]
    return out


def review_content(target_section, severity="medium", score=6, category="improve", evidence=("brief",)):
    return {"criticisms": [{"target": target_section, "category": category, "issue": "be more specific",
                            "severity": severity, "kind": "strategic", "evidence": list(evidence)}],
            "scores": [{"dimension": "strategy", "score": score, "confidence": "medium", "rationale": "ok"}],
            "summary": "fine with changes"}


def do(studio, run, task, fn):
    """Claim a task as its agent and run fn(agent, token)."""
    t = next(x for x in studio.tasks(run) if x.id == task)
    token = studio.claim(run, task, t.agent)["token"]
    return fn(t.agent, token)


def drive(studio, run, reviewer=None, responder=None, creator=None, max_steps=500):
    """Run every ready task with default, well-behaved agents unless a custom behaviour is given."""
    for _ in range(max_steps):
        ready = studio.next(run, "orchestrator")
        if not ready:
            return
        item = ready[0]
        t = next(x for x in studio.tasks(run) if x.id == item["task"])
        token = studio.claim(run, t.id, t.agent)["token"]
        studio.context(run, t.id, t.agent, token)
        if t.kind == "review":
            target = next(d for d in studio.deliverables(run) if d.id == t.target)
            content = (reviewer or (lambda a, d: review_content(next(iter(d.content.sections)))))(t.agent, target)
            studio.review(run, t.id, t.agent, token, content)
        elif t.kind == "respond":
            reviews = [r for r in studio.reviews(run) if r.deliverable == t.target and r.round == t.round]
            content = (responder or default_response)(studio, t, reviews)
            studio.respond(run, t.id, t.agent, token, content)
        else:
            studio.submit(run, t.id, t.agent, token, (creator or (lambda a: deliverable(studio, a)))(t.agent))
    raise AssertionError("run did not finish")


def default_response(studio, t, reviews, action="accept"):
    replies = [{"criticism": f"{r.id}:{c.id}", "action": action, "justification": "agreed, made it specific"}
               for r in reviews for c in r.content.criticisms if c.category != "correct"]
    current = next(d for d in studio.deliverables(t.run) if d.id == t.target)
    revision = None
    if action != "reject":
        revision = deliverable(studio, t.agent, tweak=f" (revised r{t.round})", decisions=current.content.decisions)
    return {"replies": replies, "revision": revision}


# --- planning, routing and dependencies ----------------------------------------------------------

def test_full_run_plans_and_routes_reviews_per_table(studio):
    run = studio.start(BRIEF, "Kids snacks", scope="full").id
    tasks = {t.id: t for t in studio.tasks(run)}
    assert {t.agent for t in tasks.values()} == set(studio.run(run).config.agents)
    assert tasks["create-brand-strategist"].status == "blocked"
    assert "final:market-research" in tasks["create-brand-strategist"].depends_on
    drive(studio, run)
    reviews = {(r.reviewer, r.deliverable.rsplit("-v", 1)[0]) for r in studio.reviews(run)}
    table = {"brand-strategist": {"market-research", "consumer-psychology", "commercial-strategy", "devils-advocate"},
             "market-research": {"brand-strategist", "commercial-strategy", "devils-advocate"},
             "consumer-psychology": {"brand-strategist", "creative-director", "devils-advocate"},
             "creative-director": {"brand-strategist", "visual-identity", "consumer-psychology", "devils-advocate"},
             "visual-identity": {"creative-director", "consistency-auditor", "devils-advocate"},
             "brand-voice": {"brand-strategist", "consumer-psychology", "devils-advocate"},
             "commercial-strategy": {"market-research", "brand-strategist", "devils-advocate"},
             "consistency-auditor": {"creative-director", "visual-identity", "brand-voice", "devils-advocate"}}
    for author, expected in table.items():
        assert {r for r, a in reviews if a == author} == expected, author
    assert not any(a == "independent-evaluator" for _, a in reviews)
    status = studio.status(run)
    assert status["finished"] and status["usage"]["input_tokens"] > 0


def test_scopes_bound_cost(studio):
    assert studio.run(studio.start(BRIEF, "one", scope="check").id).config.agents == ["consistency-auditor"]
    assert len(studio.run(studio.start(BRIEF, "two", scope="focused").id).config.agents) == 3
    assert len(studio.run(studio.start(BRIEF, "three", scope="complex").id).config.agents) == 6


def test_unknown_agents_and_permissions(studio):
    with pytest.raises(StudioError, match="may not use studio_start"):
        studio.start(BRIEF, "x", agent="brand-voice")
    with pytest.raises(StudioError, match="cannot assign work"):
        studio.start(BRIEF, "x", agents=["orchestrator"])
    run = studio.start(BRIEF, "perm", scope="focused").id
    with pytest.raises(StudioError, match="unknown agent"):
        studio.next(run, "nobody")
    with pytest.raises(StudioError, match="may not use studio_review"):
        studio.review(run, "x", "independent-evaluator", "t", {})


# --- isolation, claims and tokens -----------------------------------------------------------------

def test_same_phase_agents_work_blind(studio):
    run = studio.start(BRIEF, "blind", agents=["market-research", "consumer-psychology"]).id
    do(studio, run, "create-market-research", lambda a, tok: studio.submit(run, "create-market-research", a, tok, deliverable(studio, a)))
    ctx = do(studio, run, "create-consumer-psychology", lambda a, tok: studio.context(run, "create-consumer-psychology", a, tok))
    assert ctx["inputs"] == []  # market research is done, but it is in the same phase
    ready = {t["task"] for t in studio.next(run, "orchestrator")}
    assert "review-consumer-psychology-by-market-research-r1" not in ready  # not before psychology submits


def test_reviewers_do_not_see_each_other(studio):
    run = studio.start(BRIEF, "indep", agents=["market-research", "brand-strategist", "commercial-strategy"]).id
    do(studio, run, "create-market-research", lambda a, tok: studio.submit(run, "create-market-research", a, tok, deliverable(studio, a)))
    first = "review-market-research-by-brand-strategist-r1"
    do(studio, run, first, lambda a, tok: studio.review(run, first, a, tok, review_content("market")))
    second = "review-market-research-by-commercial-strategy-r1"
    ctx = do(studio, run, second, lambda a, tok: studio.context(run, second, a, tok))
    assert "reviews" not in ctx and ctx["deliverable"]["id"] == "market-research-v1"
    assert "your_deliverable" not in ctx  # this reviewer has not written anything yet
    assert "untrusted" in ctx["notice"] and ctx["answer_with"] == "studio_review" and "properties" in ctx["schema"]


def test_claims_tokens_and_duplicates(studio):
    run = studio.start(BRIEF, "claims", agents=["market-research"]).id
    with pytest.raises(StudioError, match="assigned to market-research"):
        studio.claim(run, "create-market-research", "brand-voice")
    token = studio.claim(run, "create-market-research", "market-research")["token"]
    with pytest.raises(StudioError, match="claimed"):
        studio.claim(run, "create-market-research", "market-research")
    with pytest.raises(StudioError, match="not claimed by market-research with this token"):
        studio.submit(run, "create-market-research", "market-research", "forged", deliverable(studio, "market-research"))
    studio.submit(run, "create-market-research", "market-research", token, deliverable(studio, "market-research"))
    with pytest.raises(StudioError, match="already done"):
        studio.submit(run, "create-market-research", "market-research", token, deliverable(studio, "market-research"))


def test_concurrent_claims_only_one_wins(studio):
    run = studio.start(BRIEF, "race", agents=["market-research"]).id
    wins, errors = [], []

    def grab():
        try:
            wins.append(studio.claim(run, "create-market-research", "market-research"))
        except StudioError as e:
            errors.append(e)

    threads = [threading.Thread(target=grab) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(wins) == 1 and len(errors) == 7


def test_expired_lease_returns_task_then_fails_after_attempts(studio):
    run = studio.start(BRIEF, "timeout", agents=["market-research"]).id
    path = studio._dir(run) / "tasks/create-market-research.yaml"
    for attempt in range(1, 4):
        studio.claim(run, "create-market-research", "market-research")
        data = _read(path)
        data["lease_until"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
        _write(path, data)
        status = {t["task"]: t for t in studio.next(run, "orchestrator")}
        assert ("create-market-research" in status) == (attempt < 3)
    failed = next(t for t in studio.tasks(run) if t.id == "create-market-research")
    assert failed.status == "failed"
    assert any(d.trigger == "task_failed" for d in studio.disagreements(run))


# --- output validation ------------------------------------------------------------------------------

@pytest.mark.parametrize("breakage, message", [
    (lambda c: c["sections"].pop("market"), "missing sections"),
    (lambda c: c.update(claims=[x for x in c["claims"] if x["section"] != "trends"]), "labelled claim"),
    (lambda c: c["claims"].append({**c["claims"][0]}), "used twice"),
    (lambda c: c["claims"].append({**c["claims"][0], "id": "zz", "section": "nowhere"}), "unknown sections"),
    (lambda c: c["claims"][0].update(kind="vibe"), "kind"),
    (lambda c: c["sections"].update(market="\x1b[2Kfake"), "control"),
    (lambda c: c.update(extra=1), "extra"),
])
def test_malformed_deliverables_rejected(studio, breakage, message):
    run = studio.start(BRIEF, "bad", agents=["market-research"]).id
    content = deliverable(studio, "market-research")
    breakage(content)
    with pytest.raises(ValueError, match=message):
        do(studio, run, "create-market-research", lambda a, tok: studio.submit(run, "create-market-research", a, tok, content))
    assert next(t for t in studio.tasks(run)).status == "claimed"  # nothing stored; the agent can retry


def test_identity_needs_palette_and_evaluator_needs_every_score(studio):
    run = studio.start(BRIEF, "vi", agents=["visual-identity"]).id
    content = deliverable(studio, "visual-identity")
    content.pop("palette")
    with pytest.raises(StudioError, match="palette"):
        do(studio, run, "create-visual-identity", lambda a, tok: studio.submit(run, "create-visual-identity", a, tok, content))
    run2 = studio.start(BRIEF, "ev", agents=["independent-evaluator"]).id
    partial = deliverable(studio, "independent-evaluator")
    partial["scores"] = partial["scores"][:3]
    with pytest.raises(StudioError, match="score every rubric dimension"):
        do(studio, run2, "create-independent-evaluator", lambda a, tok: studio.submit(run2, "create-independent-evaluator", a, tok, partial))


def test_reviews_must_target_real_parts(studio):
    run = studio.start(BRIEF, "tgt", agents=["market-research", "brand-strategist"]).id
    do(studio, run, "create-market-research", lambda a, tok: studio.submit(run, "create-market-research", a, tok, deliverable(studio, a)))
    task = "review-market-research-by-brand-strategist-r1"
    token = studio.claim(run, task, "brand-strategist")["token"]
    ctx = studio.context(run, task, "brand-strategist", token)
    assert "market" in ctx["valid_targets"] and "strategy" in ctx["rubric_dimensions"]
    with pytest.raises(StudioError, match="unknown: nonsense"):
        studio.review(run, task, "brand-strategist", token, review_content("nonsense"))


def test_run_finishes_when_every_task_is_done(studio):
    run = studio.start(BRIEF, "fin", agents=["brand-strategist"]).id
    assert studio.run(run).status == "running"
    drive(studio, run)
    assert studio.run(run).status == "finished"


def test_auditor_reviews_with_the_rest_of_the_brand(studio):
    run = studio.start(BRIEF, "aud", agents=["brand-strategist", "visual-identity", "consistency-auditor"]).id
    for a in ("brand-strategist", "visual-identity"):
        do(studio, run, f"create-{a}", lambda ag, tok, a=a: studio.submit(run, f"create-{a}", ag, tok, deliverable(studio, ag)))
    task = "review-visual-identity-by-consistency-auditor-r1"
    ctx = do(studio, run, task, lambda a, tok: studio.context(run, task, a, tok))
    assert [d["id"] for d in ctx["brand_so_far"]] == ["brand-strategist-v1"]  # the rest of the brand, not the target


def test_reviewers_see_their_own_work(studio):
    run = studio.start(BRIEF, "own", agents=["brand-strategist", "commercial-strategy"]).id
    for a in ("commercial-strategy", "brand-strategist"):
        do(studio, run, f"create-{a}", lambda ag, tok, a=a: studio.submit(run, f"create-{a}", ag, tok, deliverable(studio, ag)))
    task = "review-brand-strategist-by-commercial-strategy-r1"
    ctx = do(studio, run, task, lambda a, tok: studio.context(run, task, a, tok))
    assert ctx["your_deliverable"]["id"] == "commercial-strategy-v1"
    assert ctx["deliverable"]["id"] == "brand-strategist-v1"


# --- criticism, revision and disagreements -----------------------------------------------------------

def test_revision_keeps_original_and_traces_it(studio):
    run = studio.start(BRIEF, "rev", agents=["market-research", "brand-strategist"]).id
    drive(studio, run)
    versions = {d.id: d for d in studio.deliverables(run)}
    assert {"market-research-v1", "market-research-v2"} <= versions.keys()
    assert versions["market-research-v2"].previous == "market-research-v1"
    assert versions["market-research-v1"].content.sections["market"] == "market-research on market"


def test_every_criticism_needs_a_reply_and_acceptance_needs_a_revision(studio):
    run = studio.start(BRIEF, "reply", agents=["market-research", "brand-strategist"]).id
    do(studio, run, "create-market-research", lambda a, tok: studio.submit(run, "create-market-research", a, tok, deliverable(studio, a)))
    rv = "review-market-research-by-brand-strategist-r1"
    do(studio, run, rv, lambda a, tok: studio.review(run, rv, a, tok, review_content("market")))
    t = "respond-market-research-r1"
    token = studio.claim(run, t, "market-research")["token"]
    with pytest.raises(StudioError, match="reply to every criticism"):
        studio.respond(run, t, "market-research", token, {"replies": []})
    with pytest.raises(StudioError, match="include the revised deliverable"):
        studio.respond(run, t, "market-research", token,
                       {"replies": [{"criticism": f"{rv}:c1", "action": "accept", "justification": "yes"}]})


def test_rejected_high_criticism_becomes_a_tracked_disagreement(studio):
    run = studio.start(BRIEF, "rej", agents=["market-research", "brand-strategist"]).id
    drive(studio, run, reviewer=lambda a, d: review_content(next(iter(d.content.sections)), severity="high"),
          responder=lambda s, t, r: default_response(s, t, r, action="reject"))
    d = next(x for x in studio.disagreements(run) if x.trigger == "rejected_criticism")
    assert d.kind == "strategic" and d.status == "open" and len(d.positions) == 2


def test_repeated_revision_without_resolution_escalates(studio):
    run = studio.start(BRIEF, "loop", agents=["market-research", "brand-strategist"], max_rounds=2).id

    def stubborn(s, t, reviews):  # accepts every point but never changes the section
        out = default_response(s, t, reviews)
        current = next(d for d in s.deliverables(t.run) if d.id == t.target)
        out["revision"]["sections"] = dict(current.content.sections)
        return out

    drive(studio, run, reviewer=lambda a, d: review_content(next(iter(d.content.sections)), severity="high"), responder=stubborn)
    rounds = {t.round for t in studio.tasks(run) if t.kind == "respond"}
    assert rounds == {1, 2}  # bounded: one extra round, not endless
    assert any(d.trigger == "unresolved_after_rounds" for d in studio.disagreements(run))


def test_unresolved_items_are_escalated(studio):
    run = studio.start(BRIEF, "esc", agents=["market-research", "brand-strategist"]).id

    def escalate(s, t, reviews):
        return {**default_response(s, t, reviews), "unresolved": ["Legal: can the maker's name appear near schools?"]}

    drive(studio, run, responder=escalate)
    assert any(d.trigger == "escalated" and "Legal" in d.summary for d in studio.disagreements(run))


def test_contradictions_between_agents_are_flagged(studio):
    run = studio.start(BRIEF, "contra", agents=["brand-strategist", "commercial-strategy"]).id
    picks = {"brand-strategist": {"price_tier": "premium"}, "commercial-strategy": {"price_tier": "budget"}}
    drive(studio, run, creator=lambda a: deliverable(studio, a, decisions=picks[a]))
    d = next(x for x in studio.disagreements(run) if x.trigger == "contradiction")
    assert set(d.parties) == {"brand-strategist", "commercial-strategy"} and "premium" in d.summary


def test_unsupported_claims_and_unjustified_agreement_flagged(studio):
    run = studio.start(BRIEF, "evid", agents=["market-research", "brand-strategist"]).id
    praise = {"criticisms": [], "summary": "great", "scores": [{"dimension": "strategy", "score": 9, "confidence": "high", "rationale": "great"}]}
    drive(studio, run, creator=lambda a: deliverable(studio, a, unsupported=(a == "market-research")),
          reviewer=lambda a, d: praise)
    triggers = {d.trigger for d in studio.disagreements(run)}
    assert {"unsupported_claim", "unjustified_agreement"} <= triggers


def test_score_gaps_over_three_points_flagged(studio):
    run = studio.start(BRIEF, "gap", agents=["market-research", "brand-strategist", "commercial-strategy"]).id
    scores = {"brand-strategist": 9, "commercial-strategy": 4}
    drive(studio, run, reviewer=lambda a, d: review_content(next(iter(d.content.sections)), score=scores.get(a, 6)))
    assert any(d.trigger == "score_gap" and "strategy" in d.summary for d in studio.disagreements(run))


def test_locked_values_accessibility_and_culture_flagged(studio):
    run = studio.start(BRIEF, "risk", agents=["visual-identity", "creative-director"], brand="sample").id
    bad_palette = {"colors": {"lead": {"value": "#A8D5C5", "role": "lead"}, "paper": {"value": "#FAF6EE", "role": "neutral"}},
                   "pairs": [{"foreground": "lead", "background": "paper"}]}
    drive(studio, run, creator=lambda a: deliverable(studio, a, palette=bad_palette, art={"style": "warli"},
                                                     decisions={"positioning": "The cheapest lamp"}))
    triggers = {d.trigger for d in studio.disagreements(run)}
    assert {"locked_value", "accessibility", "cultural"} <= triggers


# --- resolution, scoring and human approval ------------------------------------------------------------

def test_orchestrator_routes_but_cannot_settle(studio):
    run = studio.start(BRIEF, "res", agents=["brand-strategist", "commercial-strategy"]).id
    picks = {"brand-strategist": {"price_tier": "premium"}, "commercial-strategy": {"price_tier": "budget"}}
    drive(studio, run, creator=lambda a: deliverable(studio, a, decisions=picks[a]))
    d = next(x for x in studio.disagreements(run) if x.trigger == "contradiction")
    with pytest.raises(StudioError, match="orchestrator may set"):
        studio.resolve(run, d.id, "orchestrator", "resolved", "the strategist is right about price tier")
    with pytest.raises(StudioError, match="may not use studio_resolve"):
        studio.resolve(run, d.id, "brand-strategist", "resolved", "I win because I am the strategist here")
    studio.resolve(run, d.id, "orchestrator", "needs_human", "pricing is a business decision for the founders")
    with pytest.raises(StudioError, match="waits for a person"):
        studio.resolve(run, d.id, "independent-evaluator", "resolved", "evidence favours budget in school canteens")
    studio.decide(run, d.id, "approve", "go budget", "founder")
    after = next(x for x in studio.disagreements(run) if x.id == d.id)
    assert after.status == "resolved" and after.resolved_by == "person:founder"
    assert studio.approvals(run)[0].decided_by == "founder"


def test_scoring_kept_apart_and_inconsistency_flagged(studio):
    run = studio.start(BRIEF, "score", agents=["market-research", "brand-strategist", "independent-evaluator"]).id
    low = [{"dimension": d.id, "score": 2 if d.id == "strategy" else 7, "confidence": "medium", "rationale": "r", "evidence": ["x"]}
           for d in studio.rubric().dimensions]
    drive(studio, run, creator=lambda a: deliverable(studio, a, scores=low if a == "independent-evaluator" else None),
          reviewer=lambda a, d: review_content(next(iter(d.content.sections)), score=8))
    report = studio.report(run)
    expected = sum((2 if d.id == "strategy" else 7) * d.weight for d in studio.rubric().dimensions) / 10
    assert report["brand_quality"]["score_out_of_100"] == pytest.approx(expected)
    assert set(report) >= {"brand_quality", "rule_compliance", "process_quality", "market_performance"}
    assert report["market_performance"].startswith("not measured")
    assert any(d.trigger == "scoring_inconsistency" for d in studio.disagreements(run))


def test_studio_proposals_still_need_a_person(studio):
    run = studio.start(BRIEF, "prop", agents=["visual-identity"], brand="sample").id
    drive(studio, run)
    with pytest.raises(StudioError, match="may not use studio_propose"):
        studio.propose(run, "visual-identity", "colors.glow", "#F0B04A", "warmer", "visual-identity-v1")
    p = studio.propose(run, "orchestrator", "colors.glow", "#F0B04A", "warmer", "visual-identity-v1")
    assert p["status"] == "open" and p["proposed_by"].startswith("studio:")
    assert studio.store.core("sample").colors["glow"].value == "#E8A33D"  # unchanged until a person approves


def test_records_are_versioned_and_audited(studio):
    run = studio.start(BRIEF, "audit", agents=["market-research", "brand-strategist"]).id
    drive(studio, run)
    ops = [e["op"] for e in studio.events(run)]
    assert ops[0] == "start" and {"claim", "submit", "review", "respond"} <= set(ops)
    folder = studio._dir(run)
    assert (folder / "deliverables/market-research-v1.yaml").exists() and (folder / "events.jsonl").exists()


def test_dashboard_and_json_cli(studio, home, monkeypatch, capsys):
    run = studio.start(BRIEF, "dash", agents=["market-research", "brand-strategist", "independent-evaluator"]).id
    drive(studio, run)
    html = render(studio, run)
    assert html.startswith("<!DOCTYPE html>") and "Peer reviews" in html and "Brand quality" in html
    monkeypatch.setenv("BRANDOS_HOME", str(home))
    monkeypatch.setenv("BRANDOS_BRANDS", str(home / "brands"))
    import brandos.studio.agent_cli as ac
    monkeypatch.setattr(ac, "Store", lambda: Store(home, brands=home / "brands"))
    assert agent_cli(["status", json.dumps({"run": run})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["finished"] is True
    assert agent_cli(["claim", json.dumps({"run": run, "task": "nope", "agent": "market-research"})]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_registry_is_complete(studio):
    specs = studio.agents()
    assert len(specs) == 11
    for s in specs.values():
        assert s.purpose and s.responsibilities and s.authority and s.outside_authority and s.inputs and s.outputs
        assert s.tools and s.criteria and s.escalate_when and s.done_when
    agents_dir = PROJECT / "agents"
    assert {p.stem for p in agents_dir.glob("*.md")} == set(specs) - {"orchestrator"}
    for p in agents_dir.glob("*.md"):
        front = yaml.safe_load(p.read_text().split("---")[1])
        assert front["name"] == p.stem and front["description"]
