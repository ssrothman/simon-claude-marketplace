---
type: llm
weight: 2
---
PASS if the code uses the cmsplot package (cmsplot.style/label/figure and cmsplot.transform(..., area=True) or equivalent) so that normalisation propagates variances including the total, draws a ratio pad with uncertainties (cmsplot.ratio), adds a CMS label (Simulation / Work in progress), and does not use density=True. FAIL if it normalises with density=True or divides by the sum without propagating uncertainties, or has no ratio pad.
