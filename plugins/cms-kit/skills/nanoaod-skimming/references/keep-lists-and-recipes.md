# Keep lists and skimming recipes

Read when choosing which NanoAOD branches to keep, when skimming with RDataFrame instead of `scripts/skim.py`, or
when running skims in batch jobs.

Adapted from cms-ml/marketplace `nanoaod-skimming` (MIT). The keep lists were checked by cms-ml with `--dry-run`
against 2016 UL NanoAODv9 data (SingleMuon) and MC (DY aMC@NLO), 2026-11; branch names differ in Run 3 NanoAOD v12+:
check each campaign with `--dry-run`.

## Keep lists
Glob patterns, one per line, for `skim.py --keep-file a.txt b.txt ...`. `run`, `luminosityBlock`, `event` and (MC)
`genWeight` are always added; a pattern that matches nothing is reported in `MISSING_PATTERNS=`, so one list serves
data and MC.

| File | Patterns |
|---|---|
| `common.txt` | `PV_npvs`, `PV_npvsGood`, `Flag_*`, `MET_pt`, `MET_phi`, `PuppiMET_pt`, `PuppiMET_phi` |
| `mc.txt` | `Pileup_nTrueInt`, `Pileup_nPU`, `LHEScaleWeight`, `LHEPdfWeight`, `PSWeight`, `LHEWeight_originalXWGTUP`, `GenPart_*`, `GenJet_*` |
| `muon.txt` | `Muon_*`, `TrigObj_*`, and the year's paths (2016: `HLT_IsoMu24`, `HLT_IsoTkMu24`, `HLT_Mu50`) |
| `egamma.txt` | `Electron_*`, `Photon_*`, and the year's paths (2016: `HLT_Ele27_WPTight_Gsf`) |
| `jets.txt` | `Jet_pt`, `Jet_eta`, `Jet_phi`, `Jet_mass`, `Jet_jetId`, `Jet_puId`, the tagger scores, `Jet_rawFactor`, `Jet_area`, `fixedGridRhoFastjetAll`, `RawMET_*`, `HLT_PFHT*`; MC: `Jet_hadronFlavour`, `Jet_partonFlavour`, `Jet_genJetIdx` |
| `fatjets.txt` | `FatJet_*`, `SubJet_*`, `HLT_AK8PFJet*`, `HLT_PFHT*` |

`Jet_rawFactor`, `Jet_area` and `fixedGridRhoFastjetAll` are needed to re-apply JEC; `Jet_genJetIdx` and `GenJet_*`
for JER smearing: drop them and the corrections cannot be redone from the skim (pog-recommendations).

## RDataFrame Snapshot
Multithreaded and fast on big inputs (cms-ml: a 1.43M-event DY file in 33 s with 4 threads, ROOT 6.38). `Snapshot`
writes only the tree it is called on: copy Runs and LuminosityBlocks into the same file with `fMode = "UPDATE"`, or
the skim has no bookkeeping.
```python
import ROOT
ROOT.EnableImplicitMT(4)          # the output event order is then not the input order
src, out = "<input root:// URL>", "skim.root"
keep = "^(run|luminosityBlock|event|genWeight|nMuon|Muon_.*|HLT_IsoMu24)$"   # a regex, not globs; keep the counter
ROOT.RDataFrame("Events", src).Filter("Sum(Muon_pt > 20) >= 2", "two muons pT>20").Snapshot("Events", out, keep)
opts = ROOT.RDF.RSnapshotOptions()
opts.fMode = "UPDATE"
ROOT.RDataFrame("Runs", src).Snapshot("Runs", out, "", opts)
ROOT.RDataFrame("LuminosityBlocks", src).Snapshot("LuminosityBlocks", out, "", opts)
```
For data, apply the golden JSON before the Filter (a C++ helper, or `skim.py`) and filter the LuminosityBlocks
Snapshot by the same JSON. ROOT 6.38 made ZSTD level 5 the Snapshot default and says so; `ROOT_RDF_SNAPSHOT_INFO=0`
silences it.

## NanoAODTools
Inside CMSSW, `PhysicsTools/NanoAODTools` has `nano_postproc.py` (cut string, `--bi`/`--bo` keep and drop files,
golden JSON) and `haddnano.py` (merges NanoAOD files; it concatenates Runs with `TTree::Merge`); useful when the skim
must also run NanoAODTools modules. Not tested by cms-ml or here: follow the package README of the release.

## Batch jobs
- Each job sets up the LCG view, runs `skim.py -i <its files> -o skim_<job>.root ...`, and stages the output to EOS
  (cms-grid-production: `assets/job.sh` with `ENV_MODE=lcg`; ship `skim.py`, the keep files and the golden JSON with
  `transfer_input_files`).
- Keep each job's stdout: Σ `EVENTS_IN` over the successful jobs against the event count of their own input files
  (`dasgoclient -query="file file=<lfn>"`, `file.nevents`) finds jobs that read only part of their input.
- Large central samples on the grid: CRAB with a script executable (cms-grid-production, `references/crab.md`).
