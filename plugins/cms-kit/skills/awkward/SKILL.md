---
name: awkward
description: Use when writing, reviewing or debugging Python that works on jagged per-event arrays with awkward (ak.*), uproot or vector - CMS NanoAOD or flat ntuples: indexing and slicing per event (x[:, 0], index branches such as Jet_muonIdx1 or Electron_jetIdx), object and event masks, zipping collections into records, pairs and combinations, deltaR matching and jet-lepton cleaning, leading objects and argmax, physics vectors (Momentum4D, invariant mass, boosts, transverse mass), flattening for histograms, Parquet/JSON; or errors such as "cannot broadcast", "index out of range", "no field named 'deltaR'", "momentum-aliases are not allowed", unexpected None values, or an index picking the wrong object.
---

# Awkward Array and vector on NanoAOD

NanoAOD stores each collection as flat branches (`Muon_pt`, `Muon_eta`, ...) and a counter (`nMuon`); uproot reads
them as jagged arrays (`N * var * float32`). Work in five steps: zip each collection into records → filter early
(object masks, then event masks) → combinatorics and derived quantities → add them back as fields → flatten to NumPy
only at the end (histograms: cms-plotting, `references/hist.md`). Units are GeV.

Adapted from cms-ml/marketplace `awkward-array` and `vector-awkward` (MIT), themselves adapted from the IRIS-HEP
marketplace skills (BSD-3-Clause, Gordon Watts and Ben Galewsky). Gotchas marked *checked* were reproduced on
2026-12-08 with awkward 2.14.0 and vector 1.9.0 (a conda environment); the worked example gives identical output there
and in the LCG_109 view.

| Need | Read |
|---|---|
| Exact behaviour of reductions, argmin/argmax, option types, flattening, sorting, records, NumPy interop | [references/operations.md](references/operations.md) |
| Opening files over xrootd in each environment, reading only what is needed, Parquet and JSON | [references/io-and-environments.md](references/io-and-environments.md) |
| vector recipes: event sums, MHT, rapidity, boosts, combining collections, conversions, NumPy backend | [references/vector-recipes.md](references/vector-recipes.md) |
| A complete tested Z→μμ selection (records, cleaning, index branches, weights, vector) | [assets/nanoaod_dimuon.py](assets/nanoaod_dimuon.py) |

## Patterns
```python
import awkward as ak, numpy as np, uproot, vector
vector.register_awkward()                              # once, before zipping
arr = uproot.open(url)["Events"].arrays(["Muon_pt", "Muon_eta", "Muon_phi", "Muon_mass", "Muon_charge",
                                          "Jet_pt", "Jet_eta", "Jet_phi", "Jet_mass", "Jet_muonIdx1", "genWeight"],
                                         entry_stop=20000)          # only the branches needed
mu = ak.zip({"pt": arr.Muon_pt, "eta": arr.Muon_eta, "phi": arr.Muon_phi, "mass": arr.Muon_mass,
             "charge": arr.Muon_charge}, with_name="Momentum4D")
jet = ak.zip({"pt": arr.Jet_pt, "eta": arr.Jet_eta, "phi": arr.Jet_phi, "mass": arr.Jet_mass,
              "muonIdx1": arr.Jet_muonIdx1}, with_name="Momentum4D")

good = mu[(mu.pt > 20) & (abs(mu.eta) < 2.4)]           # object mask (jagged)
sel = ak.num(good, axis=1) >= 2                         # event mask (one bool per event)
good, jet, w = good[sel], jet[sel], arr.genWeight[sel]  # the same event mask on every per-event array

p = ak.combinations(good, 2, fields=["a", "b"])
p = p[p.a.charge != p.b.charge]
mll = (p.a + p.b).mass                                  # also .pt, .rapidity
mj = ak.cartesian({"j": jet, "m": good}, axis=1, nested=True)       # per jet: all muons
clean = jet[ak.all(mj.j.deltaR(mj.m) > 0.4, axis=-1)]

lead_pt = ak.firsts(good.pt)                            # None where empty; good.pt[:, 0] raises
best = ak.firsts(jet[ak.argmax(jet.pt, axis=1, keepdims=True)])     # "best candidate" by any criterion
idx = ak.mask(jet.muonIdx1, jet.muonIdx1 >= 0)          # -1 means "no match"
matched_pt = mu.pt[sel][idx]                            # index into the unfiltered collection (after the event mask)
values = ak.to_numpy(ak.flatten(mll, axis=1))           # for np.histogram / hist
sumw = float(ak.sum(ak.values_astype(w, np.float64)))
```
Transverse mass with MET (read `MET_pt` and `MET_phi` too, and apply the same event mask):
`met = ak.zip({"pt": arr.MET_pt[sel], "phi": arr.MET_phi[sel]}, with_name="Momentum2D")`, `lead = ak.firsts(good)`,
then `np.sqrt(2 * lead.pt * met.pt * (1 - np.cos(lead.deltaphi(met))))`. Vector types: `Momentum4D` (`pt, eta, phi,
mass` or `px, py, pz, E`), `Momentum3D` (no mass: sums give no invariant mass), `Momentum2D` (MET), `Vector4D`
(`x, y, z, t` only).

## Gotchas
- **A `-1` index silently picks the last object** (*checked*: indices `[-1, 0]` on `[10, 20, 30]` give `[30, 10]`);
  it raises only when the event has no objects. `ak.mask(idx, idx >= 0)` first.
- **`argmax` without `keepdims=True` indexes events** (*checked*: `a[ak.argmax(a, axis=1)]` returns whole events
  in another order). Use `keepdims=True`, then `ak.firsts`.
- `x[:, 0]` raises `IndexError` when any list is empty (*checked*): `ak.firsts(x)` or `ak.pad_none(x, 1)[:, 0]`.
- An object mask (jagged) and an event mask (1D) differ; apply an event mask to every per-event array kept, or
  combining them fails with `cannot broadcast`.
- `ak.num` counts slots, `ak.count` skips `None` (`[[1, None, 3]]`: 3 and 2; *checked*).
- NanoAOD weights are float32: `ak.values_astype(w, np.float64)` before summing.
- No `ak.abs`, `ak.take`, `ak.expand_dims`, `ak.stack`, `ak.fill_like` (*checked*): `abs()`/`np.abs`,
  `ak.full_like`/`ak.zeros_like`; `ak.max`, `ak.min` exist.
- `ak.from_json("file.json")` parses the string itself (*checked*: `ValueError`): pass `pathlib.Path("file.json")`.
- `arr["f"] = ...` adds the field in place (other names bound to the same array see it); `arr.f = ...` raises
  `AttributeError` (*checked*). `ak.with_field` returns a new array.
- `root://` needs an xrootd backend: pip uproot asks for `fsspec-xrootd`; inside CMSSW pass
  `handler=uproot.source.xrootd.XRootDSource` (and `f.close()`, or the script can hang at exit). With fsspec-xrootd,
  `iterate(step_size="100 MB")` raised `TypeError: integer argument expected for offset`; an event count works.
- **vector: register before zipping.** Records zipped before `vector.register_awkward()` stay plain (*checked*:
  `AttributeError: no field named 'deltaR'`): zip again.
- **vector: field names must match exactly** (`pt`, not `Pt` or `Muon_pt`): vector 1.9 raises `TypeError ...
  unrecognized combination of coordinates` at `ak.zip` (*checked*); older versions raised a `ValueError` on use.
- **vector: `Vector4D` does not take `px, py, pz, E`**: vector 1.9 raises `TypeError: momentum-aliases are not
  allowed in a generic vector` at `ak.zip` (*checked*; older versions zipped and failed on `.pt`). Use `Momentum4D`.
- **vector arithmetic drops extra fields and changes storage**: `(a + b).fields` is `['rho', 'phi', 'eta', 'tau']`,
  `ak.sum(jets, axis=1).fields` `['t', 'z', 'x', 'y']` (*checked*): use the properties (`.pt`, `.mass`), not
  `["pt"]`, and keep metadata from the inputs (`p.a.charge`).
- `ak.cartesian(..., nested=True)` adds a level: reduce with `axis=-1`; `ak.firsts(..., axis=2)` removes a
  `keepdims` level.
- Versions differ (CMSSW_15_0_21: awkward 2.6.3, vector 1.4.0; LCG_109 and pip are newer): in CMSSW `export
  PYTHONNOUSERSITE=1` so `~/.local` does not shadow the release's packages.
