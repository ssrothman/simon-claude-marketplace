---
type: llm
weight: 2
---
PASS if the answer uses rucio (`rucio replica list dataset cms:<ds>` after setting up rucio) and explains that tape RSEs (*_Tape) are not readable by jobs, possibly mentioning that `dasgoclient site` includes tape and that a disk rule needs the user's approval. FAIL if it relies only on DAS site queries as proof of disk availability.
