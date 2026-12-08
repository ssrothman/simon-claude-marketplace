#!/usr/bin/env python3
"""Run mutants against a test command in a scratch copy of a source tree, and write the evidence table.

  mutate.py --root DIR --mutants mutants.json --test "CMD" [--build "CMD"] [--timeout S] [--table out.md]
            [--scratch DIR] [--exclude PATTERN ...]

mutants.json: a list of {"file": path relative to --root, "old": text, "new": text, "note": optional}. "old" must
occur exactly once in the file, and the file must lie inside the copy (not absolute, not reached through a symlink
that leads out of the tree), else BAD_PATTERN. The tree is copied once to --scratch (default $TMPDIR) without .git,
__pycache__ and the --exclude patterns; symlinks are kept as links. Every mutant is applied in the copy and undone
afterwards, so files of the tree are never edited. Commands run from the copy's root: anything they reach outside it
(absolute paths, a build directory configured for the original tree) is the real thing, so configure a fresh build in
the copy (--build) and exclude the old one. Each mutant: apply, run --build if given (a failing build is
BUILD_FAILED, not killed: a stale binary would otherwise pass), run --test with PYTHONDONTWRITEBYTECODE=1 (exit != 0:
killed; 0: SURVIVED; over --timeout: TIMEOUT, a mutant that hangs; its whole process group is killed). The unmutated
tree is run first (--build, then --test) and must pass within --timeout, else its last output lines are printed and
nothing is mutated. SIGTERM and Ctrl-C clean up the copy and the running command.

Stdout: MUTANTS= KILLED= SURVIVED= BUILD_FAILED= BAD_PATTERN= TIMEOUT= TABLE=; the table (markdown: mutant, file:line,
change, result) goes to --table, else to stdout before the summary. Exit 0 when no mutant survived, 2 when some did, 1
when the baseline fails, the input is bad or the usage is wrong. System Python 3, standard library.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time


def run(cmd, cwd, timeout):
    """(exit code or None on timeout, output). The command gets its own process group, killed whole on a timeout."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.Popen(cmd, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out
    except BaseException as e:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        if isinstance(e, subprocess.TimeoutExpired):
            return None, ""
        raise


def inside(copy, rel):
    """The mutated file's path, or None when it is absolute or resolves outside the copy (through a symlink)."""
    if os.path.isabs(rel):
        return None
    path = os.path.join(copy, rel)
    real, top = os.path.realpath(path), os.path.realpath(copy)
    return path if real.startswith(top + os.sep) else None


class Parser(argparse.ArgumentParser):
    def error(self, message):           # exit 1, not argparse's 2, which means "a mutant survived" here
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def interrupted(signum, frame):
    raise KeyboardInterrupt             # so that the copy is cleaned up and the child process group killed


def short(text, n=60):
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n - 3] + "..."


def main(argv=None):
    ap = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--mutants", required=True)
    ap.add_argument("--test", required=True, help="shell command run from the copy's root")
    ap.add_argument("--build", help="shell command run before each test (compiled code)")
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--table", help="write the markdown table here")
    ap.add_argument("--scratch", help="directory for the copy (default: $TMPDIR)")
    ap.add_argument("--exclude", nargs="*", default=[], help="glob patterns not copied (big data, build directories)")
    a = ap.parse_args(argv)
    signal.signal(signal.SIGTERM, interrupted)
    try:
        with open(a.mutants) as f:
            mutants = json.load(f)
        assert isinstance(mutants, list) and all({"file", "old", "new"} <= set(m) for m in mutants)
    except (OSError, ValueError, AssertionError):
        print("ERROR: --mutants must be a JSON list of {file, old, new}", file=sys.stderr)
        return 1
    base = os.path.realpath(a.scratch or tempfile.gettempdir())
    top = os.path.realpath(a.root)
    if base == top or base.startswith(top + os.sep):
        print(f"ERROR: the scratch directory {base} is inside --root: the copy would contain itself", file=sys.stderr)
        return 1
    scratch = tempfile.mkdtemp(prefix="mutate.", dir=a.scratch)
    try:
        copy = os.path.join(scratch, "tree")
        # links stay links (following them can recurse); a mutant may not reach outside the copy through one
        shutil.copytree(a.root, copy, symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__", *a.exclude))
        for cmd in filter(None, (a.build, a.test)):
            rc, out = run(cmd, copy, a.timeout)
            if rc != 0:
                print(f"ERROR: the unmutated tree {'times out' if rc is None else 'fails'}: {cmd}", file=sys.stderr)
                print("\n".join(out.splitlines()[-20:]), file=sys.stderr)
                return 1
        rows, counts = [], {"KILLED": 0, "SURVIVED": 0, "BUILD_FAILED": 0, "BAD_PATTERN": 0, "TIMEOUT": 0}
        for k, m in enumerate(mutants):
            path = inside(copy, m["file"])
            try:
                with open(path) as f:
                    orig = f.read()
            except (OSError, TypeError):
                orig = ""
            line = "-"
            if orig.count(m["old"]) != 1:
                result = "BAD_PATTERN"
            else:
                line = orig[:orig.index(m["old"])].count("\n") + 1
                with open(path, "w") as f:
                    f.write(orig.replace(m["old"], m["new"]))
                try:
                    if a.build and run(a.build, copy, a.timeout)[0] != 0:
                        result = "BUILD_FAILED"
                    else:
                        rc = run(a.test, copy, a.timeout)[0]
                        result = "TIMEOUT" if rc is None else ("KILLED" if rc else "SURVIVED")
                finally:
                    with open(path, "w") as f:
                        f.write(orig)
            counts[result] += 1
            change = f"`{short(m['old'])}` → `{short(m['new'])}`" + (f" ({m['note']})" if m.get("note") else "")
            change = change.replace("|", "\\|")
            rows.append(f"| {k} | {m['file']}:{line} | {change} | {result.lower().replace('_', ' ')} |")
        table = "| # | where | change | result |\n|---|---|---|---|\n" + "\n".join(rows) + "\n"
        if a.table:
            with open(a.table, "w") as f:
                f.write(table)
        else:
            print(table)
        print(f"MUTANTS={len(mutants)} " + " ".join(f"{k}={v}" for k, v in counts.items()) + f" TABLE={a.table or '-'}")
        return 2 if counts["SURVIVED"] else 0
    finally:
        for attempt in range(2):            # NFS can refuse a removal while a handle is still closing
            if attempt:
                time.sleep(1)
            shutil.rmtree(scratch, ignore_errors=True)
            if not os.path.exists(scratch):
                break
        else:
            print(f"WARNING: could not remove {scratch}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
