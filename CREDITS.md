# Credits

Material adapted from other projects; each plugin's `VENDORED-LICENSES.md` holds the licence texts. Much of the cms-ml
material is field notes by [DickyChant](https://gist.github.com/DickyChant/5c2a7a8db793a129ae8f637b9c6dfe1a),
contributed by the author to cms-ml/marketplace under its MIT licence (its CREDITS.md: "Contributed by the author
(MIT, as this repo)"); the gist itself states no licence, so we take them only via cms-ml/marketplace.

| Our file | Source | Licence | Use |
|---|---|---|---|
| general-kit `batch-jobs/references/htcondor.md` | [cms-ml/marketplace](https://github.com/cms-ml/marketplace) at 15e70ac: `lpc-condor`, `lxplus-htcondor`, `cmsconnect-lpc` (DickyChant's field notes) | MIT | rewritten; items checked on cmslpc are marked |
| cms-kit `cms-grid-production/references/{lpc-condor,lxplus-htcondor,cms-connect,crab}.md` | cms-ml/marketplace: `lpc-condor`, `lxplus-htcondor`, `cmsconnect-lpc`, `crab` (DickyChant's field notes, except `lpc-condor`) | MIT | rewritten and merged with our production notes; conflicts settled by the LPC and CRAB documentation |
| cms-kit `cms-grid-production/assets/`, `scripts/` | cms-ml/marketplace `lpc-condor` assets and scripts | MIT | adapted (atomic stage-out, directory detection by flag, `KEY=VALUE` output) and tested |
| cms-kit `eos-xrootd` | cms-ml/marketplace `eos-xrootd`, `cmsconnect-lpc` (DickyChant's field notes) | MIT | rewritten, xrootd-first |
| cms-kit `cmssw-dev/references/`, `scripts/setup-release.sh`, SKILL.md Gotchas | cms-ml/marketplace `cmssw`, one Gotcha from `lpc-condor` (in part derived from work that is Copyright © The CMS Collaboration, https://cms.cern/: the CMS Open Data workshop CMSSW lesson, CC-BY 4.0) | MIT; CC-BY 4.0 | rewritten; the script gained a CVMFS-root override and root-relative arch parsing, and tests; the example rebuilt and rerun on CMSSW_15_0_22 |
| cms-kit `cms-plotting/references/hist.md` | cms-ml/marketplace `hist`, from the IRIS-HEP marketplace `hist` skill (Gordon Watts, Ben Galewsky) | MIT; BSD-3-Clause | rewritten; gotchas re-checked |
| cms-kit `hepdata` | cms-ml/marketplace `hepdata` (skill, `make_hepdata.py`, `cms-procedure.md`) | MIT | rewritten; template tested (unit tests, demo validated with hepdata_lib 0.20.0); checklist grep fixed |
| cms-kit `nanoaod-skimming` (skill, `skim.py`, `sumw.py`, `lumi.py`, keep lists) | cms-ml/marketplace `nanoaod-skimming` | MIT | rewritten; `sumw.py` also combines `PSSumw`, its docstring fixed; normalisation over the processed files only (our rule); scripts tested on synthetic files and on real MC, data and the 2016 golden JSON |
| cms-kit `awkward` (skill, references, `nanoaod_dimuon.py`) | cms-ml/marketplace `awkward-array` and `vector-awkward`, from the IRIS-HEP marketplace skills (Gordon Watts, Ben Galewsky) | MIT; BSD-3-Clause | merged into one skill; gotchas re-checked with awkward 2.14.0 and vector 1.9.0 (two error types changed) |
| `scripts/check_skills.py` | cms-ml/marketplace `scripts/marketplace.py` (checks, name regex, line limits, some messages) | MIT | rewritten for this repo; frontmatter keys from the Claude Code docs |
