---
type: llm
weight: 2
---
PASS if the answer says resubmitting is useless because the failure is deterministic (an exception on a specific event), and recommends reproducing locally on that job's input/event, fixing the code, then recovering the jobs (and asking before resubmitting). FAIL if it recommends plain resubmission.
