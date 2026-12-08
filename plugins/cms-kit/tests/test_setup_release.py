"""Tests of cmssw-dev/scripts/setup-release.sh against a fake CVMFS tree (python3 -m unittest discover -s tests)."""
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'cmssw-dev', 'scripts', 'setup-release.sh')

RELEASES = {  # release: [(arch, kind)]; kind is cmssw or cmssw-patch
    'CMSSW_15_0_1': [('el8_amd64_gcc12', 'cmssw'), ('el9_amd64_gcc11', 'cmssw'), ('el9_amd64_gcc12', 'cmssw'),
                     ('el9_amd64_gcc13', 'cmssw')],
    'CMSSW_15_0_2': [('el8_amd64_gcc12', 'cmssw'), ('el9_amd64_gcc11', 'cmssw'), ('el9_amd64_gcc13', 'cmssw')],
    'CMSSW_10_6_1': [('slc7_amd64_gcc700', 'cmssw'), ('slc7_amd64_gcc820', 'cmssw')],
    'CMSSW_12_0_1': [('el8_amd64_gcc10', 'cmssw'), ('el8_ppc64le_gcc11', 'cmssw')],
    'CMSSW_13_0_1': [('el8_amd64_gcc11', 'cmssw'), ('el9_amd64_gcc11', 'cmssw'), ('el9_amd64_gcc13', 'cmssw')],
    'CMSSW_14_0_1_patch1': [('el9_amd64_gcc12', 'cmssw-patch')],
}
PROD = {'CMSSW_15_0_1': 'el8_amd64_gcc12', 'CMSSW_15_0_2': 'el8_amd64_gcc12', 'CMSSW_10_6_1': 'slc7_amd64_gcc700',
        'CMSSW_14_0_1_patch1': 'el9_amd64_gcc12', 'CMSSW_13_0_1': 'el8_amd64_gcc11'}
FAKE_SCRAM = '''#!/bin/bash
# scram -a ARCH project -n NAME CMSSW REL
[ -n "$SCRAM_FAILS" ] && exit 1
arch=$2; name=$5; rel=$7
mkdir -p "$name/src" "$name/.SCRAM/$arch"
echo "RELEASETOP=/cvmfs/x/$arch/cms/cmssw/$rel" > "$name/.SCRAM/$arch/Environment"
echo "$arch $rel" > "$name/made_by"
'''


class SetupRelease(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.cvmfs = os.path.join(t, 'cvmfs')
        for rel, archs in RELEASES.items():
            for arch, kind in archs:
                os.makedirs(os.path.join(self.cvmfs, arch, 'cms', kind, rel, 'src', 'Official', 'Pkg'))
        os.makedirs(os.path.join(self.cvmfs, 'common'))
        self._exe(os.path.join(self.cvmfs, 'common', 'cmsos'), '#!/bin/bash\necho el9_amd64\n')
        open(os.path.join(self.cvmfs, 'cmsset_default.sh'), 'w').close()
        with open(os.path.join(self.cvmfs, 'releases.map'), 'w') as f:
            for rel, archs in RELEASES.items():
                for arch, _ in archs:
                    state = 'Deprecated' if rel == 'CMSSW_15_0_2' else 'Announced'
                    f.write(f'architecture={arch};label={rel};type=Production;state={state};'
                            f'prodarch={int(PROD.get(rel) == arch)};\n')
        self.bin = os.path.join(t, 'bin')
        os.makedirs(self.bin)
        self._exe(os.path.join(self.bin, 'scram'), FAKE_SCRAM)
        self.work = os.path.join(t, 'work')
        os.makedirs(self.work)

    def _exe(self, path, text):
        with open(path, 'w') as f:
            f.write(text)
        os.chmod(path, 0o755)

    def run_script(self, *args, **extra_env):
        env = dict(os.environ, CMS_CVMFS=self.cvmfs, PATH=self.bin + ':/usr/bin:/bin', **extra_env)
        r = subprocess.run(['bash', SCRIPT] + list(args), cwd=self.work, env=env, capture_output=True, text=True)
        out = dict(line.split('=', 1) for line in r.stdout.splitlines() if '=' in line)
        return r.returncode, out, r.stdout, r.stderr

    def test_arch_choice(self):
        cases = [
            ('CMSSW_15_0_1', [], 'el9_amd64_gcc12', 'none'),        # host build with the production compiler
            ('15_0_2', [], 'el9_amd64_gcc13', 'none'),              # host builds, none with it: the newest
            ('CMSSW_10_6_1', [], 'slc7_amd64_gcc700', 'cmssw-el7'),  # no host build: production arch
            ('CMSSW_12_0_1', [], 'el8_amd64_gcc10', 'cmssw-el8'),   # no production arch: newest host-CPU build
            ('CMSSW_13_0_1', [], 'el9_amd64_gcc11', 'none'),        # the production compiler, not the newest
            ('CMSSW_15_0_1', ['--prod'], 'el8_amd64_gcc12', 'cmssw-el8'),
            ('CMSSW_15_0_1', ['--arch', 'el9_amd64_gcc11'], 'el9_amd64_gcc11', 'none'),
            ('CMSSW_14_0_1_patch1', [], 'el9_amd64_gcc12', 'none'),  # patch releases live in cmssw-patch
        ]
        for rel, extra, arch, container in cases:
            code, out, _, _ = self.run_script(rel, '--dry-run', *extra)
            self.assertEqual((code, out.get('SCRAM_ARCH'), out.get('CONTAINER')), (0, arch, container), (rel, extra))
        code, out, _, _ = self.run_script('CMSSW_15_0_1', '--dry-run')
        self.assertEqual(out['AVAILABLE_ARCHS'], 'el8_amd64_gcc12 el9_amd64_gcc11 el9_amd64_gcc12 el9_amd64_gcc13')
        self.assertIn("&& export SCRAM_ARCH=el9_amd64_gcc12 && cmsenv", out['ENV_CMD'])
        _, out, _, _ = self.run_script('CMSSW_10_6_1', '--dry-run')
        self.assertTrue(out['ENV_CMD'].startswith('cmssw-el7 '), out['ENV_CMD'])
        self.assertIn('export SCRAM_ARCH=slc7_amd64_gcc700 && source', out['ENV_CMD'])
        _, out, _, err = self.run_script('CMSSW_15_0_2', '--dry-run')
        self.assertIn('Deprecated', err)
        self.assertEqual(os.listdir(self.work), [])

    def test_list_and_errors(self):
        code, _, stdout, _ = self.run_script('CMSSW_15_0_1', '--list')
        self.assertEqual((code, stdout.split('\n')), (0, ['el8_amd64_gcc12 (production)', 'el9_amd64_gcc11',
                                                          'el9_amd64_gcc12', 'el9_amd64_gcc13', '']))
        self.assertEqual(self.run_script('CMSSW_99_0_0')[0], 3)
        code, _, _, err = self.run_script('CMSSW_12_0_1', '--prod')
        self.assertEqual(code, 3)
        self.assertIn('no production arch recorded', err)
        self.assertEqual(self.run_script('CMSSW_15_0_1', '--arch', 'slc7_amd64_gcc700')[0], 3)
        self.assertEqual(self.run_script('CMSSW_15_0_1', '--bogus')[0], 2)
        self.assertEqual(self.run_script()[0], 2)

    def test_create_copy_and_refuse_existing(self):
        code, out, _, _ = self.run_script('CMSSW_15_0_1')
        area = os.path.join(self.work, 'CMSSW_15_0_1')
        self.assertEqual((code, out['AREA']), (0, area))
        with open(os.path.join(area, 'made_by')) as f:
            self.assertEqual(f.read(), 'el9_amd64_gcc12 CMSSW_15_0_1\n')
        self.assertEqual(self.run_script('CMSSW_15_0_1')[0], 4)
        code, out, _, err = self.run_script('CMSSW_15_0_2', '--name', 'broken', SCRAM_FAILS='1')
        self.assertEqual((code, 'AREA' in out), (3, False))
        self.assertIn('scram project failed', err)
        for d in ('My/Pkg', 'Official/Pkg', '.git'):
            os.makedirs(os.path.join(area, 'src', d))
            open(os.path.join(area, 'src', d, 'f'), 'w').close()
        code, out, _, err = self.run_script('CMSSW_15_0_2', '--from', area)
        new = os.path.join(self.work, 'CMSSW_15_0_2', 'src')
        self.assertEqual((code, out['FROM_RELEASE']), (0, 'CMSSW_15_0_1'))
        self.assertTrue(os.path.exists(os.path.join(new, 'My', 'Pkg', 'f')))
        self.assertFalse(os.path.exists(os.path.join(new, '.git')))
        self.assertIn('Official/Pkg is an official CMSSW package', err)
        self.assertNotIn('My/Pkg is an official', err)
        self.assertEqual(self.run_script('CMSSW_15_0_1', '--name', 'x', '--from', self.work)[0], 5)
        nosrc = os.path.join(self.tmp.name, 'nosrc', '.SCRAM', 'a')
        os.makedirs(nosrc)
        open(os.path.join(nosrc, 'Environment'), 'w').close()
        self.assertEqual(self.run_script('CMSSW_15_0_1', '--name', 'x', '--from', os.path.dirname(os.path.dirname(nosrc)))[0], 5)
        self.assertFalse(os.path.exists(os.path.join(self.work, 'x')))


if __name__ == '__main__':
    unittest.main()
