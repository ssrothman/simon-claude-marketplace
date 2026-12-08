# CMS Connect and large private MC productions

Read when submitting from CMS Connect (`login.uscms.org`) or running a large private GEN→NANO, MadGraph or premix
production on HTCondor.

Source: cms-ml/marketplace `cmsconnect-lpc` (MIT), field notes from production campaigns, Oct-Nov 2026 (DickyChant,
<https://gist.github.com/DickyChant/5c2a7a8db793a129ae8f637b9c6dfe1a>). Not tested here (no CMS Connect account in
this environment).

## The CMS Connect submit wrapper
- `condor_submit` is a Python wrapper that does **not** know `-dry-run`: unknown arguments are taken as the submit
  file, so it submits for real (two sessions created real clusters this way). It reads one submit file per call (no
  macros on the command line): generate one submit file per variant with a script.
- It adds `x509userproxy`, a default `DESIRED_Sites` (unless `+DESIRED_Sites` is set), `MaxWallTimeMins` and
  `AccountingGroup`. `condor_q` and `condor_rm` are not wrapped.
- EL9 workers: `+REQUIRED_OS = "rhel9"`. The pool had no rhel8 slots: run EL8 CMSSW with `cmssw-el8 -B
  /local-scratch` on rhel9; slc7 gridpacks run natively on rhel7 slots (matched in about 15 min).
- Proxy: `voms-proxy-init -voms cms -valid 192:00` with `use_x509userproxy = true`. Jobs that read premix over xrootd
  need a proxy valid for the whole run; 192 h is the maximum, so renew it during long productions.

## Workers and sites
- CMSSW_16 (el9_amd64_gcc13) needs x86-64-v3: on a v2 worker it died with "Illegal instruction" after hours of GEN.
  `requirements = (TARGET.Microarch == "x86_64-v3") || (TARGET.Microarch == "x86_64-v4")`, and fail fast at job start
  unless `/proc/cpuinfo` has avx2, fma, bmi2 and movbe.
- Site vetoes: `TARGET.GLIDEIN_CMSSite =!= "<site>"` plus `regexp("<domain>", TARGET.Machine) =!= True`. Vetoed for
  real, Nov 2026: T2_US_Nebraska (premix routing), T2_ES_IFCA (CVMFS I/O errors), T2/T3_US_Vanderbilt (step-1
  segfaults), T2_BE_IIHE (exit 139), T1_RU_JINR (`pthread_create`/fork failures). To add a veto to idle jobs, save the
  old expression (`condor_q <cl> -af Requirements > backup`), then `condor_qedit <cl> Requirements '<expr>'`.
- Wisconsin glidein evictions ("JobLeaseDuration (2400 seconds) expired", code 1008) are harmless with
  `max_retries = 2` and a `periodic_release`, but each costs hours.

## Outputs and transfers
- Reliable path: condor transfer back to `/scratch/$USER/...` (`transfer_output_files` +
  `transfer_output_remaps`), then `xrdcp --posc --cksum adler32:<sum> <local> root://eoscms.cern.ch//eos/cms/store/...`
  (the grid DN maps to the CERN account there). `/scratch` is slow for many-file operations (45k touches took > 15
  min); the login node has little memory: no PyROOT, cmsRun or analysis there; avoid `find /`.
- During a RAID check a schedd throttle (`FILE_TRANSFER_DISK_LOAD_THROTTLE`) cut concurrent transfers to 2 and uploads
  starved for hours: before transfer-heavy submissions check
  `condor_status -schedd <schedd> -af TransferQueueNumUploading TransferQueueNumWaitingToUpload` and `/proc/mdstat`.
- Moving data out without proxy writes: `ssh cmscon 'tar cf - -C dir x' | ssh lxplus 'tar xf - -C <EOS dir>'`.

## Large GEN productions
- One cluster per channel, at most 20000 jobs per submission, `max_idle` to throttle late materialisation, a
  `periodic_release = (JobStatus == 5) && (HoldReasonCode != 26) && (NumJobStarts < 5) && ((time() -
  EnteredCurrentStatus) > 300)` against glidein evictions (it releases memory holds too: check `HoldReason` of
  released jobs), and tarballs and configurations copied into a per-submission sandbox.
- Working GEN→NANO settings: `RequestCpus 4`, `RequestMemory 8000`, `RequestDisk 20000000`, `+MaxRuntime 86400`,
  `transfer_output_remaps = "step5.root = out/$(proc)_$(Cluster)_$(Process).root"`; 8-core slots match more slowly.
- MadGraph NLO `runcmsgrid` with NCPU=8 peaks around 25 GB (each systematics worker loads every PDF member); sites
  that enforce memory kill a worker and MadGraph then fails later with a misleading `IndexError`. NCPU=4 (12.4 GB),
  about 20 GB disk; `unset PERL5LIB` inside cmssw-el8 or merge.pl fails.
- Premix: `--pileup_input filelist:...`, randomise `process.mixData.input.seed`, `skipBadFiles = True`.
- genproductions `gridpack_generation.sh` reuses a process directory only with `export iscmsconnect=1`. New PdmV
  gridpacks on EOS may not be on /cvmfs for weeks: `xrdcp` them in the job. Big shared inputs (a 0.7 GB sherpack for
  20k jobs) go to EOS and are copied per job, not through `transfer_input_files`.
- law/luigi on cmscon: `/tmp/luigi` belongs to another user; set `[luigi_core] lock_pid_dir` in law.cfg, not on the
  command line (law forwards command-line arguments into the jobs, which then exit 60); `local_scheduler = True`;
  Python there is 3.9.

## Access
- `ssh <user>@login.uscms.org`; a passphrase-protected key works non-interactively only through an ssh-agent (`-o
  IdentityAgent=<socket>` if a global agent overrides it).
- Detached processes over ssh: `setsid nohup cmd > log 2>&1 < /dev/null & disown`, or the ssh call hangs. Anchor
  `pkill -f` patterns. An ssh exit 124 (timeout) does not mean the remote command never started.
- The FNAL EOS user name can differ from the CERN or CMS Connect one.
