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
