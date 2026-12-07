---
name: cms-grid-production
description: Use for CMS batch productions with CRAB or LPC HTCondor (cmsRun over datasets, private NANO, skims) - proxies, dry runs, submission, status, CRAB exit-code triage, resubmission and recovery of failed jobs on condor, merging and staging to EOS, LPC condor quirks, xrootd input efficiency, and recording the production. The project's own skill names its submit/status/merge tools and their permissions; general-kit batch-jobs has the common sizing and monitoring rules.
---

# CMS grid production

Load general-kit's batch-jobs skill too (job shape, sizing, `/loop` monitoring, triage, recording). The project's
skill names its tools, manifests, tags, measured job sizes and what may run without asking.

## Permissions (defaults; the project's skill may be stricter)
- **Without asking:** dry runs, status queries, reading logs and triaging, merging when no job is missing.
- **Ask first, every time:** real submissions, resubmissions, merging with missing jobs, recovery productions,
  submitting from a dirty tree, anything that deletes or moves files on EOS or in the production work area. Past
  answers do not carry over to a new production tag.
- Submissions record provenance (code commits, configuration) and are made from a committed tree.

## Environment
```
cd <CMSSW area>/src && eval $(scramv1 runtime -sh)          # cmsenv
source /cvmfs/cms.cern.ch/common/crab-setup.sh             # same shell, after cmsenv
```
- Without cmsenv first, CRABAPI fails (`No module named 'past'`) and `crab status` says `CMSSW is missing`.
- Proxy: `voms-proxy-init -voms cms -valid 192:00`; CRAB also needs `crab createmyproxy --days 30`. Both ask for the
  grid pass phrase: ask the user to run them as `! <command>`.
- The CMSSW libraries must be built from the commits being produced (cmssw-dev skill); a condor tarball made at the
  first submission is reused, so rebuilt libraries need a new tag.

## Procedure
1. **Configuration** committed; jobs sized from measurements (batch-jobs, *Sizing*).
2. **Dry run.** CRAB: every test job must exit 0; its runtime estimates come from a tiny test and mean nothing. Report
   and ask to submit.
3. **Submit** after the user's OK.
4. **Monitor** (batch-jobs, *Monitoring*): failures triaged before any resubmission; running jobs checked against
   expected time and CPU efficiency (`condor_q -name <schedd> <cluster> -af JobCurrentStartDate RemoteUserCpu`).
5. **Merge** when complete; with missing jobs, report counts and causes, then ask (allow missing, or a recovery tag).
6. **Record** in the production journal: tag, configuration, code commits, jobs per sample, failures with exit codes and
   causes, the user's decisions, merged counts (events written; sum of generator weights vs DAS), the EOS location.

## CRAB failure triage
Logs: `crab status --verboseErrors -d <task dir>`; condor: the job's `.out`/`.err`.
| Exit / symptom | Meaning | Action |
|---|---|---|
| 8001 in your own producer, same job every attempt | a deterministic exception on one event | resubmitting is useless: reproduce locally on that event, fix, then a recovery production (ask) |
| 8028 at one site's disk on every retry | an unreadable input file there | blacklist the site only if the jobs will not move to a site with broken stage-out (ask) |
| 60328 / FTS HTTP 500 from one site | stage-out from that site to your storage never succeeds | keep jobs away from it; rerun those inputs on condor |
| 50664 | wall-clock limit (some T3s run at low CPU efficiency) | smaller jobs, or avoid the site |
| 50660 / memory kill | above `maxMemoryMB` | `crab resubmit --maxmemory <MB> -d <task>` (CRAB caps 5000 MB per core; ask) |
| HTTP 500 on `crab resubmit` | a second resubmit while one is still being processed | wait, then retry once |
| condor job held | `condor_q -name <schedd> <id> -af HoldReason` | fix the cause, then resubmit (ask) |

**Recovery of CRAB failures on condor:** a file list of the failed jobs' inputs, a recovery configuration on condor
with one file per job, submitted under a new tag, then merged with the original tag (checking that no lumi section
appears twice).

## LPC condor quirks
- `condor_*` wrappers have no shebang (run via `sh`); cluster ids are unique only per schedd, so `condor_q`/`condor_rm`
  need `-name <schedd>`, and the cluster id goes before `-af`.
- Schedds do not mount `/cvmfs/cms-griddata` and transfer inputs only at job start: snapshot job inputs at submission.
- `xrdfs ls -l`/`stat` print EOS times in UTC. `JobPrio` orders jobs only within one schedd. `condor.log` contains
  binary bytes: `grep -a`.
- A job can upload its output and then never exit (seen: 7 h at 7% CPU): check whether its output is on EOS before
  treating it as slow, and `condor_rm` it if so.
- EOS is read through xrootd (`root://cmseos.fnal.gov//store/...`, `xrdfs`, `xrdcp`), not through the FUSE mount; the
  cms-kit EOS hook can enforce this (*Project roles*: cms-kit options). The CMSSW Python's uproot needs
  `handler=uproot.source.xrootd.XRootDSource` for EOS.

## Inputs and efficiency
- Inputs not at FNAL stream over xrootd at a few % CPU efficiency. Check `rucio replica list file cms:<lfn>` for the
  first files; without a US disk replica, use one file per job (seen: 15 files only at European sites in one job ran
  at 3.6% CPU efficiency and was killed after 39 h).
- Typical startup per job: a few minutes (GlobalTag from Frontier, tarball).
