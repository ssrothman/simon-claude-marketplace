---
name: mutation-testing
description: Use on demand, not routinely - when a reviewer or the user doubts that a specific test or validation can fail, or when one passes suspiciously easily - to show it with a planted defect. Mutation recipe for Python and compiled code, the traps that make a mutant silently not run (stale bytecode, stale binaries, mtimes), and how to report the evidence.
---

# Mutation testing

A test is evidence only if a plausible bug makes it fail. Mutation checks are not routine: the first line of defence
is a validation of the result against a known answer, seen once to fail on a defective input. Use this skill when a
specific test or validation is in doubt: introduce the bug it exists to catch and show that it fails, then restore
the code and show that it passes.

## Choosing mutants
- The bug the test is meant to catch: a wrong sign or factor in a formula, a dropped term (e.g. a correlation), an
  off-by-one bin or boundary, a swapped argument, `<` vs `<=`, a skipped check (raise removed), the opposite branch
  of a condition, a default used instead of the configured value.
- One mutation per run; several that each target a different assertion.
- A mutant that leaves the tests green is a finding: either the test is vacuous for that behaviour (strengthen it)
  or the mutant is equivalent (say why).

## Recipe
1. Prefer mutating a **copy** of the code in scratch (copy the package and its tests; point the import path at the
   copy). The tree is never left mutated.
2. In place only when a copy is impractical: edit, run, restore with an edit, rerun green.
3. Run only the tests that cover the mutated code; record the command and the failing test.
4. The tool does steps 1 and 3: list the mutants in a JSON file (`[{"file": ..., "old": ..., "new": ..., "note": ...}]`,
   `old` occurring once), then `python3 ${CLAUDE_SKILL_DIR}/scripts/mutate.py --root <tree> --mutants m.json --test
   "<command>" [--build "<command>"] --table evidence.md [--scratch <project scratch>] [--exclude <big data>
   <build dir>]`. It copies the tree (no `.git`, no `__pycache__`, no excluded patterns; links stay links), checks
   that the unmutated copy passes, runs each mutant there with `PYTHONDONTWRITEBYTECODE=1`, and writes the table
   (killed, survived, build failed, bad pattern, timeout); exit 2 when one survived. A mutant of a file outside the
   copy (absolute, or through a link) is refused. Commands reach the real files for anything outside the copy: a
   build directory configured for the original tree builds the original sources, so exclude it and configure a fresh
   one with `--build`.

## Gotchas
- **Python bytecode:** `.pyc` files are validated by source mtime (whole seconds) and size, so a same-size mutation
  restored within a second leaves the mutant's bytecode in use (or the reverse). Run with `PYTHONDONTWRITEBYTECODE=1`
  and delete the package's and the tests' `__pycache__` before each run, or work on a copy.
- **Stale binaries:** a failed build leaves the previous binary or test executable in place, and the test runner runs
  it. Confirm each mutant compiled before reading test results; a mutant that leaves a variable unused or breaks
  syntax under `-Werror` fails to build and the stale binary passes.
- **mtimes:** restoring a file from an older copy (`cp -p`, `mv`) gives it an older mtime than the build, so the build
  system does not rebuild; `touch` restored sources before building.
- **Compile-fail tests:** check that a compiling mutant matches none of the expected-error patterns.
- **Caches and snapshots:** batch jobs and tarballs snapshot code at submission; mutate before snapshotting or not at
  all.

## Report
A table: mutation (file:line, what changed) | test run | result (failed as expected / survived). Report survivors
with their resolution. Keep this evidence in the reply or the review file, not in code comments.
