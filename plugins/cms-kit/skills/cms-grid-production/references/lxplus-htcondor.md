# CERN HTCondor (lxbatch, submitted from lxplus)

Read when writing a submit file for CERN batch or when its jobs idle, hold or are removed. Generic HTCondor practice:
general-kit batch-jobs, `references/htcondor.md`.

Source: cms-ml/marketplace `lxplus-htcondor` (MIT), field notes from about 25 agent sessions at CERN, Oct-Nov 2026
(DickyChant, <https://gist.github.com/DickyChant/5c2a7a8db793a129ae8f637b9c6dfe1a>). Not tested here (no CERN
account in this environment); where the sessions disagreed, both observations are kept.

The CERN schedds rewrite parts of a job: CPUs are derived from memory, `requirements` is overwritten, wall time comes
from `+JobFlavour`, and the standard schedds refuse EOS paths in the submit file. Most idle, held and removed jobs
trace back to one of these.

## Where to submit from
- Default: from AFS (`/afs/cern.ch/work/...`, or the small AFS home: check `fs lq ~`) on the standard schedd. Jobs
  are self-contained: software from CVMFS, code as a tarball, outputs copied to EOS with `xrdcp` at the end, and
  `transfer_output_files = ""` when nothing should come back.
- EosSubmit (`module load lxbatch/eossubmit`, submit from a directory on EOS): mixed reports. Several sessions had
  every job held at input transfer (`FILETRANSFER: plugin for type root not found`, HoldReasonCode 13, subcode 11:
  some workers, GPU nodes included, lack the xrootd plugin; `should_transfer_files = NO` does not help). One GPU
  session used it with: every path (executable, log, out, err, inputs) on EOS, one log per cluster, no directories in
  `transfer_input_files`, no `queue` inside `if/else`, and
  `periodic_release = (HoldReasonCode == 12 || HoldReasonCode == 13) && (NumJobStarts < 10)`.
- `requirements` is overwritten by the schedd (only Hostgroup/PreLocalRequirements survive); GPU-model requirements
  (`TARGET.GPUs_DeviceName =?= "NVIDIA H100 NVL"`) were reported to work. See what was kept with
  `condor_q <id> -l | grep '^Requirements'` (`-af Requirements` evaluates it and printed `false`).
- Dry run: `condor_submit -dry-run /dev/stdout x.sub` (the submit file must be named). It shows the ads before the
  schedd's transforms; check `condor_q <id> -af RequestMemory RequestCpus MaxRuntime` after submitting one test job.

## Sizing
- CPUs follow memory at about 2-3 GB per core (`ceil(mem/3072)` measured once): 32 GB became 11 CPUs and matched 1
  slot of 5214 while 14 GB matched at once; 4 CPU / 6 GB for single-threaded cmsRun matched 122 of 4647 slots, 1 CPU /
  3 GB matched 393.
- Requests below about 3 GB were raised to 3000 MB (Nov 2026): bidding lower does not match faster. The schedd also
  raised 16000 to 24000 once, which then never matched a GPU slot.
- GPU: `request_gpus = 1` forces 8 CPUs per GPU and a dynamic GPU slot has 16000 MB (`request_memory > 16000` never
  matches); some GPU nodes need `RequestCpus >= 4`; check the GPU type at run time (`nvidia-smi
  --query-gpu=compute_cap`) instead of filtering on properties not advertised everywhere; a regex on "H100" also
  matches MIG slices. Cards: `condor_status -af GPUs_DeviceName GPUs_GlobalMemoryMb | sort | uniq -c`. About 7-9
  GPU jobs per account by day, about 4 at night.

## Wall time
- `+JobFlavour`: espresso 20 min, microcentury 1 h, longlunch 2 h, workday 8 h, tomorrow 1 d, testmatch 3 d, nextweek
  1 w. `+MaxRuntime` (seconds) is honoured on some schedds and was ignored on one; a later `condor_qedit MaxRuntime`
  did not save a running job. Confirm with `condor_q <id> -af MaxRuntime`.
- Overruns are removed, not held (`Job removed by SYSTEM_PERIODIC_REMOVE due to wall time exceeded allowed max`; the
  same for disk). Jobs died at 8h01m under workday and 23.8 h under tomorrow: keep a margin (about 3×) for the slowest
  node accepted.
- About 96 h is a practical ceiling; write partial outputs to EOS during long jobs.

## Holds and failures
- Diagnose: `condor_q -hold -af HoldReason`, `condor_q -better-analyze <id>`, `condor_history <id> -af JobStatus
  ExitCode RemoveReason`.
- Some nodes lack `/usr/bin/python` or have a broken `gfal-ls`: a death in the first minute on one node is a node
  problem.
- After `SYSTEM_PERIODIC_REMOVE` counts 11 starts a job is removed; every hold-and-release uses one start.
- An AFS outage held about 600 jobs and truncated outputs at 512 KiB.

## Output, credentials, environment
- The CERN schedd rejects `stream_output`/`stream_error`: stdout returns only at the end; tee progress to EOS.
- `transfer_input_files` with `root://` takes files only; `executable`, `initialdir` and `log` cannot be xrootd URLs;
  `condor_submit -spool` keeps the sandbox off AFS.
- Kerberos: `MY.SendCredential = True` forwards a ticket that credmon renews (jobs ran about 31 h past the submitter's
  ticket); enough for CERN EOS. A VOMS proxy is needed only for other storage: for FNAL EOS keep it on AFS (`chmod
  600`), keep `MY.SendCredential = True`, and `export X509_USER_PROXY=<afs path>` in the job (validated Nov 2026).
  Do not `export XrdSecPROTOCOL=krb5` (spurious `[3012] Unable to open file; Bad address`). DAG POST scripts run on
  the schedd without the ticket, so EOS I/O there silently does nothing.
- `MY.WantOS = "el8"` runs el8 builds on el9 workers; `MY.SingularityImage = "/cvmfs/unpacked.cern.ch/..."` an image.
- `condor_submit` from inside apptainer needs `-B /afs -B /cvmfs/cms.cern.ch -B /tmp -B /etc/sysconfig/ngbauth-submit
  -B $XDG_RUNTIME_DIR --env KRB5CCNAME=FILE:$XDG_RUNTIME_DIR/krb5cc` plus the EOS mounts.
- AFS: about 33-40k entries per directory, then every create fails (`errno 27 File too large`); write-on-close (a file
  being written on node A reads as empty on node B).

## EosSubmit specifics
- `transfer_output_files = ""`: otherwise the whole sandbox, proxy and Kerberos cache included, comes back, filled a
  quota (hold code 12) and made concurrent jobs collide on "File exists".
- At most about 500 jobs per `condor_submit` (1000+ failed with "Failed to create proc"); release in waves of about
  500 every 10 min (a 5k-job burst caused an hour of xrootd `Operation expired`).
- `Iwd` is the spool and `Err` a `root://` URL: match jobs on `Err`. `next_job_start_delay` is refused.
- `max_materialize` on one schedd (Nov 2026) applied the requirement transforms twice and matched nothing
  ("[1] never PreVerRequirements"): submit without it, and run `-better-analyze` right after submitting.
- A proxy stored on EOS made a normal submit hold (the schedd cannot read it); `condor_submit -spool` ships it, and
  CERN then requires an explicit `transfer_output_files`; `condor_rm` the completed spooled jobs afterwards.

## Etiquette
Act only on cluster ids you submitted; ask the user before campaigns of more than about 20 jobs on shared accounts.

## Docs
- CERN batch: <https://batchdocs.web.cern.ch/>; flavours: <https://batchdocs.web.cern.ch/local/submit.html>; EOS
  submission: <https://batchdocs.web.cern.ch/troubleshooting/eos.html>
