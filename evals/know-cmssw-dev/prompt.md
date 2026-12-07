---
plugins: ["../../plugins/general-kit", "../../plugins/cms-kit"]
max_turns: 8
runs: 2
tags: [knowledge]
allowed_tools: [Read, Glob, Grep, Skill]
---

I introduced a deliberate bug into my CMSSW C++ module to check that my unit test catches it, but `scram b runtests` still passes. Does that mean the test is useless?
