# Performance and cost

## Use only the agents a task needs

| Scope | Agents | Agent tasks in one round |
|---|---|---|
| `check` | Consistency Auditor | 1 |
| `focused` | Strategist, Psychology, Voice | 10 |
| `complex` | Research, Psychology, Strategist, Creative Director, Visual Identity, Voice | 23 |
| `full` | all 10 workers | 45 |

These are the task counts from scripted runs where every point was settled in one round (creations, one review
per routing edge, one response per reviewed deliverable). A second round adds a review per reviewer with open
points, and a response. `agents=[...]` picks an exact team.

## Controls

- **Parallel where independent:** tasks that are ready together have no dependency on each other.
- **Sequential where dependent:** phases wait for earlier phases to finish, including their reviews.
- **Bounded revision:** `max_rounds` (default 2); then a disagreement, not another round.
- **Leases and retries:** a claimed task returns to the queue after `lease_minutes` (default 30) and fails after
  `max_attempts` (default 3).
- **Token tracking:** agents report `usage` with each submission; `studio_status` totals it per agent and flags
  `over_budget` against `budget_tokens`.
- **Caching:** rules load once and are cached by file time; approved brand values are read, not regenerated.
- **Structured messages, not chat:** agents exchange validated records only.

## Engine cost

The engine is file-based. A scripted full run (45 tasks, every record written to disk) took about 2.2 seconds of
engine time on the development machine; the complex scope took 0.9 seconds. Model time dominates every real run.
