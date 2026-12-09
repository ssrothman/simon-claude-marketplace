# Journal

Decisions and findings behind the marketplace, newest at the end. Review files of each step were kept outside the
repository; what they settled is summarised here.

## Contents
1. 2026-12-07: plan for general-kit and cms-kit
2. 2026-12-07: research, claims index and bibliography (phases 1-2)
3. 2026-12-07/08: port from cms-ml/marketplace (phase 7)
4. 2026-12-08: tools, shorter skills, review severities (phases 3-5)
5. 2026-12-08: evals (phase 6)
6. 2026-12-09: workflow v2 (general-kit 0.8.0)

## 1. 2026-12-07: plan for general-kit and cms-kit
- Motivation: a literature pipeline built on many extraction and verification agents was too slow and expensive,
  missed key papers, and spent its verification on trivia. What the work needed was cheap citation checks, targeted
  reading, and surveys that do not miss key papers.
- Phases: 1 research and claims index, 2 bibliography, 3 tools for rules a script can check, 4 shorter skills, 5 review
  severities, 6 evals, 7 port from cms-ml/marketplace. Each phase: tests with mutation evidence, an independent
  reviewer pass in a review file until every item was resolved, a version bump, a push.
- Decisions (user): the claims index is a shared, public repository; evals run last; the remaining steps run in order
  without stopping for approval (2026-12-08).

## 2. 2026-12-07: research, claims index and bibliography (phases 1-2)
- research is four tasks, cheapest first: cite-check (inline, claims index first), read, survey (synthesis first, then
  per-source summaries and a ranked reading list), compile (one budget approval per task, not per batch).
- bibliography (`bibcheck.py`): entries verbatim from INSPIRE, the publisher or arXiv; every identifier checked to
  belong to the cited work; a search ledger so failed searches are not repeated; changes as a reviewed patch.
  Identity rule: same work only when the titles agree but for one ordinary word, with the same first author and years
  within 2. Known limits (bibliography Gotchas): charge signs and bars are not compared, because INSPIRE's BibTeX
  mangles `+` and `-`; near-identical proceedings titles by one author are judged the same work.

## 3. 2026-12-07/08: port from cms-ml/marketplace (phase 7)
- Source: cms-ml/marketplace at 15e70ac (MIT; through it IRIS-HEP, BSD-3-Clause, and the CMS Open Data workshop,
  CC-BY 4.0): `CREDITS.md` and each plugin's `VENDORED-LICENSES.md`.
- Layout (user): site-specific batch content as references under cms-grid-production, not separate skills; new
  skills eos-xrootd, hepdata, nanoaod-skimming, awkward (with vector); combine skipped (its MCP servers are reachable
  only from the CERN network); no live jobs (templates checked by dry runs, local runs and against our productions);
  the linter as a pre-commit hook only.
- Settled against sources:
  - CRAB memory: the client (v3.260630.00) refuses more than max(3000, 2500 × cores) MB at submit; the twiki's 5000 MB
    single-core is out of date.
  - LPC condor: the `condor_submit` wrapper adds `use_x509userproxy=True` and passes `-dry-run` through.
  - `$(VAR:default)` in a submit file is passed unexpanded when the default contains `-` (checked on LPC).
  - CMS exit codes per the JobExitCodes twiki (50665: idle too long; 50115: no valid job report).
- Deliberate deviation: MC normalisation uses Σ genEventSumw over exactly the files whose events are used (a failed
  job drops out of numerator and denominator together), not over all files of the sample as cms-ml wrote.
- Bugs found in cms-ml's material: the CMSSW-tarball wrapper always failed (`tar | head` under pipefail); a NaN grep
  that matched ordinary words; `sumw.py`'s docstring; several hist and vector gotchas changed in newer versions.

## 4. 2026-12-08: tools, shorter skills, review severities (phases 3-5)
- Tools: `jobstat.py` (HTCondor logs: per-job and summary for /loop ticks; disk reported, not flagged, because the
  LPC pool lets jobs exceed their disk allocation), `mutate.py` (mutants in a scratch copy; files outside the copy
  refused; a scratch directory inside the tree refused), `pinned_corrections.py` (pins against the newest dated
  CVMFS directory; `absent-from-newest` rather than "deleted" because 21 files on CVMFS skip a release and come
  back), `texlint.py` (typed numbers, fractions, forward references, acronyms, generated files changed without their
  script; `% texlint: ok` silences a checked line).
- Shorter skills: all skills were already under 130 lines; only research's compile procedure moved to a reference.
- Review severities: blocking, major, minor, nit, defined to match how the reviews had graded; `Status:` open,
  resolved or deferred.

## 5. 2026-12-08: evals (phase 6)
- Full suite (22 cases, with and without the plugins, Claude Code 2.1.339): mean gain +0.48. Every knowledge case
  gains (+0.33 to +1.0) once fixed; research-cite-* gain little (+0.1) because the baseline already does well;
  research-read +0.38; research-survey +0.09 (both arms find the six key papers; the synthesis differs).
- Fixes from the run: the review-dialogue grader predated the `deferred` status; the awkward trigger words; an
  INSPIRE gotcha (a query it cannot parse returns unrelated records).
- Open: in the eval sandbox, Bash finds the run workspace, $HOME and $TMPDIR read-only (the eval docs say the
  workspace is writable). `bibcheck.py` cannot write its patch there (bib-clean 0.50 with against 0.70 without), and
  every Bash call is reported as failed, so runs sometimes abandon the INSPIRE tool (task-hep-cites +0.33). To be
  reported to Claude Code; the tools were not changed around it.

## 6. 2026-12-09: workflow v2 (general-kit 0.8.0)
- Source: an audit of one review round of the boostedV project (123 review items, 281 batch submissions). 61% of the
  items and 25 of the 28 most severe were conceptual, statistical or implementation errors; six validations could not
  fail by construction; no unit test had caught a real bug before review while about 75 mutants were written; 104
  submissions were aborted.
- Changes: a method card and a design check before code; a validation counts once seen to fail on a planted defect;
  a known-answer run before any batch submission; mutation checks on demand only; the reader pass after the substance
  passes; nits closed by the author; documents rebuilt from an outline each round; reversible decisions made and
  recorded, irreversible ones asked (CLAUDE.md template). Tools: `numdiff.py` (changed number macros between two
  versions), templates `check_docs.py` and `pre-commit`.
- Decisions (user, 2026-12-09): tests for library numerics only, against a known answer; generic rules in a user-level
  CLAUDE.md; the changes on a branch for the user to merge.
