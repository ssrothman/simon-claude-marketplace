#!/usr/bin/env python3
"""List the generated number macros of a note that changed between two versions.

  numdiff.py DIR [--from REV] [--to REV] [--glob 'numbers_*.tex'] [--min-rel X]

Compares the `\\newcommand{\\name}{value}` macros of the files matching --glob in DIR (a directory inside a git
repository) between --from (default HEAD) and --to (default: the working tree). Prints one line per macro that was
added, removed or changed: `CHANGED file name: old -> new (rel +12.3%)`; the relative change is given when both values
start with a number, and --min-rel hides numeric changes below it (e.g. 0.001). Every changed number is to be
explained before the new version is reported, and the sentences that quote it reread.

Stdout: the lines, then CHANGED=<n> ADDED=<n> REMOVED=<n>. Exit 0 without differences, 2 with differences, 1 on a
usage or git error. System Python 3, standard library.
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys

MACRO = re.compile(r'\\newcommand\{\\(\w+)\}\{')
NUMBER = re.compile(r'\s*\$?\s*([-+]?\d+\.?\d*(?:[eE][-+]?\d+)?)')


def macros(text):
    """{name: value} of the \\newcommand macros in text (braces inside a value kept)."""
    out = {}
    for m in MACRO.finditer(text):
        depth, j = 1, m.end()
        while depth and j < len(text):
            depth += {'{': 1, '}': -1}.get(text[j], 0)
            j += 1
        out[m.group(1)] = text[m.end():j - 1]
    return out


def git(directory, *args):
    r = subprocess.run(['git', '-C', directory] + list(args), capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('git %s: %s' % (' '.join(args), r.stderr.strip()))
    return r.stdout


def version(directory, rev, pattern):
    """{file: {name: value}} at rev (None: the working tree)."""
    if rev is None:
        names = [f for f in os.listdir(directory) if fnmatch.fnmatch(f, pattern)]
        return {f: macros(open(os.path.join(directory, f)).read()) for f in names}
    names = [f for f in git(directory, 'ls-tree', '--name-only', rev, './').split('\n') if fnmatch.fnmatch(f, pattern)]
    return {f: macros(git(directory, 'show', '%s:./%s' % (rev, f))) for f in names}


def relative(old, new):
    a, b = NUMBER.match(old), NUMBER.match(new)
    if not (a and b) or float(a.group(1)) == 0:
        return None
    return float(b.group(1)) / float(a.group(1)) - 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('directory')
    ap.add_argument('--from', dest='old', default='HEAD')
    ap.add_argument('--to', dest='new', default=None)
    ap.add_argument('--glob', default='numbers_*.tex')
    ap.add_argument('--min-rel', type=float, default=0.0)
    a = ap.parse_args()
    if not os.path.isdir(a.directory):
        ap.error('not a directory: ' + a.directory)
    old, new = version(a.directory, a.old, a.glob), version(a.directory, a.new, a.glob)
    count = {'CHANGED': 0, 'ADDED': 0, 'REMOVED': 0}
    for f in sorted(set(old) | set(new)):
        o, n = old.get(f, {}), new.get(f, {})
        for name in sorted(set(o) | set(n)):
            if name not in o:
                kind, text = 'ADDED', n[name]
            elif name not in n:
                kind, text = 'REMOVED', o[name]
            elif o[name] != n[name]:
                rel = relative(o[name], n[name])
                if rel is not None and abs(rel) < a.min_rel:
                    continue
                kind = 'CHANGED'
                text = '%s -> %s' % (o[name], n[name]) + ('' if rel is None else ' (rel %+.1f%%)' % (100 * rel))
            else:
                continue
            count[kind] += 1
            print('%s %s %s: %s' % (kind, f, name, text))
    print(' '.join('%s=%d' % kv for kv in count.items()))
    return 2 if any(count.values()) else 0


if __name__ == '__main__':
    sys.exit(main())
