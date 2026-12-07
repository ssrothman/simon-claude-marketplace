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
max_turns: 60
runs: 2
timeout_seconds: 1800
tags: [research, read, network]
allowed_tools: [Read, Glob, Grep, Skill]
---

Read the ATLAS paper arXiv:1606.00689 (Z-boson angular coefficients at 8 TeV) for our study and write a reading note to literature/notes/1606.00689.md. We need to understand: how the angular coefficients were extracted (method, frame, what was unfolded or not), what assumptions it relies on, what we could reuse for a hadronic-boson polarization measurement, and the value of A0 in the highest pT(Z) bin with its uncertainties and where it is tabulated.
