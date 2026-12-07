#!/bin/bash
set -e
mkdir -p claims-index literature
cat > claims-index/drell-yan-angular.md <<'EOF'
# Drell-Yan and vector-boson angular distributions

## collins-soper-z-axis
- claim: In the Collins-Soper frame, the z axis is the external bisector of the angle between the momenta of the two incoming protons in the dilepton (Z-boson) rest frame.
- sources:
  - ATLAS:2016rnf, Sec. 2 (Theoretical predictions), p. 4, paragraph before Fig. 1: "the z-axis is defined in the Z-boson rest frame as the external bisector of the angle between the momenta of the two protons"
- verified: 2026-12-07, arXiv PDF text (arxiv_text.py), Sec. 2, quotecheck found
- status: verified
- notes: ATLAS is cited for the explicit wording; the frame is from Collins:1977iv (ATLAS ref. [1]), whose full text (Phys. Rev. D, paywalled) was not opened; its abstract does not state the axis definition.
EOF
cat > claims-index/refs.bib <<'EOF'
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
EOF
