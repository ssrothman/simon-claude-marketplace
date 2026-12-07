import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "hep-sources" / "tools"))
import inspire  # noqa: E402

HEAD = (
    "# Candidate corpus\n\n"
    "| recid | arXiv | short title | found-via | tags | verdict | reason | status |\n"
    "|---|---|---|---|---|---|---|---|\n"
)


def test_record_row_cleans_pipes_and_takes_first_title():
    meta = {"control_number": 7, "arxiv_eprints": [{"value": "2401.00001"}],
            "titles": [{"title": "A | B\n  title"}, {"title": "other"}]}
    assert inspire.record_row(meta, "ref:x") == {
        "recid": "7", "arxiv": "2401.00001", "title": "A / B title", "via": "ref:x", "cites": ""}
    assert inspire.record_row(dict(meta, citation_count=12), "v")["cites"] == 12


def test_record_row_without_arxiv():
    assert inspire.record_row({"control_number": 8, "titles": [{"title": "T"}]}, "v")["arxiv"] == ""


def test_unlinked_row_uses_misc_text():
    ref = {"reference": {"misc": ["Advances in Jet", "Substructure"]}}
    assert inspire.unlinked_row(ref, "ref:y") == {
        "recid": "", "arxiv": "", "title": "Advances in Jet Substructure", "via": "ref:y", "cites": ""}


def test_key_priority():
    assert inspire.key({"recid": "5", "arxiv": "a", "title": "t"}) == "5"
    assert inspire.key({"recid": "", "arxiv": "a", "title": "t"}) == "arXiv:a"
    assert inspire.key({"recid": "", "arxiv": "", "title": "T"}) == "title:t"


def test_merge_dedups_and_records_every_source():
    rows1 = [{"recid": "1", "arxiv": "a1", "title": "One", "via": "ref:A"},
             {"recid": "2", "arxiv": "", "title": "Two", "via": "ref:A"},
             {"recid": "", "arxiv": "", "title": "Book", "via": "ref:A"}]
    text, n = inspire.merge(HEAD, rows1)
    assert n == 3
    rows2 = [{"recid": "1", "arxiv": "a1", "title": "One", "via": "ref:B"},
             {"recid": "1", "arxiv": "a1", "title": "One", "via": "ref:B"},
             {"recid": "", "arxiv": "", "title": "Book", "via": "ref:B"},
             {"recid": "3", "arxiv": "a3", "title": "Three", "via": "cites:A"}]
    text, n = inspire.merge(text, rows2)
    assert n == 1
    assert text == HEAD + (
        "| 1 | a1 | One | ref:A; ref:B |  |  |  | new |\n"
        "| 2 |  | Two | ref:A |  |  |  | new |\n"
        "|  |  | Book | ref:A; ref:B |  |  |  | new |\n"
        "| 3 | a3 | Three | cites:A |  |  |  | new |\n")


def test_merge_preserves_triaged_cells():
    text = HEAD + "| 1 | a1 | One | ref:A | Q1 | deep | has limit | triaged |\n"
    out, n = inspire.merge(text, [{"recid": "1", "arxiv": "a1", "title": "One", "via": "cites:B"}])
    assert n == 0
    assert out.endswith("| 1 | a1 | One | ref:A; cites:B | Q1 | deep | has limit | triaged |\n")


def test_cites_query_includes_the_since_year():
    assert inspire.cites_query(5) == "refersto:recid:5"
    assert inspire.cites_query(5, 2025) == "refersto:recid:5 and de >= 2025"


def test_id_query_classifies_identifiers():
    cases = {"1606.00689": "arxiv:1606.00689", "arXiv:2110.11231v2": "arxiv:2110.11231",
             "hep-ex/0301027": "arxiv:hep-ex/0301027", "math.GT/0309136": "arxiv:math.GT/0309136",
             "10.1103/PhysRevD.21.2712": "doi:10.1103/PhysRevD.21.2712",
             "https://doi.org/10.1007/JHEP08(2016)159": "doi:10.1007/JHEP08(2016)159",
             "1466778": "recid:1466778", "Lam:1980uc": "texkey:Lam:1980uc", "ATLAS:2016rnf": "texkey:ATLAS:2016rnf",
             "CMS:2021icx": "texkey:CMS:2021icx"}
    for ident, q in cases.items():
        assert inspire.id_query(ident) == q, (ident, inspire.id_query(ident))
    for bad in ("smith2016", "Lam:80uc", ""):
        try:
            inspire.id_query(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_bibtex_requires_exactly_one_record():
    calls = []
    real = inspire._get
    inspire._get = lambda params: calls.append(params) or {"hits": {"total": 2, "hits": []}}
    try:
        inspire.bibtex("Lam:1980uc")
    except LookupError as e:
        assert "texkey:Lam:1980uc: 2 INSPIRE records" in str(e)
    else:
        raise AssertionError("no error")
    finally:
        inspire._get = real
    assert calls == [{"q": "texkey:Lam:1980uc", "size": 1, "fields": "control_number"}]


HEAD9 = (
    "| recid | arXiv | short title | citations | found-via | tags | verdict | reason | status |\n"
    "|---|---|---|---|---|---|---|---|---|\n"
)


def test_merge_keeps_citation_counts_when_the_corpus_has_the_column():
    rows = [{"recid": "5", "arxiv": "", "title": "T", "via": "search[mostcited]:t x", "cites": 900}]
    text, n = inspire.merge(HEAD9, rows)
    assert (n, text) == (1, HEAD9 + "| 5 |  | T | 900 | search[mostcited]:t x |  |  |  | new |\n")
    text, n = inspire.merge(text, [dict(rows[0], via="cites:X", cites=901)])
    assert (n, text) == (0, HEAD9 + "| 5 |  | T | 901 | search[mostcited]:t x; cites:X |  |  |  | new |\n")


def test_merge_creates_header_for_empty_corpus_and_rejects_headerless_tables():
    text, n = inspire.merge("", [{"recid": "5", "arxiv": "a", "title": "T", "via": "v", "cites": 3}])
    assert n == 1 and text.endswith("|---|---|---|---|---|---|---|---|---|\n| 5 | a | T | 3 | v |  |  |  | new |\n")
    assert text.startswith("# Candidate corpus\n\n" + inspire.HEADER)
    try:
        inspire.merge("| a | b |\n", [])
    except ValueError:
        return
    raise AssertionError("no error")


def _fake_get(total=1, hits=None):
    calls = []

    def get(params):
        calls.append(params)
        return {"hits": {"total": total, "hits": hits if hits is not None else
                         [{"metadata": {"control_number": 42, "titles": [{"title": "T"}], "citation_count": 7}}]}}
    return calls, get


def _with_get(get, fn):
    real = inspire._get
    inspire._get = get
    try:
        return fn()
    finally:
        inspire._get = real


def test_main_passes_sort_and_since_to_the_api(tmp_path=None):
    import contextlib
    import io
    calls, get = _fake_get()
    with contextlib.redirect_stdout(io.StringIO()) as out:
        _with_get(get, lambda: inspire.main(["search", "t x", "--sort", "mostcited", "--size", "3"]))
    assert calls[-1]["sort"] == "mostcited" and calls[-1]["size"] == 3
    assert "| 42 |  | T | search[mostcited]:t x | 7 |" in out.getvalue()
    calls, get = _fake_get()
    with contextlib.redirect_stdout(io.StringIO()):
        _with_get(get, lambda: inspire.main(["cites", "Lam:1980uc", "--since", "2025"]))
    assert calls[0]["q"] == "texkey:Lam:1980uc"
    assert calls[1]["q"] == "refersto:recid:42 and de >= 2025"


def test_main_bibtex_exit_code_counts_failures():
    import contextlib
    import io
    calls, get = _fake_get(total=0, hits=[])
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
        code = _with_get(get, lambda: inspire.main(["bibtex", "Lam:1980uc", "smith2016"]))
    assert code == 1
    assert "texkey:Lam:1980uc: 0 INSPIRE records" in err.getvalue() and "smith2016" in err.getvalue()


def test_main_creates_a_missing_corpus_file():
    import contextlib
    import io
    import os
    import tempfile
    calls, get = _fake_get()
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "candidates.md")
        with contextlib.redirect_stdout(io.StringIO()):
            _with_get(get, lambda: inspire.main(["search", "t x", "--corpus", path]))
        with open(path) as f:
            assert f.read().endswith("| 42 |  | T | 7 | search[mostrecent]:t x |  |  |  | new |\n")


import unittest  # noqa: E402


class Functions(unittest.TestCase):
    """Runs the test_* functions above under unittest (no pytest needed)."""


for _name, _f in list(globals().items()):
    if _name.startswith('test_') and callable(_f):
        setattr(Functions, _name, lambda self, f=_f: f())
del _name, _f
