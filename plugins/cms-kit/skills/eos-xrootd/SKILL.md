---
name: eos-xrootd
description: Use when reading, writing, copying, verifying, listing or deleting files on CERN EOS (eoscms, eosuser) or FNAL EOS (cmseos) from login nodes, batch or grid jobs - root:// URLs, xrdcp/xrdfs/eos commands, checksum-verified copies, xrootd vs the FUSE mount, quotas (bytes and inodes), bulk deletes and the CMS recycle bin, proxies and Kerberos for EOS, uproot over root://, or errors such as "Operation expired", "Redirect limit has been reached", "No servers are available to read the file", "[3021] Unable to get quota space", "MGM root://localhost not online/reachable" or being mapped to user nobody.
---

# EOS and xrootd

Default: read and write EOS through xrootd (`root://` URLs, `xrdcp`, `xrdfs`, `eos root://<mgm> ...`), on login
nodes as in jobs. A project may forbid the FUSE mount entirely: cms-kit's `block_eos_fuse.py` hook enforces that
when `.claude/cms_kit.json` has `"blockEosFuse": true` (*Project roles* in the project's CLAUDE.md).

Sources: our productions (FNAL); cms-ml/marketplace `eos-xrootd` and `cmsconnect-lpc` (MIT), field notes from about 25
agent sessions, Oct-Nov 2026 (DickyChant, <https://gist.github.com/DickyChant/5c2a7a8db793a129ae8f637b9c6dfe1a>).
CERN-side items are not tested here (no CERN account in this environment).

## Instances and URLs
| FUSE path | xrootd URL | quota check |
|---|---|---|
| `/eos/uscms/store/user/<u>/...` (cmslpc) | `root://cmseos.fnal.gov//store/user/<u>/...` | `eosquota` on cmslpc |
| `/eos/cms/store/...` | `root://eoscms.cern.ch//eos/cms/store/...` | `EOS_MGM_URL=root://eoscms.cern.ch eos quota <path>` |
| `/eos/user/<u>/<user>/...` | `root://eosuser.cern.ch//eos/user/<u>/<user>/...` | `EOS_MGM_URL=root://eosuser.cern.ch eos quota <path>` |
- Note the double slash. eoscms and eosuser are separate instances with separate quotas.
- `xrdfs` takes host and path separately (`xrdfs root://cmseos.fnal.gov ls -l /store/user/<u>`); `xrdcp` takes full
  URLs. `xrdfs ls -l` prints `<perms> <owner> <group> <size> <date> <time> <path>` (times in UTC; verified on cmseos
  2026-12-07); the `eos` CLI needs the MGM (`eos root://eoscms.cern.ch ls -l <path>`, or `EOS_MGM_URL`), otherwise
  "MGM root://localhost not online/reachable" or `error: no quota for path ...`.
- Any site through a redirector: `root://cmsxrootd.fnal.gov//store/...` (US),
  `root://cms-xrd-global.cern.ch//store/...`.
- Who am I on EOS: `xrdcp -s "root://eoscms.cern.ch//proc/user/?mgm.cmd=whoami" -`; with an expired proxy eosuser maps
  you to `nobody` (uid 65534).
- `/store/user/<x>` or `/store/group/<g>` can be EOS symlinks (`xrdfs ls -l` on the link shows a tiny root-owned
  file): list a path below it. The FNAL EOS user name can differ from the CERN one.

## Copying reliably
- Create the directory first (`xrdfs <host> mkdir -p <dir>`; `xrdcp` into a missing directory fails unless `--path`).
- Copy so that a reader never sees half a file: `xrdcp -f <src> "<dst>?eos.atomic=1"` (our productions), or
  `xrdcp --posc` (persist on successful close). Retry a few times with a pause, then fail.
- Verify each copy: remote size (`xrdfs <host> stat <path>`) and checksum (`xrdfs <host> query checksum <path>`
  against `xrdadler32 <local>`); log OK, MISMATCH or COPYFAIL per file and end with a count of bad files.
  `eos find -f --checksum <dir>` lists the stored adler32 of every file. `xrdadler32` is in `/usr/bin` on lxplus but
  not in the LCG views; in Python: `'%08x' % zlib.adler32(open(f, 'rb').read())`.
- Cross-site: `xrdcp --cksum adler32:source --posc --path --retry 2`; skip files already there at the right size; try
  the site endpoint before the global redirector.
- Bulk moves: `xrdcp -r --parallel 16 <src> <dst>`; compare file count and bytes on both sides before deleting the
  source. Copying and deleting the source are separate approvals.
- Check sizes, not names: "present" merged files were 1 kB stubs from a failed `hadd`. Do not guess path prefixes or
  tags: list the parent directory first.
- Print a remote file: `xrdcp -s -f <url> -` (writing to `/dev/stdout` fails).
- `scp` onto EOS keeps the local mode (0600 files end up unreadable to others); `xrdcp` gives 0644.
- Publish atomically: write `dir/.f.tmp`, then `mv` to `dir/f`; verify archives (`gzip -t`, entry count) before
  removing their source (a quota hit left a truncated tgz).

## Reading
- uproot over `root://` needs `fsspec-xrootd`; for large reads use `handler=uproot.source.xrootd.XRootDSource` or
  `MultithreadedXRootDSource` (the fsspec backend timed out mid-stream; the CMSSW Python's uproot needs the handler
  for EOS at all).
- ROOT redirects FUSE paths to `root://`, and opening just-written files that way hung:
  `ROOT.gEnv.SetValue("TFile.CrossProtocolRedirects", 0)`.
- From a laptop, `XRD_NETWORKSTACK=IPv4` (eoscms resolved IPv6 first over slow WiFi, about 50× slower).
- Do not read a file while a copy into it runs: wait for its done marker.

## The FUSE mount
- Never write through FUSE in jobs: ROOT files written that way came out partly damaged.
- FUSE fails transiently under load (24 of 25 "corrupt" files read fine on retry; fresh files showed `-?????????` for
  minutes) and stalls jobs (42 min CPU in 9.6 h): use `root://` URLs in input lists. Never skip a failed input
  silently (a catch-all `except` dropped 35 of 429 inputs); confirm with `xrdfs stat` before calling a file missing.
- On LPC workers there is no EOS FUSE; on CERN workers `/eos/user` is usually mounted, `/eos/cms` may not be readable.
- `du` and `grep` over FUSE are very slow or hang: `eos ls -la <dir>` shows recursive directory sizes at once; list
  with `eos find`, then read only the small files.

## Quotas
- A full quota is a hard stop: every write fails with `[3021] Unable to get quota space ... Disk quota exceeded`, and
  retries do not help. Check quota before a campaign; if a test job hits it, stop and ask the user to free space or
  pick another area. Never delete the user's files to make room.
- EOS shows raw bytes at 2× the logical size; the enforced number is logical. A user quota binds inside a large group
  quota. `/eos/cms/store/user/<u>` is 1 TB logical; full, it makes CRAB stage-out fail (HTTP 507, exit 60323) and new
  tasks SUBMITREFUSED.
- Inode quotas are per group node and shared: per-chunk dumps created 46M files and nearly filled a shared node (same
  `[3021]` error). Before a campaign, count a canary job's files × the number of jobs against `eos quota ls -m`, and
  write one merged file per job.
- Some group areas are write-once (ACL `rw!d`, e.g. phys_bphys, phys_generator): members create but cannot delete;
  no test files there. Group areas may have no per-user quota (good for archives); `eos mv` between group quota nodes
  is an instant rename that moves the usage.
- The CERN user area (1 TB) filled from unrelated folders and killed jobs at their final copy: check it before long
  runs, and copy partial outputs as you go.
- Old versions live in hidden `.sys.v#.<name>/` directories and count against the quota.

## Deleting
- The CMS recycle bin is shared by all of CMS (100M inodes, 5 PB, 30-day lifetime; `eos recycle -m`): pace mass
  deletes. `eos rm -r` refuses trees above about 90k entries ("query limit"): remove subdirectories bottom-up. Undo:
  `eos recycle ls` (restore keys `pxid:...`), `eos recycle restore <key>`.
- Batch deletes: `xargs -0 -P 8 eos rm` handles about 10k files in minutes, within the pacing above. The parent's
  `treefiles` count lags after big removals: sum the child directories.
- Deleting needs the user's OK (cms-grid-production, *Permissions*).

## Credentials
- On the CERN network a Kerberos ticket alone reads eoscms (losing it kills FUSE access mid-job); with a grid proxy
  eosuser maps you to `nobody`. FNAL EOS needs a grid proxy (`voms-proxy-init -voms cms -valid 192:00`, run by the
  user) and a DN registered with the LPC.
- `xrdfs stat` succeeds even with an expired proxy: test access by opening a file. Check `voms-proxy-info -timeleft`
  and `-actimeleft`.
- Keep a proxy for unattended use on AFS or EOS readable where it is used (`chmod 600`) and point `X509_USER_PROXY` at
  it, not at node-local `/tmp`. Never copy proxies or keys between sites on your own.
- Cron uses `FILE:/tmp/krb5cc_<uid>`; tickets renew for at most 5 days.

## Gotchas
- `Operation expired` at file open hits bursts of hundreds of jobs; frameworks with `--skipbadfiles`-style
  validation drop the file and exit 0 (5.6k of 59k files lost in one pass): compare processed with input files and
  recover only the dropped ones.
- "Redirect limit has been reached" through global/INFN redirectors is intermittent: use a site endpoint
  (`root://eoscms.cern.ch` for a CERN replica), then `cmsxrootd.fnal.gov`.
- `No servers are available to read the file` can mean 0 replicas while DBS says valid: check rucio (cms-datasets
  skill). A file corrupt through every redirector is excluded and recorded, not retried.
- An empty branch is not a missing one (`nLHEScaleWeight == 0` across a whole file).
- `eos find` and an unscoped `eos recycle ls` stop at 100k entries ("Result is truncated!"): run per subdirectory
  (`eos recycle ls -m <YYYY/MM/DD>`).
- Wrap `eos` calls in `timeout`: 300 s hangs on `eos ls` and `eos quota` were seen.
- Interrupted transfers left outputs at mode 600: check modes after a campaign.
- Archiving AFS to EOS: `tar --zstd`, restored with `xrdcp root://...x.tar.zst - | zstd -dc | tar -xf -`. Merge
  EDM4hep/PODIO files with PODIO's merger, never bare `hadd`.
- Bulk download of a dataset: `dasgoclient -query="file dataset=<ds>" | xargs -P 8 -I{} sh -c 'timeout 300 xrdcp -s
  root://cms-xrd-global.cern.ch/{} . || echo FAIL {}'`. A CERN disk copy: `rucio rule add cms:<ds> --rses
  T2_CH_CERN --copies 1 --lifetime <s> --activity "User AutoApprove" --ask-approval --asynchronous` (uses quota and is
  visible to others: ask first).
- Sharing at CERN: `/eos/user/<u>/<user>` is `drwx------`; a copy into its `www/<sub>/` is served at once at
  `<user>.web.cern.ch/<sub>/` and counts against the user quota.
