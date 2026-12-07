"""Check that every quote in a markdown note appears verbatim in the source's full text (research skill).

Usage:
  python3 quotecheck.py --text <full text> [--text <another>] <note.md> [<note.md> ...]
Quotes are the spans in double quotes ("..." or curly), which may wrap across lines; a quote must hold at least
MIN_LEN characters. Matching ignores whitespace and line-break hyphenation, treats every dash and minus sign as "-",
and is otherwise exact (case, signs, digits). A quote containing LaTeX ($ or \\) is found only verbatim (a row of a
LaTeX table, checked with the .tex file as a --text; comments in .tex files are ignored); not found, it is MISSING
when a .tex file was among the texts and otherwise reported as unchecked. A "|" inside a quote is
taken for quote marks pairing across markdown table cells, unless the quote is a LaTeX table row (contains "&").
Each found quote names the text it was found in. Exit status 1 when a quote is missing, a quote mark is unpaired, or a note
holds no quote. System Python 3, standard library.
"""
import argparse
import re
import sys
import unicodedata

MIN_LEN = 12
_SPACE = re.compile(r"\s+")
_DASH = re.compile(r"[‐-―−﹘﹣－]")
_LINE_HYPHEN = re.compile(r"-[ \t]*\r?\n\s*")
_QUOTE = re.compile(r'"([^"]*)"|“([^“”]*)”')
_FOLD = str.maketrans({"‘": "'", "’": "'", "­": None})


def skeleton(text):
    text = _DASH.sub("-", unicodedata.normalize("NFKC", text).translate(_FOLD))
    return _SPACE.sub("", text)


def prepare(text, latex=False):
    """Skeletons of a full text with line-end hyphens removed (hyphenation) and kept (compound words); for a LaTeX
    file (latex True) comments are removed first, since they are not in the paper."""
    if latex:
        text = re.sub(r"(?<!\\)%.*", "", text)
    norm = _DASH.sub("-", unicodedata.normalize("NFKC", text).translate(_FOLD))
    return (_SPACE.sub("", _LINE_HYPHEN.sub("", norm)), _SPACE.sub("", norm))


def quotes_in(markdown):
    """(quotes, problems): quotes of at least MIN_LEN characters; problems for unpaired or malformed quote marks."""
    quotes, problems = [], []
    rest = _QUOTE.sub(" ", markdown)
    if '"' in rest or "“" in rest or "”" in rest:
        problems.append("unpaired quote mark")
    for m in _QUOTE.finditer(markdown):
        q = (m.group(1) if m.group(1) is not None else m.group(2)).strip()
        if ("|" in q and "&" not in q) or re.search(r"\n\s*\n", q):
            problems.append(f"quote marks pair across a table cell or paragraph: \"{' '.join(q.split())[:60]}\"")
        elif len(q) >= MIN_LEN:
            quotes.append(" ".join(q.split()))
    return quotes, problems


def verdict(quote, prepared, latex_searched=False):
    """found / MISSING / unchecked against one prepared text (a tuple from prepare). A quote with LaTeX ($ or \\)
    that is not found is unchecked, since a PDF text renders it differently, unless a LaTeX source was searched
    (latex_searched), where it would have been found verbatim: then it is MISSING."""
    s = skeleton(quote)
    if any(s in p for p in prepared):
        return "found"
    return "unchecked" if ("$" in quote or "\\" in quote) and not latex_searched else "MISSING"


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--text", action="append", required=True, help="full text of the source (repeatable)")
    p.add_argument("notes", nargs="+")
    a = p.parse_args(argv)
    texts = [(t, prepare(_read(t), latex=t.endswith(".tex"))) for t in a.text]
    latex = any(t.endswith(".tex") for t in a.text)
    bad = 0
    for note in a.notes:
        quotes, problems = quotes_in(_read(note))
        for msg in problems:
            print(f"ERROR     {note}: {msg}")
        bad += len(problems)
        if not quotes:
            print(f"ERROR     {note}: no quotes to check")
            bad += 1
        for q in quotes:
            where = [t for t, prep in texts if verdict(q, prep) == "found"]
            v = "found" if where else verdict(q, texts[0][1], latex)
            bad += v == "MISSING"
            src = f" [{', '.join(where)}]" if where else ""
            print(f"{v:9} {note}: \"{q[:100]}\"{src}")
        print(f"{note}: quotes={len(quotes)}")
    print(f"problems={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
