---
plugins: ["../../plugins/general-kit", "../../plugins/cms-kit"]
append_system_prompt: |
  This project's CLAUDE.md (simulated for the eval) names these paths in its Project roles table:
  literature directory (research skill): `literature/`;
  claims index (shared, research skill): `claims-index/`;
  bibliography of the document: `refs.bib`;
  journal: `JOURNAL.md`.
max_turns: 150
runs: 1
timeout_seconds: 3600
tags: [research, survey, network]
allowed_tools: [Read, Glob, Grep, Skill, Agent]
---

Survey the experimental measurements of W and Z boson polarization (helicity fractions, angular coefficients, joint polarization in diboson production) at the LHC. Write the result to literature/surveys/vpol-lhc.md. Budget: up to 15 sources read in full and up to 4 parallel readers; proceed without asking.
