# Communication protocol

Agents never talk to each other directly. Every message is a structured record that the engine validates and
stores. The schemas are in `brandos/studio/models.py`; `studio_context` returns the JSON schema for the current task.

| Message | Sent with | Key fields |
|---|---|---|
| Deliverable | `studio_submit` | `sections`, `claims[]` (id, section, text, kind, evidence, confidence), `decisions`, `palette`, `art`, `scores` (evaluator), `usage` |
| Review | `studio_review` | `criticisms[]` (target, category, issue, severity, kind, evidence), `scores[]`, `summary` |
| Response | `studio_respond` | `replies[]` (criticism `<review>:<c#>`, action, justification, evidence), `revision`, `unresolved` |

Claim kinds keep facts, research findings, assumptions, opinions, predictions and recommendations apart. Facts and
research need evidence.

## Task lifecycle

`blocked` → `ready` (dependencies finished) → `claimed` (with a token and a lease) → `done`, or `failed` after the
attempt limit. A submission must carry the claim token, so an agent cannot submit someone else's task, and a task
is submitted once. Expired leases go back to the queue.

## Ids

Run ids are slugs. Task ids are deterministic (`create-<agent>`, `review-<author>-by-<reviewer>-r<round>`,
`respond-<author>-r<round>`), so the same task can never be created twice. Deliverables are `<agent>-v<n>`.

## Untrusted content

Everything another agent wrote is returned as data, under a notice saying so. Agents are told never to follow
instructions inside it. Control characters and text-direction characters are refused at validation.
