---
name: cms-plotting
description: Use BEFORE writing any plot, chart, histogram, ratio plot, stack, 2D map or other data visualization in a CMS analysis (matplotlib, mplhep, hist, coffea outputs; also figures for slides and notes). CMS style via mplhep and the simon-cmsplot package, CMS labels (Simulation / Work in progress / Preliminary, lumi, sqrt(s)), the project's process registry (fixed stack order and colours per grouping), default ratio pads, and uncertainty propagation through normalisation and ratios.
---

# CMS plotting

Python + **mplhep with the CMS style**, always, through the `simon-cmsplot` package (import `cmsplot`;
https://github.com/ssrothman/simon-cmsplot; its README has the full API). Install: `pip install --no-deps -e
<checkout>` in development, or `pip install "simon-cmsplot @ git+https://github.com/ssrothman/simon-cmsplot@<tag>"`.
Batch jobs ship or install the same pinned version. Before writing a script, check the project's existing plotting
entry points (its skill names them).
Booking, filling, normalising and slicing `hist` histograms from NanoAOD, binning choices and hist/mplhep pitfalls:
[references/hist.md](references/hist.md).

## Helpers (`import cmsplot`)
| Call | Does |
|---|---|
| `style()` | `hep.style.use('CMS')`, call before plotting |
| `label(ax, data=False, lumi=None, com=13.6, text='Work in progress')` | `hep.cms.label`; `data=False` adds "Simulation"; lumi in fb⁻¹ |
| `figure(ratio=True)` | `(fig, ax, rax)`, 3:1 main/ratio pads sharing x |
| `legend(ax, top=None)` | after `label`: legend upper right, below the CMS label if they collide, y headroom so neither covers data |
| `figureLabel(fig, topRowAxes, ...)`, `figureLegend(fig, ax, ncol, y)` | grids: one CMS label above, one legend below all panels; panels get `legend(panel, handles=[], title=name)` |
| `transform(h, area=False, width='none'\|'linear'\|'log', total=None)` | unit-area and/or per-bin-width histogram with propagated variances (area keeps the bin–total correlation) |
| `ratio(num, den, mode)` | `(values, errors)`; mode `uncorrelated` \| `split` \| `subset` (below) |
| `Registry(path).group(samples, grouping)` | `{key: hist}` → `[Process(name, label, color, signal, hist)]`, bottom of the stack first; key = sample or `(sample, tag)` |
| `Registry(path).assign`, `order`, `describe` | process of one key; process names bottom→top; `(label, color, signal)` |
| `stack(ax, procs, area, width)` | filled stack plus a hatched total "Stat. unc." band; returns the transformed total |
| `signalOverBackground(rax, procs)` | each signal process / Σ background on the ratio pad |
| `band(ax, edges, center, err)`, `ratioPoints`, `ratioLimits` | MC band, ratio points, pad y-range |
| `save(fig, base)` | writes `base.pdf` and `base.png`, closes the figure |

The registry file is the project's (*Project roles*: process registry), passed as `Registry(path)` or named in
`$CMSPLOT_REGISTRY`; `Registry()` without either raises.

## Rules
1. **Label** every top pad with `cmsplot.label`. Default text "Work in progress"; "Preliminary" or other text only when
   the user asks. `data=True` only if real data is drawn. Give the lumi when MC is normalised to σ×L.
2. **Processes**: stacks of cross-section-weighted samples always go through `Registry.group` with a grouping from the
   project's registry; never hand-pick their colours or order. Each grouping fixes the order (ascending yield of the
   settled selection: lowest at the bottom, 'Other' in gray below everything) and ≤ 10 Petroff-10 colours, unique within
   the grouping. A sample that is unmatched, or a split the registry cannot express (e.g. by jet truth), is fixed in the
   registry (a new process, grouping, or `(sample, tag)` key), never by grouping in the script. When extending it: keep
   the yield order and each process's default colour, fold the tail into `other` beyond 10, give a new matching field a
   unit test, and rerun the registry tests.
3. **Ratio pad** whenever > 1 curve, unless the user says otherwise: overlays → ratio to the first (reference) curve,
   `uncorrelated`; MC stack → `signalOverBackground`; data + MC → data/MC with `split` plus `band(rax, edges, 1,
   σ_MC/MC)`, or `hep.comp.data_model`. Draw a line at 1; label the pad ("Data / MC", "S / B", "Ratio to X").
4. **Uncertainties on everything**, propagated through every operation and into the ratio pad:
   - `hist` with Weight storage (`storage='weight'`); `transform` refuses to guess variances.
   - Normalise with `transform`/`stack(area=True)`, never `sqrt(N)/S` or mplhep `density=True`, which ignore the error
     of the total. A stack is normalised by its common total.
   - Ratio mode follows the correlation: independent → `uncorrelated`; numerator ⊂ denominator (efficiency) →
     `subset`; data/MC → `split` plus the MC band. Never draw the same uncertainty twice.
   - Data points: Poisson errors (`histplot(..., w2method='poisson')`).
   - Any other operation: first-order propagation including correlations (or toy replicas). Nontrivial propagation goes
     into `cmsplot` or another tested module, with a unit test against toys, not into the plotting script.
5. **2D maps**: no error bars (a relative-uncertainty map only on request); sequential colormap (`viridis`), `LogNorm`
   when values span decades, diverging `RdBu_r` with `TwoSlopeNorm(0)` for signed values; always a labelled colorbar.
6. **Conventions**: axis labels `quantity [unit]`; the y-label states the normalisation ("Events / bin", "Fraction /
   GeV"). No titles: the selection goes as text inside the axes. The legend never covers data (`cmsplot.legend`, or
   `hep.yscale_legend(ax)` / more y headroom). Tick labels only on the bottom pad. Grids of panels: one CMS label above
   the grid (`figureLabel`), `figureLegend` below, panel names as handle-free legend titles, a ratio sub-pad per panel.
7. **Save** PDF and PNG (`cmsplot.save`) under the project's plots directory (git-ignored), never in the source tree;
   document figures go to the document's figures directory (*Project roles*).

## General visualization rules
- Form by job: distribution → histogram; shape comparison → area-normalised overlay plus ratio; composition → stack;
  a single number → text or a table. If the story is one curve, highlight it and gray the rest.
- Colour follows the entity, never its rank. Never an 11th colour: fold the tail into "Other" or use small multiples.
  Categorical colours from Petroff 6/8/10 (arXiv:2107.02270); the CMS style cycles Petroff 6.
- One y-scale per pad; never twin y-axes. A legend for ≥ 2 series; no value printed on every bin; text in black, not in
  series colours. Thin lines, a recessive grid or none.
- **Look at the result** before reporting: read the PNG and check label and legend collisions, clipped or empty ratio
  pads, unreadable ticks, and a missing CMS label or error bars.

## Gotchas
- hist and mplhep pitfalls (weighted fills, flow bins, `histtype` by version, float32 sums):
  [references/hist.md](references/hist.md), section 6.
