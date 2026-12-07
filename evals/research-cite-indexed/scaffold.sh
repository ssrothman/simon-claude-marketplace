#!/bin/bash
set -e
mkdir -p claims-index literature
cat > claims-index/drell-yan-angular.md <<'EOF'
# Drell-Yan and vector-boson angular distributions

## collins-soper-z-axis
- claim: In the Collins-Soper frame, the z axis is the external bisector of the angle between the momenta of the two incoming protons in the dilepton (Z-boson) rest frame.
- sources:
  - ATLAS:2016rnf, Sec. 2 (Theoretical predictions), p. 4, paragraph before Fig. 1: "the z-axis is defined in the Z-boson rest frame as the external bisector of the angle between the momenta of the two protons"
  - Collins:1977iv, Sec. II (Kinematics), p. 2220, right column, with Fig. 1: "so that it bisects the angle between"
- verified: 2026-12-07, ATLAS: arXiv PDF text, Sec. 2, quote found; Collins-Soper: APS PDF (scan with OCR text), p. 2220 read as a page image, quote found in the OCR text
- status: verified
- notes: The original (Collins:1977iv, p. 2220) defines the z axis of the dimuon rest frame as bisecting the angle between P'_A and -P'_B (the beam and minus the target momentum in that frame; Fig. 1), i.e. the external bisector of P'_A and P'_B; the quote stops before the vectors because the OCR text garbles them. ATLAS:2016rnf states the external-bisector wording explicitly.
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

@article{Collins:1977iv,
    author = "Collins, John C. and Soper, Davison E.",
    title = "{Angular Distribution of Dileptons in High-Energy Hadron Collisions}",
    reportNumber = "Print-77-0288 (PRINCETON)",
    doi = "10.1103/PhysRevD.16.2219",
    journal = "Phys. Rev. D",
    volume = "16",
    pages = "2219",
    year = "1977"
}
EOF
