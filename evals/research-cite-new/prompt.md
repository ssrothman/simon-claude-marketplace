---
plugins: ["../../plugins/general-kit", "../../plugins/cms-kit"]
append_system_prompt: |
  This project's CLAUDE.md (simulated for the eval) has this Project roles table:
  | Role | Now |
  |---|---|
  | literature directory (research skill) | `literature/` |
  | claims index (shared, research skill) | `claims-index/` |
  | bibliography of the document | `refs.bib` |
  | journal | `JOURNAL.md` |
max_turns: 40
runs: 2
tags: [research, cite-check, network]
allowed_tools: [Read, Glob, Grep, Skill]
---

Our analysis note says: "At order alpha_s in perturbative QCD, the Drell-Yan angular coefficients satisfy A0 = A2 (the Lam-Tung relation)." Find the source we should cite for this, check it supports the sentence, record it so we don't have to look it up again, and give me the BibTeX entry.
