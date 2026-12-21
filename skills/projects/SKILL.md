---
name: projects
description: Work on a Brand OS project - read the project and its designer brief, make design work for one of its patterns, review the real values, and submit the files with submit_work so a person can approve, ask for changes or reject them. Use when a person names a project or campaign under a brand, asks for a designer brief, asks to submit or revise work, or asks what is waiting for a decision.
---

# Projects and submissions with Brand OS

A project groups work under a brand. You read it, make the work, review it and submit it. Brand OS stores the work
with its review. A person decides on it, in their own terminal. You never decide, and you never give a score.

## Before you make anything

1. Call `list_projects` for the brand, then `get_project` for the one the person means. Check its status is active.
   A paused or done project takes no work.
2. Call `get_brief` and read it whole: the goal, the channels, the approved values, the patterns the project uses
   and the approved work so far. Take exact values from `get_tokens`; never invent or round one.
3. Pick the pattern that fits the job from the brief or `get_patterns`. A pattern marked `project` belongs to this
   project only.
4. If you work for a freelancer or an agency, pass their id as `as_person` (or the person sets `BRANDOS_AS`): you
   then see only the projects they may see. It is a record, not access control; do not look past it.

## Make and review the work

1. Make the work with whatever connection you have: Figma, Canva, code or another tool. If you have none, say so.
2. Read the real values back from that tool: colours, foreground and background pairs, fonts and the size.
3. Call `review_design` with those values, the pattern and `project`. Show every code finding. A finding marked
   `excepted` still counts as a finding: say which exception covers it, its owner and its end date.
4. Compare the work yourself with the `references` (approved work) and `discouraged` (rejected work), and judge the
   rules in `judge_now`. Leave the rules in `for_people` to a person. Give no score.

## Submit it

1. Save the files inside the folder the server runs in (the company repo). `submit_work` copies nothing from
   elsewhere, and refuses links, hard links and pipes. Use plain lower-case names: `poster.svg`, not `Poster.SVG`.
2. Call `submit_work` with the brand, the project, the files, the pattern, `by` (the person who made the work: the
   project's lead or a team member, never you), the `values` you read back and a short `note`.
3. Report what came back: the submission id (such as `s1`), the revision, the stored review's findings, what was
   not checked, and `next_step`.
4. Tell the person how to decide, with the command in `next_step`:
   `brandos submission approve | request-changes | reject <brand>/<project>/s<n> --as <their id> --reason "..."`.
   They type the revision's full path to confirm. Never run it yourself, and never edit files under `projects/` or
   `memory/`.

## Revise it

When a person asked for changes, `get_submission` shows their reason and feedback on the latest revision. Make the
changes, review again, and call `submit_work` with `revise` set to the submission id (such as `s1`). The pattern
stays the submission's. Approved, rejected and withdrawn work takes no revision: submit new work instead.

## What only a person does

Creating or changing a project, deciding on a submission, withdrawing one, and adding or ending an exception are a
person's, in their terminal: `brandos project new`, `brandos project change`, `brandos submission approve`,
`brandos submission withdraw`, `brandos exception add` and the rest. No tool can do them. If one is needed, say so
and give the person the command.

When the brand, its patterns or the project changed after the work was reviewed, a decision is refused until the
work is revised with a new review, or the person decides with `--accept-stale`. Say which it is; let them choose.
