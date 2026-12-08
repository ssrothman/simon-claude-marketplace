#!/usr/bin/env python3
"""Which jobs of a job list left their output in an xrootd directory; writes the lines to resubmit.

  check_outputs.py --jobs jobs.txt --outdir root://cmseos.fnal.gov//store/user/<you>/<area> \
                   --pattern 'output_{jobid}.root' [--min-bytes 1000] [--resubmit jobs_resubmit.txt]

jobs.txt lines are "<index> <inputs>" (make_joblist.py). A job is done when --pattern with {jobid} replaced exists
and has at least --min-bytes (size only: check the content too, e.g. entry counts, before using the outputs).
The lines of the other jobs are written unchanged to --resubmit, for `queue jobid,inputs from <it>` in the same
submit file; when every job is done, an old resubmit file is removed.

Stdout: TOTAL=<n> DONE=<n> MISSING=<ids,...> SMALL=<ids,...> RESUBMIT=<path or ->.
Exit 0 when all are done, 2 when some need resubmission, 1 when the listing fails.
System Python 3, standard library; xrdfs on PATH.
Adapted from cms-ml/marketplace lpc-condor/scripts/check_outputs.py:
Copyright (c) 2026 cms-ml, MIT License (full text in cms-kit's VENDORED-LICENSES.md).
"""
import argparse
import os
import subprocess
import sys


def list_sizes(url):
    """{file name: size} of the regular files in an xrootd directory."""
    host, _, path = url[len("root://"):].partition("/")
    res = subprocess.run(["xrdfs", f"root://{host}", "ls", "-l", "/" + path.lstrip("/")], capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"error: listing {url} failed: {res.stderr.strip()[:300]}")
    sizes = {}
    for line in res.stdout.splitlines():
        # <perms> <owner> <group> <size> <date> <time> <path>
        parts = line.split()
        if len(parts) >= 7 and parts[0].startswith("-"):
            sizes[parts[-1].rsplit("/", 1)[-1]] = int(parts[3])
    return sizes


def classify(lines, sizes, pattern, min_bytes):
    missing, small, redo = [], [], []
    for line in lines:
        jobid = line.split(maxsplit=1)[0]
        size = sizes.get(pattern.format(jobid=jobid))
        if size is None or size < min_bytes:
            (missing if size is None else small).append(jobid)
            redo.append(line)
    return missing, small, redo


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--pattern", default="output_{jobid}.root")
    ap.add_argument("--min-bytes", type=int, default=1)
    ap.add_argument("--resubmit", default="jobs_resubmit.txt")
    a = ap.parse_args(argv)
    if not a.outdir.startswith("root://"):
        ap.error("--outdir must be a root:// URL")
    with open(a.jobs) as f:
        lines = [s.rstrip("\n") for s in f if s.strip()]
    missing, small, redo = classify(lines, list_sizes(a.outdir), a.pattern, a.min_bytes)
    if redo:
        with open(a.resubmit, "w") as f:
            f.write("\n".join(redo) + "\n")
    elif os.path.exists(a.resubmit):
        os.remove(a.resubmit)
    print(f"TOTAL={len(lines)} DONE={len(lines) - len(redo)} MISSING={','.join(missing) or '-'} "
          f"SMALL={','.join(small) or '-'} RESUBMIT={a.resubmit if redo else '-'}")
    return 2 if redo else 0


if __name__ == "__main__":
    sys.exit(main())
