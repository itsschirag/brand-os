# Evaluation framework

The report keeps four results apart, because a brand can be compliant and weak, or attractive and incoherent.

| Result | Who produces it | How |
|---|---|---|
| **Brand quality** | Independent Evaluator | 10 rubric dimensions, 0-10 each, weighted to a score out of 100 |
| **Rule compliance** | the engine | accessibility, cultural and locked-value findings |
| **Process quality** | the engine | claims by kind, unsupported claims, criticisms and replies, revisions, disagreements, tasks, tokens |
| **Market performance** | nobody | always "not measured": only customers and sales can show it |

## Rubric (`studio/rubric.yaml`)

| Dimension | Weight |
|---|---:|
| Brand strategy | 15 |
| Differentiation | 15 |
| Audience resonance | 12 |
| Brand psychology | 10 |
| Visual identity | 12 |
| Brand voice | 8 |
| Brand coherence | 10 |
| Cultural relevance | 5 |
| Scalability | 5 |
| Commercial viability | 8 |

Anchors: 0 missing or harmful; 3 generic or contradicted; 5 workable but not distinctive or assumption-only;
7 strong, specific and evidenced; 10 exceptional and hard to copy. Each dimension in the file also states its
criteria and the evidence that should back a score. Every score carries a confidence and a rationale.

## Consistency checks on scores

- Reviewers more than 3 points apart on a dimension of the same deliverable → `score_gap` disagreement.
- The evaluator more than 3 points from the reviewers' mean → `scoring_inconsistency` disagreement.
- High scores with no evidenced findings → `unjustified_agreement`.

The orchestrator never edits scores; the report shows the evaluator's score next to the reviewers' mean.
