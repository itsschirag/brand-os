# Cross-validation

## Stages

1. **Independent creation.** Each agent's `create-<agent>` task waits until every earlier phase is finished
   (research → strategy → creative → identity → audit → challenge → evaluate). Agents in the same phase never see
   each other's work through the studio, and a same-phase reviewer's review task waits until that reviewer has
   submitted its own deliverable.
2. **Peer review.** When a deliverable is submitted, the engine creates one review task per reviewer from the
   routing table. Reviewers see the deliverable only, not each other's reviews. Each criticism must name a real
   section or claim, a category (correct, incorrect, missing, contradictory, unsupported, improve), a severity, a
   kind (factual, strategic, creative, subjective) and evidence.
3. **Response.** After all reviews of a round, the author gets a `respond` task. It must reply to every criticism
   (accept, partial or reject, with a justification) and include a revision if it accepted anything. The revision
   becomes `<agent>-v2`, with `previous: <agent>-v1`; v1 is never changed.
4. **Re-review.** If accepted points left their section unchanged, or high-severity points were only partly
   accepted, the reviewers who raised them review the revision in round 2. After `max_rounds` (default 2) the
   point becomes an `unresolved_after_rounds` disagreement instead of another round.
5. **Final audit and challenge.** The Consistency Auditor checks the finished work; the Devil's Advocate reviews
   every author and submits its challenge report.
6. **Evaluation.** The Independent Evaluator sees everything, including disagreements, and scores all 10 rubric
   dimensions with evidence and confidence.

## What the engine checks on every submission

- All required sections present; every section has at least one labelled claim; claim ids unique.
- Facts and research without evidence are flagged as unsupported.
- The identity deliverable must include a palette. Its pairs are checked for contrast; its signal colours for
  colour-blind confusion.
- Art choices are checked against the catalogue; cultural forms need a matching named culture.
- If the run is bound to a brand, values that differ from locked brand values are flagged.
- Key choices in `decisions` are compared across agents; different values for the same key are a contradiction.
- Text with control or direction-changing characters is refused, so agents cannot hide instructions.
