"""Tests of scripts/check_skills.py on a small synthetic marketplace (python3 -m unittest discover -s tests)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import check_skills  # noqa: E402

GOOD_SKILL = """---
name: {name}
description: Use when testing the linter.
---

# Title

See [references/a.md](references/a.md) and `scripts/run.py`.

## Gotchas
- none
"""


class Linter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.plugin('kit')
        self.skill('kit', 'alpha')

    def write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w') as f:
            f.write(text)

    def plugin(self, pdir, **manifest):
        self.write(f'plugins/{pdir}/.claude-plugin/plugin.json',
                   json.dumps(dict({'name': pdir, 'version': '1.0.0', 'description': 'd'}, **manifest)))

    def skill(self, plugin, name, text=None):
        self.write(f'plugins/{plugin}/skills/{name}/SKILL.md', text or GOOD_SKILL.format(name=name))
        self.write(f'plugins/{plugin}/skills/{name}/references/a.md', 'x')
        self.write(f'plugins/{plugin}/skills/{name}/scripts/run.py', 'x')

    def lint(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_skills.main(['--root', self.root] + list(extra))
        lines = out.getvalue().splitlines()
        return code, [l for l in lines[:-1]], lines[-1]

    def test_clean_tree(self):
        self.write('plugins/kit/agents/helper.md', '---\nname: helper\ndescription: Delegate x.\neffort: high\n---\nbody')
        self.assertEqual(self.lint(), (0, [], 'ERRORS=0 WARNINGS=0'))

    def test_skill_errors(self):
        cases = [
            (GOOD_SKILL.format(name='other'), "name 'other' must equal 'alpha'"),
            (GOOD_SKILL.format(name='alpha').replace('Use when', 'For'), "must start with 'Use '"),
            (GOOD_SKILL.format(name='alpha').replace('Use when testing the linter.', 'Use ' + 'x' * 1021),
             'description is 1025 chars'),
            (GOOD_SKILL.format(name='alpha').replace('name: alpha', 'name: alpha\nfoo: 1'), "unknown frontmatter key 'foo'"),
            (GOOD_SKILL.format(name='alpha').replace('references/a.md)', 'references/b.md)'), 'broken relative link'),
            (GOOD_SKILL.format(name='alpha').replace(' and `scripts/run.py`', ''), 'scripts/run.py: not mentioned'),
            ('# no frontmatter\n', 'no frontmatter'),
            (GOOD_SKILL.format(name='alpha') + 'x\n' * 500, 'lines (max 500)'),
        ]
        for text, message in cases:
            self.skill('kit', 'alpha', text)
            code, findings, _ = self.lint()
            self.assertEqual(code, 1, message)
            self.assertTrue(any(message in f and f.startswith('ERROR') for f in findings), (message, findings))
        self.skill('kit', 'alpha', GOOD_SKILL.format(name='alpha').replace('Use when testing the linter.',
                                                                            'Use ' + 'x' * 1020))
        self.assertEqual(self.lint()[0], 0)                                           # exactly 1024 is allowed

    def test_bad_names_manifests_and_duplicates(self):
        self.skill('kit', 'Bad_Name', GOOD_SKILL.format(name='Bad_Name'))
        self.plugin('other', name='wrong', version='1.0')
        self.skill('other', 'alpha')
        code, findings, _ = self.lint()
        text = '\n'.join(findings)
        self.assertEqual(code, 1)
        for message in ("'Bad_Name': lowercase letters", "name 'wrong' must equal the directory name 'other'",
                        "version '1.0' is not semver", "name 'alpha' also used by plugins/kit/skills/alpha/SKILL.md"):
            self.assertIn(message, text)

    def test_warnings_and_strict(self):
        body = GOOD_SKILL.format(name='alpha').replace('## Gotchas\n- none\n', 'A' * 121 + '\n| ' + 'B' * 200 + ' |\n'
                                                       '```\n' + 'C' * 200 + '\n```\nsee https://' + 'D' * 200 + '\n')
        self.skill('kit', 'alpha', body + 'x\n' * 290)
        self.write('plugins/kit/agents/helper.md', '---\nname: helper\ndescription: d\nodd: 1\n---\n')
        code, findings, summary = self.lint()
        self.assertEqual((code, summary), (0, 'ERRORS=0 WARNINGS=4'), findings)
        text = '\n'.join(findings)
        for message in ("no '## Gotchas' section", 'has 121 chars', 'lines (target <= 300)', "unknown frontmatter key 'odd'"):
            self.assertIn(message, text)
        self.assertEqual(self.lint('--strict')[0], 1)

    def test_links_quotes_and_names(self):
        text = GOOD_SKILL.format(name='alpha').replace('description: Use when testing the linter.',
                                                       'description: "Use when testing the linter."')
        text += 'See [docs](https://example.org/x), [mail](mailto:a@b.c) and [a](references/a.md#section).\n'
        self.skill('kit', 'alpha', text)
        self.assertEqual(self.lint()[0], 0)
        self.skill('kit', 'al_pha', GOOD_SKILL.format(name='al_pha'))       # matches [a-z0-9]+ only at the start
        code, findings, _ = self.lint()
        self.assertTrue(any("'al_pha': lowercase letters" in f for f in findings), findings)

    def test_plugin_agent_keys(self):
        self.write('plugins/kit/agents/helper.md', '---\nname: helper\ndescription: d\nmemory: user\nisolation: worktree\n---\n')
        self.assertEqual(self.lint(), (0, [], 'ERRORS=0 WARNINGS=0'))
        self.write('plugins/kit/agents/helper.md', '---\nname: helper\ndescription: d\ninitialPrompt: hi\n---\n')
        self.assertIn("key 'initialPrompt' is ignored", self.lint()[1][0])
        self.write('plugins/kit/agents/helper.md', '---\nname: helper\ndescription: d\nmcpServers: x\n---\n')
        code, findings, _ = self.lint()
        self.assertEqual(code, 1)
        self.assertIn("key 'mcpServers' is ignored in plugin subagents", findings[0])

    def test_file_names_match_as_whole_words_and_every_file_is_checked(self):
        text = GOOD_SKILL.format(name='alpha') + 'Run `tools/hepdata_fetch.py` and `${CLAUDE_SKILL_DIR}/tools/run2.py`.\n'
        self.skill('kit', 'alpha', text)
        self.write('plugins/kit/skills/alpha/tools/hepdata_fetch.py', 'x')
        self.write('plugins/kit/skills/alpha/tools/run2.py', 'x')                # its path after a `/`
        self.write('plugins/kit/skills/alpha/tools/hepdata_fetch', 'x')          # a prefix of a mentioned name
        self.write('plugins/kit/skills/alpha/scripts/run2.py', 'x')              # its bare name only after a `/`
        self.write('plugins/kit/skills/alpha/scripts/fetch.py', 'x')         # only a substring of hepdata_fetch.py
        self.write('plugins/kit/skills/alpha/templates/rc', 'x')             # outside the usual directories
        self.write('plugins/kit/skills/alpha/notes.txt', 'x')                # next to SKILL.md
        self.write('plugins/kit/skills/alpha/fetch.py', 'x')                 # next to SKILL.md, a substring too
        self.write('plugins/kit/skills/alpha/tools/hepdata_fetch.pyc2', 'x') # longer name sharing the prefix
        code, findings, _ = self.lint()
        self.assertEqual(code, 1)
        self.assertEqual(sorted(f.split(': ')[0].split('/')[-1] for f in findings), ['fetch.py', 'fetch.py', 'hepdata_fetch', 'hepdata_fetch.pyc2', 'notes.txt', 'rc', 'run2.py'])

    def test_bundled_file_in_a_subdirectory_and_pycache(self):
        self.write('plugins/kit/skills/alpha/tools/sub/helper.py', 'x')
        self.write('plugins/kit/skills/alpha/tools/__pycache__/helper.cpython-39.pyc', 'x')
        code, findings, _ = self.lint()
        self.assertEqual(code, 1)
        self.assertEqual(len(findings), 1)
        self.assertIn('tools/sub/helper.py: not mentioned', findings[0])


if __name__ == '__main__':
    unittest.main()
