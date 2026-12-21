# Projects and submissions

A project groups work under a brand: a campaign, a launch, a new site. Designers submit work to it. Brand OS
reviews each submission and keeps it with its review. A person approves it, asks for changes or rejects it, with a
reason. Approved work becomes a reference for later reviews; rejected work is listed as work to avoid.

Nothing here lets an agent decide, and nothing gives a design a score.

You need a company brand repo with `company.yaml` (see [Use the whole thing](use-the-whole-thing.md)): people are
checked against it. Projects do not work in a single project's `.brand-os/brands`.

## Who may do what

Roles come from `company.yaml`.

| Who | May |
|---|---|
| `founder`, `creative-director`, `brand-manager` | create a project, change it, add or end an exception, decide on a submission they did not make |
| the project's lead | change the project, withdraw a submission, submit work |
| the project's team | submit work and revisions |
| the submitter | withdraw their submission |

A decider may not decide on work they made: the submission or any revision of it. In a one-person company, submit
`--by` the person who made the work.

`--as` names who you are. Before logins (a later phase) it is self-declared: the check is against accidents, not
fraud. The terminal's login name is recorded with every change, as a record, not as proof.

Freelancers and agencies may be limited to some brands and projects in `company.yaml`:

```yaml
people:
  - id: sam
    name: Sam
    role: designer
    type: freelance
    brands: [acme]
    projects: [spring]
```

With `--as sam` (or `BRANDOS_AS=sam` in the environment), `brandos project list`, `brandos submissions`,
`brandos project show`, `brandos exception list` and the brief show only the spring project of acme, and asking for
another project gets the same answer as asking for one that does not exist. The references of a review leave out
the other projects' work, both in a new review and in a review stored with a submission: `brandos submission show`
lists only the references Sam may see, even when the submitter could see more. The MCP read tools do the same with
`as_person` or `BRANDOS_AS`. A name that is not in `company.yaml` is refused. This is a record of what Sam should
see, not access control: anyone with the repo can read every file.

## Make a project

A person, at a terminal:

```bash
brandos project new acme spring --name "Spring campaign" --lead chirag --assign priya --assign sam \
  --goal "Launch the spring lamp" --channel instagram --due 2027-03-01 --as chirag
```

Brand OS shows the project and asks you to type `acme/spring`. Anything else changes nothing. The project lives in
`brands/acme/projects/spring/`: `project.yaml` and its `history.yaml`.

Read it:

```bash
brandos project list acme
brandos project show acme/spring
brandos project brief acme/spring
brandos project brief acme/spring --out spring-brief.html
```

The brief holds what a designer needs: the goal, the channels, the strategy, voice, colours, fonts and art
direction, the patterns the project uses with their examples, and the project's approved work so far. With `--out`
it is one HTML page that works offline. Like the brand book (`brandos book <id> --out FILE`), it is never written inside the brands folder,
through a link or a hard link, or over a folder, and replaces a file only with `--force`.

Change it (status, people, dates, goal, channels):

```bash
brandos project change acme/spring --as chirag --reason "Waiting for stock" --status paused
brandos project change acme/spring --as chirag --reason "Maya joins" --assign maya --unassign sam
```

Each change raises the project's version and is added to its history. A paused or done project takes no
submissions.

### Project patterns

A person may add `brands/acme/projects/spring/patterns.yaml`, with the same format as the brand's `patterns.yaml`.
A project adds patterns; it never overrides one. A project pattern with the id of a brand pattern is refused.

## Submit work

Anyone on the project team, or an agent for them; no terminal is needed:

```bash
brandos submit acme/spring poster.svg --pattern social-post --by priya --values values.yaml --note "First go"
```

`values.yaml` holds the values read back from the real design, as `brandos review` takes them:

```yaml
colors: ["#1F5C4A", "#FAF6EE"]
pairs:
  - {foreground: "#1C1B19", background: "#FAF6EE", use: text}
fonts: [Fraunces, Inter]
size: 1080x1080
```

Brand OS reviews the values against the pattern inside the project, then stores the files and the review as
submission `s1`, revision `r1`, in `brands/acme/projects/spring/submissions/s1/`. The record names the brand
version, the patterns, the project version, the Brand OS version and the rule set it was reviewed against.

- Files: at most 20, at most 25 MB each, `svg`, `png`, `jpg`, `jpeg`, `pdf` or `webp`, with plain lower-case names.
  Rename `Poster.SVG` to `poster.svg`.
- A link, a hard link, a pipe or a file that changes while it is copied is refused.
- An agent's `submit_work` copies only files inside the folder the server runs in.
- A file inside the brands folder, such as another submission's file, is refused: submit your own file.

After a person asks for changes, add a revision:

```bash
brandos submit acme/spring poster-v2.svg --by priya --values values.yaml --revise s1
```

Earlier revisions are never changed. An approved, rejected or withdrawn submission takes no revision.

List and read submissions:

```bash
brandos submissions acme
brandos submissions acme/spring --state open --by priya
brandos submission show acme/spring/s1
```

## Decide

A person who may decide, at a terminal:

```bash
brandos submission approve acme/spring/s1 --as maya --reason "Clear and on brand. Keep the corner mark."
brandos submission request-changes acme/spring/s1 --as maya --reason "Headline too small" --feedback notes.md
brandos submission reject acme/spring/s1 --as maya --reason "Two messages in one post"
brandos submission withdraw acme/spring/s1 --as priya --reason "Wrong file"
```

Brand OS shows the latest revision, its files and its review, then asks you to type that revision's full path, such
as `acme/spring/s1/r2`. Anything else changes nothing. If someone added a revision after you looked, the path you
saw is no longer the latest and the decision is refused: look again.

The reason is stored word for word. `--feedback` is a text file stored with a request for changes.

If the brand, its patterns or the project changed since the latest revision was reviewed, the decision is refused.
Submit a revision with a new review, or decide anyway with `--accept-stale`; the decision then records both what
the work was reviewed against and what is current.

Approved and rejected work is added to `brands/acme/memory/index.yaml`. From then on, a review of the same pattern
lists up to 5 approved submissions as references (same project first, newest first) and up to 3 rejected ones as
work to avoid, each with its reason:

```bash
brandos review acme --pattern social-post --project spring --colors "#1F5C4A" --fonts Inter
brandos review acme --pattern social-post --project spring --colors "#1F5C4A" --fonts Inter --as sam
```

A sub-brand's reviews list only its own approved work, never its parent's.

## Exceptions

A project may relax a warning-level rule for a while, for one pattern or for all:

```bash
brandos exception add acme/spring --rule follow-the-pattern --owner chirag --as chirag \
  --reason "Square test for the print run" --until 2027-01-31 --pattern social-post
brandos exception list acme/spring
brandos exception end acme/spring e1 --as chirag --reason "Test over"
```

You type `acme/spring` to confirm. `--until` is required and at most 365 days ahead. In that project's reviews the
finding stays, marked `excepted`, with the exception's owner, reason and date; it never disappears. After the date
it is a warning again and the review says the exception expired.

A must-pass rule cannot be excepted, and neither can a locked pattern. An exception written by hand that breaks this
is never applied, and `brandos validate` reports it.

## Checks

`brandos validate` also checks projects, submissions, memory and exceptions:

- errors: people not in `company.yaml`, a missing submitted file or one whose bytes changed (by sha256), a decision
  by its own maker or by a role that may not decide, a memory entry with no submission, two memory entries for one
  submission (from a git merge of two clones), an exception that may not apply;
- warnings: an expired exception that was never ended, a decider whose role has changed since.

It exits 1 on an error, so CI fails.

`brandos migrate` reads every project file and lists it as current. All of them use `schema_version: 1`.

## Working with git

Brand OS never commits or pushes. Submissions and decisions are files: commit them. Two clones that each submit
take the same id `s3`, and two decisions merged from two branches can conflict. Submit and decide from one
up-to-date clone, and pull first. Large image files are your choice; Git LFS works.
