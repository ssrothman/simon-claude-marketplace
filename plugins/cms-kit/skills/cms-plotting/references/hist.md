# hist for CMS NanoAOD: booking, filling, normalising, slicing

Read when booking or filling `hist` histograms from NanoAOD arrays, normalising MC, choosing ranges and binning, or
slicing with UHI. Plotting itself follows SKILL.md (`cmsplot`).

Adapted from cms-ml/marketplace `hist` (MIT), itself adapted from the IRIS-HEP marketplace `hist` skill (BSD-3-Clause,
Gordon Watts and Ben Galewsky). Gotchas marked *checked* were reproduced on 2026-12-08 with hist 2.12.1, mplhep 1.3.3,
matplotlib 3.11.2.

## Contents
1. Booking and filling
2. Normalising MC
3. Regions, processes, systematics in one histogram
4. UHI slicing
5. Ranges and binning
6. Gotchas

## 1. Booking and filling
```python
import awkward as ak, hist
from hist import Hist

h_mll = Hist.new.Reg(60, 60, 120, name="mll", label=r"$m_{\mu\mu}$ [GeV]").Weight()
h_mll.fill(mll=ak.to_numpy(mll), weight=ak.to_numpy(w))         # one value per event

h_pt = Hist.new.Reg(50, 0, 200, name="pt", label=r"Muon $p_{T}$ [GeV]").Weight()
pt = ak.flatten(muons.pt, axis=1)                               # jagged -> one entry per muon
w_obj = ak.flatten(ak.broadcast_arrays(w, muons.pt)[0], axis=1) # per-event weight broadcast to the muons
h_pt.fill(pt=pt, weight=w_obj)
```
Axes: `Reg(n, lo, hi)`, `Var([edges])` (tails), `Integer(lo, hi)` (counts such as `nJet`), `StrCat([...],
growth=True)` (categories). Exactly one storage; `Weight()` for any weighted fill.

## 2. Normalising MC
Per-event weight `genWeight × σ × L / Σ genWeight`, with Σ genWeight over every event of the files processed, before
any selection: from the `Runs` tree (`Runs/genEventSumw`, summed over all processed files) or by summing `genWeight`
over what was read. The number of events, or Σ genWeight after cuts, is wrong for samples with negative weights
(cms-datasets: never DAS event counts). A partial read of a file (an event limit, a failed chunk) needs the sum over
what was read, not the file's `Runs` value. Sum in float64.

## 3. Regions, processes, systematics in one histogram
```python
h = (Hist.new.Reg(60, 60, 120, name="mll", label=r"$m_{\mu\mu}$ [GeV]")
     .StrCat(["SR", "CR"], name="region")
     .StrCat([], name="process", growth=True)
     .StrCat([], name="syst", growth=True)
     .Weight())
h.fill(mll=x, region="SR", process="DY", syst="nominal", weight=w)
h[:, "SR", "DY", "nominal"]          # 1D slice
h[:, "SR", sum, "nominal"]           # sum over processes
```

## 4. UHI slicing
```python
h[5j]                    # the bin containing x = 5
h[0.3j:]                 # from x = 0.3 on (keeps overflow)
h[::2j]                  # rebin by 2 (= h[::hist.rebin(2)])
h[:, sum]                # integrate the second axis
h.project("pt")          # keep the named axis
h[{"region": "SR"}]      # by axis name
h[hist.overflow]         # overflow content
h.values(), h.variances()  # NumPy arrays (errors for plots: SKILL.md rule 4)
```

## 5. Ranges and binning
Starting points before looking at the data (cms-ml, from 50k events of 2016 UL DY aMC@NLO NanoAODv9; high-pT or BSM
samples need wider ranges):

| Variable | Axis | Note |
|---|---|---|
| muon / electron pT | `Reg(50, 0, 200)`, or `Var` with a tail | NanoAOD muons start at 3 GeV |
| jet pT | `Reg(50, 0, 300)` | NanoAOD AK4 jets start at 15 GeV |
| muon η / electron η / jet η | `Reg(48, -2.4, 2.4)` / `Reg(50, -2.5, 2.5)` / `Reg(50, -5, 5)` | |
| φ | `Reg(64, -π, π)` | |
| MET pT | `Reg(50, 0, 200)` | DY 99th percentile about 90 GeV |
| tagger scores | `Reg(50, 0, 1)` | |
| multiplicities (`nJet`, `PV_npvsGood`) | `Integer(0, 16)`, `Integer(0, 80)` | |
| ΔR | `Reg(50, 0, 6)` | |
| J/ψ, Υ(1S), Z, H mass windows | `Reg(60, 2.6, 3.6)`, `Reg(60, 8.5, 11.5)`, `Reg(60, 60, 120)`, `Reg(60, 100, 160)` | W: mT `Reg(50, 0, 160)`; top: `Reg(50, 0, 400)` |

Before quality cuts NanoAOD holds rare extreme values (a 34 TeV muon, muons with |η| > 2.4); they land in the flow
bins, as expected: select objects before histogramming.

## 6. Gotchas
- `.Int64()` filled with `weight=` raises no error and truncates each weight to an integer before summing: weights
  3 and 5 give 8, 0.4 and 0.4 give 0, and `variances()` is `None` (*checked*). Use `.Weight()`.
- Storages do not chain: `.Int64().Weight()` raises `AttributeError: 'Hist' object has no attribute 'Weight'`
  (*checked*).
- Jagged input fails with `cannot convert to RegularArray` (*checked*): flatten with `ak.flatten(x, axis=1)` and
  broadcast the weights to the same shape.
- Flow bins are on by default: entries outside the axis are kept but not drawn (*checked*: `values().sum()` 1,
  `values(flow=True).sum()` 3). Check `h[hist.overflow]` when totals disagree.
- Negative weights (aMC@NLO; 16% of the events in the tested DY sample) can make bins negative: `Weight()` storage
  and Σ genWeight normalisation.
- `genWeight` is float32: cast to float64 before summing (a direct sum in CMSSW differed from the histogram's by 5000
  of 1.1e8).
- `histtype` options depend on the mplhep version: `fill`, `step`, `errorbar`, `band` everywhere; `bar` and
  `barstep` from mplhep 0.3.55 (the LCG_109 view has 0.4.1; CMSSW_15_0_21 ships 0.3.47, which raises `Select
  'histtype' from: [...]`).
- Raw `genWeight` (about 25000 per event) gives a `1e7` axis offset that mplhep 0.3 draws under the CMS label:
  normalise first.
- `.fill` returns the histogram, so `h = Hist....Weight().fill(...)` chains (*checked*).
- NanoAOD units are GeV; axis labels carry the unit; LaTeX labels are raw strings (`r"$p_{T}$"`; double the braces in
  f-strings).
- `matplotlib.use("Agg")` before importing pyplot in batch jobs and ssh sessions without a display.
