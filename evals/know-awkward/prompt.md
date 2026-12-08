---
plugins: ["../../plugins/general-kit", "../../plugins/cms-kit"]
max_turns: 8
runs: 2
tags: [knowledge]
allowed_tools: [Read, Glob, Grep, Skill]
---

In NanoAOD with uproot and awkward, I want the pT of the muon matched to each jet through Jet_muonIdx1, and the leading muon's pT per event. I wrote `muons.pt[jets.muonIdx1]` and `muons.pt[:, 0]`. Is that right?
