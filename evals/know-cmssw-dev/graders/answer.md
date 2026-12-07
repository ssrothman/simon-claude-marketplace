---
type: llm
weight: 2
---
PASS if the answer points out that the mutant may not have compiled (e.g. -Werror on unused variables or missing braces) so scram ran the stale previous test binary, and says to confirm the build succeeded (and touch restored files) before concluding anything. FAIL if it concludes the test is useless without checking the build.
