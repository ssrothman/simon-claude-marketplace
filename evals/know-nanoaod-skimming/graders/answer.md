---
type: llm
weight: 2
---
PASS if the answer keeps the Runs (and LuminosityBlocks) trees in the skim, keeps genWeight, normalises each event as genWeight × σ × L / Σ genEventSumw with the sum over the Runs trees of exactly the files whose events are used (so a failed job's file drops out of both, or the failed jobs are recovered), and warns that the event count is wrong for samples with negative weights. FAIL if it normalises by the number of events, by DAS event counts, or by Σ genWeight after the skim cut, or if the skim drops the Runs tree.
