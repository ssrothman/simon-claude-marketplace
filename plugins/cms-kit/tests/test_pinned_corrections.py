"""Tests of pog-recommendations/scripts/pinned_corrections.py on a fake correction tree."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'pog-recommendations', 'scripts'))
import pinned_corrections as pc  # noqa: E402

TREE = {  # POG/era/date/file: content
    'JME/Run3-X/2026-01-01/jet.json.gz': 'v1', 'JME/Run3-X/2026-02-01/jet.json.gz': 'v1',
    'JME/Run3-X/2026-03-01/jet.json.gz': 'v2', 'JME/Run3-X/2026-03-01/changes.md': '## Changes: 2026-03-01 (new JEC)',
    'JME/Run3-X/2026-04-01/met.json.gz': 'm',                      # the newest directory has no jet.json.gz
    'JME/Run3-X/latest/jet.json.gz': 'v2',
    'MUO/Run3-X/2026-01-01/mu.json.gz': 'a', 'MUO/Run3-X/2026-05-01/mu.json.gz': 'a',
    # BTV dropped prelim.json.gz in 2026-03-01 (announced there), and a later directory says nothing about it
    'BTV/Run3-X/2026-01-01/prelim.json.gz': 'p', 'BTV/Run3-X/2026-02-01/prelim.json.gz': 'p',
    'BTV/Run3-X/2026-03-01/sf.json.gz': 's', 'BTV/Run3-X/2026-03-01/changes.md': 'prelim.json.gz is deleted',
    'BTV/Run3-X/2026-04-01/sf.json.gz': 's2', 'BTV/Run3-X/2026-04-01/changes.md': 'new sf',
    'EGM/Run3-X/2026-01-01/e.json.gz': 'e1', 'EGM/Run3-X/2026-02-01/e.json.gz': 'e2',
}


class Pinned(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = os.path.join(self.tmp.name, 'metadata')
        for rel, text in TREE.items():
            os.makedirs(os.path.dirname(os.path.join(self.base, rel)), exist_ok=True)
            with open(os.path.join(self.base, rel), 'w') as f:
                f.write(text)

    def p(self, rel):
        return os.path.join(self.base, rel)

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pc.main(list(args) + ['--base', self.base])
        lines = out.getvalue().splitlines()
        rows = [dict(kv.split('=', 1) for kv in l.split()) for l in lines[:-1]]
        return code, rows, dict(kv.split('=', 1) for kv in lines[-1].split()), err.getvalue()

    def test_statuses(self):
        paths = ['JME/Run3-X/2026-03-01/jet.json.gz', 'JME/Run3-X/2026-02-01/jet.json.gz', 'MUO/Run3-X/2026-01-01/mu.json.gz',
                 'JME/Run3-X/2026-04-01/met.json.gz', 'EGM/Run3-X/2026-01-01/e.json.gz']
        code, rows, s, err = self.run_tool(*[self.p(x) for x in paths])
        self.assertEqual([(r['STATUS'], r['NEWEST']) for r in rows],
                         [('absent-from-newest', '2026-04-01'), ('absent-from-newest', '2026-04-01'),
                          ('newer-same', '2026-05-01'), ('current', '2026-04-01'), ('newer-differs', '2026-02-01')])
        self.assertEqual((rows[1]['POG'], rows[1]['ERA'], rows[1]['FILE'], rows[1]['PINNED']),
                         ('JME', 'Run3-X', 'jet.json.gz', '2026-02-01'))
        self.assertEqual((code, s['CURRENT'], s['NEWER_SAME'], s['ABSENT_FROM_NEWEST'], s['PROBLEMS']), (2, '1', '1', '2', '0'))
        self.assertEqual(s['NEWER_DIFFERS'], '1')
        self.assertIn('## Changes: 2026-03-01 (new JEC)', err)

    def test_file_absent_from_the_newest_directory(self):
        code, rows, s, err = self.run_tool(self.p('BTV/Run3-X/2026-01-01/prelim.json.gz'))
        self.assertEqual((rows[0]['STATUS'], rows[0]['NEWEST'], code, s['ABSENT_FROM_NEWEST']), ('absent-from-newest', '2026-04-01', 2, '1'))
        self.assertIn('prelim.json.gz is deleted', err)                          # the intermediate directory's notes
        self.assertIn('new sf', err)
        self.assertNotIn('new JEC', err)                                         # other eras' notes are not shown

    def test_problems(self):
        code, rows, s, _ = self.run_tool(self.p('JME/Run3-X/latest/jet.json.gz'), self.p('JME/Run3-X/v2/jet.json.gz'),
                                         self.p('JME/Run3-X/2026-01-01/nope.json.gz'), self.p('JME/jet.json.gz'),
                                         '/elsewhere/jet.json.gz', self.p('MUO/Run3-X/2026-05-01/mu.json.gz'))
        self.assertEqual([r['STATUS'] for r in rows], ['latest', 'not-dated', 'missing', 'not-dated', 'unknown', 'current'])
        self.assertEqual((code, s['PROBLEMS'], s['CURRENT']), (1, '5', '1'))

    def test_scan_finds_file_paths_only(self):
        cfg = os.path.join(self.tmp.name, 'cfg.yaml')
        with open(cfg, 'w') as f:
            f.write(f"# template: {self.base}/<POG>/<era>/, all files in {self.base}/JME/Run3-X/2026-03-01\njec: '{self.p('JME/Run3-X/2026-02-01/jet.json.gz')}'\n"
                    f"mu: [\"{self.p('MUO/Run3-X/2026-05-01/mu.json.gz')}\", \"{self.p('MUO/Run3-X/2026-05-01/mu.json.gz')}\"]\n")
        code, rows, s, _ = self.run_tool('--scan', cfg)
        self.assertEqual([r['FILE'] for r in rows], ['jet.json.gz', 'mu.json.gz'])           # once each, no template
        self.assertEqual((code, s['CHECKED']), (2, '2'))
        for args in (['--scan', os.path.join(self.tmp.name, 'empty.yaml')], [], ['--bogus']):
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                self.run_tool(*args)
            self.assertEqual(e.exception.code, 1, args)                         # 2 means newer-differs


if __name__ == '__main__':
    unittest.main()
