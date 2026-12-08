# simon-claude-marketplace

Claude Code plugins for research software and CMS analysis.

| Plugin | Contents |
|---|---|
| `general-kit` | Verified literature research, bibliography checks (`bibcheck.py`), review dialogues with reviewer agents, technical notes, mutation testing, batch-job sizing and monitoring, project scaffolding (CLAUDE.md template with the project roles table) |
| `cms-kit` | CMS plotting (with the `simon-cmsplot` package), datasets (DAS, rucio, McM, brilcalc), POG recommendations, batch and grid work (CRAB, LPC condor, CERN lxbatch, CMS Connect; job templates), EOS and xrootd, CMSSW development. Depends on `general-kit`. |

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

## Credits
Some skills adapt material from other projects (cms-ml/marketplace, MIT): `CREDITS.md`, and `VENDORED-LICENSES.md` in each plugin.

## Development
`claude plugin validate --strict .` and the same for each `plugins/<name>`; bump `version` in a plugin's
`plugin.json` to release it to installed users.
