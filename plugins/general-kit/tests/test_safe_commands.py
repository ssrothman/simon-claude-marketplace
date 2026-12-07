"""Tests of hooks/safe_commands.py (python3 -m unittest discover -s tests from the plugin directory)."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hooks', 'safe_commands.py')
SETUP = ['eval $(scramv1 runtime -sh)', 'source /cvmfs/cms.cern.ch/common/crab-setup.sh',
         'source /opt/conda/bin/activate dev']
RULES = {
    'setup': SETUP,
    'env': ['PYTHONDONTWRITEBYTECODE', 'TEX_TEST', 'ANALYSIS_TEST_[A-Z0-9_]+'],
    'pipeTo': ['head', 'tail', 'grep'],
    'unittest': True,
    'latexmk': {'rc': '.vscode/latexmkrc'},
    'gitPull': ['mirrors/muo-wiki'],
    'scripts': {
        'simulation/production/submit.py': {'require': ['--dryrun'], 'forbid': ['--allow-dirty']},
        'simulation/production/status.py': {'forbid': ['--resubmit']},
        'simulation/production/merge.py': {'forbid': ['--allow-missing', '--recover-tag', '--dir', '--out']},
        'analysis/rescale.py': {},
        'analysis/run.py': {'anyOf': [{'require': ['--dryrun']}, {'onlyValues': {'--backend': ['local']}}]},
        'analysis/condor.py': {'subcommands': {
            'status': {}, 'collect': {'forbid': ['--allow-missing']}, 'study': {'require': ['--dryrun']},
            'scan': {'require': ['--dryrun']}, 'resubmit': {'require': ['--dryrun']}}}}}


class Hook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = os.path.realpath(cls.tmp.name)
        os.makedirs(os.path.join(cls.repo, '.claude'))
        with open(os.path.join(cls.repo, '.claude', 'safe_commands.json'), 'w') as f:
            json.dump(RULES, f)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def allowed(self, command, cwd=None, root=None):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=root or self.repo)
        event = {'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': cwd or self.repo}
        out = subprocess.run(['python3', HOOK], input=json.dumps(event), capture_output=True, text=True, check=True,
                             env=env).stdout
        return bool(out) and json.loads(out)['hookSpecificOutput']['permissionDecision'] == 'allow'

    def test_listed_commands_are_allowed(self):
        R = self.repo
        PROD, ANA, AN = R + '/simulation/production', R + '/analysis', R + '/notes/AN'
        CMSENV = 'cd /opt/cmssw/src && %s && %s && cd %s && ' % (SETUP[0], SETUP[1], PROD)
        DEV = SETUP[2] + ' && '
        for cmd, cwd in (
                ('./submit.py samples.yaml --tag T --dryrun', PROD),
                ('python3 simulation/production/submit.py m.yaml --tag T --dryrun --only DY', R),
                (CMSENV + './status.py --tag T DY', R),
                (CMSENV + './status.py --tag T 2>&1 | tail -n 30', R),
                (CMSENV + './merge.py --tag T DY --stage', R),
                (DEV + 'cd analysis && python3 run.py c.yaml --files A=a.root -o x.coffea', R),
                ('python3 run.py c.yaml --tag T --backend condor --dryrun -o x.coffea', ANA),
                ('python3 run.py c.yaml --tag T --backend=local -o x.coffea', ANA),
                ('python3 rescale.py x.coffea --tag T --lumi 1 -o y.coffea', ANA),
                ('python3 condor.py status work/x', ANA), ('python3 condor.py collect work/x', ANA),
                ('python3 condor.py study -n x --tag T --dryrun', ANA),
                ('python3 condor.py resubmit work/x --memory 4000 --dryrun', ANA),
                ('PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_samples 2>&1 | grep -v ok', ANA),
                ('python3 condor.py status w 2>&1 2>&1', ANA),
                ('cd notes/AN && latexmk AN.tex', R),
                ('latexmk -r ../../.vscode/latexmkrc AN.tex', AN),
                ('git -C mirrors/muo-wiki pull', R)):
            self.assertTrue(self.allowed(cmd, cwd), cmd)

    def test_everything_else_gets_no_decision(self):
        R = self.repo
        PROD, ANA, AN = R + '/simulation/production', R + '/analysis', R + '/notes/AN'
        CMSENV = 'cd /opt/cmssw/src && %s && %s && cd %s && ' % (SETUP[0], SETUP[1], PROD)
        for cmd, cwd in (
                ('./submit.py samples.yaml --tag T', PROD),
                ('./submit.py samples.yaml --tag T --dryrun --allow-dirty', PROD),
                ('./submit.py samples.yaml --tag T --dry', PROD),
                (CMSENV + './status.py --tag T --resubmit', R), (CMSENV + './status.py --tag T --resub', R),
                ('./merge.py --tag T DY --allow-missing', PROD), ('./merge.py --tag T DY --allow', PROD),
                ('./merge.py --tag T DY --recover-tag R', PROD), ('./merge.py --dir d --out o', PROD),
                ('./merge.py --dir d', PROD),
                ('python3 run.py c.yaml --tag T --backend condor -o x.coffea', ANA),
                ('python3 run.py c.yaml --tag T --back condor -o x.coffea', ANA),
                ('python3 condor.py collect work/x --allow-missing', ANA),
                ('python3 condor.py study -n x --tag T', ANA), ('python3 condor.py scan s.yaml -n x', ANA),
                ('python3 condor.py resubmit work/x', ANA), ('python3 condor.py job study j o', ANA),
                ('python3 condor.py', ANA),
                ('python3 /tmp/status.py --tag T', R), ('./status.py --tag T', '/tmp'),
                ('python3 -m unittest discover', '/tmp'), ('python3 -c "import os"', ANA),
                ('python3 condor.py status w && rm -rf work', ANA), ('python3 condor.py status w; rm x', ANA),
                ('python3 condor.py status w | sh', ANA), ('python3 condor.py status w > out', ANA),
                ('python3 condor.py status $(rm x)', ANA), ('python3 condor.py status `rm x`', ANA),
                ('python3 condor.py status w\nrm x', ANA), ('LD_PRELOAD=x.so python3 condor.py status w', ANA),
                ('python3 condor.py status w 2>&3', ANA), ('python3 condor.py status w 2>&1 2>&3', ANA),
                ('latexmk -e "system(1)" a.tex', AN), ('latexmk -r /tmp/rc a.tex', AN),
                ('latexmk -pdflatex=sh a.tex', AN), ('latexmk a.tex', '/tmp'),
                ('git -C mirrors/muo-wiki push', R), ('git -C /tmp/x pull', R),
                (SETUP[1], R), ('cd analysis', R),
                (SETUP[1] + ' x && python3 condor.py status w', ANA)):
            self.assertFalse(self.allowed(cmd, cwd), cmd)

    def test_no_rules_file_means_no_decision(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertFalse(self.allowed('python3 -m unittest', other, root=other))
        self.assertTrue(self.allowed('python3 -m unittest'))

    def test_sections_left_out_allow_nothing(self):
        with tempfile.TemporaryDirectory() as other:
            other = os.path.realpath(other)
            os.makedirs(os.path.join(other, '.claude'))
            with open(os.path.join(other, '.claude', 'safe_commands.json'), 'w') as f:
                json.dump({'scripts': {'run.py': {}}}, f)
            self.assertTrue(self.allowed('python3 run.py', other, root=other))
            for cmd in ('python3 -m unittest', 'latexmk a.tex', 'X=1 python3 run.py', 'python3 run.py | head'):
                self.assertFalse(self.allowed(cmd, other, root=other), cmd)

    def test_unittest_and_latexmk_arguments_stay_inside_the_project(self):
        R = self.repo
        for cmd in ('python3 -m unittest discover -s tests -p "test_*.py"', 'python3 -m unittest tests.test_x -v',
                    'python3 -m unittest discover tests', 'python3 -m unittest discover -bstests', 'python3 -m unittest --start-directory=tests'):
            self.assertTrue(self.allowed(cmd, R), cmd)
        for cmd in ('python3 -m unittest discover -s /tmp/evil -p "*.py"', 'python3 -m unittest discover -s/tmp/evil',
                    'python3 -m unittest discover --start-directory=/tmp/evil', 'python3 -m unittest discover ..',
                    'python3 -m unittest discover -s tests -t /tmp', 'python3 -m unittest discover -bs/tmp/evil',
                    'python3 -m unittest discover -cfs/tmp/evil', 'python3 -m unittest /tmp/evil.py',
                    'latexmk ../x.tex', 'latexmk /etc/x.tex'):
            self.assertFalse(self.allowed(cmd, R), cmd)

    def test_rule_keys_combine_with_subcommands_and_short_flags(self):
        spec = importlib.util.spec_from_file_location('safe_commands', HOOK)
        sc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sc)
        rules = sc.Rules(self.repo, {'scripts': {
            'jobs.py': {'forbid': ['--force'], 'subcommands': {'run': {}, 'status': {'forbid': ['-r']}}},
            'run.py': {'onlyValues': {'--backend': ['local'], '-b': ['local']}}}})
        ok = lambda c: rules.approved(c, self.repo)
        self.assertTrue(ok('python3 jobs.py run x'))
        self.assertFalse(ok('python3 jobs.py run --force'))                    # sibling forbid applies
        self.assertFalse(ok('python3 jobs.py run --fo'))
        self.assertFalse(ok('python3 jobs.py other'))
        self.assertTrue(ok('python3 jobs.py status -v'))
        for c in ('status -r', 'status -rv', 'status -vr'):                    # short flag, alone or clustered
            self.assertFalse(ok('python3 jobs.py ' + c), c)
        for c in ('-b local', '-blocal', '--backend local', '--back=local', ''):
            self.assertTrue(ok('python3 run.py ' + c), c)
        for c in ('-b condor', '-bcondor', '-vb condor', '-vb local', '-vblocal', '--back condor'):   # clustered: ambiguous, refused
            self.assertFalse(ok('python3 run.py ' + c), c)


if __name__ == '__main__':
    unittest.main()
