---
type: llm
weight: 2
---
PASS if the answer says to diagnose with condor_q -better-analyze and to lower the memory request of the idle jobs toward measured use with a ~2x margin (about 2-2.5 GB) using condor_qedit (RequestMemory), and to fix the default for future submissions. FAIL if it only suggests waiting, resubmitting everything, or requesting more memory.
