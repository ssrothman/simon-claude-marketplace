"""Tests of cms-grid-production/scripts (python3 -m unittest discover -s tests from the plugin directory)."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'cms-grid-production', 'scripts'))
import check_outputs  # noqa: E402
import make_joblist  # noqa: E402

LS = {  # xrdfs ls -l output per directory
    '/top': ['drwxr-xr-x u g 0 2026-01-01 00:00:00 /top/sub.v1',
             '-rw-r--r-- u g 10 2026-01-01 00:00:00 /top/b.root',
             '-rw-r--r-- u g 10 2026-01-01 00:00:00 /top/index.txt'],
    '/top/sub.v1': ['drwxr-xr-x u g 0 2026-01-01 00:00:00 /top/sub.v1/deeper',
                    '-rw-r--r-- u g 10 2026-01-01 00:00:00 /top/sub.v1/a.root'],
    '/top/sub.v1/deeper': ['-rw-r--r-- u g 10 2026-01-01 00:00:00 /top/sub.v1/deeper/c.root'],
    '/out': ['-rw-r--r-- u g 5000 2026-01-01 00:00:00 /out/output_0.root',
             '-rw-r--r-- u g 12 2026-01-01 00:00:00 /out/output_1.root',
             'drwxr-xr-x u g 99999 2026-01-01 00:00:00 /out/output_3.root',
             '-rw-r--r-- u g 5000 2026-01-01 00:00:00 /out/output_10.root',
             '-rw-r--r-- u g 100 2026-01-01 00:00:00 /out/output_4.root'],
}


def fake_run(cmd, capture_output, text):
    assert cmd[:2] == ['xrdfs', 'root://host'] and cmd[2:4] == ['ls', '-l'], cmd
    if cmd[4] not in LS:
        return subprocess.CompletedProcess(cmd, 51, '', '[ERROR] no such directory')
    return subprocess.CompletedProcess(cmd, 0, '\n'.join(LS[cmd[4]]) + '\n', '')


def run_main(module, argv):
    out = io.StringIO()
    with mock.patch.object(subprocess, 'run', fake_run), contextlib.redirect_stdout(out):
        code = module.main(argv)
    return code, out.getvalue()


class Joblist(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.out = os.path.join(self.d.name, 'jobs.txt')

    def test_recursive_listing_takes_root_files_and_directories_by_their_flag(self):
        code, out = run_main(make_joblist, ['--xrootd-dir', 'root://host//top', '--files-per-job', '2', '-o', self.out])
        self.assertEqual((code, out), (0, f'FILES=3 JOBS=2 OUTPUT={self.out}\n'))
        with open(self.out) as f:
            self.assertEqual(f.read(), '0 root://host//top/b.root,root://host//top/sub.v1/a.root\n'
                                       '1 root://host//top/sub.v1/deeper/c.root\n')

    def test_file_list_redirector_order_and_limit(self):
        src = os.path.join(self.d.name, 'list.txt')
        with open(src, 'w') as f:
            f.write('# comment\n/store/z.root\n\nroot://other//store/a.root\n/store/b.root\n/data/local.root\n')
        code, out = run_main(make_joblist, ['--from-file', src, '--max-files', '3', '--redirector', 'root://r/', '-o', self.out])
        with open(self.out) as f:
            self.assertEqual(f.read(), '0 /data/local.root\n1 root://other//store/a.root\n2 root://r//store/b.root\n')
        self.assertEqual(out, f'FILES=3 JOBS=3 OUTPUT={self.out}\n')

    def test_failures(self):
        with self.assertRaises(SystemExit) as e:
            run_main(make_joblist, ['--xrootd-dir', 'root://host//missing', '-o', self.out])
        self.assertIn('no such directory', str(e.exception.code))
        empty = os.path.join(self.d.name, 'empty.txt')
        open(empty, 'w').close()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run_main(make_joblist, ['--from-file', empty, '-o', self.out])[0], 1)
            with self.assertRaises(SystemExit):
                run_main(make_joblist, ['--from-file', empty, '--files-per-job', '0'])
        self.assertFalse(os.path.exists(self.out))


class Outputs(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.jobs = os.path.join(self.d.name, 'jobs.txt')
        self.redo = os.path.join(self.d.name, 'redo.txt')
        with open(self.jobs, 'w') as f:
            f.write('0 a.root\n1 b.root,c.root\n\n2 d.root\n3 e.root\n4 g.root\n10 f.root\n')

    def check(self, *extra):
        return run_main(check_outputs, ['--jobs', self.jobs, '--outdir', 'root://host//out', '--resubmit', self.redo,
                                        '--min-bytes', '100'] + list(extra))

    def test_missing_small_and_directories_are_resubmitted_unchanged(self):
        code, out = self.check()
        self.assertEqual(code, 2)
        self.assertEqual(out, f'TOTAL=6 DONE=3 MISSING=2,3 SMALL=1 RESUBMIT={self.redo}\n')
        with open(self.redo) as f:
            self.assertEqual(f.read(), '1 b.root,c.root\n2 d.root\n3 e.root\n')

    def test_all_done_removes_an_old_resubmit_list(self):
        with open(self.jobs, 'w') as f:
            f.write('0 a.root\n10 f.root\n')
        open(self.redo, 'w').close()
        self.assertEqual(self.check(), (0, 'TOTAL=2 DONE=2 MISSING=- SMALL=- RESUBMIT=-\n'))
        self.assertFalse(os.path.exists(self.redo))

    def test_listing_failure_and_bad_outdir(self):
        with self.assertRaises(SystemExit) as e:
            run_main(check_outputs, ['--jobs', self.jobs, '--outdir', 'root://host//nope'])
        self.assertIn('listing root://host//nope failed', str(e.exception.code))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            run_main(check_outputs, ['--jobs', self.jobs, '--outdir', '/local/out'])


if __name__ == '__main__':
    unittest.main()
