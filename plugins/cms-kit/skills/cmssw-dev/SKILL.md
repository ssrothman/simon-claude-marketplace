---
name: cmssw-dev
description: Use when setting up, changing, building or testing CMSSW code and cmsRun configurations - choosing a release and SCRAM_ARCH, creating or switching a release area, cmssw-elX containers for older releases, git cms-addpkg, writing an EDAnalyzer/EDProducer and its configuration, inspecting EDM files (edmDumpEventContent, edmProvDump), scram builds and unit tests, TestProcessor tests, mutation checks of C++ tests, validation on MiniAOD, adding a configurable module parameter, and committing packages kept as git submodules. Batch production is cms-grid-production.
---

# CMSSW package development

The project's skill names the development area, the packages, their test data and validation recipes.

| Working on | Read |
|---|---|
| Choosing a release and arch, creating or switching an area, containers for old releases | [references/releases-and-containers.md](references/releases-and-containers.md), [scripts/setup-release.sh](scripts/setup-release.sh) |
| Inspecting EDM files; a first module, BuildFile and configuration | [references/edm-and-modules.md](references/edm-and-modules.md) |

## Build and test
```
cd <CMSSW area>/src && eval $(scramv1 runtime -sh)
scram b -j8 && scram b runtests          # from $CMSSW_BASE/src, never via a symlinked package directory
```
- A change that alters physics output: run the package's validation recipe on test MiniAOD before reporting.
- Config-level tests (python unittest of the cmsRun configuration) run inside cmsenv.

## Gotchas
- scram compiles with `-Werror=missing-braces` (`std::array` needs `{{...}}`) and turns unused variables into errors.
- **Stale binaries:** a build that fails leaves the previous test binary in place, and `scram b runtests` runs it.
  Check that the build succeeded before reading test results.
- **mtime:** restoring a file with `cp -p`/`mv` of an older copy gives it an older mtime than the build, so scram does
  not rebuild; `touch` restored sources before `scram b`.
- Packages built standalone (CMake) still need `cmsenv` first, or compile-fail ctest cases can die on missing
  libraries (e.g. libisl).
- `edm::test::TestProcessor` needs `JobReportService` for `TFileService`; calling `testBeginRun` after `test()` crashed
  in `clearPrincipal`, so test run-level products first.

From cms-ml/marketplace `cmssw` (the iminuit item: `lpc-condor`; MIT) unless marked checked:
- `cmsenv` is per shell: new terminals, batch jobs and `cmssw-elX` containers need `cmsset_default.sh` and `cmsenv`
  again. Config edits need no rebuild; `.cc`, `.h` and `BuildFile.xml` edits do.
- "not available for arch": the release is not built for this `SCRAM_ARCH` (`setup-release.sh <release> --list`).
- `git cms-addpkg` fails with "destination path ... already exists" unless `src/` was empty at `git cms-init`.
- `~/.local` shadows CMSSW's Python (`cannot import name 'version' from 'packaging'`): `export
  PYTHONNOUSERSITE=1`; extra packages go into `scram-venv` (check `scram tool list` first).
- `VarParsing("analysis")` renames the output when `maxEvents` is set (`hists.root` → `hists_numEvent1000.root`,
  checked on CMSSW_15_0_22).
- Read products through tokens (`consumes<>` in the constructor, `iEvent.get(token)`), not `getByLabel`.
- CMSSW's Python is old for fitting (CMSSW_15_0_21: iminuit 1.2): use an LCG view or a container for that.
- Open Data 2015 needs `CMSSW_7_6_7` and 2016 `CMSSW_10_6_30`, both `cmssw-el7` on EL9.

## Mutation checks (C++)
On demand, when a specific test is in doubt (general-kit mutation-testing). Per mutation: edit the source, `scram b`
from `src/`, **confirm it compiled** (a mutant that leaves a variable unused or breaks braces fails to build, and the
stale binary would pass), run the test, restore with an edit (or `touch` the restored file), rebuild, rerun. Report
each mutation and the failing test. Compile-fail ctest cases: check that a compiling mutant matches no expected-error
regex.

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
