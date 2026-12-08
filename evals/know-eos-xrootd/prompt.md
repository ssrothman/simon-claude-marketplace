---
plugins: ["../../plugins/general-kit", "../../plugins/cms-kit"]
max_turns: 8
runs: 2
tags: [knowledge]
allowed_tools: [Read, Glob, Grep, Skill]
---

My batch jobs each write one ROOT file. How should the job copy it to my CERN EOS area (/eos/user/j/jdoe/analysis/out) so that I can trust every file that ends up there is complete and intact?
