# Eval suites

`claude plugin eval` cases (https://code.claude.com/docs/en/plugin-evals) that measure whether the skills trigger and
change behaviour. Each case runs with the plugins and without them (baseline arm); the report gives the score of both
and their difference.

All cases live here, each naming the plugins it loads (`plugins:` in `prompt.md`): cms-kit cases load general-kit
too, because cms-kit depends on it and a plugin loaded from a path does not resolve its dependencies (loaded alone,
cms-kit has no skills).

| Cases | What they test |
|---|---|
| `know-*` | one per skill: the skill triggers on a realistic question, and the answer contains what the skill teaches |
| `task-hep-cites` | INSPIRE citations through the hep-sources tool |
| `bib-clean` | bibliography rules on a seeded `refs.bib`: INSPIRE keys, duplicates, publication updates, arXiv discovery, DOI identity, search ledger |
| `research-cite-indexed`, `research-cite-new` | cite-check with the claim already in the claims index, and with a new claim (find, verify, record) |
| `research-read` | a reading note with a known HEPData value |
| `research-survey` | recall of six key papers and the quality of the synthesis |

Run everything: `evals/run.sh` (options are passed on, e.g. `--tag knowledge`, `--case research-*`, `--runs 1`,
`--ablation none`, `--max-cost-usd 20`). It grants Write, Edit, Bash and web access to the bibliographic domains
(INSPIRE, arXiv, Crossref, doi.org, HEPData): without the domain grants, Bash cannot reach them in the sandbox.
`--scaffold` runs the cases' own `scaffold.sh` (seed files); only run it on cases from this repository.

Runs have no project configuration: cases that need a *Project roles* table supply it with `append_system_prompt`.
Ground truth in the graders (INSPIRE keys, DOIs, arXiv ids, the A0 value of HEPData Table 12 of arXiv:1606.00689) was
checked against INSPIRE and the verified literature notes when the cases were written (2026-12-07).

Results go to `evals/results/` (git-ignored).
