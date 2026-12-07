---
plugins: ["../../plugins/general-kit", "../../plugins/cms-kit"]
max_turns: 8
runs: 2
tags: [knowledge]
allowed_tools: [Read, Glob, Grep, Skill]
---

Write (in your answer, as a code block) a short Python script that takes two hist.Hist histograms `sig` and `bkg` (filled with weights) and draws them area-normalised on top of each other in CMS style, with a ratio pad.
