"""Tests of mutation-testing/scripts/mutate.py on a tiny project (python3 -m unittest discover -s tests)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'mutation-testing', 'scripts'))
import mutate  # noqa: E402

CODE = "def clip(x, lo, hi):\n    if x < lo:\n        return lo\n    return min(x, hi)\n"
TEST = ("import unittest\nfrom lib import clip\n\n\nclass T(unittest.TestCase):\n    def test(self):\n"
        "        self.assertEqual((clip(-1, 0, 5), clip(9, 0, 5), clip(3, 0, 5)), (0, 5, 3))\n")
TEST_CMD = f"{sys.executable} -m unittest test_lib"


class Mutate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, 'proj')
        os.makedirs(os.path.join(self.root, '.git'))
        for name, text in (('lib.py', CODE), ('test_lib.py', TEST), ('.git/HEAD', 'ref')):
            with open(os.path.join(self.root, name), 'w') as f:
                f.write(text)

    def run_mutate(self, mutants, *extra):
        path = os.path.join(self.tmp.name, 'm.json')
        with open(path, 'w') as f:
            json.dump(mutants, f)
        table = tempfile.mktemp(suffix='.md', dir=self.tmp.name)               # a fresh path: no table from a previous run
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mutate.main(['--root', self.root, '--mutants', path, '--test', TEST_CMD, '--table', table] + list(extra))
        rows = []
        if os.path.exists(table):
            with open(table) as f:
                rows = f.read().splitlines()[2:]
        summary = dict(kv.split('=', 1) for kv in out.getvalue().split()) if out.getvalue().strip() else {}
        return code, rows, summary, err.getvalue()

    def test_results_table_and_exit_codes(self):
        mutants = [{"file": "lib.py", "old": "x < lo", "new": "x <= lo", "note": "boundary"},        # equivalent
                   {"file": "lib.py", "old": "return min(x, hi)", "new": "return x"},
                   {"file": "lib.py", "old": "not there", "new": "x"},
                   {"file": "lib.py", "old": "lo", "new": "hi"},                              # occurs 3 times
                   {"file": "missing.py", "old": "a", "new": "b"}]
        code, rows, s, _ = self.run_mutate(mutants)
        self.assertEqual(code, 2)
        self.assertEqual((s['MUTANTS'], s['KILLED'], s['SURVIVED'], s['BAD_PATTERN']), ('5', '1', '1', '3'))
        self.assertEqual([r.split('|')[-2].strip() for r in rows],
                         ['survived', 'killed', 'bad pattern', 'bad pattern', 'bad pattern'])
        self.assertIn('lib.py:2', rows[0])
        self.assertIn('lib.py:4', rows[1])
        self.assertIn('(boundary)', rows[0])
        with open(os.path.join(self.root, 'lib.py')) as f:
            self.assertEqual(f.read(), CODE)                                     # the real tree is never edited
        code, _, s, _ = self.run_mutate(mutants[1:2])
        self.assertEqual((code, s['KILLED']), (0, '1'))

    def test_build_failures_timeouts_and_a_failing_baseline(self):
        build = f"{sys.executable} -c \"import ast; ast.parse(open('lib.py').read())\""
        mutants = [{"file": "lib.py", "old": "return lo", "new": "return lo +"},                    # does not build
                   {"file": "lib.py", "old": "    if x < lo:", "new": "    while True: pass\n    if x < lo:"}]
        code, rows, s, _ = self.run_mutate(mutants, '--build', build, '--timeout', '5')
        self.assertEqual((s['BUILD_FAILED'], s['TIMEOUT'], s['SURVIVED']), ('1', '1', '0'))
        self.assertEqual(code, 0)
        with open(os.path.join(self.root, 'lib.py'), 'w') as f:
            f.write(CODE.replace('min(x, hi)', 'x'))
        code, rows, s, err = self.run_mutate(mutants[:1])
        self.assertEqual((code, rows, s), (1, [], {}))
        self.assertIn('unmutated tree fails', err)

    def test_the_copy_has_no_git_and_bytecode_is_off(self):
        check = (f"{sys.executable} -c \"import os, sys; "
                 "sys.exit(os.path.exists('.git') or os.environ.get('PYTHONDONTWRITEBYTECODE') != '1')\"")
        path = os.path.join(self.tmp.name, 'none.json')
        with open(path, 'w') as f:
            f.write('[]')
        with mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            os.environ.pop('PYTHONDONTWRITEBYTECODE', None)
            self.assertEqual(mutate.main(['--root', self.root, '--mutants', path, '--test', check]), 0)

    def test_files_outside_the_copy_are_refused(self):
        outside = os.path.join(self.tmp.name, 'outside.py')
        with open(outside, 'w') as f:
            f.write('X = 1\n')
        os.symlink(outside, os.path.join(self.root, 'link.py'))
        os.symlink(self.tmp.name, os.path.join(self.root, 'linkdir'))
        mutants = [{"file": outside, "old": "X = 1", "new": "X = 2"},
                   {"file": "link.py", "old": "X = 1", "new": "X = 3"},
                   {"file": "linkdir/outside.py", "old": "X = 1", "new": "X = 4"}]
        code, rows, s, _ = self.run_mutate(mutants)
        self.assertEqual((code, s['BAD_PATTERN']), (0, '3'))
        with open(outside) as f:
            self.assertEqual(f.read(), 'X = 1\n')

    def test_baseline_build_failure_timeout_and_process_group(self):
        code, rows, s, err = self.run_mutate([], '--build', "printf 'bu%sld log line' i; exit 3")
        self.assertEqual((code, s), (1, {}))
        self.assertIn('build log line', err)                                     # the output, not the command
        self.assertEqual(self.run_mutate([], '--build', 'sleep 5', '--timeout', '1')[0], 1)
        marker = os.path.join(self.tmp.name, 'marker')
        hang = f"grep -q HANG lib.py && sh -c 'sleep 3; touch {marker}'; {TEST_CMD}"           # a separate process
        path = os.path.join(self.tmp.name, 'm.json')
        with open(path, 'w') as f:
            json.dump([{"file": "lib.py", "old": "return lo", "new": "return lo  # HANG"}], f)
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            mutate.main(['--root', self.root, '--mutants', path, '--test', hang, '--timeout', '1'])
        self.assertIn('TIMEOUT=1', out.getvalue())
        time.sleep(4)
        self.assertFalse(os.path.exists(marker))                               # the sleeping child was killed

    def test_scratch_and_exclude(self):
        os.makedirs(os.path.join(self.root, 'big'))
        open(os.path.join(self.root, 'big', 'data.bin'), 'w').close()
        scratch = os.path.join(self.tmp.name, 'scratch')
        os.makedirs(scratch)
        check = (f"{sys.executable} -c \"import os, sys; here = os.getcwd(); "
                 f"sys.exit(os.path.exists('big') or not here.startswith({scratch!r}))\"")
        path = os.path.join(self.tmp.name, 'none.json')
        with open(path, 'w') as f:
            f.write('[]')
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mutate.main(['--root', self.root, '--mutants', path, '--test', check,
                                          '--scratch', scratch, '--exclude', 'big']), 0)
        self.assertEqual(os.listdir(scratch), [])                               # cleaned up

    def test_scratch_inside_the_tree_is_refused(self):
        inner = os.path.join(self.root, 'scratch')
        os.makedirs(inner)
        for scratch in (inner, self.root):
            code, rows, s, err = self.run_mutate([], '--scratch', scratch)
            self.assertEqual((code, s), (1, {}))
            self.assertIn('inside --root', err)
        self.assertEqual(os.listdir(inner), [])

    def test_usage_errors_exit_1(self):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            mutate.main(['--root', self.root])
        self.assertEqual(e.exception.code, 1)

    def test_bad_mutant_file(self):
        path = os.path.join(self.tmp.name, 'bad.json')
        with open(path, 'w') as f:
            f.write('{"file": "lib.py"}')
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mutate.main(['--root', self.root, '--mutants', path, '--test', 'true']), 1)


if __name__ == '__main__':
    unittest.main()
