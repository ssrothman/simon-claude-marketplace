# CLAUDE.md

This file provides guidance to Claude Code when working with code in this repository. Template from general-kit
(simon-claude-marketplace): replace every `<...>`, delete rows and sections that do not apply.

## Project overview
<What the project is, its main parts and where they live, and what it produces.> Work list: `TODO.md`; questions and
open decisions: `OPEN_QUESTIONS.md`.

## Project roles
The general-kit and cms-kit skills never name project paths; they read them here. When the current study changes,
update this table (and the code pointers listed under it).
| Role | Now |
|---|---|
| status file (steps, conventions, scope of the current study) | `<Study>.md` |
| plans directory (`<topic>_plan.md`, deleted once implemented) | `planning/` |
| questions for the user, and decisions made | `<Study>_QUESTIONS.md` |
| open questions for others (e.g. POGs) and open decisions | `OPEN_QUESTIONS.md` |
| journals (newest entries at the end, table of contents at the top) | `<Study>_JOURNAL.md`, `<area>/JOURNAL.md` |
| reviews directory (reviews outside a document) | `reviews/` |
| document (directory, main file) | `notes/<Study>/`, `<Study>.tex` |
| document figures (git-ignored) | `plots/<Study>/figures/` |
| plots directory (git-ignored) | `plots/` |
| literature directory (research skill: corpus, notes, reports, cache) | `literature/` |
| claims index (research skill; a checkout of the shared index repository) | `<e.g. ~/simon-claims-index/>` |
| bibliography of the document | `notes/<Study>/refs.bib` |
| safe-command rules (general-kit hook) | `.claude/safe_commands.json` |
| process registry (cmsplot) | `<path>/processes.yaml` |
| cms-kit options (EOS FUSE block) | `.claude/cms_kit.json` |
| POG documentation mirrors (cms-kit pog-recommendations, cms-datasets) | `<e.g. ~/nobackup/cms-wikis/>` |
| DAS cache for scripts (cms-kit cms-datasets) | `<path, if any>` |
| library (tested backbone code; scripts are thin wrappers around it) | `<package directory>` |
| documentation check (pre-commit) | `python3 tools/check_docs.py` |

Code pointers to the same: <files that hardcode any path above>.

### Environments
| Environment | Setup | For |
|---|---|---|
| <name> | `<activation command>` | <what runs in it> |

Code that runs on batch workers must work in an environment the workers have; a script's docstring names its
environment.

The sections from *Principles* to *Project memory* are generic: they can live once in a user-level
`~/.claude/CLAUDE.md` instead, leaving this file with the project facts.

## Principles
- **Evidence.** Every claim is backed by evidence (a run, a test, a reference). Guesses are never reported as fact;
  an inference is marked as one, with the test that would settle it.
- **Right the first time.** The cheapest place to catch a mistake is before the code exists, the next cheapest before
  a batch job runs. Effort goes there first (*Work packages*), and reviews are the second line, not the first.
- **Decide what is reversible, ask about what is not.**
  - Decide yourself, record the decision and its reason in the questions file under "Decisions made", and continue:
    code and directory structure, the structure of a document, names, refactors, which of several methods to try
    first, dropping or merging material that no longer serves the objectives. Git makes all of these reversible.
  - Ask first: the goals and scope of a study, anything that deletes or overwrites data, batch or storage use beyond
    the budget of the approved plan, anything outward-facing (messages, pushes to a default branch, publication),
    and anything on real data that the plan does not cover.
  - A question is asked when its answer would change the work materially and the repository cannot answer it; ask
    once, state the assumption, and carry on with everything that does not depend on it.
- **Bold on structure.** A document, a plan or a module layout is rebuilt when it no longer fits what we now know;
  nothing is kept because it exists. Each round of a document starts from the outline its current objectives call for
  (*Documents*).
- **Done** means every in-scope item that needs no decision is finished: bugs fixed or worked around (never only
  documented), in-flight jobs waited for and their results used. Return early only for a decision, or for a finding
  that changes the direction or makes the remaining work moot. Return only when at least 95% certain that the answer
  or result is correct.
- **Reports** are terse and exact, lead with the verdict, and say what is not obvious.
- Before working in an area, load its skill and check that it still matches the repository.

## Work packages
A work package is one result or one capability. Small edits skip to step 3.

1. **Method card**, written in the plan before any code:
   - *definition*: the exact quantity (formula, frame and axes, objects, level, sample, selection);
   - *prediction*: what we expect and why (a value, a range, a sign, a limit), or "unknown" with the control that
     will calibrate it;
   - *validation*: the known-answer checks that a wrong implementation would fail: recovery of an injected truth on
     an independent sample, a limiting case, a no-information control, a null test for every model shift. A
     validation counts only once it has been seen to fail on an input with a planted defect (a shifted truth, a
     swapped sample, a dropped term);
   - *reuse*: the library functions it uses, and where any new function will live;
   - *cost*: local time, batch CPU-hours, storage.
2. **Design check** for a new method, observable or statistical procedure: a fresh `general-kit:reviewer` reads the
   card only (no code exists yet) for conceptual errors: does the definition measure what the text says, are the
   conventions consistent, is the statistics valid, would the validation discriminate. Minutes, not hours.
3. **Implement.** Logic goes into the project's library; scripts are thin wrappers (*Code*). Read the code once
   without running it.
4. **Known-answer run**, locally, in minutes, on a subsample, end to end including the writing of outputs, compared
   with the card's prediction. No batch submission without it; the journal line of a submission names the check and
   its result.
5. **Batch** (batch-jobs skill): a pilot job whose output content is inspected, not only its exit code; then the
   rest, followed by a `/loop`.
6. **Read the result** against the prediction. A surprise is investigated before anything is built on it, and a
   2–3σ deviation is a surprise: it is never called consistent. After a regeneration, every sentence that quotes or
   interprets the changed numbers is reread. A
   regenerated result that moves by much more than its uncertainty, or than the change explains, is investigated
   before it replaces the old one, and the cause is stated where the number is quoted.
7. **Independent review** (review-dialogue skill): a substance pass by a fresh reviewer on the code and its results,
   before the result is scaled out or built upon where that is possible; a reader pass on every document draft,
   after the substance passes are closed. Reviews are file dialogues, run until every item is closed.
8. **Record**: the journal, and the documentation in the same commit as the code it describes.

## Code
- **Library first.** Nontrivial logic (a formula, an algorithm, a selection, a fit, error propagation, input and
  output of the project's data) lives in the project's library, once. Before writing a function, search the library;
  the second script that needs a piece of logic moves it to the library instead of copying it. Scripts parse
  arguments, call the library and write outputs.
- Library changes are minimal diffs that touch nothing unrelated. Scripts, documents and layouts follow *Bold on
  structure*.
- **Tests** are for library numerics and algorithms only, and each asserts a known answer (an analytic value, an
  injected truth, an independent implementation), not that the code does what the code does. No tests for
  configuration values, wiring, formatting or scripts. Mutation checks are not routine: they are run when a reviewer
  or the user doubts that a specific test discriminates (mutation-testing skill).
- Run the tests a change could plausibly break, not the whole suite.
- Consult the documentation of unknown libraries and tools. Check for an existing script before writing one, and read
  a script's documented inputs and outputs before running it.
- **Comments** are claims nobody checks: few and short. A comment says one thing the code cannot (the reason for a
  choice, an invariant, the rule implemented, a trap), in one sentence. Never: what other code does, history,
  evidence, a restatement of the code. A wrong comment is deleted, not elaborated.
- **Documentation** states each fact in one place, next to what it describes (a script's docstring names its inputs,
  environment and outputs); tables of scripts are generated from the docstrings. The project's documentation check
  passes before every commit.

## Documents
- Each round starts with an outline derived from the current objectives; existing material is moved into it,
  rewritten or dropped. The technical-note skill has the structure, pedagogy and evidence rules.
- Every result number in a document is generated, and a change of the generated numbers between two versions is
  listed and explained before it is reported.

## Reviews
- Replies to a review (human or agent) are checked against the current document and code before they are written.
- Findings are verified adversarially: a fix addresses the root cause and introduces no new issue.
- A nit is fixed and closed in the reply; only blocking, major and minor items go back to the reviewer.

## Research documentation
Claims are backed by literature or by our own studies; every reference is checked to support the claim (research
skill). Findings go into markdown journals with a table of contents, newest entries at the end, older work compacted.

## Plans
A large task has a plan in the project's plans directory: objectives, work packages with their method cards, the
batch and storage budget, and the decisions that are the user's. It is confirmed with the user before the work
starts, revised as the work teaches us (changes of scope are the user's decision, changes of route are not), and
deleted when the iteration closes; what is kept goes to the journal.

## Project memory
Durable memory holds facts that are expensive to rediscover (build quirks, tooling traps, decisions and their
reasons), each with what would make it retirable; not general lessons about how to work.

## Tooling
Plugins (simon-claude-marketplace): `general-kit` (research, bibliography, review-dialogue, technical-note,
mutation-testing, batch-jobs, project-scaffold; agents reviewer, skeptical-reader, source-extractor, source-verifier;
safe-command hook) and <`cms-kit` (cms-plotting, cms-datasets, pog-recommendations, cms-grid-production, eos-xrootd,
cmssw-dev, hep-sources, hepdata, nanoaod-skimming,
awkward)>.
Project skills in `.claude/skills/`: <name: what it adds>.

## Agent workflows
- Give sub-agents meaningful names. <Model and effort for sub-agents.>
- Agents are referred to by their session name, or their uuid when unnamed.

## Git and commits
Conventional commits, authored as <name and email>, with the trailer `Assisted-by: <harness>:<model-string>`. Commit
or push only when asked. PR descriptions and comments start with `:robot: AI text below :robot:`.
