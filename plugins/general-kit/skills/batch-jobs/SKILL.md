---
name: batch-jobs
description: Use when submitting, sizing, monitoring or triaging batch work (HTCondor and similar schedulers) - splitting into short parallel jobs, sizing requests from measured use, idle and held jobs, checking running jobs against expected time and CPU efficiency, self-paced monitoring with /loop, and recording what ran. Experiment-specific tools (e.g. CRAB) are in their own skills.
---

# Batch jobs

The project's batch tools, their permissions and its measured job sizes live in its own skills; this skill is the
common procedure. Long processes go to batch, never to a login node. HTCondor submit files, job wrappers, holds,
retries and completeness checks: [references/htcondor.md](references/htcondor.md) (field knowledge, read when
writing or debugging jobs).

## Shape of a submission
- Many parallel short jobs (about 1-2 h each), never one long job, also for a small test or pilot: a long job loses
  everything to one failure and hides a slow input.
- But never many times more jobs than can run at once (the slots the pool gives you, or the scheduler's throttle):
  the extra jobs only run one after another, like one long job with scheduler overhead added. For a large sample, make
  each job longer so the count stays near what can run concurrently.
- Code that runs on the workers must work in an environment the workers have (a container or a software stack on a
  shared filesystem), not a personal environment on the submit node. Each script's docstring names its environment.
- Jobs snapshot the code at submission: finish edits (and rebuild compiled parts) first; later edits do not reach
  submitted jobs.
- Stage every input the job reads: an input not listed in the job's transfer list (or staged by the job) is absent in
  the job.
- Outputs go to storage the workers can write and the submit node can read. Check each job's exit code (HTCondor:
  `return value` in `condor.log`) before using its outputs: a failed job may still return partial outputs, which are
  not used, and its traceback is in the job's stderr.
- Long scans (fits, grid points) run one point per job, merged afterwards: the cost per point can vary by large
  factors (e.g. near a physical boundary).
- **Known-answer run first.** Before any submission, the code runs locally, in minutes, on a subsample, end to end
  including the writing of its outputs, and the result is compared with what was predicted (a previous number, an
  injected truth, a limit). A dry run shows that jobs start, not that the answer is right. The journal line of the
  submission names the check and its result. A project may enforce this in its submit script.
- Large submissions start with a pilot job whose output content is inspected (not only its exit code), and need the
  user's OK unless they are within the budget of a plan the user approved.

## Sizing
- Request the minimum resources sized from measured use: the peak memory and disk of a test job or of finished jobs
  (HTCondor `condor.log`: `MemoryUsage`, `Disk (KB)`), with a margin of about 2×, never a round guess. An
  out-of-memory job costs more than the margin.
- Measure the time per unit of work (event, file, grid point) on a test job and size jobs to 1-2 h from it; record the
  measurement in the project's skill with the configuration it was measured on.
- Inputs read remotely over the network can run at a few percent CPU efficiency: check where the inputs are and use
  fewer inputs per job when they are not local.

## Monitoring
- Start a self-paced `/loop` right after a large submission. Each tick: progress, idle and held jobs, run time and CPU
  efficiency against the expectation, outputs; merge or collect as units complete. Pick the delay from how fast the
  state changes (a 1-2 h job: check every 20-30 min).
- HTCondor: `python3 ${CLAUDE_SKILL_DIR}/scripts/jobstat.py <user logs> --expected-min <M> [--jobs]` gives per job the
  state, exit code, wall time, memory, and for finished jobs CPU efficiency and use against request, and one summary
  line with flags (running past 2x the expected time; finished below 50% CPU efficiency or over the memory request; a
  memory request over 4x the peak use). Its summary line is the tick's record; the CPU efficiency of running jobs
  comes from `condor_q` (next point).
- Running jobs are checked, not only failures: a job past 2× its expected time or below 50% CPU efficiency is
  investigated (inputs, logs via `condor_tail`), not waited on. HTCondor: `condor_q <cluster> -af JobCurrentStartDate
  RemoteUserCpu` gives wall and CPU time.
- Many idle jobs: `condor_q -better-analyze` on one. If they match only slots that would need draining, or few slots
  pass the memory or disk step, lower the request toward measured use × 2 (`condor_qedit <job> RequestMemory <MB>`)
  and fix the default where it is set. If the pool is simply full, order the queue (`JobPrio`) so complete units finish
  first.
- Held jobs: read `HoldReason`, fix the cause, then release or resubmit (resubmission follows the project's
  permissions).

## Triage and recording
- Every failure is triaged before a resubmission is proposed: the exit code, the log, whether it is deterministic
  (same input fails every attempt: resubmitting is useless; reproduce locally on that input).
- Merging or collecting with units missing needs the user's OK, with the counts and causes reported.
- Record in the project's journal: what was submitted (tag, code commit, configuration), jobs and failures with causes,
  the user's decisions, measured resources, and where the outputs are.
- When a batch task is done, in-flight jobs have been waited for and their results used.

## Gotchas
- A job can upload its output and then never exit (seen: 7 h at 7% CPU efficiency): check whether its output
  already exists before treating it as slow, and remove it if so.
