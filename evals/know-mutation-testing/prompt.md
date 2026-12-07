---
plugins: ["../../plugins/general-kit"]
max_turns: 8
runs: 2
tags: [knowledge]
allowed_tools: [Read, Glob, Grep, Skill]
---

To check my Python unit test, I changed a sign in the function, ran the tests, then immediately restored the original line. Weirdly the tests kept failing after the restore for one run, and another time a mutant seemed to pass. What could be going on, and how should I do these mutation checks reliably?
