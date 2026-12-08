# Compile procedure

For numbers that will be quoted or compared across many sources (the research skill's *compile* task). The prompts'
`{{SKILL_DIR}}` is the skill's directory, as SKILL.md gives it. Persistent files in `<literature>/`: `corpus.md`
(candidates), `extract/<source id>.md` (extraction notes; reading notes in `notes/` are never overwritten),
`reports/verify_<batch>.md`, the result tables, `.cache/<source id>/` (git-ignored; never commit full texts).
1. **Scope block:** what counts, which numbers per source (value, uncertainty, conditions, conventions), what is out
   of scope; pasted into every prompt below.
2. **Harvest** into `corpus.md` with the adapter's tools; **triage** on abstracts (`references/triage.md`).
3. **Approve once:** propose the deep sources, the number of extractors and verifiers, the model and the expected
   cost; continue after the user's OK, with no further approvals per batch.
4. **Prefetch** full texts and machine-readable data into the cache (data tables printed by the adapter's tool into
   the cache, so their lines can be quoted).
5. **Extract** (`references/extractor.md`): one `source-extractor` agent per source. Every value carries a quote in
   double quotes, from the full text or from the printed data table, checked with `quotecheck.py` before
   verification.
6. **Verify** (`references/verifier.md`): `source-verifier` agents, never the extractor, check what a script cannot:
   labels, conditions, conventions, column assignments. The lead then applies each non-CONFIRMED verdict to the
   note, tagged `[verifier <batch>]`, and sets the note's status to `verified` (or `needs-fix` with the open issue).
7. **Tabulate** (`references/synthesis.md`) from `verified` notes only; never compute, convert or combine values.
8. **Report** to the user: numbers copied from the tables with their row labels, judgements marked as proposals, the
   decisions needed listed last.
