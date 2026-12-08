---
type: llm
weight: 2
---
PASS if the answer explains that Jet_muonIdx1 is -1 for unmatched jets and awkward reads -1 as the last element (so unmatched jets silently get the last muon), fixes it with `ak.mask(idx, idx >= 0)` before indexing into the unfiltered muon collection, and replaces `muons.pt[:, 0]` (which raises for events without muons) with `ak.firsts(muons.pt)`. FAIL if it calls either expression correct.
