# Reading note template (read task)

`<literature>/notes/<source id>.md`. Written for a reader of our project who has not read the source: what it does,
why, and what we take from it. Every number and every statement we may rely on carries its location and a verbatim
quote (at most 40 words, in double quotes) that `quotecheck.py` finds in the full text, or for data-table values in
the table tool's printed lines; what the note infers is marked as inference.

```markdown
# <source id> — <title>
- <authors or collaboration>, <year>, <journal or "preprint">; <arXiv id, DOI, data record or "none">
- Read: <date>, <full text used (e.g. cache/<id>/text.txt), sections read>

## Why we read it
<The question it answers for us, in one or two sentences.>

## What was done
<Setting (data, energy, population), observables and their definitions, the method step by step, what is corrected
or unfolded and what is not. Paragraphs, not fragments.>

## Assumptions and their consequences
- <assumption> (<location>): <what breaks, or which result changes, if it does not hold>

## Key equations and definitions
- <equation or definition, as stated, with conventions> (<location>)

## Results we need
| quantity | value | uncertainties (as split in the source) | conditions | location | quote |

## What we can reuse
<Methods, inputs, cross-checks, numbers for comparison; and what we cannot reuse, with the reason.>

## Open questions
<What the source does not settle for us; what would settle it.>
```

Rules
- Numbers from machine-readable data come from the adapter's table tool output, copied, never typed by eye; the
  location names the record and table, and the quote is the printed line. Check the note with
  `quotecheck.py --text <full text> --text <printed tables> <note>`.
- Never compute, convert or round a value in the note; a derived quantity is marked as ours, with its inputs.
- Values only in figures are marked figure-only (no quote marks) with the figure number; look at the figure (the
  adapter's figure tool) and, where useful, add `≈ <value> (read from Fig. N, approximate)` (without quote marks,
  which are kept for verbatim quotes). Tables are read in the LaTeX source when there is one (SKILL.md, *Figures,
  tables and scans*).
- Conventions (frames, signs, normalisations) are recorded exactly as stated, or "not stated".
