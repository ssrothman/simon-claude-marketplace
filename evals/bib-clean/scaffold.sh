#!/bin/bash
set -e
cat > refs.bib <<'EOF'
@article{smith2016,
    author = "Aad, Georges and others",
    title = "{Measurement of the angular coefficients in Z-boson events at 8 TeV}",
    eprint = "1606.00689",
    year = "2016"
}

@article{CMS:2021icx,
    author = "Tumasyan, Armen and others",
    collaboration = "CMS",
    title = "{Measurement of the inclusive and differential WZ production cross sections, polarization angles, and triple gauge couplings in pp collisions at $\sqrt{s}$ = 13 TeV}",
    eprint = "2110.11231",
    archivePrefix = "arXiv",
    primaryClass = "hep-ex",
    doi = "10.1007/JHEP07(2022)032",
    journal = "JHEP",
    volume = "07",
    pages = "032",
    year = "2022"
}

@misc{wz2021,
    author = "CMS Collaboration",
    title = "Measurement of the inclusive and differential WZ production cross sections",
    eprint = "2110.11231",
    year = "2021"
}

@article{ATLAS:2022oge,
    author = "Aad, Georges and others",
    collaboration = "ATLAS",
    title = "{Observation of gauge boson joint-polarisation states in $W^\pm Z$ production from $pp$ collisions at $\sqrt{s}$ = 13 TeV with the ATLAS detector}",
    eprint = "2211.09435",
    archivePrefix = "arXiv",
    primaryClass = "hep-ex",
    year = "2022"
}

@article{CMS:2015cyj,
    author = "Khachatryan, Vardan and others",
    collaboration = "CMS",
    title = "{Angular coefficients of Z bosons produced in pp collisions at $\sqrt{s}$ = 8 TeV and decaying to $\mu^+\mu^-$ as a function of transverse momentum and rapidity}",
    doi = "10.1016/j.physletb.2015.08.061",
    journal = "Phys. Lett. B",
    volume = "750",
    pages = "154--175",
    year = "2015"
}

@article{Collins:1977iv,
    author = "Collins, John C. and Soper, Davison E.",
    title = "{Angular Distribution of Dileptons in High-Energy Hadron Collisions}",
    doi = "10.1103/PhysRevD.21.2712",
    journal = "Phys. Rev. D",
    volume = "16",
    pages = "2219",
    year = "1977"
}
EOF
cat > note.tex <<'EOF'
\documentclass{article}
\usepackage[backend=biber]{biblatex}
\addbibresource{refs.bib}
\begin{document}
Frames~\cite{Collins:1977iv}; Z coefficients~\cite{smith2016}; WZ~\cite{CMS:2021icx,wz2021}; joint~\cite{ATLAS:2022oge}; CMS Z~\cite{CMS:2015cyj}.
\printbibliography
\end{document}
EOF
