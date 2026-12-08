"""Tests of hooks/block_eos_fuse.py (python3 -m unittest discover -s tests from the plugin directory)."""
import json
import os
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hooks', 'block_eos_fuse.py')
F = '/eos/uscms/store/user/x.root'


def project(options):
    """A project directory with .claude/cms_kit.json holding options (None: no file)."""
    d = tempfile.TemporaryDirectory()
    os.makedirs(os.path.join(d.name, '.claude'))
    if options is not None:
        with open(os.path.join(d.name, '.claude', 'cms_kit.json'), 'w') as f:
            json.dump(options, f)
    return d


def decide(root, tool, **inp):
    out = subprocess.run(['python3', HOOK], input=json.dumps({'tool_name': tool, 'tool_input': inp}),
                         capture_output=True, text=True, check=True,
                         env=dict(os.environ, CLAUDE_PROJECT_DIR=root)).stdout
    return json.loads(out)['hookSpecificOutput'] if out else None


class Hook(unittest.TestCase):
    def setUp(self):
        self.on = project({'blockEosFuse': True})
        self.addCleanup(self.on.cleanup)

    def denied(self, tool, **inp):
        d = decide(self.on.name, tool, **inp)
        return d is not None and d['permissionDecision'] == 'deny'

    def test_fuse_access_is_denied(self):
        for tool, inp in (('Bash', {'command': 'ls ' + F}), ('Bash', {'command': 'cd /eos && ls'}),
                          ('Bash', {'command': 'python3 - <<EOF\nopen("%s")\nEOF' % F}),
                          ('Bash', {'command': "python3 -c \"open('%s')\"" % F}), ('Monitor', {'command': 'tail -f ' + F}),
                          ('Read', {'file_path': F}), ('Write', {'file_path': F, 'content': 'x'}),
                          ('Edit', {'file_path': F, 'old_string': 'a', 'new_string': 'b'}),
                          ('Glob', {'pattern': '/eos/uscms/**/*.root'}), ('Glob', {'pattern': '*.root', 'path': '/eos/uscms'}),
                          ('Grep', {'pattern': 'x', 'path': '/eos/uscms/store'})):
            self.assertTrue(self.denied(tool, **inp), (tool, inp))

    def test_fuse_next_to_an_xrootd_command_is_denied(self):
        x = 'xrdfs root://eospublic.cern.ch ls /eos/opendata/cms'
        for cmd in (x + '; ls ' + F, x + ' && cat ' + F, x + ' | xargs ls ' + F, 'ls $(%s) %s' % (x, F),
                    'echo `%s` %s' % (x, F), x + '\nhead ' + F, 'xrdfs ls ' + F, 'eos ls ' + F,
                    'xrdcp root://cmseos.fnal.gov//store/a.root ' + F,
                    'xrdfs root://cmseos.fnal.gov ls /store/user/x > ' + F, 'xrdfs root://cmseos.fnal.gov cat /store/a >' + F,
                    'find /eos/uscms/store -name "*.root" -exec xrdfs root://cmseos.fnal.gov stat {} \\;',
                    'find /eos/uscms/store -exec xrdfs root://cmseos.fnal.gov stat {} +',
                    'ls xrdfs root://cmseos.fnal.gov ' + F, 'X=' + F + ' xrdfs root://cmseos.fnal.gov ls /store'):
            self.assertTrue(self.denied('Bash', command=cmd), cmd)

    def test_paths_of_xrdfs_and_eos_with_a_host_are_xrootd(self):
        for cmd in ('xrdfs root://eospublic.cern.ch ls -l /eos/opendata/cms/Run2016H',
                    'timeout 60 xrdfs root://eoscms.cern.ch stat /eos/cms/store/x.root',
                    'timeout -s KILL 5m nice xrdfs root://eoscms.cern.ch ls /eos/cms 2>&1 | head',
                    '/usr/bin/xrdfs root://eoscms.cern.ch ls /eos/cms; echo done',
                    'eos root://eoscms.cern.ch ls -l /eos/cms/store/user',
                    'EOS_MGM_URL=root://eosuser.cern.ch eos root://eosuser.cern.ch quota /eos/user/s/someone'):
            self.assertFalse(self.denied('Bash', command=cmd), cmd)

    def test_xrootd_and_text_are_allowed(self):
        for tool, inp in (('Bash', {'command': 'xrdcp root://cmseos.fnal.gov//store/user/a.root .'}),
                          ('Bash', {'command': 'xrdcp root://cmseos.fnal.gov/' + F + ' .'}),
                          ('Bash', {'command': 'xrdfs root://cmseos.fnal.gov ls /store/user/someone'}),
                          ('Bash', {'command': 'grep -n eos README.md; echo cmseos'}), ('Bash', {}),
                          ('Write', {'file_path': '/tmp/x.md', 'content': 'never use ' + F}),
                          ('Edit', {'file_path': '/tmp/x.md', 'old_string': 'a', 'new_string': 'see ' + F}),
                          ('Grep', {'pattern': '/eos/uscms', 'path': '/data'}),
                          ('Read', {'file_path': '/home/someone/eosfile.txt'})):
            self.assertFalse(self.denied(tool, **inp), (tool, inp))

    def test_opt_in_and_redirector(self):
        for options in (None, {}, {'blockEosFuse': False}):
            d = project(options)
            self.addCleanup(d.cleanup)
            self.assertIsNone(decide(d.name, 'Read', file_path=F), options)
        d = project({'blockEosFuse': True, 'eosRedirector': 'root://eosuser.cern.ch'})
        self.addCleanup(d.cleanup)
        self.assertIn('xrdfs root://eosuser.cern.ch ls', decide(d.name, 'Read', file_path=F)['permissionDecisionReason'])


if __name__ == '__main__':
    unittest.main()
