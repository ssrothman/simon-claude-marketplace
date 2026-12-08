---
name: nanoaod-skimming
description: Use when skimming or slimming CMS NanoAOD (keeping selected branches and events) with uproot or RDataFrame, keeping the Runs and LuminosityBlocks bookkeeping, applying a golden JSON to data, merging skims, summing genEventSumw and LHE/PS variation sums over files for MC normalisation, or computing the integrated luminosity of processed lumi sections from a brilcalc --byls CSV; also errors such as "no Runs tree", "lacks branches", "Operation expired" while skimming, or a skim whose normalisation or luminosity looks wrong.
---

# NanoAOD skimming and its bookkeeping

A skim keeps the events the analysis can use (skimming) and the branches it reads (slimming); a NanoAOD file has
about 1400-1900 branches and an analysis needs 50-150, so a skim is often 50-500 times smaller. It must not lose the
bookkeeping:
- **Runs**: `genEventSumw` and the variation sums of MC, copied unchanged: they describe every generated event of the
  file, not the ones that passed.
- **LuminosityBlocks**: the lumi sections processed, from which the data luminosity is computed.
- `run`, `luminosityBlock`, `event` for every event, and `genWeight` for MC.

Adapted from cms-ml/marketplace `nanoaod-skimming` (MIT). The scripts were run on 2026-12-08 with the LCG_109 view
(`source /cvmfs/sft.cern.ch/lcg/views/LCG_109/x86_64-el9-gcc15-opt/setup.sh`): a central Run 3 MC file, a 2016 Open
Data SingleMuon file with the 2016 golden JSON, and the Open Data 2016 `--byls` CSV (full golden JSON: 36.31 fb⁻¹).

| Script | Does | Prints |
|---|---|---|
| [scripts/skim.py](scripts/skim.py) | keep/drop globs, `--cut` expression, golden JSON for data, copies Runs and LuminosityBlocks; writes `<out>.part`, renamed on success | `EVENTS_IN`, `EVENTS_OUT`, `SUMW_READ`, `SUMW_OUT`, `PARTIAL_FILES`, `MISSING_PATTERNS` |
| [scripts/sumw.py](scripts/sumw.py) | sums Runs over files, combines LHE scale/PDF and PS variation sums, `--xsec --lumi` weight factor | `SUMW`, `SUMW2`, `N_EFF`, `<BRANCH>_SUMW`, `WEIGHT_FACTOR` |
| [scripts/lumi.py](scripts/lumi.py) | integrated luminosity of the files' lumi sections (each counted once), or of a whole golden JSON | `LUMI_PB`, `LUMI_FB`, `N_LS`, `N_LS_MISSING` |

All take `--help`, write `KEY=VALUE` to stdout and progress to stderr, and read local paths or `root://` URLs.
Keep lists for common analyses, the RDataFrame recipe and batch use:
[references/keep-lists-and-recipes.md](references/keep-lists-and-recipes.md).

## Procedure
1. **Decide what to keep.** List the branches the analysis reads; `skim.py -i <file> -o x.root --keep-file keep.txt
   --dry-run` prints `KEEP=` lines and `MISSING_PATTERNS=` (MC-only patterns on data are expected; anything else is a
   typo). Preselect only on quantities that never change, looser than the analysis: a 30 GeV jet cut wants a 20-25
   GeV skim, so that JEC/JER variations migrating across the threshold stay in.
2. **Skim**, one job per input file or a few small ones (cms-grid-production for batch):
   ```
   python3 skim.py -i <root:// URL> -o skim_<job>.root --keep 'Muon_*' 'HLT_IsoMu24' 'MET_pt' --drop 'Muon_*Err' \
       --cut '(HLT_IsoMu24 | HLT_IsoTkMu24) & (ak.sum((Muon_pt > 26) & Muon_tightId, axis=1) >= 1)' \
       --lumi-json <golden JSON, local file>
   ```
   The cut is a Python expression over branch names with `ak` and `np`; use `&`, `|`, `~` (not `and`, `or`), and
   `ak.sum(..., axis=1)` or `ak.any` per object. Branches it needs are read even if not kept. `--lumi-json` is ignored
   for MC. Collections are written with `n<Coll>` counters (int32 where NanoAOD has uint32, same values), so ROOT and
   coffea's NanoEvents read the skim unchanged. Write locally, then `xrdcp` to EOS (eos-xrootd).
3. **Check every job**: the sum of `EVENTS_IN` over the successful jobs equals the event count of their input files
   (a failed job is recovered, or left out of step 5 as described there); no `PARTIAL_FILES=1` in
   production (`--max-events` is for tests).
4. **Merge**: `hadd -f -k out.root skim_*.root` (1-4 GB per output); Runs keeps one entry per input and `sumw.py`
   sums them. `-k` skips corrupt inputs: recount afterwards.
5. **Normalise MC**: `sumw.py -i @files.txt --xsec <pb> --lumi <pb⁻¹>`. The denominator is Σ genEventSumw over
   exactly the files whose events are in the analysis (cms-datasets: never DAS event counts): run it on the skims,
   whose Runs trees came with their events, so a failed job's file drops out of numerator and denominator together.
   Normalising to the whole sample instead would understate yields by the failed fraction; recover failed jobs, or
   report the missing fraction. Each LHE/PS `<BRANCH>_SUMW` is that variation's sum of weights (the nominal scale
   entry equals `SUMW`, a quick check).
6. **Luminosity of data**: `lumi.py -i @skims.txt --byls <csv>` sums the recorded luminosity of the processed golden
   lumi sections (failed jobs' sections are absent, as they should be); `lumi.py --golden <json> --byls <csv>` gives
   the full-year value for comparison. The `--byls` CSV comes from brilcalc with the recommended normtag
   (cms-datasets, *Certification and luminosity*: `brilcalc lumi --byls ... --output-style csv`); Open Data publishes
   one per year.

## Gotchas
From cms-ml (MIT) unless marked checked.
- **Normalised by event count** instead of genWeight × σL / Σ genEventSumw (checked on 200k events of 2016 UL
  aMC@NLO DY Open Data: 16% of `genWeight` negative, every |genWeight| 25259.67, Σ|w|/Σw = 1.48): σL/N per event,
  ignoring `genWeight`, is right inclusively but wrong after a selection, here 2.1% low with two muons, because the
  selection changes the fraction of negative events; sign(`genWeight`) × σL/N is low by Σw/Σ|w| = 0.674. `N_EFF`
  (Σw)²/Σw² measures statistical power, not normalisation.
- **Partial reads**: Runs holds the whole file's `genEventSumw`; `skim.py` prints `SUMW_READ` (Σ genWeight of what was
  read) and `PARTIAL_FILES=1`, and keeps only the lumi sections whose events were read (checked). Use `SUMW_READ` for
  tests only; never ship a partial skim, and quote luminosity only from complete files.
- **Runs tree lost**: `RDataFrame.Snapshot` and many hand-written skims write only `Events`; `sumw.py` then exits 2
  ("no Runs tree"); on data it exits 2 with "Runs has no genEventSumw" (checked).
- **The variation sums are stored divided by the file's `genEventSumw`** (Run 3 NanoAODv12 branch titles: "Sum of
  genEventWeight * LHEScaleWeight[i], divided by genEventSumw", the same for `LHEPdfSumw` and `PSSumw`; checked): files
  are combined weighted by their `genEventSumw`, which `sumw.py` does.
- `N_LS_MISSING` > 0 from `lumi.py` (exit 3): the lumi sections were not filtered by the CSV's golden JSON, or the CSV
  is for another year.
- NanoAOD v7 and older name the Runs branches `genEventSumw_` (`sumw.py` reads both). Branch names change between
  versions (`Jet_btagDeepFlavB` in v9, `Jet_btagPNetB` in Run 3 v12): run `--dry-run` on one file of each campaign.
- Branch lists can differ between files of one dataset (2016G SingleMuon: 1370 and 1380 branches): `skim.py` stops
  with "lacks branches" (checked); run one job per file or keep only common branches. `hadd` of skims with different
  branch lists fails.
- Each `skim.py` holds about 2 GB at `--step-size 100 MB`; six at once killed an 11 GB login node: use batch jobs.
- `OSError: ... Operation expired` (xrootd timeout): `skim.py` exits 1 and leaves only `<output>.part` (the rename
  on success is checked), so a merge never picks up half a skim; rerun that job.
- A file where no event passes still has Runs and LuminosityBlocks (and no Events tree): keep it, its Runs entry is
  part of the normalisation; `hadd` merges it.
- Overlapping primary datasets (SingleMuon and SingleElectron share events): remove the overlap with the trigger
  logic in the analysis, not in the skim.
- uproot writes a dict of flat jagged branches with one counter per branch (`nMuon_pt`, ...); `skim.py` groups them
  per collection (`ak.zip`) to get one `nMuon`.
