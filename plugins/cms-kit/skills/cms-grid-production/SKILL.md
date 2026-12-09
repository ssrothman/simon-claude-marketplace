---
name: cms-grid-production
description: Use for CMS batch work on CRAB, the FNAL LPC condor pool, CERN lxbatch (lxplus) or CMS Connect - productions (cmsRun over datasets, private NANO or MC, skims) and analysis jobs over file lists. Covers proxies, job lists, submit files and wrappers, dry runs, submission, status, exit codes and held jobs, resubmission and recovery, checking outputs, merging, staging to EOS, xrootd input efficiency, and recording the production. The project's own skill names its tools and permissions; general-kit batch-jobs has the common sizing and monitoring rules.
---

# CMS grid production

Load general-kit's batch-jobs skill too (job shape, sizing, `/loop` monitoring, triage, recording; its
`references/htcondor.md` for submit-file and wrapper pitfalls). The project's skill names its tools, manifests, tags,
measured job sizes and what may run without asking.

## Where to read next
| Working on | Read |
|---|---|
| LPC condor (cmslpc): pool facts, the job templates, troubleshooting | [references/lpc-condor.md](references/lpc-condor.md) |
| CERN lxbatch from lxplus: schedd transforms, flavours, EosSubmit, GPUs | [references/lxplus-htcondor.md](references/lxplus-htcondor.md) |
| CMS Connect, large private GEN→NANO / MadGraph / premix productions | [references/cms-connect.md](references/cms-connect.md) |
| CRAB: setup, limits, sites, exit codes, recovery | [references/crab.md](references/crab.md) |
| EOS copies, quotas, verification | the eos-xrootd skill |

Templates (LPC; adapt elsewhere): [assets/job.jdl](assets/job.jdl), [assets/job.sh](assets/job.sh),
[assets/payload.py](assets/payload.py). Scripts: [scripts/make_joblist.py](scripts/make_joblist.py) (job list from a
dataset, an xrootd directory or a file list), [scripts/check_outputs.py](scripts/check_outputs.py) (missing or small
outputs → a resubmit list).

## Permissions (defaults; the project's skill has the project's list)
- **Without asking:** dry runs, status queries, reading logs and triaging, merging when no job is missing; and,
  within the batch and storage budget of a plan the user approved, real submissions of what that plan names (after
  the known-answer run and an inspected pilot job, general-kit batch-jobs) and one resubmission of failed jobs.
- **Ask first:** real submissions (also a single test job) that no approved plan covers or that would exceed its
  budget, further resubmissions, merging with missing jobs, recovery productions, submitting from a dirty tree,
  anything that deletes or moves files on EOS or in the production work area. Past answers do not carry over to a
  new production tag.
- Submissions record provenance (code commits, configuration) and are made from a committed tree.
- Never `condor_submit -dry-run` on CMS Connect: its wrapper submits for real.

## Procedure
1. **Configuration** committed; jobs sized from measurements (batch-jobs, *Sizing*); the CMSSW libraries built from the
   commits being produced (cmssw-dev skill). A tarball or payload copied at the first submission is reused, so rebuilt
   code needs a new tag.
2. **Dry run.** Condor: `condor_submit -dry-run - <jdl>` (LPC) and a local run of the wrapper on one job's inputs.
   CRAB: every test job exits 0; its runtime estimates come from a tiny test and mean nothing. Report (and ask,
   unless an approved plan covers the submission).
3. **Submit** (after the user's OK where *Permissions* asks for it); record cluster and schedd (LPC) or the task
   directory (CRAB).
4. **Monitor** (batch-jobs, *Monitoring*): failures triaged before any resubmission, with the site reference's table;
   running jobs checked against expected time and CPU efficiency.
5. **Check and merge**: missing outputs from the expected list (`check_outputs.py`, or the project's tool), then the
   content (events, a marker); with missing jobs, report counts and causes, then ask (allow missing, or a recovery tag).
6. **Record** in the production journal: tag, configuration, code commits, jobs per sample, failures with exit codes and
   causes, the user's decisions, merged counts (events written; sum of generator weights vs DAS), the EOS location.

## Inputs and efficiency
- Inputs not at FNAL stream over xrootd at a few % CPU efficiency. Check `rucio replica list file cms:<lfn>` for the
  first files; without a US disk replica, use one file per job (seen: 15 files only at European sites in one job ran at
  3.6% CPU efficiency and was killed after 39 h).
- Typical startup per job: a few minutes (GlobalTag from Frontier, tarball).
- The CMSSW Python's uproot needs `handler=uproot.source.xrootd.XRootDSource` for EOS.

## Gotchas
- `$(VAR:default)` in a submit file is passed unexpanded when the default contains `-`: the job writes locally and
  "succeeds" (LPC, verified 2026-12-07). Use `if !defined`.
- A job's exit 0 is no proof: condor returns outputs of failed jobs too, and CRAB jobs can exit 0 and lose their
  stage-out. Check outputs against the expected list.
- CRAB memory at submit: at most 3000 MB single-core, 2500 MB × cores multi-core (the CRAB client; the twiki's
  5000 MB single-core is out of date).
