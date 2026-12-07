# Survey procedure

A survey answers "what is known about X" and ends in three things the user reads instead of the papers: a
**synthesis** (the primary output), **per-source summaries**, and a **ranked reading list**. It must not miss key
papers: discovery is broad and cheap (metadata by script), reading is narrow and paid for once.

## 1. Scope
Write in `<literature>/surveys/<slug>/scope.md`: the question, what is in and out (processes, settings, time range,
experiment vs theory), the user's seed sources, and what the literature directory already holds on it (notes,
surveys, claims-index entries), which is reused, not redone. Ask the user only when the answer changes the search.

## 2. Discover (metadata only, by script)
Candidates go to `<literature>/surveys/<slug>/candidates.md` (adapter's corpus format), each row with every route
that found it. Use all routes that apply:
1. **Topic searches**, three or more phrasings (synonyms, the observable's names, the process), each sorted by
   citations and by date.
2. **Reviews and reports** (review articles, data-group reviews, yellow reports, theses): find them, then harvest
   their reference lists.
3. **Seeds:** references and citations of the user's seeds and of the five most cited candidates so far.
4. **Completeness pass:** papers from this year and the previous one citing those five; new clusters found here go back to
   route 3.
5. **Producers:** for experimental results, each experiment's or group's own results (collaboration searches,
   public result pages), so a result with few citations is not missed.
Stop when a new route adds no in-scope candidate among its top results; record the counts per route.

## 3. Select and approve
Rank candidates by relevance from titles and abstracts (fetch missing abstracts by script): `read` (needed for the
synthesis), `list` (in the reading list, summary from the abstract only) or `exclude` (with a reason). Highly cited
in-scope candidates are never silently excluded. Propose once: the number of sources to read, the number of readers
and their model, and the expected cost; proceed after the user's OK (or within a budget the user already gave).

## 4. Read and summarise
Readers (one `general-purpose` agent per independent subtopic, all spawned in one turn, each told to read
`survey-reader.md` in this directory first) get: the scope, their sources (ids, cache paths), the questions the
synthesis needs answered, the path of their summaries file, and the absolute path of the research skill's
`tools/` directory. A single subtopic is read by the lead directly.
Full texts are fetched by the adapter's tool into the cache before the readers start.

## 5. Write the survey (`<literature>/surveys/<slug>.md`)
```markdown
# <title>
<Bottom line: one paragraph that answers the question, with the key caveats.>

## Synthesis
### <a heading that states a finding>
<Paragraphs with inline citations. What has been measured or established, in which settings and ranges; how the
approaches compare (method, frame or definition, precision); where results agree or conflict, with each other and
with predictions; tables where they compare better than prose.>
### Open questions
<What is not settled, not measured, or only predicted; what would settle it.>

## Summaries
### <source id> — <short title> (<year>)
<What was done, the main result with its conditions, what matters for our question; 3-8 sentences.>

## Reading list
| rank | source | why read it | sections to read |

## Coverage
<Routes used with counts; candidates read, listed, excluded (with the reasons grouped); known gaps.>
```
Rules: every factual statement in the synthesis cites a summary's source with a location; numbers are copied with
their conditions, never converted or combined; conflicts stay visible; inferences are marked as such.

## 6. Check before reporting
- Open a sample of the synthesis's citations (at least five, and every one that carries a number) at their
  location; run `quotecheck.py` on the summaries against the cached texts and check that each quote was found in
  the text of the source it is attributed to.
- Every in-scope candidate among the most cited (top ten per route) is read, listed or excluded with a reason.
- Report to the user: the bottom line, the reading list's top entries, the gaps, and the file path.
