---
name: hepdata
description: Use when preparing, writing, validating or reviewing a HEPData record for a CMS paper, PAS or study - converting spectra, efficiencies, cutflows, fit results, limits or hist/ROOT histograms into HEPData YAML with hepdata_lib, keywords, qualifiers and asymmetric uncertainties, hepdata-validate, the HEPData sandbox, and the CMS (EXO, B2G) requirements; or errors such as "Got unexpected extra argument", "takes 2 positional arguments", "The tar ball is not valid", "Inconsistent length of 'values' list" or .nan values in the YAML. Reading published HEPData tables is the hep-sources skill.
---

# HEPData records

A record is a `submission.yaml`, one YAML file per table, and optional images. A table has independent variables (x:
bins or labels) and dependent variables (y: values with uncertainties). Build it with **hepdata_lib**, check it with
**hepdata-validate**, upload the archive to the HEPData sandbox for review.

Adapted from cms-ml/marketplace `hepdata` (MIT). The template was run on 2026-12-08 with hepdata_lib 0.20.0 from
the LCG_109 view (demo record valid; NaN guards stop the build).

## Environment
`source /cvmfs/sft.cern.ch/lcg/views/LCG_109/x86_64-el9-gcc15-opt/setup.sh` (hepdata_lib, hepdata-validate and
ImageMagick's `convert`), or `pip install hepdata_lib` (pulls hepdata-validator).

## Template: [assets/make_hepdata.py](assets/make_hepdata.py)
Copy it next to the analysis and fill `build()`; every number is read from the files the figures were made from.
```
python3 make_hepdata.py --demo -o /tmp/hd_demo          # toy record: one example of every helper
python3 my_hepdata.py -o hepdata --input summary.json --input plots [--no-tar]
```
Helpers: `figure_table` (one table per figure panel, absolute image path, keywords), `binned_x`, `category_x` (string
labels), `y_var` (`zero_ok=True` for values without errors; integers stay integers), `add_sym`, `add_asym` (positive
sizes in, `(minus, plus)` with minus negative out), `require_files`, `finite`. Stdout `TABLES=`, `OUTDIR=`, `VALID=`;
exit 0 valid, 1 validation failed, 2 bad input. `main(argv)` for use from another script.

## Tables
| Piece | Content |
|---|---|
| Table | one per figure panel or paper table, named after it (`Figure 5a`); the name becomes the file name (ASCII, no quotes) |
| `description`, `location` | what is shown, the selection, normalisation and what the uncertainties include; `Data from Figure 5a.` |
| keywords | `observables` (`N`, `EFF`, `SIG`, ...), `reactions` (`P P --> JET JET`), `cmenergies` (`13000.0`), `phrases` |
| independent variable | bins `(low, high)` with units, or string labels for categories (never an encoded integer) |
| dependent variable | values and uncertainties (`stat`, `syst` or named sources), qualifiers such as `SQRT(S)` |
| licence | hepdata_lib 0.20 writes CC0 by default; `table.add_data_license(name, url)` per table (check what the group expects) |
- From `hist`: `hepdata_lib.hist_utils.create_hist_base_table(name, h, axes_rename=..., axes_units=...)` and
  `hist_as_variable("Data", h, uncertainty={"stat": "poisson_sym"})`.
- Category × scan point: two independent variables, one row per combination. Fit parameters: one table per category,
  parameters as a string variable. A covariance matrix is a 2D table.
- Statistical errors as in the figure (sqrt(N), or Garwood for low counts), said in the description.
- Zero-content bins print "bins with zero content should preferably be omitted": a note, not an error; keep them in
  fitted spectra.

## Validate and upload
```
cd hepdata && hepdata-validate -d .       # "<dir> is valid", exit 0
tar czf ../submission.tar.gz *            # YAML and images
```
Upload at <https://www.hepdata.net/record/sandbox> (CERN or ORCID login) and check that every table renders; for a CMS
paper the group's HEPData contact creates the real record. What CMS expects (EXO reinterpretation minimum, full
statistical models, B2G repositories, review checklist): [references/cms-procedure.md](references/cms-procedure.md).

## Gotchas
- NaN passes validation: hepdata_lib writes `.nan` and `hepdata-validate` says valid (checked 2026-12-08). The
  template's `finite()` stops the build; empty-denominator efficiencies are the usual source.
- `Variable.__init__() takes 2 positional arguments but 4 were given`: hepdata_lib 0.20 takes keyword arguments only
  (`is_independent=..., is_binned=..., units=...`).
- `Error: Got unexpected extra argument (dir)`: `hepdata-validate -d <dir>` (or `-a <archive>`).
- `AssertionError: The tar ball is not valid` from `create_files()`: the YAML was written but fails validation; run
  `hepdata-validate -d` for the table (e.g. `Inconsistent length of 'values' list`).
- `create_files()` writes `submission.tar.gz` into the current directory, not the output directory (the template
  `chdir`s to the parent); relative image paths then break (`RuntimeError: File ... does not exist!`): the template
  makes them absolute.
- `add_image` needs ImageMagick (`convert`) and writes a PNG plus a thumbnail per image (about 1.2 MB for 6 figures).
- A record of private or Open Data work is not a CMS result: say so in `submission.comment` and every description,
  and never attach a CMS paper's INSPIRE id. Never digitise a figure.
