---
name: review-dialogue
description: Use for every independent review by a fresh agent and to answer any review, human or agent - the design check of a method card before code is written, the substance pass over a work package's code and results, the reader pass over a document draft - findings in a review file, inline replies to every item, follow-ups by the same reviewer until every item is closed. Also for the round-based human review of a document (human-review-N.md).
---

# Review dialogue

A review is a dialogue held in a file, not a message: findings, replies and follow-ups stay together and are kept for
the project's lifetime (committed, never deleted or moved).

## Who reviews, and when
- **Design check** (`general-kit:reviewer`, given the method card only): before any code of a new method, observable
  or statistical procedure. Does the definition measure what the text says, are the conventions consistent, is the
  statistics valid, would the validation fail for a wrong implementation, is existing library code reused. A
  short pass: the card is a few lines, and so is the review.
- **Substance** (`general-kit:reviewer`): code, the validation evidence and the numbers it produces: correctness,
  whether each validation can fail, plausibility of results, the project's rules. At the end of every nontrivial work
  package, and before its result is scaled out (a large batch production) or built upon, where that is possible.
- **Reader** (`general-kit:skeptical-reader`): a built document only, read as a skeptical external expert; it is given
  the document and nothing else (no code, journals, plans or other reviews). It runs after the substance passes of
  the round are closed: a reader cannot see that a number is wrong.
- Both are fresh agents, given what the change is meant to do, the diff range or files, the area's skill, and the
  review-file path. A project's own reviewer checklist (its skill of the area) is named in the prompt.

## Review file
- Location: the *Project roles* table of `CLAUDE.md` names the reviews directory; a document's reviews sit in its
  directory (`agent-review-<N>-reader.md`, `agent-review-<N>-<topic>.md` for round N), other reviews in
  `<reviews>/<YYYYMMDD>-<topic>.md`.
- The reviewer writes a verdict line, then one `## <n>. <title>` item per finding: location (file:line, section,
  table), the failure scenario, the evidence; most severe first. "Nothing found" is said explicitly.
- Directly under each item's heading: a `Severity:` line and a `Status:` line (`open`; the reviewer changes it in
  place to `resolved`, or to `deferred (<where it is recorded>)` for an item left to the user or a later round).
  Severity, with code and document examples:
  - **blocking**: the work must not ship: a wrong or unsupported central result, lost data or a destructive side
    effect, a broken rule the project marks NON-NEGOTIABLE.
  - **major**: wrong in a case that matters, or a silent failure: a check or gate that passes what it must refuse,
    an untested safety or correctness check, a precision or claim without its evidence.
  - **minor**: wrong or misleading in a corner case, an ordinary gap in a test, an unclear definition or explanation.
  - **nit**: style, wording, formatting (a long line, a missing newline).
  There is no cap on the number of items, and every item is replied to; severity orders the items and tells the user
  what was at stake. A nit is fixed and its `Status:` set to `resolved` by the author in the reply; only blocking,
  major and minor items go back to the reviewer.

## The loop
1. The reviewer writes its findings to the file.
2. Reply inline to every item, also when nothing changes: a paragraph directly after the item starting
   `> Claude:`, saying what was fixed (file, section, table, commit) or why nothing changed, with evidence. Each
   number, label and claim in a reply is checked against the current code and document first. The reviewer's text is
   never modified, reordered or deleted; replies are the only edits to the file.
3. The same agent (SendMessage to its name; a fresh one only if it is gone) reads the replies, checks the fixes, and
   appends under each item `> Reviewer: resolved` (and sets its `Status:`) or `> Reviewer:` with a follow-up, plus
   new items for problems the fixes introduced.
4. Repeat 2-3 until every item is `resolved` or `deferred`. Only then is the pass complete.

A reviewer's finding can be wrong: a reply that disagrees gives the evidence, and the reviewer checks it.

Items resolved only by a decision deferred to the user, and items deferred to a later round (recorded with the reason
in the project's questions file or plan), are named in the report to the user together with the review files.

## Human reviews of a document (rounds)
Round N of a document:
1. Claude writes the draft, optionally with a questions file for the user.
2. The user writes `<document dir>/human-review-N.md`: comments, answers, ideas.
3. Claude makes the changes and studies it calls for, replying inline to every comment, question, answer and idea
   exactly as in step 2 of the loop; the human text is never modified, reordered or deleted, and the replies are the
   only edits to the file.
4. Before the draft is reported: a substance pass over each work package, then a reader pass over the built document.
5. The round is reported only when complete; round N+1 reviews the new draft and the replies.

## Gotchas
None recorded yet.
