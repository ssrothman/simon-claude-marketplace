---
plugins: ["../../plugins/general-kit", "../../plugins/cms-kit"]
max_turns: 50
runs: 2
timeout_seconds: 1800
tags: [bibliography, network]
allowed_tools: [Read, Glob, Grep, Skill]
---

Bring refs.bib (cited by note.tex) in line with our bibliography rules, and report every change and every problem you could not fix automatically.
