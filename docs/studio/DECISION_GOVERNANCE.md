# Decision governance

## Disagreements

The engine opens a tracked item automatically when it sees:

| Trigger | When |
|---|---|
| `score_gap` | two reviewers more than 3 points apart on one dimension |
| `rejected_criticism` | an author rejects a high or critical criticism |
| `contradiction` | two agents give different values for the same decision key |
| `unsupported_claim` | a fact or research claim has no evidence |
| `locked_value` | a deliverable changes a locked brand value |
| `accessibility` | a palette pair fails contrast, or colours are confusable |
| `cultural` | a living tradition is used without naming the culture it comes from |
| `unresolved_after_rounds` | points still open after the round limit |
| `unjustified_agreement` | high scores with no evidenced findings |
| `task_failed` | a task ran out of attempts |
| `scoring_inconsistency` | the evaluator differs from the reviewers' mean by more than 3 |
| `escalated` | an author lists a question outside its authority in `unresolved` |

Each records its kind (factual, strategic, creative, subjective or process), the parties, their positions,
evidence and references.

## Who can do what

| Actor | May set |
|---|---|
| Orchestrator | `needs_research`, `needs_human` (route only) |
| Independent Evaluator | `resolved`, `accepted`, `rejected_with_justification`, `needs_research`, `needs_human`, with a note of at least a sentence |
| A person | approve or reject a `needs_human` item with `brandos studio decide`, in a terminal |
| Any other agent | nothing |

There is no majority vote. Once an item is `needs_human`, no agent can change it.

## Brand changes

The studio never writes to a brand. `studio_propose` (orchestrator only) creates an ordinary Brand OS proposal,
marked `studio:<run>:orchestrator`, with the deliverable as evidence. A person approves it with `brandos approve`,
exactly like any other change. Every studio action is appended to the run's `events.jsonl`; deliverables, reviews
and revisions are kept as separate files and are never overwritten.
