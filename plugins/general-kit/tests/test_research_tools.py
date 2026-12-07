import contextlib
import io
import os
import shutil
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills", "research", "tools"))
import claims  # noqa: E402
import quotecheck  # noqa: E402

BIB = """@article{Lam:1980uc,
    author = "Lam, C. S. and Tung, Wu-Ki",
    title = "{A Parton Model Relation Sans {QCD} Modifications in Lepton Pair Productions}",
    doi = "10.1103/PhysRevD.21.2712",
    year = "1980"
}

@article{ATLAS:2016rnf,
    author = "Aad, Georges and others",
    eprint = "1606.00689",
    year = "2016"
}
"""

TOPIC = """# Drell-Yan angular distributions

## cs-frame-z-axis
- claim: In the Collins-Soper frame the z axis bisects the angle between the proton momenta.
- sources:
  - ATLAS:2016rnf, Sec. 2, first paragraph: "external bisector of the angle between the momenta of the two protons"
- verified: 2026-11-20, read Sec. 2 of the arXiv HTML
- status: verified

## lam-tung
- claim: At order alpha_s, A0 = A2.
- sources:
  - Lam:1980uc, abstract: "a parton model relation"
- verified: 2026-12-07, abstract
- status: verified
- used-in: demo:note.tex
"""


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = claims.main(argv)
    return code, out.getvalue()


class Quotecheck(unittest.TestCase):
    def test_matching_ignores_whitespace_and_line_hyphenation_only(self):
        text = quotecheck.prepare("the external bi-\nsector of the an\u2013gle\n between the  momenta")
        self.assertEqual(quotecheck.verdict("external bisector of the an-gle between", text), "found")
        self.assertEqual(quotecheck.verdict("external bisector of the angles between", text), "MISSING")
        self.assertEqual(quotecheck.verdict("External bisector of the an-gle between", text), "MISSING")
        self.assertEqual(quotecheck.verdict("bisector $\\theta$ of the angle", text), "unchecked")
        self.assertEqual(quotecheck.verdict("the angle $x$ between", text), "unchecked")

    def test_latex_quotes_are_found_verbatim_in_a_tex_source(self):
        tex = quotecheck.prepare("Channel & $ee$ & $\\mu\\mu$ \\\\\n\\multicolumn{3}{c||}{$A_{0}$} & x \\\\")
        self.assertEqual(quotecheck.verdict("Channel & $ee$ & $\\mu\\mu$", tex), "found")
        self.assertEqual(quotecheck.verdict("Channel & $ee$ & $\\mu\\nu$", tex), "unchecked")
        quotes, problems = quotecheck.quotes_in('- Table 4: "\\multicolumn{3}{c||}{$A_{0}$} & x"')
        self.assertEqual((quotes, problems), (["\\multicolumn{3}{c||}{$A_{0}$} & x"], []))
        self.assertEqual(quotecheck.verdict(quotes[0], tex), "found")
        self.assertEqual(quotecheck.verdict("Channel & $ee$ & $\\mu\\nu$", tex, latex_searched=True), "MISSING")
        commented = quotecheck.prepare("% Z = 5 corresponds to $p = 2.87$\nkept \\% text here\n", latex=True)
        self.assertEqual(quotecheck.verdict("Z = 5 corresponds to $p = 2.87$", commented, True), "MISSING")
        self.assertEqual(quotecheck.verdict("kept \\% text here", commented), "found")
        with tempfile.TemporaryDirectory() as d:
            t, n = os.path.join(d, "t.tex"), os.path.join(d, "n.md")
            pathlib.Path(t).write_text("A & $2.87$ & B \\\\\n")
            pathlib.Path(n).write_text('- "A & $2.88$ & B"\n')
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(quotecheck.main(["--text", t, n]), 1)
            self.assertIn("MISSING", out.getvalue())

    def test_signs_and_ranges_are_kept(self):
        text = quotecheck.prepare("The measured value is A4 = 0.0592 in the 10\u201320 GeV bin, B = \u22121.5")
        self.assertEqual(quotecheck.verdict("A4 = -0.0592 in the", text), "MISSING")
        self.assertEqual(quotecheck.verdict("in the 1020 GeV bin", text), "MISSING")
        self.assertEqual(quotecheck.verdict("in the 10-20 GeV bin", text), "found")
        self.assertEqual(quotecheck.verdict("GeV bin, B = -1.5", text), "found")
        self.assertEqual(quotecheck.verdict("in the 10\u201320 GeV bin", quotecheck.prepare("in the 10-20 GeV bin")),
                         "found")

    def test_line_end_hyphen_of_a_compound_word_still_matches(self):
        text = quotecheck.prepare("a two-\nloop calculation")
        self.assertEqual(quotecheck.verdict("a two-loop calculation", text), "found")
        self.assertEqual(quotecheck.verdict("a twoloop calculation", text), "found")

    def test_ligatures_curly_apostrophes_and_soft_hyphens_are_folded(self):
        text = quotecheck.prepare("the \ufb01nal state\u2019s mass, renor\u00admalised")
        self.assertEqual(quotecheck.verdict("the final state's mass", text), "found")
        self.assertEqual(quotecheck.verdict("mass, renormalised", text), "found")

    def test_quotes_in_wrapped_curly_and_short(self):
        md = ('a "short one" b "this is a longer quote that\n  wraps onto the next line" c \u201ccurly quoted text\u201d'
              ' d "x"')
        self.assertEqual(quotecheck.quotes_in(md),
                         (["this is a longer quote that wraps onto the next line", "curly quoted text"], []))

    def test_quotes_in_reports_unpaired_and_cross_cell_pairs(self):
        quotes, problems = quotecheck.quotes_in('| a | "first quote here | b |\n| c | second" |')
        self.assertEqual(quotes, [])
        self.assertTrue(any("table cell" in p for p in problems), problems)
        quotes, problems = quotecheck.quotes_in('one "complete quote here" and a stray " mark')
        self.assertEqual((quotes, problems), (["complete quote here"], ["unpaired quote mark"]))

    def test_main_exit_status_and_attribution(self):
        with tempfile.TemporaryDirectory() as d:
            t, t2, n = (os.path.join(d, x) for x in ("t.txt", "u.txt", "n.md"))
            pathlib.Path(t).write_text("We measure the angular coefficients in bins of pT.")
            pathlib.Path(t2).write_text("Other text.")
            pathlib.Path(n).write_text('- "angular coefficients in\n  bins of pT"\n')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(quotecheck.main(["--text", t2, "--text", t, n]), 0)
            self.assertIn(f"[{t}]", out.getvalue())
            self.assertNotIn("u.txt]", out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                pathlib.Path(n).write_text('- "angular coefficients in bins\n  of mass"\n')
                self.assertEqual(quotecheck.main(["--text", t, n]), 1)
                pathlib.Path(n).write_text("- no quotes at all\n")
                self.assertEqual(quotecheck.main(["--text", t, n]), 1)
                pathlib.Path(n).write_text('- "angular coefficients in bins of pT" and a stray " mark\n')
                self.assertEqual(quotecheck.main(["--text", t, n]), 1)


class Claims(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.index = self.tmp.name
        pathlib.Path(os.path.join(self.index, "refs.bib")).write_text(BIB)
        pathlib.Path(os.path.join(self.index, "drell-yan.md")).write_text(TOPIC)
        pathlib.Path(os.path.join(self.index, "README.md")).write_text("## not-an-entry\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_reads_fields_and_sources(self):
        e = claims.load(self.index)
        self.assertEqual([x["id"] for x in e], ["cs-frame-z-axis", "lam-tung"])
        self.assertEqual(e[0]["sources"], [{"key": "ATLAS:2016rnf", "location": "Sec. 2, first paragraph",
                                           "quote": "external bisector of the angle between the momenta of the two protons"}])
        self.assertEqual(e[1]["fields"]["used-in"], "demo:note.tex")
        self.assertEqual(claims.problems(e, claims.bib_entries(BIB)), [])

    def test_check_flags_each_structural_problem(self):
        bad = TOPIC.replace("- status: verified\n\n## lam-tung", "- status: maybe\n\n## lam-tung") \
                   .replace("Lam:1980uc, abstract", "Lam:1981xx, abstract") \
                   .replace("- verified: 2026-12-07, abstract", "- verified: last week") \
                   + "\n## Lam-Tung\n- claim: x\n- sources:\n  - Lam:1980uc no comma\n"
        msgs = [m for _, _, m in claims.problems(claims.parse_topic(bad), claims.bib_entries(BIB + BIB))]
        for want in ("status 'maybe'", "Lam:1981xx not in refs.bib", "does not start with a YYYY-MM-DD",
                     "'Lam-Tung' is not lower-case", "unparsed source line", "missing verified", "missing status",
                     "no sources", "duplicate BibTeX key Lam:1980uc"):
            self.assertTrue(any(want in m for m in msgs), (want, msgs))

    def test_duplicate_ids_across_files(self):
        pathlib.Path(os.path.join(self.index, "other.md")).write_text(TOPIC.split("\n## lam-tung")[0])
        code, out = run(["check", self.index])
        self.assertEqual(code, 1)
        self.assertIn("id cs-frame-z-axis also at drell-yan.md:3", out)

    def test_search_requires_every_term(self):
        code, out = run(["search", self.index, "collins", "PROTONS"])
        self.assertIn("cs-frame-z-axis", out)
        self.assertIn("hits=1 of 2", out)
        code, out = run(["search", self.index, "collins", "alpha_s"])
        self.assertIn("hits=0 of 2", out)
        code, out = run(["search", self.index, "Lam:1980uc"])
        self.assertIn("lam-tung", out)

    def test_add_appends_entry_and_only_new_bibtex(self):
        newbib = os.path.join(self.index, "new.bib")
        pathlib.Path(newbib).write_text(BIB + '\n@article{Collins:1977iv,\n    title = "{Angular Distribution}",\n}\n'
                                        '\n@misc{MyPrivateNote,\n    title = "{not cited}",\n}\n')
        code, out = run(["add", self.index, "--topic", "frames", "--title", "Reference frames", "--id", "cs-frame",
                         "--claim", "The CS frame is defined in the dilepton rest frame.",
                         "--source", "Collins:1977iv|Sec. II|in the rest frame of the lepton pair",
                         "--verified", "2026-12-07, read Sec. II", "--bib", newbib])
        self.assertIn("BibTeX added: Collins:1977iv\n", out)
        text = pathlib.Path(self.index, "frames.md").read_text()
        self.assertTrue(text.startswith("# Reference frames\n\n## cs-frame\n"))
        bib = claims.bib_entries(pathlib.Path(self.index, "refs.bib").read_text())
        self.assertEqual(sorted(bib), ["ATLAS:2016rnf", "Collins:1977iv", "Lam:1980uc"])
        code, out = run(["check", self.index])
        self.assertEqual((code, out.strip().splitlines()[-1]), (0, "entries=3 problems=0"))

    def test_add_refuses_existing_id_unknown_key_and_bad_source(self):
        base = ["add", self.index, "--topic", "x", "--claim", "c", "--verified", "2026-12-07, x"]
        for extra, msg in ((["--id", "lam-tung", "--source", "Lam:1980uc|p|qqqq"], "already exists"),
                           (["--id", "n1", "--source", "Nobody:2000aa|p|qqqq"], "no BibTeX for"),
                           (["--id", "n2", "--source", "Lam:1980uc|p"], "must be 'key|location|quote'"),
                           (["--id", "Bad Id", "--source", "Lam:1980uc|p|qqqq"], "not lower-case"),
                           (["--id", "n3", "--source", "Lam:1980uc|p|qqqq", "--topic", "../x"], "file stem")):
            with self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(io.StringIO()):
                claims.main(base + extra)
            self.assertIn(msg, str(cm.exception))
        self.assertFalse(os.path.exists(os.path.join(self.index, "x.md")))

    def test_check_texts_by_key_or_eprint(self):
        texts = os.path.join(self.index, "texts")
        os.makedirs(os.path.join(texts, "1606.00689"))
        pathlib.Path(os.path.join(texts, "1606.00689", "text.txt")).write_text(
            "the z axis is the external bisector of the angle between the momenta of the two protons")
        code, out = run(["check", self.index, "--texts", texts])
        self.assertIn("quotes: found=1, MISSING=0, unchecked=0, no-text=1", out)
        self.assertEqual(code, 0)
        pathlib.Path(os.path.join(texts, "Lam:1980uc.txt")).write_text("an unrelated abstract")
        code, out = run(["check", self.index, "--texts", texts])
        self.assertIn("quote MISSING: lam-tung (Lam:1980uc)", out)
        self.assertEqual(code, 1)

    def test_check_texts_old_style_and_versioned_eprints_use_the_cache_names(self):
        self.assertEqual(claims.cache_dir_name("hep-ph/9705404v2"), "hep-ph_9705404")
        self.assertEqual(claims.cache_dir_name("1606.00689v3"), "1606.00689")
        bib = '@article{Old:1997aa,\n    eprint = "hep-ph/9705404v2",\n}\n'
        entries = claims.parse_topic('## a\n- claim: c\n- sources:\n  - Old:1997aa, p. 1: "an old quoted sentence"\n')
        with tempfile.TemporaryDirectory() as texts:
            os.makedirs(os.path.join(texts, "hep-ph_9705404"))
            pathlib.Path(texts, "hep-ph_9705404", "text.txt").write_text("this is an old quoted sentence.")
            self.assertEqual(claims.quote_results(entries, claims.bib_entries(bib), texts),
                             [("a", "Old:1997aa", "found")])

    def test_check_texts_found_through_ids_txt_by_texkey_or_doi(self):
        bib = ('@article{Collins:1977iv,\n    doi = "10.1103/PhysRevD.16.2219",\n}\n'
               '@article{Other:1978aa,\n    doi = "10.1103/PHYSREVD.18.1",\n}\n'
               '@article{Missing:1979aa,\n    doi = "10.1/none",\n}\n')
        entries = claims.parse_topic('## a\n- claim: c\n- sources:\n'
                                     '  - Collins:1977iv, p. 2220: "so that it bisects the angle between"\n'
                                     '  - Other:1978aa, p. 1: "a sentence of the other paper"\n'
                                     '  - Missing:1979aa, p. 1: "a sentence nobody fetched"\n')
        with tempfile.TemporaryDirectory() as texts:
            for sid, ids, text in (("ins5163", "texkey: Collins:1977iv\nrecid: 5163\n", "it bisects the angle between"),
                                   ("ins9", "doi: 10.1103/PhysRevD.18.1\n", "a sentence of the other paper"),
                                   ("ins7", "doi: 10.1/none\n", None)):
                os.makedirs(os.path.join(texts, sid))
                pathlib.Path(texts, sid, "ids.txt").write_text(ids)
                if text:
                    pathlib.Path(texts, sid, "text.txt").write_text(text)
            pathlib.Path(texts, "ins5163", "text.txt").write_text("choose the axis so that it bisects the angle between")
            self.assertEqual(claims.quote_results(entries, claims.bib_entries(bib), texts),
                             [("a", "Collins:1977iv", "found"), ("a", "Other:1978aa", "found"),
                              ("a", "Missing:1979aa", "no-text")])

    def test_check_texts_finds_table_rows_in_the_latex_source(self):
        bib = '@article{T:2016aa,\n    eprint = "1606.00689",\n}\n'
        entries = claims.parse_topic('## a\n- claim: c\n- sources:\n'
                                     '  - T:2016aa, Table 4: "Data Stat. & $0.0034$ & 0.0029"\n'
                                     '  - T:2016aa, Table 4: "Lepton & $0.0065$ & 0.0099"\n')
        with tempfile.TemporaryDirectory() as texts:
            os.makedirs(os.path.join(texts, "1606.00689", "src", "tables"))
            pathlib.Path(texts, "1606.00689", "text.txt").write_text("Data Stat.\n0.0034\n0.0029\n")
            pathlib.Path(texts, "1606.00689", "src", "tables", "t0.tex").write_text(
                "Data Stat. & $0.0034$ & 0.0029 \\\\\nLepton & $0.0065$ & 0.0006 \\\\\n")
            pathlib.Path(texts, "1606.00689", "src", "tables", "t0.tex").write_text(
                "Data Stat. & $0.0034$ & 0.0029 \\\\\n%Lepton & $0.0065$ & 0.0099 \\\\\nLepton & $0.0065$ & 0.0006\n")
            self.assertEqual(claims.quote_results(entries, claims.bib_entries(bib), texts),
                             [("a", "T:2016aa", "found"), ("a", "T:2016aa", "MISSING")])
            shutil.rmtree(os.path.join(texts, "1606.00689", "src"))
            self.assertEqual(claims.quote_results(entries, claims.bib_entries(bib), texts)[1],
                             ("a", "T:2016aa", "unchecked"))

    def test_empty_quote_is_a_problem(self):
        e = claims.parse_topic('## a\n- claim: c\n- sources:\n  - Lam:1980uc, p. 1: ""\n- verified: 2026-01-01, x\n'
                               '- status: verified\n')
        self.assertEqual([m for _, _, m in claims.problems(e, claims.bib_entries(BIB))],
                         ["source Lam:1980uc has an empty quote"])


if __name__ == "__main__":
    unittest.main()
