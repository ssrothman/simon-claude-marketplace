#!/usr/bin/env python3
"""Per-job statistics from HTCondor user logs (the submit file's `log =`), and one summary line for monitoring.

  jobstat.py LOG [LOG ...] [--expected-min M] [--jobs] [--now "YYYY-MM-DD HH:MM:SS"]

Reads the events of each job (cluster.proc): submitted (000), started (001), evicted (004), image size (006: the
running job's memory), aborted (009), held (012, with the reason), released (013), terminated (005: return value or
signal, CPU time, and the Partitionable Resources table with Cpus, Disk and Memory usage and request). A job's state
is its last event: idle, running, held, done (return value 0), failed (non-zero or a signal), aborted. CPU time and
the requests are only in event 005, so CPU efficiency is known for finished jobs only: for running jobs ask condor
(`condor_q <cluster> -af JobCurrentStartDate RemoteUserCpu`).

Flags (on stderr and in the summary): a running job past 2x --expected-min, a finished job below 50% CPU efficiency
(CPU time / (wall time x CPUs requested)), a finished job's memory use above its request, and a memory request above
4x the peak use of the finished jobs. Disk use and request are reported, not flagged (pools differ: the LPC pool lets
jobs exceed their disk allocation; CERN's removes them).

Stdout: with --jobs, one line per job (JOB= STATE= EXIT= WALL_MIN= CPU_EFF= MEM_MB= MEM_REQ_MB= DISK_KB= DISK_REQ_KB=
STARTS= HOLD=); then the summary: JOBS= IDLE= RUNNING= HELD= DONE= FAILED= ABORTED= WALL_MIN_MEDIAN= WALL_MIN_MAX=
CPU_EFF_MEDIAN= MEM_MB_MAX= MEM_REQ_MB_MAX= DISK_KB_MAX= DISK_REQ_KB_MAX= FLAGS=. Exit 0, or 1 when a log cannot be
read or yields no event. System Python 3, standard library. Times in the log are the submit node's local time.
"""
import argparse
import datetime
import re
import statistics
import sys

# ISO dates, or the MM/DD dates of older HTCondor versions (the year is then that of --now, or the one before)
EVENT_RE = re.compile(r"^(\d{3}) \((\d+)\.(\d+)\.\d+\) (\d{4}-\d{2}-\d{2}|\d{2}/\d{2}) (\d{2}:\d{2}:\d{2}) (.*)$")
IMAGE_RE = re.compile(r"^\s*(\d+)\s+-\s+MemoryUsage of job \(MB\)")
RESOURCE_RE = re.compile(r"^\s*(Cpus|Disk \(KB\)|Memory \(MB\))\s*:\s*(\S*)\s+(\S*)\s*(\S*)")
USAGE_RE = re.compile(r"Usr (\d+) (\d+):(\d+):(\d+), Sys (\d+) (\d+):(\d+):(\d+)\s+-\s+Run Remote Usage")
STATE_OF = {"000": "idle", "001": "running", "004": "idle", "009": "aborted", "012": "held", "013": "idle"}


def seconds(d, h, m, s):
    return ((int(d) * 24 + int(h)) * 60 + int(m)) * 60 + int(s)


def parse(lines, jobs, now):
    """Update jobs {(cluster, proc): dict} from the lines of one user log; returns the number of events read."""
    event, found = None, 0
    for line in lines:
        if line.startswith("..."):
            event = None
            continue
        m = EVENT_RE.match(line)
        if m:
            found += 1
            code, cluster, proc, day, clock, text = m.groups()
            job = jobs.setdefault((int(cluster), int(proc)), {"state": "idle", "starts": 0, "exit": None, "hold": "",
                                                              "start": None, "end": None, "cpu": None, "res": {},
                                                              "mem_running": None})
            if "-" in day:
                t = datetime.datetime.strptime(f"{day} {clock}", "%Y-%m-%d %H:%M:%S")
            else:                            # MM/DD: the year of --now, or the one before for a date after --now
                t = datetime.datetime.strptime(f"{now.year}-{day.replace('/', '-')} {clock}", "%Y-%m-%d %H:%M:%S")
                if t > now:
                    t = t.replace(year=now.year - 1)
            event = (code, job)
            if code in STATE_OF:
                job["state"] = STATE_OF[code]
            if code == "001":
                job["starts"] += 1
                job["start"], job["end"] = t, None
            elif code == "005":
                job["end"] = t
            elif code == "012":
                job["hold"] = ""
            continue
        if event is None:
            continue
        code, job = event
        if code == "005":
            rv = re.search(r"return value (-?\d+)", line)
            sig = re.search(r"signal (\d+)", line)
            if rv:
                job["exit"] = int(rv.group(1))
                job["state"] = "done" if job["exit"] == 0 else "failed"
            elif sig:
                job["exit"], job["state"] = f"signal{sig.group(1)}", "failed"
            u = USAGE_RE.search(line)
            if u:
                job["cpu"] = seconds(*u.groups()[:4]) + seconds(*u.groups()[4:])
            r = RESOURCE_RE.match(line)
            if r:
                job["res"][r.group(1).split()[0]] = (r.group(2), r.group(3), r.group(4))
        elif code == "006":
            im = IMAGE_RE.match(line)
            if im:
                job["mem_running"] = float(im.group(1))
        elif code == "012" and not job["hold"]:
            job["hold"] = line.strip()
    return found


def number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def stats(job, now):
    end = job["end"] or (now if job["state"] == "running" else None)
    wall = (end - job["start"]).total_seconds() / 60 if job["start"] and end else None
    cpus = number(job["res"].get("Cpus", (None, None, None))[1]) or 1
    eff = job["cpu"] / (wall * 60 * cpus) if job["cpu"] is not None and wall else None
    mem, mem_req, _ = (number(x) for x in job["res"].get("Memory", (None, None, None)))
    if mem is None and job["state"] == "running":
        mem = job["mem_running"]                       # the last image-size update (006)
    disk, disk_req, _ = (number(x) for x in job["res"].get("Disk", (None, None, None)))
    return {"wall": wall, "eff": eff, "mem": mem, "mem_req": mem_req, "disk": disk, "disk_req": disk_req}


def fmt(x, digits=1):
    return "-" if x is None else (f"{x:.{digits}f}" if isinstance(x, float) else str(x))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--expected-min", type=float, help="expected wall time per job, minutes")
    ap.add_argument("--jobs", action="store_true", help="also print one line per job")
    ap.add_argument("--now", help="the current time, as in the log (default: the clock)")
    a = ap.parse_args(argv)
    now = datetime.datetime.strptime(a.now, "%Y-%m-%d %H:%M:%S") if a.now else datetime.datetime.now()
    jobs = {}
    for path in a.logs:
        try:
            with open(path, errors="replace") as f:      # user logs can contain binary bytes
                found = parse(f, jobs, now)
            if not found:
                print(f"ERROR: {path}: no HTCondor event found (not a user log?)", file=sys.stderr)
                return 1
        except OSError as e:
            print(f"ERROR: {path}: {e}", file=sys.stderr)
            return 1
    flags, rows = [], {}
    for key in sorted(jobs):
        job, s = jobs[key], stats(jobs[key], now)
        rows[key] = s
        name = f"{key[0]}.{key[1]}"
        if a.expected_min and job["state"] == "running" and s["wall"] and s["wall"] > 2 * a.expected_min:
            flags.append(f"{name}:slow")
        if job["state"] in ("done", "failed") and s["eff"] is not None and s["eff"] < 0.5:
            flags.append(f"{name}:cpu_eff")
        # disk is reported, not flagged: the LPC pool lets jobs exceed their disk allocation, CERN removes them
        if s["mem"] is not None and s["mem_req"] and s["mem"] > s["mem_req"]:
            flags.append(f"{name}:mem_over")
        if a.jobs:
            print(f"JOB={name} STATE={job['state']} EXIT={fmt(job['exit'])} WALL_MIN={fmt(s['wall'])} "
                  f"CPU_EFF={fmt(s['eff'], 2)} MEM_MB={fmt(s['mem'], 0)} MEM_REQ_MB={fmt(s['mem_req'], 0)} "
                  f"DISK_KB={fmt(s['disk'], 0)} DISK_REQ_KB={fmt(s['disk_req'], 0)} STARTS={job['starts']} "
                  f"HOLD={job['hold'].replace(' ', '_') or '-'}")
        if job["state"] == "held":
            print(f"held {name}: {job['hold']}", file=sys.stderr)
    finished = [rows[k] for k in rows if jobs[k]["state"] in ("done", "failed")]
    count = {st: sum(j["state"] == st for j in jobs.values()) for st in ("idle", "running", "held", "done", "failed", "aborted")}
    pick = lambda field, rs: [r[field] for r in rs if r[field] is not None]  # noqa: E731
    walls, effs = pick("wall", finished), pick("eff", finished)
    mem, mem_req, disk, disk_req = (pick(f, finished) for f in ("mem", "mem_req", "disk", "disk_req"))
    if mem and mem_req and max(mem_req) > 4 * max(mem):
        flags.append("mem_request_over_4x_peak")
    for f in flags:
        print(f"flag: {f}", file=sys.stderr)
    print(f"JOBS={len(jobs)} " + " ".join(f"{k.upper()}={v}" for k, v in count.items()) +
          f" WALL_MIN_MEDIAN={fmt(statistics.median(walls) if walls else None)} WALL_MIN_MAX={fmt(max(walls) if walls else None)}"
          f" CPU_EFF_MEDIAN={fmt(statistics.median(effs) if effs else None, 2)}"
          f" MEM_MB_MAX={fmt(max(mem) if mem else None, 0)} MEM_REQ_MB_MAX={fmt(max(mem_req) if mem_req else None, 0)}"
          f" DISK_KB_MAX={fmt(max(disk) if disk else None, 0)} DISK_REQ_KB_MAX={fmt(max(disk_req) if disk_req else None, 0)}"
          f" FLAGS={','.join(flags) or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
