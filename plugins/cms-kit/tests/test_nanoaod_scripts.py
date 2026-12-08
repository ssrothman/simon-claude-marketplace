"""Tests of nanoaod-skimming/scripts on small synthetic NanoAOD-like files. They need uproot and awkward (the LCG view:
python3 -m unittest discover -s tests -p test_nanoaod_scripts.py) and are skipped without them."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

try:
    import awkward as ak
    import numpy as np
    import uproot
except ImportError:
    uproot = None

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'nanoaod-skimming', 'scripts')


def run(script, *args, cwd):
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args), cwd=cwd, capture_output=True,
                       text=True)
    return r.returncode, dict(l.split('=', 1) for l in r.stdout.splitlines() if '=' in l), r.stderr


def nano(path, events, runs, lumis):
    """events: dict of flat or jagged lists; runs: dict for the Runs tree; lumis: (run, ls) pairs."""
    with uproot.recreate(path) as f:
        flat = {k: np.asarray(v) for k, v in events.items() if not isinstance(v[0], list)}
        jag = {k.split('_', 1)[1]: ak.Array(v) for k, v in events.items() if isinstance(v[0], list)}
        f['Events'] = dict(flat, **({'Muon': ak.zip(jag)} if jag else {}))
        f['Runs'] = {k: (ak.Array(v) if isinstance(v[0], list) else np.asarray(v)) for k, v in runs.items()}
        f['LuminosityBlocks'] = {'run': np.array([r for r, _ in lumis], np.uint32),
                                 'luminosityBlock': np.array([l for _, l in lumis], np.uint32)}


@unittest.skipIf(uproot is None, 'needs uproot and awkward (LCG view)')
class Scripts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name
        # MC file: 6 events, muons per event, weights with a negative one
        self.mc = os.path.join(self.d, 'mc.root')
        nano(self.mc, {'run': [1] * 6, 'luminosityBlock': [1, 1, 2, 2, 3, 3], 'event': list(range(6)),
                       'genWeight': np.array([2., -1., 2., 2., 2., 2.], np.float32), 'HLT_Mu': [1, 1, 0, 1, 1, 1],
                       'MET_pt': [5., 6., 7., 8., 9., 10.],
                       'Muon_pt': [[30., 5.], [40.], [50.], [], [10.], [27., 28.]],
                       'Muon_tightId': [[True, True], [True], [True], [], [True], [False, True]]},
             {'genEventSumw': [7.], 'genEventSumw2': [21.], 'genEventCount': [6],
              'LHEScaleSumw': [[1.2, 1.0, 0.8]], 'PSSumw': [[1.1, 0.9]]}, [(1, 1), (1, 2), (1, 3)])
        self.mc2 = os.path.join(self.d, 'mc2.root')
        nano(self.mc2, {'run': [1], 'luminosityBlock': [4], 'event': [9], 'genWeight': np.array([3.], np.float32),
                        'HLT_Mu': [1], 'MET_pt': [1.], 'Muon_pt': [[31.]], 'Muon_tightId': [[True]]},
             {'genEventSumw': [3.], 'genEventSumw2': [9.], 'genEventCount': [1], 'LHEScaleSumw': [[2.0, 1.0, 0.5]],
              'PSSumw': [[1.0, 2.0]]},
             [(1, 4)])
        # data file: runs 10 and 11, golden JSON keeps 10:[1,2] and 11:[5,5]
        self.data = os.path.join(self.d, 'data.root')
        nano(self.data, {'run': [10, 10, 10, 11, 11], 'luminosityBlock': [1, 2, 3, 5, 6], 'event': [1, 2, 3, 4, 5],
                         'HLT_Mu': [1, 1, 1, 1, 1], 'MET_pt': [1., 2., 3., 4., 5.],
                         'Muon_pt': [[30.], [30.], [30.], [30.], [30.]],
                         'Muon_tightId': [[True]] * 5},
             {'run': [10]}, [(10, 1), (10, 2), (10, 3), (11, 5), (11, 6)])
        self.golden = os.path.join(self.d, 'golden.json')
        with open(self.golden, 'w') as f:
            json.dump({'10': [[1, 2]], '11': [[5, 5]]}, f)

    def read(self, path, tree, branches=None):
        with uproot.open(path) as f:
            return f[tree].arrays(branches, library='ak') if tree in f else None

    def test_skim_mc_cut_keep_and_bookkeeping(self):
        out = os.path.join(self.d, 'skim.root')
        code, kv, err = run('skim.py', '-i', self.mc, self.mc2, '-o', out, '--keep', 'Muon_*', 'HLT_Mu', 'Nope_*',
                            '--drop', 'Muon_tightId', '--cut', 'HLT_Mu & (ak.sum((Muon_pt > 26) & Muon_tightId, axis=1) >= 1)',
                            cwd=self.d)
        self.assertEqual(code, 0, err)
        # events 0, 1, 5 of mc pass (event 2 fails the trigger, 3 has no muon, 4 a soft one) and mc2's event
        self.assertEqual((kv['EVENTS_IN'], kv['EVENTS_OUT'], kv['PARTIAL_FILES'], kv['MISSING_PATTERNS']),
                         ('7', '4', '0', 'Nope_*'))
        self.assertEqual((float(kv['SUMW_READ']), float(kv['SUMW_OUT'])), (12.0, 6.0))
        ev = self.read(out, 'Events')
        self.assertEqual(sorted(ev.fields), ['HLT_Mu', 'Muon_pt', 'event', 'genWeight', 'luminosityBlock', 'nMuon', 'run'])
        self.assertEqual(ev.event.tolist(), [0, 1, 5, 9])
        self.assertEqual(ak.num(ev.Muon_pt).tolist(), ev.nMuon.tolist())
        self.assertEqual(self.read(out, 'Runs').genEventSumw.tolist(), [7.0, 3.0])          # every Runs entry kept
        self.assertEqual(len(self.read(out, 'LuminosityBlocks')), 4)                         # every lumi section read
        self.assertFalse(os.path.exists(out + '.part'))
        # a file where no event passes keeps its Runs and LuminosityBlocks entries (part of the normalisation)
        code, kv, err = run('skim.py', '-i', self.mc, self.mc2, '-o', out, '--cut', 'MET_pt > 1e6', cwd=self.d)
        self.assertEqual((code, kv['EVENTS_OUT']), (0, '0'), err)
        self.assertIsNone(self.read(out, 'Events'))
        self.assertEqual(self.read(out, 'Runs').genEventSumw.tolist(), [7.0, 3.0])
        self.assertEqual(len(self.read(out, 'LuminosityBlocks')), 4)
        self.assertEqual(run('sumw.py', '-i', out, cwd=self.d)[1]['SUMW'], '10')
        # naming the counter in --keep is allowed: it is written once, by uproot
        code, kv, err = run('skim.py', '-i', self.mc, '-o', out, '--keep', 'nMuon', 'Muon_pt', cwd=self.d)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.read(out, 'Events').nMuon.tolist(), [2, 1, 1, 0, 1, 2])

    def test_skim_data_lumi_mask_and_partial_read(self):
        out = os.path.join(self.d, 'dskim.root')
        code, kv, err = run('skim.py', '-i', self.data, '-o', out, '--lumi-json', self.golden, cwd=self.d)
        self.assertEqual((code, kv['IS_MC'], kv['EVENTS_AFTER_LUMIMASK'], kv['EVENTS_OUT']), (0, '0', '3', '3'), err)
        self.assertNotIn('SUMW_READ', kv)
        lb = self.read(out, 'LuminosityBlocks')
        self.assertEqual(list(zip(lb.run.tolist(), lb.luminosityBlock.tolist())), [(10, 1), (10, 2), (11, 5)])
        self.assertEqual(self.read(out, 'Events').event.tolist(), [1, 2, 4])
        # a partial read keeps only the lumi sections whose events were read
        out2 = os.path.join(self.d, 'part.root')
        code, kv, _ = run('skim.py', '-i', self.data, '-o', out2, '--max-events', '2', cwd=self.d)
        lb = self.read(out2, 'LuminosityBlocks')
        self.assertEqual((code, kv['PARTIAL_FILES'], lb.luminosityBlock.tolist()), (0, '1', [1, 2]))

    def test_skim_errors(self):
        out = os.path.join(self.d, 'bad.root')
        code, _, err = run('skim.py', '-i', self.mc, '-o', out, '--cut', 'Muon_ptt > 3', cwd=self.d)
        self.assertEqual(code, 2)
        self.assertIn("['Muon_ptt']", err)
        code, _, err = run('skim.py', '-i', self.mc, self.data, '-o', out, '--keep', 'genWeight', cwd=self.d)
        self.assertEqual(code, 1)
        self.assertIn('lacks branches', err)
        self.assertFalse(os.path.exists(out) or os.path.exists(out + '.part'))
        code, kv, _ = run('skim.py', '-i', self.mc, '-o', out, '--keep', 'MET_*', '--dry-run', cwd=self.d)
        self.assertEqual((code, kv['N_KEPT'], os.path.exists(out)), (0, '5', False))

    def test_sumw_combines_files_and_variations(self):
        code, kv, err = run('sumw.py', '-i', self.mc, self.mc2, '--xsec', '2', '--lumi', '5', cwd=self.d)
        self.assertEqual(code, 0, err)
        self.assertEqual((kv['N_FILES'], kv['GEN_EVENT_COUNT'], kv['SUMW'], kv['SUMW2']), ('2', '7', '10', '30'))
        self.assertAlmostEqual(float(kv['N_EFF']), 100 / 30, 5)
        # stored divided by each file's genEventSumw: 7 * [1.2, 1, 0.8] + 3 * [2, 1, 0.5]
        self.assertEqual([float(x) for x in kv['LHESCALESUMW_SUMW'].split(',')], [14.4, 10.0, 7.1])
        self.assertEqual([round(float(x), 6) for x in kv['PSSUMW_SUMW'].split(',')], [10.7, 12.3])
        self.assertEqual(float(kv['WEIGHT_FACTOR']), 1.0)
        code, _, err = run('sumw.py', '-i', self.data, cwd=self.d)
        self.assertEqual(code, 2)
        self.assertIn('no genEventSumw', err)

    def test_lumi_dedup_missing_and_units(self):
        csv = os.path.join(self.d, 'byls.csv')
        with open(csv, 'w') as f:
            f.write('#run:fill,ls,time,beamstatus,E(GeV),delivered(/fb),recorded(/fb),avgpu,source\n'
                    '10:1,1:1,t,S,6500,0.002,0.001,1,X\n10:1,2:2,t,S,6500,0.002,0.002,1,X\n'
                    '11:1,5:5,t,S,6500,0.002,0.004,1,X\n')
        skim = os.path.join(self.d, 'dskim.root')
        run('skim.py', '-i', self.data, '-o', skim, '--lumi-json', self.golden, cwd=self.d)
        code, kv, _ = run('lumi.py', '-i', skim, skim, '--byls', csv, cwd=self.d)      # the same sections twice
        self.assertEqual((code, kv['N_LS'], kv['N_LS_MISSING']), (0, '3', '0'))
        self.assertAlmostEqual(float(kv['LUMI_PB']), 7.0)
        code, kv, _ = run('lumi.py', '-i', self.data, '--byls', csv, cwd=self.d)       # (10,3), (11,6) not in the CSV
        self.assertEqual((code, kv['N_LS_MISSING']), (3, '2'))
        code, kv, _ = run('lumi.py', '--golden', self.golden, '--byls', csv, cwd=self.d)
        self.assertEqual((code, kv['N_LS']), (0, '3'))
        self.assertAlmostEqual(float(kv['LUMI_FB']), 0.007)


if __name__ == '__main__':
    unittest.main()
