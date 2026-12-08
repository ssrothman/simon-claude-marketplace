#!/usr/bin/env python3
"""Pinned POG correction files against the newest dated directory of the same POG and era.

  pinned_corrections.py PATH [PATH ...]          correction file paths
  pinned_corrections.py --scan FILE [FILE ...]   every correction file path (.json, .json.gz) in these files

A path is <base>/<POG>/<era>/<YYYY-MM-DD>/<file> with base /cvmfs/cms-griddata.cern.ch/cat/metadata (--base for
another root). For each path: the newest dated directory of that POG and era that has the same file, and whether its
content differs; a pin whose file the era's newest dated directory does not have is `absent-from-newest` (deleted, renamed, or a
partial release: some directories hold only part of the files). Never a switch by itself: a newer file is a question for the POG and the user (SKILL.md).

Stdout, one line per path: PATH= POG= ERA= FILE= PINNED= NEWEST= STATUS=, with STATUS one of current, newer-same
(newer directory, identical file), newer-differs, absent-from-newest (the newest directory lacks the file), latest (pinned to
latest/: never), not-dated, missing (the pinned file does not exist), unknown (not under --base); then CHECKED=
CURRENT= NEWER_SAME= NEWER_DIFFERS= ABSENT_FROM_NEWEST= PROBLEMS=. The changes.md of every directory newer than the pin is printed on
stderr for newer-differs and absent-from-newest. Exit 0 when nothing is newer-differs, absent-from-newest or a problem; 2 when
something is newer-differs or absent-from-newest and nothing is a problem; 1 with a problem or a usage error.
System Python 3, standard library.
"""
import argparse
import filecmp
import os
import re
import sys

BASE = "/cvmfs/cms-griddata.cern.ch/cat/metadata"
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def scan(files, base):
    # paths to a .json(.gz) file only: templates in comments (<POG>/<era>/) are not pins
    pattern = re.compile(re.escape(base.rstrip("/")) + r"/[^\s\"'`,;)\]}<>]+\.json(?:\.gz)?")
    found = []
    for path in files:
        with open(path, errors="replace") as f:
            for m in pattern.finditer(f.read()):
                if m.group(0) not in found:
                    found.append(m.group(0))
    return found


def check(path, base):
    base = base.rstrip("/")
    out = {"PATH": path, "POG": "-", "ERA": "-", "FILE": "-", "PINNED": "-", "NEWEST": "-"}
    if not path.startswith(base + "/"):
        return dict(out, STATUS="unknown")
    parts = path[len(base) + 1:].split("/")
    if len(parts) < 4:
        return dict(out, STATUS="not-dated")
    pog, era, pinned, name = parts[0], parts[1], parts[2], "/".join(parts[3:])
    out.update(POG=pog, ERA=era, FILE=name, PINNED=pinned)
    if pinned == "latest":
        return dict(out, STATUS="latest")
    if not DATE_RE.fullmatch(pinned):
        return dict(out, STATUS="not-dated")
    if not os.path.isfile(path):
        return dict(out, STATUS="missing")
    era_dir = os.path.join(base, pog, era)
    dates = sorted(d for d in os.listdir(era_dir) if DATE_RE.fullmatch(d))
    if dates[-1] > pinned and not os.path.isfile(os.path.join(era_dir, dates[-1], name)):
        return dict(out, NEWEST=dates[-1], STATUS="absent-from-newest")  # deleted, renamed, or a partial release
    newest = [d for d in dates if os.path.isfile(os.path.join(era_dir, d, name))][-1]
    out["NEWEST"] = newest
    if newest <= pinned:
        return dict(out, STATUS="current")
    same = filecmp.cmp(path, os.path.join(era_dir, newest, name), shallow=False)
    return dict(out, STATUS="newer-same" if same else "newer-differs")


class Parser(argparse.ArgumentParser):
    def error(self, message):           # exit 1, not argparse's 2, which is a result here
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main(argv=None):
    ap = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--scan", nargs="+", metavar="FILE", help="find correction paths in these files")
    ap.add_argument("--base", default=BASE)
    a = ap.parse_args(argv)
    try:
        paths = list(a.paths) + (scan(a.scan, a.base) if a.scan else [])
    except OSError as e:
        ap.error(str(e))
    if not paths:
        ap.error("no correction paths given or found")
    counts = {"current": 0, "newer-same": 0, "newer-differs": 0, "absent-from-newest": 0}
    problems = 0
    for path in paths:
        r = check(path, a.base)
        print(" ".join(f"{k}={v}" for k, v in r.items()))
        if r["STATUS"] in counts:
            counts[r["STATUS"]] += 1
        else:
            problems += 1
        if r["STATUS"] in ("newer-differs", "absent-from-newest"):
            # every newer directory's notes: a deletion is announced where it happened, not in the newest
            era_dir = os.path.join(a.base.rstrip("/"), r["POG"], r["ERA"])
            for d in sorted(x for x in os.listdir(era_dir) if DATE_RE.fullmatch(x) and x > r["PINNED"]):
                changes = os.path.join(era_dir, d, "changes.md")
                if os.path.isfile(changes):
                    print(f"--- {changes}", file=sys.stderr)
                    with open(changes, errors="replace") as f:
                        print(f.read().rstrip(), file=sys.stderr)
    print(f"CHECKED={len(paths)} CURRENT={counts['current']} NEWER_SAME={counts['newer-same']} "
          f"NEWER_DIFFERS={counts['newer-differs']} ABSENT_FROM_NEWEST={counts['absent-from-newest']} PROBLEMS={problems}")
    return 1 if problems else (2 if counts["newer-differs"] or counts["absent-from-newest"] else 0)


if __name__ == "__main__":
    sys.exit(main())
