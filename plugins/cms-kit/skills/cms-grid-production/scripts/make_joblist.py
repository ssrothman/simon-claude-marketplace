#!/usr/bin/env python3
"""Job list for `queue jobid,inputs from jobs.txt`: one line per job, "<index> <url1,url2,...>".

Sources (one of):
  --xrootd-dir root://HOST//path   *.root files below an xrootd directory (recursive, via xrdfs)
  --das /Primary/Processed/TIER    files of a DAS dataset (dasgoclient; needs a grid proxy)
  --from-file list.txt             one URL or LFN per line (# comments allowed)
LFNs (/store/...) get --redirector in front. Files are sorted by path; --max-files keeps the first N (test runs).

Stdout: FILES=<n> JOBS=<n> OUTPUT=<path>. Diagnostics on stderr. Exit 1 when no file is found or a listing fails.
System Python 3, standard library; xrdfs or dasgoclient on PATH for those sources.
Adapted from cms-ml/marketplace lpc-condor/scripts/make_filelist.py:
Copyright (c) 2026 cms-ml, MIT License (full text in cms-kit's VENDORED-LICENSES.md).
"""
import argparse
import subprocess
import sys


def run(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"error: {' '.join(cmd)} failed: {res.stderr.strip()[:300]}")
    return [line for line in res.stdout.splitlines() if line.strip()]


def split_url(url):
    """root://host//path -> ('root://host', '/path')."""
    if not url.startswith("root://"):
        sys.exit(f"error: not a root:// URL: {url}")
    host, _, path = url[len("root://"):].partition("/")
    return f"root://{host}", "/" + path.lstrip("/")


def list_xrootd(url):
    host, top = split_url(url)
    files, todo = [], [top]
    while todo:
        for line in run(["xrdfs", host, "ls", "-l", todo.pop()]):
            # <perms> <owner> <group> <size> <date> <time> <path>
            perms, path = line.split()[0], line.split()[-1]
            if perms.startswith("d"):
                todo.append(path)
            elif path.endswith(".root"):
                files.append(f"{host}/{path}")
    return files


def with_redirector(names, redirector):
    return [redirector.rstrip("/") + "/" + n if n.startswith("/store/") else n for n in names]


def job_lines(files, per_job):
    return [f"{k} " + ",".join(files[i:i + per_job]) for k, i in enumerate(range(0, len(files), per_job))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--xrootd-dir")
    src.add_argument("--das")
    src.add_argument("--from-file")
    ap.add_argument("--redirector", default="root://cmsxrootd.fnal.gov/", help="prefix for /store LFNs")
    ap.add_argument("--files-per-job", type=int, default=1)
    ap.add_argument("--max-files", type=int)
    ap.add_argument("-o", "--output", default="jobs.txt")
    a = ap.parse_args(argv)
    if a.files_per_job < 1:
        ap.error("--files-per-job must be at least 1")
    if a.xrootd_dir:
        files = list_xrootd(a.xrootd_dir)
    elif a.das:
        files = with_redirector(run(["dasgoclient", "-query", f"file dataset={a.das}"]), a.redirector)
    else:
        with open(a.from_file) as f:
            files = with_redirector([s.strip() for s in f if s.strip() and not s.startswith("#")], a.redirector)
    files = sorted(files)[:a.max_files]
    if not files:
        print("error: no files found", file=sys.stderr)
        return 1
    lines = job_lines(files, a.files_per_job)
    with open(a.output, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"FILES={len(files)} JOBS={len(lines)} OUTPUT={a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
