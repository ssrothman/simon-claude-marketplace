# CRAB

Read before a `crab submit` or `crab resubmit`, when decoding a CRAB exit code, and when recovering a task.

Sources: our productions; the CRAB3 configuration twiki (limits, checked 2026-12-07); cms-ml/marketplace `crab` (MIT),
field notes from about 25 agent sessions at CERN, Oct-Nov 2026 (DickyChant,
<https://gist.github.com/DickyChant/5c2a7a8db793a129ae8f637b9c6dfe1a>), marked *field note*.

## Contents
1. Setup
2. Limits and sizing
3. Sandbox and payload
4. Sites
5. Exit codes and triage
6. Recovery

## 1. Setup
```
cd <CMSSW area>/src && eval $(scramv1 runtime -sh)          # cmsenv first
source /cvmfs/cms.cern.ch/common/crab-setup.sh             # same shell
export PYTHONNOUSERSITE=1                                  # ~/.local packages shadow CRAB's
```
- Without cmsenv first, CRABAPI fails (`No module named 'past'`) and `crab status` says `CMSSW is missing`.
- Proxy: `voms-proxy-init -voms cms -valid 192:00` and `crab createmyproxy --days 30`; both ask for the grid pass
  phrase, so the user runs them (`! <command>`). Check `voms-proxy-info -timeleft` and `-actimeleft`.
- The CRAB client caches the PSet per Python process ("A different CMSSW configuration was already cached"): one
  process per task when submitting many.
- *Field note:* with the AFS token expired mid-submission, the remaining tasks fail with `[Errno 13] Permission denied:
  '/afs/.../.crab3.NNNN'`; after `kinit`, resubmit only the SUBMITFAILED tasks found in the submit log.
- *Field note:* a proxy on EOS becomes unreadable when the Kerberos ticket expires, and then every CRAB command fails.

## 2. Limits and sizing
- `maxMemoryMB`: default 2000. `crab submit` refuses more than max(3000, 2500 × `numCores`): 3000 MB single-core
  (CRAB client v3.260630.00, `ServerUtilities.py` and `Commands/submit.py`, checked 2026-12-07; the configuration
  twiki's 5000 MB single-core is out of date). `ServerUtilities.py` also defines 5000 MB single-core for resubmits.
  For more memory, more cores. `numCores` is 1, 2, 4 or 8 and must equal `process.options.numberOfThreads`.
- `maxJobRuntimeMin`: default 1250 min in the client's mapping (the twiki and `crab resubmit --help` say 1315); jobs
  running longer are removed; not compatible with automatic splitting. The twiki asks for jobs of a few hours,
  "ideally 8-10 hours", against start/end overheads. Our rule (batch-jobs, *Shape of a submission*): short jobs, but
  never many times more jobs than can run at once; for a large sample, longer jobs.
- *Field note:* prefer 1 core with measured memory: a 4-core/8 GB task lost 13.7% of its jobs to 50665,
  against 0.05% for 1 core / 2 GB. `crab resubmit` cannot change `numCores`; `--maxmemory` works.
- *Field note:* measure memory on whole files: 5k-event tests underestimated it (then 50660).
- *Field note:* sizing references: MINIAOD→HiForest with ParT 2.1-2.3 GB RSS, 3000 MB / 720 min with 250 lumis per
  job; NanoGEN with 4 threads, 500 events: 3.4 h mean, 7.2 h max, 4.1 GB peak.

## 3. Sandbox and payload
- *Field notes:*
  - The sandbox limit is about 120 MB: a payload that sourced a large software stack before calling the client got it
    packed (149 MB, rejected). Run the client from a clean environment in an empty release; jobs fetch heavy software
    themselves (`xrdcp` from EOS).
  - Ship everything the payload reads (missing weight files: every job exit 5); a one-task test after any payload
    change.
  - Linux limits one argument to 128 KB: a ~750 KB per-job argument table killed 841 jobs (`Argument list too long`).
    Pass tables as files.
  - `scriptExe` chaining several steps broke the bookkeeping (exit 50115).
  - `crab submit --dryrun` unpacks the sandbox locally (a big gridpack put about 2.9 GB in `crab_projects`): check the
    quota first.
  - Delete `inputs/*default.tgz` in project directories after submitting, to save quota.
  - PrivateMC randomises seeds per job; cmsDriver configurations run outside CRAB need the seed and
    `firstLuminosityBlock` set per job.
  - NanoGEN drops custom LHE weight groups unless branches are added; each thread unpacks the gridpack separately
    (1.26 GB each), so strip unused files from gridpacks.
- Non-cmsRun payloads (e.g. law fits): a dummy PSet with N threads; the client needs `python` on EL9 (a `python3`
  shim); keep the heavy step on the grid and harvest locally.

## 4. Sites
- Check disk replicas before choosing white- or blacklists: `rucio replica list dataset cms:<dataset>`
  (cms-datasets skill); a blacklist covering every disk replica strands the jobs (they idle out with 50665 at site
  "Unknown").
- *Field notes:*
  - Wildcard lists (`T1_*,T2_*,T3_*`) were SUBMITREFUSED with no reason; an explicit list from CRIC was accepted.
  - `crab resubmit --siteblacklist=X` replaces the task's blacklist (also a way to un-block a site).
  - The server's global blacklist overrides your whitelist (`Site.ignoreGlobalBlacklist` forces a site); a site in both
    your whitelist and `--siteblacklist` stays allowed.
  - A `T2_*` whitelist with T2_CH_CERN nodes lacking `/cvmfs` gave 636 failures in the first minute.
  - Long jobs were killed at T3_US_FNALLPC; blacklist it for them.

## 5. Exit codes and triage
Logs: `crab status --verboseErrors -d <task dir>`. Validate outputs, not exit codes (*field note:* 6.8% of NanoGEN
POWHEG sub-processes wrote wrong weights in successful jobs).

| Exit / symptom | Meaning | Action |
|---|---|---|
| 8001 (other CMS exception) in your own producer, same job every attempt | a deterministic exception on one event | resubmitting is useless: reproduce locally on that event, fix, then a recovery production (ask) |
| 8021 FileReadError / 8028 FileOpenError with fallback, at one site on every retry | an unreadable input file there (*field note:* dCache socket timeouts) | check replicas in rucio; whitelist the other holders, or blacklist the site if jobs will not land on a site with broken stage-out (ask) |
| 5 | generic; often xrootd `Operation expired` on input reads (*field note*) | `crab resubmit --siteblacklist=<bad sites>` |
| 50660 | killed by the wrapper: RSS above `maxMemoryMB` | `crab resubmit --maxmemory <MB> -d <task>` (§2; ask) |
| 50664 | killed by the wrapper: wall-clock limit (some T3s run at low CPU efficiency) | smaller jobs, or avoid the site |
| 50665 | killed by the wrapper: the job stayed idle too long (*field note:* seen with 4-core requests, and with every disk replica blacklisted) | 1 core, measured memory; check replicas and lists |
| 50115 | cmsRun produced no valid job report, often a segfault (*field note:* also chained `scriptExe` steps) | the job's log; one step per grid job |
| 60323 | user quota exceeded at the destination | check the destination quota |
| 60326 | likely error at the source site; with `curl error (56)` a failed FTS pull from its temporary area that retries do not fix (*field note*) | blacklist those sites; inspect the FTS job with `curl --cert $X509_USER_PROXY --key $X509_USER_PROXY https://fts3-cms.cern.ch:8446/jobs/<id>/files` |
| 60328 (generic transfer failure) / FTS HTTP 500 from one site | stage-out from that site never succeeds | keep jobs away from it; rerun those inputs on condor |
| "Postprocessing failed" after a good run | site stage-out problem (*field note*) | as 60328 |
| HTTP 500 on `crab resubmit` | a second resubmit while one is still processed | wait, then retry once |
| SUBMITREFUSED: block with > 100k lumis; "intersection []" | (*field note*) | `splitting = 'FileBased'`; the lumi mask has no runs in the dataset |
| `crab resubmit`: "Problems delegating My-proxy" | expired user certificate with a valid proxy (*field note*) | the Python API `crabCommand('resubmit', ..., proxy=...)` |
| `crab status` byte-identical for days | stage-out (ASO) backlog (*field note*) | CRAB support |

## 6. Recovery
- *Field notes:*
  - SUBMITREFUSED and SUBMITFAILED tasks cannot be resubmitted: move the project directory aside and `crab submit`
    again (a failed submit can leave `crab_projects/crab_<name>/` without `.requestcache`).
  - Once "Status on the scheduler" is FAILED, `crab resubmit` answers "sent" and nothing reruns; a task where every
    job failed is the same. Move the directory aside (`*_FAILED_<id>`), submit again with the same tag and LFN.
  - Near expiry (within 7 days of 30) resubmit is refused: a top-up task with a new `requestName` and the same
    `outputPrimaryDataset`/`outputDatasetTag`.
  - Automatic splitting does not restart failed processing or tail jobs on resubmit: `crab report`, then a new task
    with `lumiMask = notFinishedLumis.json`, `ignoreLocality = True` and a whitelist, same output tag. `crab report`
    crashes on a task with no completed job.
  - A job can exit 0 and lose its stage-out (then `crab report` raises `KeyError`): the real gap is the input lumi
    mask minus the lumis read back from the outputs.
  - Do not poll `crab status` in tight loops (hundreds of directories take minutes).
- Our recovery of CRAB failures on condor: a file list of the failed jobs' inputs, a recovery configuration on condor
  with one file per job, under a new tag, merged with the original tag (checking that no lumi section appears twice).

## Docs
- Configuration: <https://twiki.cern.ch/twiki/bin/view/CMSPublic/CRAB3ConfigurationFile>; FAQ:
  <https://twiki.cern.ch/twiki/bin/view/CMSPublic/CRAB3FAQ>; exit codes:
  <https://twiki.cern.ch/twiki/bin/view/CMSPublic/JobExitCodes>; sites: <https://cms-cric.cern.ch/>
