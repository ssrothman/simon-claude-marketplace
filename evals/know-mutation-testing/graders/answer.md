---
type: llm
weight: 2
---
PASS if the answer identifies stale .pyc bytecode (validated by source mtime in whole seconds and size, so a same-size edit within a second can be missed) and recommends PYTHONDONTWRITEBYTECODE=1 and/or deleting __pycache__ and/or mutating a copy of the code in a scratch directory. FAIL if it does not mention bytecode caching.
