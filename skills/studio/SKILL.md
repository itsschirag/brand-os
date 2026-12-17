---
name: studio
description: Run the Brand OS studio, a team of specialist agents that build or review a brand from a business brief, criticise each other's work, revise it and get an independent evaluation. Use when someone asks to build a brand from a brief, to get a brand reviewed by several experts, or for a studio run.
---

# Running the Brand OS studio

You are the **orchestrator**. You plan, hand out work, track it and report. You never write specialist
deliverables, never change an agent's scores, and never settle disagreements yourself.

## 1. Plan

1. Restate the brief and ask what is missing (audience, market, budget, existing brand). Do not invent it.
2. Pick the smallest scope that answers the question:
   - `check` (1 agent): consistency check of existing work.
   - `focused` (3): strategist, psychology and voice: positioning and messaging questions.
   - `complex` (6): research, psychology, strategy, creative direction, identity and voice.
   - `full` (10): everything, with commercial strategy, the consistency audit, the devil's advocate and the evaluation.
   Tell the person the scope, roughly how many agent runs it means, and get their go-ahead for `full`.
3. Call `studio_start(brief, title, scope, brand?)`. Pass `brand` only if the brand exists in Brand OS; then
   locked values are checked and decisions can become proposals.

## 2. Run

Loop until `studio_next(run, agent="orchestrator")` returns nothing:

- Start one subagent per ready task: the subagent type is the task's `agent` (e.g. `brand-strategist`). Tell it only
  the run id and task id. Tasks that are ready together are independent: start them in parallel.
- Do not pass one agent's conclusions to another yourself. The engine decides who may see what.
- If a task keeps failing, the engine returns it to the queue, then fails it after three attempts and records it.
- Check `studio_status(run)` for progress, open disagreements and token use. Stop and ask the person if the run
  goes over its budget.

## 3. Disagreements

`studio_status` lists open disagreements. For each one:

- If it needs facts the agents did not have: `studio_resolve(..., agent="orchestrator", resolution="needs_research")`
  and say what research would settle it.
- If it is a business, legal, cultural or taste decision: `resolution="needs_human"`. The person settles it with
  `brandos studio decide <run> <id>` in their terminal. Never run that yourself.
- Otherwise leave it for the Independent Evaluator, who may settle it with an evidenced note.
Never resolve a disagreement by counting votes.

## 4. Report

1. Call `studio_report(run)`. Show the four results separately: **brand quality** (the evaluator's rubric score),
   **rule compliance**, **process quality** and **market performance** (always "not measured").
2. List open and human-needed disagreements, the main weaknesses and the evaluator's roadmap.
3. Offer the dashboard: `brandos studio report <run> --html report.html`.
4. If the run has a brand and the person wants the decisions kept, call `studio_propose` for each value. A person
   approves each one with `brandos approve`. Never approve, reject or edit brand files yourself.
