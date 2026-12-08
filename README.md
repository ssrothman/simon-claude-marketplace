# simon-claude-marketplace

Claude Code plugins for research software and CMS analysis.

| Plugin | Contents |
|---|---|
| `general-kit` | Verified literature research, bibliography checks (`bibcheck.py`), review dialogues with reviewer agents, technical notes, mutation testing, batch-job sizing and monitoring, project scaffolding (CLAUDE.md template with the project roles table) |
| `cms-kit` | CMS plotting (with the `simon-cmsplot` package), datasets (DAS, rucio, McM, brilcalc), POG recommendations, batch and grid work (CRAB, LPC condor, CERN lxbatch, CMS Connect; job templates), EOS and xrootd, CMSSW development (release setup, modules, EDM tools), HEPData records, NanoAOD skims and their bookkeeping, awkward/vector. Depends on `general-kit`. |

## Install
Once per machine:
```
claude plugin marketplace add ssrothman/simon-claude-marketplace
claude plugin install cms-kit@simon-claude-marketplace      # also installs general-kit
```
A project can declare the marketplace and enable the plugins in its `.claude/settings.json`
(`extraKnownMarketplaces`, `enabledPlugins`); each clone still runs
`claude plugin install <plugin>@simon-claude-marketplace --scope project` once, since a plugin enabled only in
project settings is not fetched.

## Project configuration
The skills never name project paths. They read the *Project roles* table in the project's `CLAUDE.md`
(template: `plugins/general-kit/templates/CLAUDE.md`).

## History
Decisions and findings behind the plugins: `JOURNAL.md`.

## Credits
Some skills adapt material from other projects (cms-ml/marketplace, MIT; through it the IRIS-HEP marketplace,
BSD-3-Clause, and the CMS Open Data workshop, CC-BY 4.0): `CREDITS.md`, and `VENDORED-LICENSES.md` in each plugin.

## Development
- Once per clone: `git config core.hooksPath .githooks`. The pre-commit hook runs `scripts/check_skills.py --strict`
  (frontmatter, names, description length, SKILL.md size, links, unmentioned bundled files, Gotchas sections, long
  lines) and `claude plugin validate --strict` on the root and each plugin.
- Tests: `python3 -m unittest discover -s tests` at the root and in each `plugins/<name>`; the uproot and hepdata
  tests run under the LCG view (`discover -s tests -p 'test_[mn]*.py'`).
- Every skill has a `## Gotchas` section. A new entry is a failure met while using the skill, recorded here in the
  marketplace repository (installed plugins are a read-only cache): symptom (error text) → cause → fix, with the date
  it was seen. Entries ported from elsewhere keep their source's date when it has one.
- New scripts shipped with a skill: non-interactive, `--help`, results as `KEY=VALUE` on stdout, diagnostics on stderr,
  documented exit codes, `--dry-run` for anything that writes, and the environment they need named in the docstring.
- Bump `version` in a plugin's `plugin.json` to release it to installed users.
