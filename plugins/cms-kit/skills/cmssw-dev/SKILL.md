---
name: cmssw-dev
description: Use when changing, building or testing CMSSW packages and cmsRun configurations - scram builds and unit tests, TestProcessor tests, mutation checks of C++ tests, validation on MiniAOD, adding a configurable module parameter, and committing packages kept as git submodules. Batch production is cms-grid-production.
---

# CMSSW package development

The project's skill names the development area, the packages, their test data and validation recipes.

## Build and test
```
cd <CMSSW area>/src && eval $(scramv1 runtime -sh)
scram b -j8 && scram b runtests          # from $CMSSW_BASE/src, never via a symlinked package directory
```
- A change that alters physics output: run the package's validation recipe on test MiniAOD before reporting.
- Config-level tests (python unittest of the cmsRun configuration) run inside cmsenv.

## Traps
- scram compiles with `-Werror=missing-braces` (`std::array` needs `{{...}}`) and turns unused variables into errors.
- **Stale binaries:** a build that fails leaves the previous test binary in place, and `scram b runtests` runs it.
  Check that the build succeeded before reading test results.
- **mtime:** restoring a file with `cp -p`/`mv` of an older copy gives it an older mtime than the build, so scram does
  not rebuild; `touch` restored sources before `scram b`.
- Packages built standalone (CMake) still need `cmsenv` first, or compile-fail ctest cases can die on missing
  libraries (e.g. libisl).
- `edm::test::TestProcessor` needs `JobReportService` for `TFileService`; calling `testBeginRun` after `test()` crashed
  in `clearPrincipal`, so test run-level products first.

## Mutation checks (C++)
Tests must be shown to discriminate (general-kit mutation-testing). Per mutation: edit the source, `scram b` from
`src/`, **confirm it compiled** (a mutant that leaves a variable unused or breaks braces fails to build, and the stale
binary would pass), run the test, restore with an edit (or `touch` the restored file), rebuild, rerun. Report each
mutation and the failing test. Compile-fail ctest cases: check that a compiling mutant matches no expected-error regex.

## Adding a configurable parameter
No `fillDescriptions` default is relied on for a tracked parameter: it is set from the project's configuration. A new
parameter needs the module (`fillDescriptions` and its use, with a unit test if what it does with the value is
nontrivial), the configuration schema and default, the wiring in the package's python cff, and a run of the
configuration tests.

## Submodule commits
A requested commit that touches a package kept as a submodule covers both repositories: commit in the submodule first
(on its branch, never on a detached HEAD: check `git -C <pkg> status`), then the pointer bump in the parent
(`chore: bump <Pkg> (<what>)`, or inside the parent commit that needs it). Push only when asked, submodule first, so the
bump never points to an unpushed commit.
