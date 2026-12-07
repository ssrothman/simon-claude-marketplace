#!/bin/bash
set -e
mkdir -p claims-index literature
cat > claims-index/drell-yan-angular.md <<'EOF'
# Drell–Yan angular distributions

## cs-frame-z-axis
- claim: In the Collins–Soper frame (the dilepton rest frame), the z axis is the external bisector of the angle between the momenta of the two incoming protons.
- sources:
  - ATLAS:2016rnf, Sec. 2: "external bisector of the angle between the momenta of the two protons"
- verified: 2026-11-20 (literature note 1606.00689, verifier batch w2)
- status: verified
- bibtex:
```bibtex
@article{ATLAS:2016rnf,
    author = "Aad, Georges and others",
    collaboration = "ATLAS",
    title = "{Measurement of the angular coefficients in $Z$-boson events using electron and muon pairs from data taken at $\sqrt{s}=8$ TeV with the ATLAS detector}",
    eprint = "1606.00689",
    archivePrefix = "arXiv",
    primaryClass = "hep-ex",
    reportNumber = "CERN-EP-2016-087",
    doi = "10.1007/JHEP08(2016)159",
    journal = "JHEP",
    volume = "08",
    pages = "159",
    year = "2016"
}
```
EOF
