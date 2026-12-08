# HEPData in CMS: what to provide, when, and who reviews it

Read when planning the HEPData record of a CMS paper (which tables, when to start, who signs off) or when reviewing a
record before it goes to the physics group's HEPData contact.

Adapted from cms-ml/marketplace `hepdata` (MIT), which summarised the public EXO MC & Interpretation pages (checked
there in October 2026); the CMS-internal publication twiki is linked, not copied. Recheck the pages: contacts and
procedures change.

## Timeline
- Contact the group's HEPData contact around the approval talk or CWR, so that a record is created for the analysis;
  submit to that record, not a personal one.
- The contact reviews it (green light or feedback).
- The record goes public with the paper; the HEPData link goes into the draft before the arXiv submission.
- Group addresses and contact names: the EXO page and the CMS publication twiki (look them up, do not hard-code).

## What to include (EXO minimum for reinterpretation)
- Signal generation inputs: gridpacks or cards, cross sections and k-factors used.
- Cutflows: for each signal model, relative and absolute efficiencies after each event-level selection step in each
  region, with statistical uncertainties or generator-level yields (the minimal requirement, also when the final
  selection is a neural network).
- Figure content: limits; background, signal and data yields in the regions behind them; other figures useful for
  reinterpretation (spectra, efficiencies).
- Covariance matrices: optional; full likelihoods are preferred where they can be shared.

## Full statistical models
Datacards and ROOT inputs that reproduce the paper's results, with a README on how to run Combine, published through a
CERN GitLab repository and the CMS statistical-models community on the CERN repository, reviewed by the Combine and
HEPData contacts (current process: the EXO page).

## B2G
B2G keeps its HEPData submissions in the `cms-b2g-hepdata` group on CERN GitLab (CERN login): follow the layout and
naming of a recent analysis there.

## Checklist before review
- [ ] One table per figure panel or paper table, named after it (`Figure 3a`, `Table 2`).
- [ ] `description` gives the selection, the normalisation and what the uncertainties include.
- [ ] `observables`, `reactions`, `cmenergies` on every table, plus `phrases`.
- [ ] Units on every axis (GeV for CMS kinematics).
- [ ] Asymmetric uncertainties with the minus value negative.
- [ ] No NaN or inf: `grep -nE '\.(nan|inf)\b' *.yaml` prints nothing (a bare `grep nan` also matches words such as
      "Resonance").
- [ ] Values read from the analysis outputs by the script, not digitised.
- [ ] `hepdata-validate -d .` exits 0, and the sandbox upload renders every table and image.
- [ ] Cutflows and signal-model inputs present (EXO minimum).

## Records that are not CMS results
A record built from private work or CMS Open Data is labelled so in `submission.comment` and every table description,
and carries no CMS paper's INSPIRE id.

## Links
- EXO MC & Interpretation, reinterpretation materials:
  <https://exo-mc-and-i.gitbook.io/exo-mc-and-interpretation/reinterpretationmaterials>
- CMS publication procedure (internal): <https://twiki.cern.ch/twiki/bin/viewauth/CMS/Internal/Publications>
- CMS B2G HEPData repositories: <https://gitlab.cern.ch/cms-b2g-hepdata>
- HEPData submission format: <https://hepdata-submission.readthedocs.io/en/latest/>; hepdata_lib:
  <https://hepdata-lib.readthedocs.io/en/latest/>
