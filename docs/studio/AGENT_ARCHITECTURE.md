# Studio architecture

## What existed before the studio

Brand OS was one MCP server (`brandos/server.py`) over one store (`brandos/store.py`):

```
agent ──MCP──▶ server.py (11 tools) ──▶ store.py ──▶ brands/<id>/core.yaml, decisions.yaml, proposals/, history/
                                     ├─▶ checks.py, color.py (palette and design checks)
                                     └─▶ art.py (art dialogue and suggestions)
person ──terminal──▶ cli.py (validate, approve, reject, rollback, history, new, art)
```

- **Agents:** none. Brand OS served whichever single agent connected to it. `AGENTS.md` and the `brand-os` skill told
  that agent how to behave.
- **Orchestration, peer review, scoring:** none.
- **Governance:** agents propose; a person approves in a terminal. Every decision is recorded and versioned.

## Gaps the studio fills

| Needed | Before | Now |
|---|---|---|
| Specialist agents with defined scope | one general agent | 11 specs in `studio/agents.yaml`, 10 Claude Code subagents in `agents/` |
| Independent first drafts | n/a | the engine hides same-phase work until each agent has submitted |
| Peer review, response, revision | n/a | routed reviews, required replies, revisions kept as new versions |
| Disagreement tracking | n/a | 11 automatic triggers, routing to research or a person |
| Quality scoring | n/a | 10-dimension weighted rubric, kept apart from compliance and process |
| Cost control | n/a | scopes, bounded rounds, leases, attempt limits, token budget |

## Design

Brand OS cannot call AI models itself. So the studio is split in two:

- **The engine** (`brandos/studio/engine.py`) is the referee and the record. It plans tasks, enforces who may see
  and do what, validates every submission, detects problems, scores and reports. It is plain code and fully tested.
- **The agents** are Claude Code subagents (or any MCP client, or the `brandos-studio` JSON command). They do the
  thinking and talk only through the studio tools. The main session plays the orchestrator, following
  `skills/studio/SKILL.md`.

```
person ─▶ main Claude session (orchestrator, skills/studio)
             │ studio_start / studio_next / studio_status / studio_resolve / studio_report / studio_propose
             ▼
          engine.py ◀── studio_claim / studio_context / studio_submit / studio_review / studio_respond ── subagents
             │                                                                                       (agents/*.md)
             ├─▶ .brand-os/studio-runs/<run>/  run.yaml, tasks/, deliverables/, reviews/, responses/,
             │                                  disagreements.yaml, approvals.yaml, events.jsonl
             └─▶ store.propose()  ──▶  person approves with `brandos approve` (unchanged)
```

Files:

| File | Role |
|---|---|
| `studio/agents.yaml` | the agent registry: specs, routing, permissions |
| `studio/rubric.yaml` | the quality rubric and anchors |
| `brandos/studio/models.py` | message and record schemas |
| `brandos/studio/engine.py` | task manager, review engine, disagreement detection, scoring |
| `brandos/studio/dashboard.py` | the HTML dashboard |
| `brandos/studio/agent_cli.py` | `brandos-studio`, the JSON command for agents without MCP |
| `brandos/server.py` | 11 studio MCP tools alongside the original 11 |
| `brandos/cli.py` | `brandos studio list/status/report/decide` for people |
| `scripts/gen_agents.py` | builds `agents/*.md` from the registry |

## Limits

- The engine cannot tell whether an agent really researched something. It can only require evidence fields,
  flag their absence and let reviewers challenge them.
- Isolation is enforced for what the studio tools return. An agent with other tools (web, files) could still read
  run files on disk; the agent files limit subagents to studio and Brand OS tools.
- Runs are stored as files with a per-run lock; that is right for one machine, not for a shared server.
