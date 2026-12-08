# Releases, SCRAM_ARCH and OS containers

Read when choosing a CMSSW release, when `cmsrel` says a release is not available for the architecture, or when a
release must run on another OS than the host (e.g. an `slc7` release on an EL9 node).

Adapted from cms-ml/marketplace `cmssw` (MIT; parts from the CMS Open Data workshop CMSSW lesson, CC-BY 4.0).
`setup-release.sh` was checked on cmslpc on 2026-12-08.

## Choose the release (the user decides)
Never assume one; state which was used. In order:
1. The release the user names (`CMSSW_14_0_15`, or `14_0_15`).
2. The one active in the shell: `echo $CMSSW_VERSION $SCRAM_ARCH` (empty before `cmsenv`).
3. One fixed by the task: the project's existing area, its README or CI, or the release that produced the input
   (`dasgoclient -query="release dataset=<dataset>"`; `edmProvDump <file> | head` for each processing step).
4. Otherwise ask, suggesting the newest patch of the needed cycle (<https://cmssdt.cern.ch/SDT/ReleaseNotes/>).

Reading MiniAOD generally works with the production cycle or a newer one; re-running or extending a NanoAOD
production needs the campaign's cycle (`X_Y`).

## Set up an area: `scripts/setup-release.sh`
Creates an area for any release: picks `SCRAM_ARCH` (a build for the host OS, preferring the production compiler;
else the production arch from `/cvmfs/cms.cern.ch/releases.map`; else the newest build for the host CPU), reports
whether a `cmssw-elX` container is needed, and can copy user code from an old area. Results are `KEY=VALUE` lines on
stdout (`RELEASE`, `SCRAM_ARCH`, `AVAILABLE_ARCHS`, `PROD_ARCH`, `STATE`, `AREA`, `CONTAINER`, `ENV_CMD`).
```
setup-release.sh CMSSW_14_0_15 --list                 # archs it is built for; production marked
setup-release.sh CMSSW_14_0_15 --dir <parent>         # create the area
setup-release.sh CMSSW_10_6_30 --dry-run              # SCRAM_ARCH=slc7_amd64_gcc700, CONTAINER=cmssw-el7
setup-release.sh CMSSW_15_0_21 --from ../CMSSW_15_0_20  # new area + copy of src/ (no .git); warns for official packages
setup-release.sh CMSSW_15_0_21 --prod                 # the production arch (exact reproduction), container if needed
```
Exit codes: 2 usage, 3 release or arch not found, 4 the area exists, 5 bad `--from`. Old areas are never modified.
By hand: `source /cvmfs/cms.cern.ch/cmsset_default.sh; cmsrel CMSSW_X_Y_Z` (uses the current `SCRAM_ARCH`);
`scram -a <arch> project CMSSW <release>` for another arch, `scram project -n <dir> CMSSW <release>` for another name.

## Architectures
- `ls -d /cvmfs/cms.cern.ch/*/cms/cmssw*/CMSSW_12_4_25` lists every arch; patch releases (`_patchN`) live under
  `cms/cmssw-patch/`. `scram list -c CMSSW_13_0` lists only the current `SCRAM_ARCH`.
- Example eras (checked with DAS and /cvmfs by cms-ml on 2026-10-06; confirm for your dataset):

| Data | Release (DAS) | Archs on CVMFS | On an EL9 host |
|---|---|---|---|
| Open Data 2011/2012 (Run 1) | `CMSSW_5_3_32` | `slc6_amd64_gcc472` | `cmssw-el6` |
| Open Data 2015 MiniAOD | `CMSSW_7_6_7` | `slc6_amd64_gcc493`, `slc7_amd64_gcc493` | `cmssw-el7` |
| Run 2 Ultra-Legacy (`RunIISummer20UL*`) | `CMSSW_10_6_X` | `slc7_amd64_gcc700` | `cmssw-el7` |
| Run 3 2022 (`Run3Summer22MiniAODv4`) | `CMSSW_13_0_13` | `el8_amd64_gcc11`, `el9_amd64_gcc11`, ... | native |
| Run 3 2024 prompt (`Run2024A-PromptReco`) | `CMSSW_14_0_4` | `el8_amd64_gcc12`, `el9_amd64_gcc12`, ... | native |

- Names: `CMSSW_15_0_21` production; `CMSSW_15_0_X` the GitHub branch of the cycle (browse code there, not on
  `master`); `CMSSW_14_0_15_patch1` a patch release; `CMSSW_15_1_0_pre3` a pre-release (not for analysis);
  `CMSSW_15_0_X_<date>` an integration build on `/cvmfs/cms-ib.cern.ch` (short-lived).
- Release notes (<https://cmssdt.cern.ch/SDT/ReleaseNotes/CMSSW_<major>/CMSSW_X_Y_Z.html>) list every merged PR and
  external (CMSDIST) change: use them to check whether a fix reached a release, or why results changed between two.

## OS containers: `cmssw-elX`
- `cmssw-el6`, `-el7`, `-el8`, `-el9` (in `/cvmfs/cms.cern.ch/common`) run apptainer on an image from
  `/cvmfs/unpacked.cern.ch`. On cmslpc, `/cvmfs`, the home and the EOS FUSE mount are visible inside but
  `/uscms_data` (nobackup) is not: add `-B /uscms_data`.
  ```
  cmssw-el7 -B /uscms_data -- 'cd <area>/src && export SCRAM_ARCH=slc7_amd64_gcc700 && cmsenv && scram b -j 4'
  cmssw-el7 --show-command -- true          # the underlying apptainer call
  ```
- When the OS differs from the host, the wrapper unsets `SCRAM_ARCH` and re-sources `cmsset_default.sh`, so the
  default becomes the container's newest compiler: export the release's arch before `cmsrel` or `cmsenv`.
- Build and run with the same container: objects built on EL9 against an `slc7` release do not load. Batch jobs of a
  container release start the container too (CRAB picks the worker OS from the release's arch).
- Use the full path (`/cvmfs/cms.cern.ch/common/cmssw-el7`) over non-interactive ssh.
