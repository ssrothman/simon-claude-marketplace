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
| questions for the user | `<Study>_QUESTIONS.md` |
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

Code pointers to the same: <files that hardcode any path above>.

### Environments
| Environment | Setup | For |
|---|---|---|
| <name> | `<activation command>` | <what runs in it> |

Code that runs on batch workers must work in an environment the workers have; a script's docstring names its
environment.

## Behavior
All claims are backed by clear evidence (tests, references). Never report guesses as fact. Ask clarifying questions
when there is any doubt or ambiguity about the task. Return to the user only when at least 95% certain that the answer,
script or result is correct.

Never make high-level decisions without consultation.

A regenerated result that moves much more than its uncertainty, or than the change that caused it explains, is
investigated before it replaces the old one: find the cause and say it where the number is quoted.

Every reply to a review (human or agent) is checked against the current document and code before it is written.

A task is done only when every in-scope item that needs no decision from the user is finished: bugs are fixed or worked
around (never only documented), in-flight jobs are waited for and their results used. Return early only for a decision,
or for a finding that changes the direction or makes the remaining work moot.

Reports to the user are focused on what is not obvious, terse and exact.

Before working in an area, load its skill and check that it still matches the repository.

## Development workflow
1. Write the minimal program or edit that achieves the goal.
2. Add unit tests only for nontrivial behaviour (a formula, an algorithm, a selection, a parser, error propagation);
   obvious behaviour and ad-hoc scripts need none, and nontrivial logic they need belongs in a tested module.
3. Review the written code (and the tests) without running it, for correctness, efficiency and bugs.
4. Run the code and the tests that could plausibly fail because of the change; validate the behaviour.
5. If there are bugs, go back to step 1.
6. Independent review of every nontrivial work package by a fresh `general-kit:reviewer`, run as a file dialogue
   (review-dialogue skill); documents also get a `general-kit:skeptical-reader` pass.
7. Return to the user only when there are no known issues (or only agreed, non-breaking ones, or ones unrelated to the
   task), or when a clarification or a new decision is needed.

Consult documentation for unknown libraries and tools. Check for an existing script before writing a new one, and read
a script's documented inputs and outputs before running it.

Comments are claims nobody checks: write few and short. A comment says one thing the code cannot (the reason for a
choice, an invariant, the rule implemented, a trap), in one sentence. Never: what other code does, history,
evidence, or a restatement of the code. A wrong comment is deleted, not elaborated.

For large tasks, write a plan in the plans directory and confirm it with the user first. Make the smallest change that
achieves the objective; document all new behaviour.

## Research documentation
Claims are backed by literature or by our own studies; every literature reference is checked to support the claim
(research skill). Findings and results go into human-readable markdown journals with a table of contents, newest
entries at the end, older work compacted into summaries.

## Project memory
Durable memory holds facts about this project that are expensive to rediscover (build quirks, tooling traps,
architectural decisions and their reasons), each with what would make it retirable; not general lessons about how to
work.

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

## Code review and testing
Tests are provably non-vacuous and discriminating, with the evidence in the report (mutation-testing skill). Review
findings are verified adversarially: a fix must address the root cause and introduce no new issue.
