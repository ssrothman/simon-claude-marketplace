# HTCondor: field knowledge

Read when writing a submit file or a job wrapper, or when jobs are idle, held, removed, or finish without their
outputs. Pool-specific facts (LPC, CERN lxbatch, CMS Connect) are in the project's or cms-kit's skills.

Unless marked otherwise, items are field notes from the cms-ml/marketplace skills `lpc-condor`, `lxplus-htcondor` and
`cmsconnect-lpc` (MIT; collected Oct-Nov 2026, many from [DickyChant's notes](https://gist.github.com/DickyChant/5c2a7a8db793a129ae8f637b9c6dfe1a)),
rewritten here. A dated item was true on that date and pool; recheck before relying on it.

## Contents
1. Submit file
2. Job wrapper
3. Environment in the job
4. Sizing and matching
5. Retries, holds and removal
6. Monitoring
7. Completeness and resubmission
8. Large campaigns

## 1. Submit file
- `$(VAR:default)` macros are passed to the job unexpanded when the default contains `-` (seen: an output URL);
  the job then writes to a local file and "succeeds". Use `if !defined VAR` / `VAR = ...` / `endif`.
- Preview without submitting: `condor_submit -dry-run - job.jdl | grep '^Arguments'` (LPC; the dry-run output goes to
  the file named after `-dry-run`, here stdout). It shows each job's arguments before any schedd transform; a
  wrapper `condor_submit` may not know `-dry-run` at all and submit for real (CMS Connect: its pool reference).
- `queue jobid,inputs from jobs.txt`: a fixed index per line survives resubmission from a subset, unlike
  `$(Process)`. A blank line queues an empty job.
- Strings containing `=` break inside `arguments`; pass simple tokens, or a file.
- `getenv = true` ships values literally (`$PYTHONPATH` inside a value is never expanded); set the environment with
  `export` lines in the wrapper instead.
- Condor does not create the directories of `output`, `error` and `log`; they are relative to `initialdir`.
- Leftover files in the job's scratch directory come back to the submit directory at job end: delete large outputs in
  the wrapper after their stage-out succeeded (or set `transfer_output_files` to what should come back).
- Late materialisation (`max_materialize`, `max_idle`) keeps creating jobs while the cluster is held: `condor_rm` a
  dead cluster instead of leaving it held. `condor_q -totals` counts only materialised jobs.

## 2. Job wrapper
- The first line is `#!/bin/bash`, nothing before it.
- No `set -u` when sourcing software stacks: the LCG view's `setup.sh` reads unset variables
  (`COMPILER: unbound variable`, job exits in seconds). Use `set -eo pipefail`, or `set +u` around the `source`.
- Save the payload's status at once (`payload; RC=$?`): a stage-out block placed before `if [ $? -eq 0 ]` made failed
  jobs look successful.
- Exit non-zero when an expected output is missing: retries and `max_retries` never see an exit 0.
- Stage out with a few retries and a pause (e.g. 3 tries, 30 s), then exit with a distinct code.
- A multi-output payload under `set -e` loses the outputs that did succeed; print a marker line per finished output
  and check the markers instead.
- Return only log tails from verbose tools: a dump of an error log made multi-GB `.out` files and filled a quota.
- Put `timeout` on every long step: a hung parallel fit ran 9+ h.
- Workers use UTC; output names built from "today" break across midnight. Pin the date, or set `TZ`.
- Make jobs idempotent: exit 0 at the start if the final output already exists (jobs restarted after node loss, and
  completed jobs were seen reappearing as idle).

## 3. Environment in the job
- `export PYTHONNOUSERSITE=1`: a visible `~/.local` (AFS home, or pip `--user`) shadows the stack's packages.
- CMSSW and LCG set `PYTHONHOME`/`PYTHONPATH`, which break a venv or pixi Python: `env -u PYTHONHOME -u PYTHONPATH`.
- Do not run code or a venv from a FUSE-mounted shared filesystem at scale: imports failed with `OSError: [Errno 5]`
  in about half of 800 jobs, and hundreds of jobs writing `.pyc` at once also failed. Ship a tarball and unpack it in
  `$_CONDOR_SCRATCH_DIR`, or set `PYTHONDONTWRITEBYTECODE=1`.
- `os.cpu_count()` returns the node's cores, not the slot's: an oversubscribed `mp.Pool` was OOM-killed and
  `Pool.map` then hung for 4+ h. Use `len(os.sched_getaffinity(0))` (or `PYTHON_CPU_COUNT`, Python ≥ 3.13). Pin the
  parallelism of tools that default to every core (MadGraph `nb_core`).
- Build portably: `-march=native` binaries from a login node die with "Illegal instruction" on older workers; use
  `-march=x86-64-v2`, or require the microarchitecture (`TARGET.Microarch`) and check `/proc/cpuinfo` at job start.
- Freeze the payload before submitting (an immutable copy, sha256 recorded): editing a driver script while jobs ran it
  corrupted about 20 jobs. A payload read from shared storage at job start changes queued jobs when it is redeployed:
  hold the idle jobs during a swap, keep the old copy, then release.

## 4. Sizing and matching
- Bid from measurement, never defensively: a job that used about 650 MB but asked for 4 GB sat idle for hours, while
  1.5 GB started at once. Peak memory: `/usr/bin/time -v` ("Maximum resident set size") on one job's inputs before the
  first submission; afterwards the log's "Partitionable Resources" table or `MemoryUsage`.
- Lower the request of idle jobs in place: `condor_qedit <cluster> RequestMemory <MB>`. Use only cluster ids you
  submitted; a constraint-based `condor_qedit` once rewrote 9,567 unrelated jobs.
- Exceeding `request_memory` holds or kills the job through its cgroup, even after its useful work is done: split
  memory-heavy post-steps into their own job.
- A request that adapts on retry: `RequestMemory = ifThenElse(isUndefined(MemoryUsage), <MB>, int(MemoryUsage*1.1))`.
- In an old-OS image on a cgroup-v2 host, `/sys/fs/cgroup/memory.current` shows the whole node; use condor's
  `MemoryUsage`.
- 8-core slots match more slowly than 4-core ones; 1 core with measured memory matches fastest.
- `condor_q -better-analyze <id>`: "would match if drained" means wait; few slots passing the memory step means
  lower the request.

## 5. Retries, holds and removal
- Keep retry budgets small (1-2 job retries, about 3 per command): 10×10 nested retries hid a deterministic failure for
  4.5 h. Alarm on output progress, not on running counts.
- Retries that derive their random seed from the job index repeat byte-identical failures; seed from
  ClusterId/ProcId, or do not retry deterministic failure classes.
- A job that dies in its first minute on one node and succeeds elsewhere is a node problem: resubmit it.
- Holds are not failures: DAG `RETRY` and `max_retries` do not cover them. Release only transient codes
  automatically, e.g. file transfer (12, 13): `periodic_release = (HoldReasonCode == 12 || HoldReasonCode == 13) &&
  (NumJobStarts < 3)`. A broad `HoldReasonCode != 26` also releases memory and resource holds (34) without triage;
  it suits only campaigns where evictions dominate (CMS Connect, its pool reference).
- Do not `periodic_remove` held jobs: an outage held about 600 jobs, which were then deleted at once.
- In DAGMan one nonzero node can remove its siblings (945 nearly done jobs lost): have such jobs exit 0, write a
  failure marker, and count complete outputs between stages.

## 6. Monitoring
- The job's user log (`log = ...`) is the authoritative record (`001` executing, `005` terminated with
  `return value`, `012` held, `009` aborted); `condor_q` can lag about a minute, miss a schedd, or print nothing on
  failure ("Could not fetch schedd mapping data"). Accept a poll only on exit 0.
- `condor_history` can take minutes and rolls off after a few weeks; the user log is faster. Record job statistics
  while they are fresh.
- Slow or hung: `condor_ssh_to_job <id> "<cmd>"` (inherits the job's environment), `condor_tail -maxbytes N <id>`.
- `condor_prio` only orders one user's jobs; raising one campaign starves your others.
- Act only on cluster ids you submitted; never remove, hold or edit by owner or constraint without previewing the
  count and owners.

## 7. Completeness and resubmission
- Validate content, not existence or exit codes: condor brings back the outputs of failed jobs too (an empty 1.5 kB
  ROOT file passed `test -s`), and a generator printed "success" with an empty tarball.
- Find gaps by comparing the expected outputs with what is there (at least a minimum size, better an entry count or a
  marker), then resubmit from the missing lines (`queue ... from missing.txt`): this catches held, evicted and lost
  jobs alike.
- Never chunk inputs by list index if more files may arrive later; put late files in an extra chunk.
- Interrupted transfers left some outputs unreadable (mode 600): check permissions of outputs after a campaign.

## 8. Large campaigns
- One cluster per sample or channel, at most about 20000 jobs per submission; `max_materialize` (e.g. 400) or
  `max_idle` to stay polite. Some schedds refuse much less (CERN EosSubmit: about 500 per submit).
- Copy tarballs and configurations into a per-submission sandbox, so later rebuilds cannot change queued jobs.
- Large shared inputs (e.g. a 0.7 GB file for 20k jobs) go to storage the jobs copy from, not into
  `transfer_input_files`, which would push it through the submit node once per job; input sandboxes over about 1 GB
  are refused on some pools.
- Before transfer-heavy submissions check the schedd's transfer queue
  (`condor_status -schedd <schedd> -af TransferQueueNumUploading TransferQueueNumWaitingToUpload`): a throttle once
  starved uploads for hours.
- New jobs start at JobPrio 0, behind your own older jobs of higher priority.
