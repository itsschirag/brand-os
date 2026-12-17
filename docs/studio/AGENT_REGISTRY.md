# Agent registry

The source of truth is `studio/agents.yaml`. Each entry has the 13 parts of an agent specification:
identity (`id`, `name`, `team`), `purpose`, `responsibilities`, `authority`, `outside_authority`, `inputs`,
`outputs` and required `sections`, `tools`, `criteria`, communication (the studio protocol, shared by all),
`reviews` (peer-review duties), `escalate_when` and `done_when`.

After editing the registry, run `.venv/bin/python scripts/gen_agents.py` to rebuild `agents/*.md`.

| Agent | Team | Phase | Required sections | Reviews |
|---|---|---|---|---|
| Orchestrator | orchestration | none (main session) | none | none; plans, routes and reports |
| Market Research | strategy | research | market, competitors, trends, gaps, segments, personas, competitor_positioning, opportunities | Brand Strategist, Commercial Strategy |
| Consumer Psychology | strategy | research | emotional_positioning, motivations, trust, perception, attention_memory, purchase_behaviour, resonance | Brand Strategist, Creative Director, Brand Voice |
| Brand Strategist | strategy | strategy | purpose, vision, mission, positioning, promise, architecture, personality, differentiation | Market Research, Consumer Psychology, Creative Director, Brand Voice, Commercial Strategy |
| Commercial Strategy | business | strategy | commercial_positioning, pmf_hypotheses, pricing, portfolio, revenue, scalability, risks, validation_needed | Market Research, Brand Strategist |
| Creative Director | creative | creative | direction, concepts, aesthetics, philosophy, art_direction, differentiation | Consumer Psychology, Visual Identity, Consistency Auditor |
| Brand Voice | creative | creative | naming, tone, personality, messaging, taglines, story | Consistency Auditor |
| Visual Identity | creative | identity | logo, colours, typography, layout, illustration, applications, guidelines | Creative Director, Consistency Auditor |
| Consistency Auditor | quality | audit | touchpoints, rule_compliance, inconsistencies, verdict | Visual Identity |
| Devil's Advocate | quality | challenge | challenges, blind_spots, verdict | every other author |
| Independent Evaluator | quality | evaluate | assessment, strengths, weaknesses, critical_issues, roadmap (+ all 10 rubric scores) | nobody; scores the whole brand |

"Reviews" lists whose work the agent reviews. Read the other way, it gives the routing table: for example the
Brand Strategist is reviewed by Market Research, Consumer Psychology and Commercial Strategy (and the Devil's
Advocate), as the brief asked.

## Permissions (least privilege)

| Agent | Studio operations |
|---|---|
| Orchestrator | start, next, status, resolve (route only), report, propose |
| Specialists (7) | next, claim, context, submit, review, respond |
| Consistency Auditor | next, claim, context, submit, review, respond |
| Devil's Advocate | next, claim, context, submit, review |
| Independent Evaluator | next, claim, context, submit, resolve (settle with evidence) |

Every agent also gets the read-only Brand OS tools. No agent gets `propose_change` directly, and none can approve.
The engine checks the permission on every call, whatever client the call came from.
