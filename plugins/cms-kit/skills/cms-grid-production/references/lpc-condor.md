# LPC HTCondor (cmslpc)

Read when submitting to, monitoring or debugging the FNAL LPC condor pool. Generic HTCondor practice:
general-kit batch-jobs, `references/htcondor.md`.

Sources: cms-ml/marketplace `lpc-condor` and the FNAL part of `cmsconnect-lpc` (MIT; Oct-Nov 2026), our productions,
and the LPC documentation (linked at the end). Items marked *verified 2026-12-07* were checked on cmslpc that day.

## Contents
1. The pool
2. Workflow with the templates
3. Monitoring and debugging
4. Symptom → cause → fix

## 1. The pool
- Submit from an EL9 cmslpc node, from an NFS directory (nobackup is fine; not from EOS). `condor_submit` is a
  wrapper that picks a schedd (`lpcschedd<N>.fnal.gov`) and prints both the cluster ("N job(s) submitted to cluster
  X") and the schedd ("Attempting to submit jobs to ..."), in either order: record both. Cluster ids are unique only
  per schedd; `condor_q`, `condor_rm`, `condor_tail`, `condor_hold`, `condor_release`, `condor_ssh_to_job` need
  `-name <schedd>` (the cluster id goes before `-af`). Find jobs of unknown schedd: `condor_q -global <user>`.
- The `condor_*` wrappers have no shebang: from a program, run them through `sh`.
- The wrapper passes `-dry-run` to the real `condor_submit` and adds `use_x509userproxy=True` (*verified
  2026-12-07*, reading `/usr/local/bin/condor_submit`): the proxy is `$X509_USER_PROXY` from `voms-proxy-init` on a
  cmslpc node; no `x509userproxy` line is needed, and a hard-coded `/tmp` proxy path must not be used (LPC docs).
- Jobs run in an Apptainer container of the submit node's OS (EL9); `+DesiredOS = "SL7"` (or `EL8`) selects another,
  `+ApptainerImage = "/cvmfs/unpacked.cern.ch/..."` a given image. Scratch is `$_CONDOR_SCRATCH_DIR` (`/srv`, about
  40 GB). The container sees `/cvmfs`, not NFS (nobackup, home) and not the EOS FUSE mount: inputs come over xrootd or
  with the job (< 1 GB in all), outputs go out with `xrdcp`. `$USER` is empty on workers.
- Schedds do not mount `/cvmfs/cms-griddata` and transfer inputs only when each job starts: snapshot the job's inputs
  at submission.
- Python stacks: the LCG view (`/cvmfs/sft.cern.ch/lcg/views/LCG_109/x86_64-el9-gcc15-opt`: Python 3.13, uproot,
  awkward, hist, iminuit 2, coffea, XRootD, hepdata_lib) or a coffea container. CMSSW's Python is old for fitting
  (CMSSW_15_0_21: iminuit 1.2).
- Memory: a 650 MB job asking for 4 GB idled for hours, 1.5 GB matched at once; `condor_qedit <id> RequestMemory <MB>`
  on idle jobs (with `-name`).

## 2. Workflow with the templates
`assets/job.jdl`, `assets/job.sh`, `assets/payload.py`, `scripts/make_joblist.py`, `scripts/check_outputs.py` (this
skill's directory). Contract: `job.sh` runs `python3 payload.py --inputs <URLs> --output output_<jobid>.<OUT_EXT>`,
which writes exactly that file; the wrapper stages it out with `?eos.atomic=1` (it appears only when complete) and
exits 90 (bad OUTDIR), 91 (no output), 92 (stage-out failed after 3 tries), 93 (no CMSSW area in the tarball) or the
payload's code.
1. Proxy and space: `voms-proxy-info -timeleft`; `eosquota`; `xrdfs root://cmseos.fnal.gov mkdir -p
   /store/user/<you>/<area>/out` (and `.../test`).
2. Job list: `make_joblist.py --das <dataset> | --xrootd-dir root://host//path | --from-file list.txt
   --files-per-job N -o jobs.txt` (`--max-files N` for tests). Choose N from the one-job test, not a local run: workers
   took 3-10× longer than the same work run locally (cold CVMFS and xrootd).
3. Copy the three assets into a job directory, set `OUTDIR` (or pass `OUTDIR=...` to `condor_submit`), `mkdir logs`.
4. Test locally (`OUT_EXT=root bash job.sh 0 "<urls>" <test OUTDIR>`; a local run does not read the submit file's
   `environment`), preview with `condor_submit -dry-run - job.jdl | grep '^Arguments'`, then one job
   (`condor_submit JOBS=jobs_one.txt OUTDIR=<test dir> job.jdl`), then all.
5. Check and resubmit: `check_outputs.py --jobs jobs.txt --outdir <OUTDIR> --pattern 'output_{jobid}.root'
   --min-bytes <n>`; exit 2 writes `jobs_resubmit.txt` for `condor_submit JOBS=jobs_resubmit.txt job.jdl` (indices
   kept). Then validate content (entries, a marker) and merge.

## 3. Monitoring and debugging
- `logs/cluster_<id>.log`: `001` executing, `005` terminated (`grep -a -A2 '^005' ... | grep 'return value'`), `012`
  held, `009` aborted. The log contains binary bytes: `grep -a`. `condor_q` lags about a minute.
- `condor_q -name <schedd> <cluster> -af JobCurrentStartDate RemoteUserCpu` (wall and CPU time); `condor_q -hold`;
  `condor_tail -name <schedd> <id>.<proc>`; `condor_ssh_to_job -name <schedd> <id>.<proc> "<cmd>"`.
- A job can upload its output and then never exit (seen: 7 h at 7% CPU): check whether its output is on EOS before
  treating it as slow, and `condor_rm` it if so.
- `JobPrio` orders jobs only within one schedd. `xrdfs ls -l` and `stat` print times in UTC.
- Submit-time detail for a ticket: `condor_submit -debugfile /tmp/${USER}_$(date +%F).log job.jdl`. Pool status:
  <https://landscape.fnal.gov/lpc/> (lags about 5 min).

## 4. Symptom → cause → fix
| Symptom | Cause | Fix |
|---|---|---|
| Exits in seconds, return value 1, `.err`: `setup.sh: line 18: COMPILER: unbound variable` | LCG view sourced under `set -u` | `set -eo pipefail`, or `set +u` around the `source` |
| Exit 0, no output on EOS, `.out` shows a literal `$(OUTDIR:...)` | `$(VAR:default)` with `-` in the default is passed unexpanded (*verified 2026-12-07*) | `if !defined` blocks (template); check with `-dry-run` |
| `No such file or directory` for a nobackup or home file | NFS not mounted in the job | `transfer_input_files`, or EOS + `xrdcp` |
| A FUSE EOS path not found in the job | no FUSE on workers | `root://cmseos.fnal.gov//store/...` |
| Paths like `/store/user//...` | `$USER` empty on workers | `export USER=$(whoami)` in the wrapper |
| Submit directory fills up | outputs left in scratch come back | delete outputs after a successful stage-out (template) |
| Stage-out fails repeatedly | quota, missing directory, or DN not registered | `eosquota`; `xrdfs ... mkdir -p`; register the DN in the LPC Service Portal ("CMS Storage Space Request", takes hours) |
| GSI/AUTHENTICATE errors at submit | no or old proxy | `voms-proxy-init -voms cms -valid 192:00` on an EL9 cmslpc node |
| Held: memory | above `request_memory` | measure, raise it, `condor_release -name <schedd> <cluster>` |
| Nothing submitted | no `queue` line, or an empty job list | |
| An empty job in the queue | a blank line in a `queue ... from` file | preflight the list (`xrdfs stat` each input) |
| `rm`/`tail`/`hold` cannot find the job | no `-name`, or the wrong schedd | the schedd printed at submit |

## Docs
- LPC batch: <https://uscms.org/uscms_at_work/computing/setup/batch_systems.shtml>
- Condor refactor (schedds, proxy, `-name`): <https://uscms.org/uscms_at_work/computing/setup/condor_refactor.shtml>
- EOS at the LPC: <https://uscms.org/uscms_at_work/computing/LPC/usingEOSAtLPC.shtml>
