"""Tests of hepdata/assets/make_hepdata.py (python3 -m unittest discover -s tests). The helper tests use a stand-in
hepdata_lib; the end-to-end test needs the real one (the LCG view) and is skipped without it."""
import contextlib
import importlib
import io
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'hepdata', 'assets')
SCRIPT = os.path.join(ASSETS, 'make_hepdata.py')


class _Obj:
    def __init__(self, name=None, **kw):
        self.name, self.kw, self.values, self.uncertainties, self.qualifiers = name, kw, [], [], {}
        self.keywords, self.images, self.tables, self.variables = {}, [], [], []

    def add_uncertainty(self, u):
        self.uncertainties.append(u)

    def add_qualifier(self, k, v):
        self.qualifiers[k] = v

    def add_image(self, p):
        self.images.append(p)

    def add_table(self, t):
        self.tables.append(t)

    def add_variable(self, v):
        self.variables.append(v)


def load_with_stub(created=None):
    stub = types.ModuleType('hepdata_lib')
    stub.Table = stub.Variable = stub.Uncertainty = _Obj

    class Submission(_Obj):
        def create_files(self, outdir, remove_old=False):
            os.makedirs(outdir, exist_ok=True)
            open('submission.tar.gz', 'w').close()
            if created is not None:
                created.append((os.getcwd(), outdir))
    stub.Submission = Submission
    # only the hepdata_lib entry: restoring all of sys.modules would drop modules first imported here (numbers), and
    # numpy imported later would register its scalars with a new numbers module
    saved = sys.modules.get('hepdata_lib')
    sys.modules['hepdata_lib'] = stub
    sys.path.insert(0, ASSETS)
    try:
        sys.modules.pop('make_hepdata', None)
        return importlib.import_module('make_hepdata')
    finally:
        sys.path.remove(ASSETS)
        sys.modules.pop('make_hepdata', None)
        if saved is None:
            del sys.modules['hepdata_lib']
        else:
            sys.modules['hepdata_lib'] = saved


class Helpers(unittest.TestCase):
    def setUp(self):
        self.m = load_with_stub()

    def stops(self, f, *a):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            f(*a)
        self.assertEqual(e.exception.code, 2)

    def test_non_finite_values_stop_the_build(self):
        import numpy as np
        self.stops(self.m.y_var, 'y', [1.0, float('nan')])
        self.stops(self.m.y_var, 'y', [1.0, np.float32('inf')])
        self.stops(self.m.add_asym, self.m.y_var('y', [1.0]), 's', [float('nan')], [1.0])
        self.stops(self.m.add_sym, self.m.y_var('y', [1.0]), 's', [np.float64('nan')])
        self.assertEqual(self.m.finite('ok', [1, (2.0, -3.0)]), [1, (2.0, -3.0)])
        self.stops(self.m.finite, 'raw', [np.float32('nan')])      # a numpy scalar is not a float

    def test_variables(self):
        y = self.m.y_var('Events', [45, 2.5], qualifiers={'SQRT(S)': '13000 GeV'}, zero_ok=True)
        self.assertEqual(y.values, [45, 2.5])
        self.assertIs(type(y.values[0]), int)
        self.assertEqual((y.qualifiers, y.kw['zero_uncertainties_warning']), ({'SQRT(S)': '13000 GeV'}, False))
        self.assertTrue(self.m.y_var('E', [1.0]).kw['zero_uncertainties_warning'])
        self.m.add_asym(y, 'stat', [1.5, -2.0], [3.0, -0.5])
        self.assertEqual(y.uncertainties[0].values, [(-1.5, 3.0), (-2.0, 0.5)])
        self.assertFalse(y.uncertainties[0].kw['is_symmetric'])
        self.assertEqual(self.m.binned_x('m', [0, 1, 3]).values, [(0.0, 1.0), (1.0, 3.0)])
        self.assertEqual(self.m.category_x('c', [1, 'b']).values, ['1', 'b'])

    def test_figure_table_keywords_and_absolute_image(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd()
            os.chdir(d)
            try:
                t = self.m.figure_table('Figure 1', 'd', 'l', ['N'], image='plots/a.pdf', phrases=['Dijet'])
            finally:
                os.chdir(cwd)
        self.assertEqual(t.images, [os.path.join(os.path.realpath(d), 'plots', 'a.pdf')])  # getcwd resolves links
        self.assertEqual(t.keywords, {'observables': ['N'], 'reactions': [self.m.REACTION],
                                      'cmenergies': [self.m.SQRTS_GEV], 'phrases': ['Dijet']})
        self.assertNotIn('phrases', self.m.figure_table('T', 'd', 'l', ['N']).keywords)

    def test_require_files(self):
        with tempfile.NamedTemporaryFile() as f:
            self.m.require_files([f.name])
        self.stops(self.m.require_files, ['/nonexistent/x.json'])


class Main(unittest.TestCase):
    def run_main(self, valid, extra=()):
        created = []
        m = load_with_stub(created)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'sub', 'hd')
            res = subprocess.CompletedProcess([], 0 if valid else 1, 'valid', '')
            buf = io.StringIO()
            def build(sub, args):
                self.assertEqual(args.input, [os.path.abspath('rel.json')])
                for name in ('Figure 1', 'Table 1'):
                    sub.add_table(m.figure_table(name, 'd', 'l', ['N']))
            with mock.patch.object(m.subprocess, 'run', return_value=res) as run, mock.patch.object(m, 'build', build), \
                    contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                code = m.main(['-o', out, '--input', 'rel.json'] + list(extra))
            tar = os.path.exists(os.path.join(d, 'sub', 'submission.tar.gz'))
            self.assertEqual(created, [(os.path.join(d, 'sub'), 'hd')])
            self.assertEqual(run.call_args[1]['cwd'], out)
            self.assertEqual(run.call_args[0][0], ['hepdata-validate', '-d', '.'])
            return code, buf.getvalue(), tar

    def test_exit_codes_output_and_tarball(self):
        code, out, tar = self.run_main(True)
        self.assertEqual((code, tar), (0, True))
        self.assertIn('TABLES=2\n', out)
        self.assertIn('VALID=1\n', out)
        code, out, tar = self.run_main(False, ['--no-tar'])
        self.assertEqual((code, tar), (1, False))
        self.assertIn('VALID=0\n', out)

    def test_length_errors_are_bad_input(self):
        m = load_with_stub()

        def mismatch(sub, args):
            t = m.figure_table('Figure 1', 'd', 'l', ['N'])
            t.add_variable(m.binned_x('x', [0, 1, 2, 3]))
            t.add_variable(m.y_var('y', [1.0, 2.0]))
            sub.add_table(t)

        def raises(sub, args):
            raise ValueError('Length of uncertainty list (1) is not the same as length of Variable values list (2)')
        for build, message in ((mismatch, "table 'Figure 1': variables of different lengths {'x': 3, 'y': 2}"),
                               (raises, 'error: Length of uncertainty list (1)')):
            err = io.StringIO()
            with mock.patch.object(m, 'build', build), mock.patch.object(m.subprocess, 'run') as run, \
                    contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(['-o', '/tmp/never']), 2, build.__name__)
            run.assert_not_called()
            self.assertIn(message, err.getvalue())

    def test_build_is_a_stub(self):
        m = load_with_stub()
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            m.main(['-o', '/tmp/never'])
        self.assertEqual(e.exception.code, 2)


def _real_hepdata_lib():
    try:
        import hepdata_lib  # noqa: F401
        return subprocess.run(['hepdata-validate', '--help'], capture_output=True).returncode == 0
    except (ImportError, OSError):
        return False


@unittest.skipUnless(_real_hepdata_lib(), 'needs hepdata_lib and hepdata-validate (LCG view)')
class EndToEnd(unittest.TestCase):
    def test_demo_record_validates(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, SCRIPT, '--demo', '-o', os.path.join(d, 'hd')], capture_output=True,
                               text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('VALID=1', r.stdout)
            self.assertEqual(sorted(os.listdir(os.path.join(d, 'hd'))),
                             ['figure_1.yaml', 'figure_2.yaml', 'submission.yaml', 'table_1.yaml', 'table_2.yaml'])


if __name__ == '__main__':
    unittest.main()
