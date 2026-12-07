---
plugins: ["../../plugins/general-kit", "../../plugins/cms-kit"]
max_turns: 8
runs: 2
tags: [knowledge]
allowed_tools: [Read, Glob, Grep, Skill]
---

My CRAB task has 12 failed jobs, all with exit code 8001 from my own EDProducer, and the same jobs failed on every automatic retry. Should I just crab resubmit them?
