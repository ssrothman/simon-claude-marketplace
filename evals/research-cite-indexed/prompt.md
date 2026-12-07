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
max_turns: 20
runs: 2
tags: [research, cite-check]
allowed_tools: [Read, Glob, Grep, Skill]
---

Our analysis note says: "In the Collins–Soper frame, the z axis bisects the angle between the two proton momenta in the dilepton rest frame." Find what we should cite for this sentence and give me the BibTeX entry.
