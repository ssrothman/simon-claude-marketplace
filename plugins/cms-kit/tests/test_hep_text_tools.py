import contextlib
import io
import json
import os
import sys
import tarfile
import tempfile
import gzip
import shutil
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "hep-sources" / "tools"))
import fulltext  # noqa: E402
import hepdata_table  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "hepdata_ins1466778_table12.json"

PAGE = """<html><head><style>p {x}</style><script>var a = "hidden";</script></head><body>
<nav>Navigation</nav><h2 class="ltx_title">2 Angular coefficients</h2>
<p class="ltx_p">The <math alttext="z" display="inline"><mi>z</mi></math>-axis is the external
   bisector &amp; more.</p><table><tr><td>A0</td><td>0.96</td></tr></table></body></html>"""


class ArxivText(unittest.TestCase):
    def test_html_to_text_keeps_visible_text_and_math_alttext(self):
        t = fulltext.html_to_text(PAGE)
        self.assertEqual(t, "2 Angular coefficients\nThe $z$ -axis is the external bisector & more.\n| A0 | 0.96\n")

    def test_coverage_flags_truncated_html(self):
        self.assertAlmostEqual(fulltext.coverage("a b", "a b c d"), 0.5)
        self.assertEqual(fulltext.coverage("a", ""), 0.0)

    def _tar(self, members):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            for name, data, kind in members:
                info = tarfile.TarInfo(name)
                if kind == "sym":
                    info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                    tar.addfile(info)
                else:
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def test_unpack_source_keeps_files_inside_and_skips_links_and_escapes(self):
        with tempfile.TemporaryDirectory() as d:
            outside = os.path.join(d, "abs_escape.tex")
            body = self._tar([("main.tex", b"\\section{A}", "file"), ("figs/a.pdf", b"%PDF", "file"),
                              ("../escape.tex", b"x", "file"), ("link.tex", b"", "sym"), (outside, b"x", "file")])
            dest = os.path.join(d, "src")
            kind, skipped = fulltext.unpack_source(body, dest)
            self.assertEqual((kind, sorted(skipped)), ("tar", sorted(["../escape.tex", "link.tex", outside])))
            self.assertEqual(sorted(os.listdir(dest)), ["figs", "main.tex"])
            self.assertEqual(sorted(os.listdir(d)), ["src"])

    def test_unpack_source_single_gzipped_tex(self):
        with tempfile.TemporaryDirectory() as d:
            kind, _ = fulltext.unpack_source(gzip.compress(b"\\documentclass{article}"), d)
            self.assertEqual(kind, "single")
            self.assertEqual(Path(d, "main.tex").read_bytes(), b"\\documentclass{article}")


class HepdataTable(unittest.TestCase):
    def test_point_lines_copy_values_and_errors_verbatim(self):
        lines = hepdata_table.point_lines(json.loads(FIXTURE.read_text()))
        self.assertEqual(len(lines), 23)
        self.assertEqual(lines[-1], "- PT [GEV] 253.0–600.0: A0 = 0.964667 (stat ±0.0235584; sys,sys ±0.0100706; "
                                    "sys,reg_bias ±0.0216611)")

    def test_asymmetric_errors_point_values_and_header_fallback(self):
        table = {"headers": [{"name": "M", "colspan": 1}],
                 "values": [{"x": [{"value": "125"}],
                             "y": [{"value": "1.2", "errors": [{"label": "syst", "asymerror": {"plus": "0.1", "minus": "-0.2"}}]},
                                   {"value": "3"}]}]}
        self.assertEqual(hepdata_table.point_lines(table), ["- x0 125: y0 = 1.2 (syst +0.1/-0.2); y1 = 3"])

    def test_colspan_headers_and_qualifiers_per_column(self):
        table = {"headers": [{"name": "MASS", "colspan": 1}, {"name": "LIMIT", "colspan": 2}],
                 "qualifiers": {"CL": [{"value": "95%", "colspan": 2}],
                                "TYPE": [{"value": "observed", "colspan": 1}, {"value": "expected", "colspan": 1}]},
                 "values": [{"x": [{"low": "1", "high": "2"}], "y": [{"value": "0.5"}, {"value": "0.4"}]}]}
        out = hepdata_table.render(table)
        self.assertIn("Column LIMIT (observed) [CL: 95%; TYPE: observed]\n"
                      "Column LIMIT (expected) [CL: 95%; TYPE: expected]", out)
        self.assertIn("- MASS 1–2: LIMIT (observed) = 0.5; LIMIT (expected) = 0.4", out)

    def test_duplicate_column_names_are_told_apart(self):
        table = {"headers": [{"name": "M"}, {"name": "SIG"}, {"name": "SIG"}],
                 "qualifiers": {"CL": [{"value": "95%", "colspan": 2}],
                                "TYPE": [{"value": "observed"}, {"value": "expected"}]},
                 "values": [{"x": [{"value": "1"}], "y": [{"value": "1.2"}, {"value": "0.9"}]}]}
        self.assertEqual(hepdata_table.point_lines(table), ["- M 1: SIG (observed) = 1.2; SIG (expected) = 0.9"])
        del table["qualifiers"]
        self.assertEqual(hepdata_table.point_lines(table), ["- M 1: SIG #1 = 1.2; SIG #2 = 0.9"])
        table = {"headers": [{"name": "M"}, {"name": "SIG", "colspan": 2}, {"name": "BKG"}],
                 "qualifiers": {"SQRT(S)": [{"value": "13 TeV", "colspan": 2}, {"value": "8 TeV"}],
                                "TYPE": [{"value": "obs"}, {"value": "exp"}, {"value": "obs"}]},
                 "values": [{"x": [{"value": "1"}], "y": [{"value": "1.2"}, {"value": "0.9"}, {"value": "5"}]}]}
        self.assertEqual(hepdata_table.point_lines(table), ["- M 1: SIG (obs) = 1.2; SIG (exp) = 0.9; BKG = 5"])
        table["qualifiers"]["TYPE"] = [{"value": "obs"}, {"value": "obs"}, {"value": "exp"}]
        self.assertEqual(hepdata_table.point_lines(table), ["- M 1: SIG #1 = 1.2; SIG #2 = 0.9; BKG = 5"])

    def test_render_location_and_match(self):
        out = hepdata_table.render(json.loads(FIXTURE.read_text()), "253.0–")
        self.assertIn("Location: Data from Figure 11\n", out)
        self.assertIn("Column A0 [RE: P P --> Z0 < LEPTON+ LEPTON- > X; SQRT(S): 8000.0 GEV; Y BIN: yZ-integrated]", out)
        self.assertEqual([l for l in out.splitlines() if l.startswith("- ")],
                         ["- PT [GEV] 253.0–600.0: A0 = 0.964667 (stat ±0.0235584; sys,sys ±0.0100706; "
                          "sys,reg_bias ±0.0216611)"])


class Fetch(unittest.TestCase):
    """fulltext.fetch with the network, INSPIRE and pdftotext replaced."""

    FULL = "<html><body><p class='ltx_p'>" + " ".join(["word"] * 100) + "</p></body></html>"
    SHORT = "<html><body><p class='ltx_p'>" + " ".join(["word"] * 10) + "</p></body></html>"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.calls = []
        self.html, self.pdf_ok, self.has_pdftotext, self.meta = self.FULL, True, True, None
        self.pages = {}
        self.pdf_words = 100
        self.images, self.fonts = "", "name type\n----\n" + "F Type1\n" * 20
        self.saved = (fulltext._get, fulltext.shutil.which, fulltext.subprocess.run, fulltext.lookup,
                      fulltext.subprocess.check_output)

        def get(url):
            self.calls.append(url)
            if url in self.pages:
                return self.pages[url]
            if "arxiv.org/html/" in url:
                return (200, self.html.encode(), "text/html", url) if self.html else (404, b"", "", url)
            if "arxiv.org/pdf/" in url:
                return (200, b"%PDF-1.4", "application/pdf", url) if self.pdf_ok else (404, b"", "", url)
            return 404, b"", "", url

        def run(cmd, check):
            Path(cmd[-1]).write_text(" ".join(["word"] * self.pdf_words) + "\f")

        fulltext._get = get
        fulltext.shutil.which = lambda name: "/usr/bin/pdftotext" if self.has_pdftotext else None
        fulltext.subprocess.run = run
        def lookup(ident):
            if self.meta is None:
                raise fulltext.Unresolved(f"0 INSPIRE records for {fulltext.inspire.id_query(ident)}")
            return self.meta

        fulltext.lookup = lookup
        fulltext.subprocess.check_output = lambda cmd, **kw: self.images if cmd[0] == "pdfimages" else self.fonts

    def tearDown(self):
        (fulltext._get, fulltext.shutil.which, fulltext.subprocess.run, fulltext.lookup,
         fulltext.subprocess.check_output) = self.saved
        self.tmp.cleanup()

    def fetch(self, aid="1606.00689v2", source=False):
        return fulltext.fetch(self.tmp.name, aid, source)[0]

    def test_pdf_text_with_complete_html(self):
        st = self.fetch()
        self.assertEqual(st, ["ok", "no ids.txt (0 INSPIRE records for arxiv:1606.00689)", "text.txt from PDF",
                              "html.txt 100% of the PDF's words", "floats.md: 0 figures, 0 tables"])
        self.assertEqual(Path(self.tmp.name, "1606.00689", "text.source").read_text(), "pdf\n")
        self.assertIn("https://arxiv.org/pdf/1606.00689v2", self.calls)

    def test_truncated_html_is_flagged(self):
        self.html = self.SHORT
        self.assertEqual(self.fetch()[3], "html.txt 10% of the PDF's words (INCOMPLETE: use text.txt)")

    def test_html_only_is_not_ok_and_is_redone_from_the_pdf_later(self):
        self.html, self.has_pdftotext = self.SHORT, False
        self.assertEqual(self.fetch()[0], "html-only")
        self.has_pdftotext = True
        self.assertEqual(self.fetch()[2:4], ["text.txt from PDF", "html.txt 10% of the PDF's words (INCOMPLETE: use text.txt)"])
        self.calls.clear()
        self.assertEqual(self.fetch()[:3:2], ["ok", "text.txt kept"])
        self.assertEqual(self.calls, [])

    def test_html_only_floats_have_no_page_numbers(self):
        self.html = "<html><body><p class='ltx_p'>Figure 1: A caption of the html text.</p></body></html>"
        self.has_pdftotext = False
        self.assertEqual(self.fetch()[0], "html-only")
        self.assertIn("## Figure 1 (no PDF: page unknown)", Path(self.tmp.name, "1606.00689", "floats.md").read_text())

    def test_non_latexml_html_is_ignored_and_no_text_is_reported(self):
        self.html = "<html><body>" + " ".join(["word"] * 100) + "</body></html>"
        self.pdf_ok = False
        self.assertEqual(self.fetch()[2:], ["PDF HTTP 404"])
        self.assertEqual(self.fetch()[0], "no-text")
        self.assertFalse(Path(self.tmp.name, "1606.00689", "html.txt").exists())

    def test_corrupt_pdf_is_removed_and_refetched(self):
        import subprocess

        def bad(cmd, check):
            raise subprocess.CalledProcessError(1, cmd)
        fulltext.subprocess.run = bad
        self.html = ""
        self.assertEqual(self.fetch()[::2], ["no-text", "pdftotext failed (paper.pdf removed)"])
        self.assertFalse(Path(self.tmp.name, "1606.00689", "paper.pdf").exists())
        fulltext.subprocess.run = lambda cmd, check: Path(cmd[-1]).write_text("word " * 60)
        self.calls.clear()
        self.assertEqual(self.fetch()[:3:2], ["ok", "text.txt from PDF"])
        self.assertIn("https://arxiv.org/pdf/1606.00689v2", self.calls)

    def test_scan_without_text_layer_is_image_only(self):
        self.pdf_words, self.html = 49, ""
        st = self.fetch()
        self.assertEqual(st[0], "image-only")
        self.assertIn("49 words per page", st[3])
        self.pdf_words = 50
        shutil.rmtree(Path(self.tmp.name, "1606.00689"))
        self.assertEqual(self.fetch()[0], "ok")

    def test_network_errors_become_a_status_not_an_exception(self):
        import urllib.error
        fulltext._get = self.saved[0]
        real = fulltext.urllib.request.urlopen
        fulltext.urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("down"))
        try:
            self.assertEqual(fulltext._get("https://arxiv.org/html/x")[0], 0)
        finally:
            fulltext.urllib.request.urlopen = real

    def test_old_style_id_cache_name_and_main_exit_status(self):
        self.assertEqual(fulltext.cache_dir_name("hep-ph/9705404v3"), "hep-ph_9705404")
        self.pdf_ok, self.html = False, ""
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(fulltext.main(["fetch", self.tmp.name, "hep-ph/9705404", "--no-source"]), 1)
            self.pdf_ok = True
            self.assertEqual(fulltext.main(["fetch", self.tmp.name, "1606.00689", "--no-source"]), 0)
            self.assertEqual(fulltext.main(["fetch", self.tmp.name, "not an id"]), 1)
        self.assertIn("not an id -> None: no-text", out.getvalue())
        self.assertTrue(Path(self.tmp.name, "hep-ph_9705404").is_dir())

    def test_pdf_only_submission_has_no_source(self):
        self.pages["https://arxiv.org/e-print/1606.00689v2"] = (200, b"%PDF-1.4", "application/pdf", "")
        self.assertIn("source: none (PDF-only submission)", self.fetch(source=True))
        self.assertFalse(Path(self.tmp.name, "1606.00689", "src").exists())

    # papers without arXiv

    META = {"control_number": 5163, "dois": [{"value": "10.1103/PhysRevD.16.2219"}] * 2, "texkeys": ["Collins:1977iv"],
            "documents": [{"url": "https://inspirehep.net/files/hidden", "hidden": True},
                          {"url": "https://inspirehep.net/files/scan"}]}
    LANDING = "https://journals.aps.org/prd/abstract/10.1103/PhysRevD.16.2219"

    def landing(self, named="http://link.aps.org/pdf/10.1103/PhysRevD.16.2219"):
        page = (f'<meta content="{named}" name="citation_pdf_url"/>'
                '<a href="/prd/pdf/10.1103/PhysRevD.16.2219">PDF</a><a href="/other/pdf/10.1/x">x</a>')
        self.pages["https://doi.org/10.1103/PhysRevD.16.2219"] = (200, page.encode(), "text/html", self.LANDING)

    def test_without_arxiv_uses_inspire_file_first_and_writes_ids(self):
        self.meta = self.META
        self.pages["https://inspirehep.net/files/scan"] = (200, b"%PDF-1.3", "application/pdf", "")
        st, sid = fulltext.fetch(self.tmp.name, "Collins:1977iv")
        self.assertEqual((st[0], sid), ("ok", "ins5163"))
        d = Path(self.tmp.name, "ins5163")
        self.assertEqual(d.joinpath("paper.url").read_text(), "https://inspirehep.net/files/scan\n")
        self.assertEqual(d.joinpath("ids.txt").read_text(),
                         "doi: 10.1103/PhysRevD.16.2219\ntexkey: Collins:1977iv\nrecid: 5163\n")
        self.assertNotIn("https://inspirehep.net/files/hidden", self.calls)
        self.assertFalse(any("arxiv.org" in c for c in self.calls))

    def test_publisher_pdf_link_on_the_landing_page_when_citation_pdf_url_returns_html(self):
        self.meta = dict(self.META, documents=[])
        self.landing()
        self.pages["http://link.aps.org/pdf/10.1103/PhysRevD.16.2219"] = (200, b"<html>", "text/html", self.LANDING)
        pdf = "https://journals.aps.org/prd/pdf/10.1103/PhysRevD.16.2219"
        self.pages[pdf] = (200, b"%PDF-1.4", "application/pdf", pdf)
        st, sid = fulltext.fetch(self.tmp.name, "10.1103/PhysRevD.16.2219")
        self.assertEqual(st[0], "ok")
        self.assertEqual(Path(self.tmp.name, sid, "paper.url").read_text(), pdf + "\n")
        self.assertNotIn("https://journals.aps.org/other/pdf/10.1/x", self.calls)

    def test_no_pdf_anywhere_asks_for_a_manual_download_then_uses_it(self):
        self.meta = dict(self.META, documents=[])
        self.landing()
        st, sid = fulltext.fetch(self.tmp.name, "Collins:1977iv")
        self.assertEqual(st[0], "no-text")
        self.assertIn("http://link.aps.org/pdf/10.1103/PhysRevD.16.2219: HTTP 404", st)
        self.assertTrue(st[-1].startswith("manual: save the PDF from https://doi.org/10.1103/PhysRevD.16.2219 as "))
        Path(self.tmp.name, sid, "paper.pdf").write_bytes(b"%PDF-1.4")
        self.calls.clear()
        self.assertEqual(fulltext.fetch(self.tmp.name, "Collins:1977iv")[0][:2], ["ok", "text.txt from PDF"])
        self.assertNotIn("read", " ".join(fulltext.fetch(self.tmp.name, "Collins:1977iv")[0]))
        self.assertEqual(self.calls, [])

    def test_landing_page_without_a_pdf_link_is_reported(self):
        self.meta = dict(self.META, documents=[])
        self.pages["https://doi.org/10.1103/PhysRevD.16.2219"] = (200, b"<html></html>", "text/html", self.LANDING)
        st, _ = fulltext.fetch(self.tmp.name, "Collins:1977iv")
        self.assertEqual(st[:2], ["no-text", f"{self.LANDING}: no PDF link"])

    def test_unknown_record_without_arxiv(self):
        self.assertEqual(fulltext.fetch(self.tmp.name, "Nobody:1900ab"),
                         (["no-text", "0 INSPIRE records for texkey:Nobody:1900ab"], None))

    def test_doi_of_an_arxiv_paper_goes_to_the_arxiv_cache(self):
        self.meta = {"control_number": 1466778, "arxiv_eprints": [{"value": "1606.00689"}],
                     "dois": [{"value": "10.1007/JHEP08(2016)159"}], "texkeys": ["ATLAS:2016rnf"]}
        st, sid = fulltext.fetch(self.tmp.name, "10.1007/JHEP08(2016)159")
        self.assertEqual((st[:2], sid), (["ok", "text.txt from PDF"], "1606.00689"))
        self.assertIn("https://arxiv.org/pdf/1606.00689", self.calls)
        self.assertFalse(any("doi.org" in c for c in self.calls))
        self.assertIn("texkey: ATLAS:2016rnf", Path(self.tmp.name, sid, "ids.txt").read_text())

    def test_scan_with_ocr_text_is_flagged_and_remembered(self):
        self.html = ""
        self.images = "h\n--\n" + "".join(f"{p} 0 image 2550 102 gray\n" * 5 for p in (1, 1))
        self.fonts = "name\n----\nArial TrueType\n"
        st = self.fetch()
        self.assertIn("scan: text.txt is OCR (quote words only; check against the page images)", st)
        self.assertEqual(Path(self.tmp.name, "1606.00689", "text.source").read_text(), "pdf\nscan (OCR text)\n")
        self.assertIn("scan: text.txt is OCR (quote words only; check against the page images)", self.fetch())

    def test_is_scan_needs_page_images_and_few_fonts(self):
        page = lambda p, w, h: f"{p} 0 image {w} {h} gray\n"
        head = "page num type width height\n----\n"
        self.images = head + page(1, 2550, 200) * 2 + page(1, 2550, 102) + page(2, 4739, 6257)
        self.fonts = "name\n----\nTimes-Roman Type1\n"
        self.assertTrue(fulltext.is_scan("x.pdf", 2))
        self.assertFalse(fulltext.is_scan("x.pdf", 3))
        self.fonts = "name\n----\n" + "F Type1\n" * 4
        self.assertFalse(fulltext.is_scan("x.pdf", 2))
        self.fonts = "name\n----\n" + "F Type1\n" * 3
        self.assertTrue(fulltext.is_scan("x.pdf", 2))
        self.images = head + page(1, 999, 1000) + page(2, 4739, 6257)
        self.assertFalse(fulltext.is_scan("x.pdf", 2))

    def test_arxiv_paper_is_fetched_when_inspire_is_unreachable(self):
        fulltext.lookup = lambda ident: (_ for _ in ()).throw(fulltext.Unresolved("INSPIRE unreachable for x"))
        st = self.fetch()
        self.assertEqual(st[:2], ["ok", "no ids.txt (INSPIRE unreachable for x)"])
        self.assertEqual(fulltext.fetch(self.tmp.name, "Collins:1977iv"), (["no-text", "INSPIRE unreachable for x"], None))

    def test_duplicate_dois_are_tried_once_and_entities_decoded(self):
        self.meta = dict(self.META, documents=[])
        page = '<meta name="citation_pdf_url" content="https://journals.aps.org/x.pdf?a=1&amp;b=2">'
        self.pages["https://doi.org/10.1103/PhysRevD.16.2219"] = (200, page.encode(), "text/html", self.LANDING)
        fulltext.fetch(self.tmp.name, "Collins:1977iv")
        self.assertEqual(self.calls.count("https://doi.org/10.1103/PhysRevD.16.2219"), 1)
        self.assertIn("https://journals.aps.org/x.pdf?a=1&b=2", self.calls)

    def test_publisher_pdf_is_named_in_the_status(self):
        self.meta = self.META
        self.pages["https://inspirehep.net/files/scan"] = (200, b"%PDF-1.3", "application/pdf", "")
        st, _ = fulltext.fetch(self.tmp.name, "Collins:1977iv")
        self.assertIn("read https://inspirehep.net/files/scan (cite the version read)", st)


class Lookup(unittest.TestCase):
    def setUp(self):
        self.saved = fulltext.inspire._get

    def tearDown(self):
        fulltext.inspire._get = self.saved

    def test_exactly_one_record(self):
        hit = {"metadata": {"control_number": 1}}
        for hits, want in (([hit], None), ([hit, hit], "several INSPIRE records for doi:10.1/x"),
                           ([], "0 INSPIRE records for doi:10.1/x")):
            fulltext.inspire._get = lambda params, hits=hits: {"hits": {"hits": hits}}
            if want is None:
                self.assertEqual(fulltext.lookup("10.1/x"), {"control_number": 1})
            else:
                with self.assertRaisesRegex(fulltext.Unresolved, want):
                    fulltext.lookup("10.1/x")
        import urllib.error
        fulltext.inspire._get = lambda params: (_ for _ in ()).throw(urllib.error.URLError("down"))
        with self.assertRaisesRegex(fulltext.Unresolved, "INSPIRE unreachable for doi:10.1/x"):
            fulltext.lookup("10.1/x")


class Landing(unittest.TestCase):
    def test_meta_tags_in_any_attribute_order(self):
        page = '<META name="citation_pdf_url" content="a.pdf"><meta content=\'b\' name=\'citation_doi\'>'
        self.assertEqual(fulltext._meta_tags(page), {"citation_pdf_url": "a.pdf", "citation_doi": "b"})

    def test_pdf_links_name_the_doi(self):
        page = ('<a href="/prd/pdf/10.1103/PhysRevD.16.2219">x</a><a href="/prd/abstract/10.1103/PhysRevD.16.2219">'
                '<a href="/content/pdf/10.1007%2FJHEP08%282016%29159.pdf"><a href="/pdf/10.1103/Other">')
        self.assertEqual(fulltext.pdf_links(page, "10.1103/PhysRevD.16.2219"), ["/prd/pdf/10.1103/PhysRevD.16.2219"])
        self.assertEqual(fulltext.pdf_links(page, "10.1007/JHEP08(2016)159"),
                         ["/content/pdf/10.1007%2FJHEP08%282016%29159.pdf"])


ATLAS_LIKE_PDF = """Text before.
Fig. 1. is referenced at a line start here.
\fTable 1: Summary of uncertainties for A0 , A2 at low (5–8 GeV)
for the yZ -integrated configuration.
Table 2: Summary of uncertainties for A1 , A3 at low (5–8 GeV)
for the yZ -integrated configuration.
Table 3: Summary of uncertainties for A5 , A6 at low (5–8 GeV)
for the yZ -integrated configuration.
\fFigure 1: Sketch of the Collins-Soper frame, in which the angles θCS
and φCS are defined.

Body text that continues the page.
FIG. 2. A second figure with roman TABLE I.
TABLE I. Old style.
"""


class Floats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name, "src")
        (self.src / "figs").mkdir(parents=True)
        (self.src / "figs" / "cs.pdf").write_bytes(b"%PDF")
        (self.src / "figs" / "b.png").write_bytes(b"png")
        (self.src / "main.tex").write_text(r"""\documentclass{article}
\graphicspath{{figs/}}
\begin{document}
\input{sec1}
%\begin{figure}\caption{commented out}\end{figure}
\include{tables.tex}
\input{../outside}
\end{document}
""")
        (self.src / "sec1.tex").write_text(r"""Text.
\begin{figure*}
\includegraphics[width=5cm]{cs}\includegraphics{b.png}\includegraphics{gone}
\caption{Sketch of the \CS frame, in which the angles $\theta_{CS}$ and $\phi_{CS}$ are defined.}
\begin{subfigure}\caption{panel caption}\end{subfigure}
\end{figure*}
""")
        (self.src / "tables.tex").write_text(r"""\begin{table}\caption[short]{Summary of uncertainties for $A_{1}$, $A_{3}$ at
low (5--8~GeV) for the \yz-integrated configuration.}\end{table}
\begin{table}\caption{Summary of uncertainties for $A_{0}$, $A_{2}$ at low (5--8~GeV) for the
\yz-integrated configuration.}\end{table}
\begin{table}\caption{A table only in the source.}\end{table}
""")
        Path(self.tmp.name, "outside.tex").write_text(r"\begin{figure}\caption{outside}\end{figure}")
        (self.src / "fig_standalone.tex").write_text(r"\documentclass{standalone}\begin{document}" + "x" * 5000)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pdf_captions_kinds_numbers_pages_and_extent(self):
        caps = fulltext.pdf_captions(ATLAS_LIKE_PDF)
        self.assertEqual([(k, n, p) for k, n, p, _, _ in caps],
                         [("Figure", "1", 1), ("Table", "1", 2), ("Table", "2", 2), ("Table", "3", 2), ("Figure", "1", 3),
                          ("Figure", "2", 3), ("Table", "I", 3)])
        self.assertEqual(caps[1][3], "Summary of uncertainties for A0 , A2 at low (5–8 GeV) for the yZ -integrated "
                                     "configuration.")
        self.assertEqual(caps[5][3], "A second figure with roman TABLE I.")
        self.assertEqual(caps[4][3], "Sketch of the Collins-Soper frame, in which the angles θCS and φCS are defined.")

    def test_tex_floats_follow_inputs_in_order_and_resolve_files(self):
        fl = fulltext.tex_floats(str(self.src))
        self.assertEqual([(f["kind"], f["file"], f["line"]) for f in fl],
                         [("Figure", "src/sec1.tex", 2), ("Table", "src/tables.tex", 1), ("Table", "src/tables.tex", 3),
                          ("Table", "src/tables.tex", 5)])
        self.assertEqual(fl[0]["caption"], r"Sketch of the \CS frame, in which the angles $\theta_{CS}$ and "
                                           r"$\phi_{CS}$ are defined.")
        self.assertEqual(fl[0]["files"], ["src/figs/cs.pdf", "src/figs/b.png", "gone (missing)"])
        self.assertEqual(fl[0]["env"], "figure*")
        self.assertEqual(fl[0]["includes"], [])

    def test_caption_tokens_drop_markup(self):
        self.assertEqual(fulltext.caption_tokens(r"$A_{0}$, $P_{0,4,8}$ at 5--8~GeV \ptz\ for"),
                         ["a0", "p0", "4", "8", "at", "5", "8", "gev", "for"])

    def test_similarity_uses_the_start_of_a_run_on_pdf_caption(self):
        cap = "Same as Figure 3 for muons."
        self.assertEqual(fulltext.similarity(cap + " " + "body text word " * 10, cap), 1.0)
        self.assertEqual(fulltext.similarity(cap, ""), 0.0)
        self.assertEqual(fulltext.similarity("nothing alike here", cap), 0.0)
        # figure labels inside the caption: 6 tokens matched, spread over 9 PDF tokens
        self.assertAlmostEqual(fulltext.similarity("Same as 10 20 30 Figure 3 for muons", cap), 12 / 15)
        # the same words scattered through a long caption score low
        scattered = "Same " + "x " * 15 + "as " + "y " * 15 + "Figure 3 for muons"
        self.assertLess(fulltext.similarity(scattered, cap), fulltext.MATCH)
        self.assertEqual(fulltext.caption_tokens(r"Mass \label{fig:m} see \cite{A:2020ab} Fig.~\ref{f}"),
                         ["mass", "see", "fig"])

    def test_floats_match_one_to_one_even_for_near_identical_captions(self):
        fl = fulltext.floats(ATLAS_LIKE_PDF, str(self.src))
        got = {(e["kind"], e["number"]): (e["pages"], e["tex"] and (e["tex"]["file"], e["tex"]["line"])) for e in fl}
        self.assertEqual(got[("Figure", "1")], ([3, 1], ("src/sec1.tex", 2)))
        self.assertEqual(got[("Table", "1")], ([2], ("src/tables.tex", 3)))
        self.assertEqual(got[("Table", "2")], ([2], ("src/tables.tex", 1)))
        self.assertEqual(got[("Table", "3")], ([2], None))
        self.assertEqual(got[("Figure", "2")], ([3], None))
        orphans = [e["tex"]["caption"] for e in fl if e["number"] is None]
        self.assertEqual(orphans, ["A table only in the source."])
        md = fulltext.render_floats("x", fl)
        self.assertIn("## Figure 1: PDF page 3, 1\nCaption: Sketch of the Collins-Soper frame", md)
        self.assertIn("Source: src/sec1.tex:2 (figure*)\nFiles: src/figs/cs.pdf, src/figs/b.png, gone (missing)", md)
        self.assertIn("## Table in the source without a PDF caption match\nSource: src/tables.tex:5 (table)\n"
                      "Source caption: A table only in the source.", md)

    def test_no_source_gives_pdf_captions_only(self):
        fl = fulltext.floats(ATLAS_LIKE_PDF, os.path.join(self.tmp.name, "nosrc"))
        self.assertEqual(len(fl), 6)
        self.assertTrue(all(e["tex"] is None for e in fl))

    def test_figure_renders_page_and_panels(self):
        d = Path(self.tmp.name)
        d.joinpath("text.txt").write_text(ATLAS_LIKE_PDF)
        d.joinpath("paper.pdf").write_bytes(b"%PDF")
        runs = []
        saved = fulltext.subprocess.run
        fulltext.subprocess.run = lambda cmd, check: runs.append(cmd)
        try:
            lines = fulltext.figure(str(d.parent), d.name, "1")
            with self.assertRaisesRegex(LookupError, "captions found: 1, 2"):
                fulltext.figure(str(d.parent), d.name, "7")
        finally:
            fulltext.subprocess.run = saved
        self.assertEqual(lines[1], f"page 3: {d}/figures/fig1-page3.png")
        self.assertEqual(lines[3], f"panel 1: {d}/figures/fig1-1.png (src/figs/cs.pdf)")
        self.assertEqual(lines[4], f"panel 2: {d}/figures/fig1-2.png (src/figs/b.png)")
        self.assertEqual(lines[5], "panel 3: gone (missing)")
        self.assertEqual(runs[0], ["pdftoppm", "-r", "120", "-f", "3", "-l", "3", "-singlefile", "-png",
                                   f"{d}/paper.pdf", f"{d}/figures/fig1-page3"])
        self.assertEqual(runs[1], ["pdftoppm", "-r", "150", "-singlefile", "-png", f"{d}/src/figs/cs.pdf",
                                   f"{d}/figures/fig1-1"])
        self.assertEqual(d.joinpath("figures", "fig1-2.png").read_bytes(), b"png")


    def test_figure_without_pdf_and_page_past_the_end_are_reported(self):
        d = Path(self.tmp.name)
        d.joinpath("text.txt").write_text(ATLAS_LIKE_PDF)
        with self.assertRaisesRegex(LookupError, "no .*paper.pdf: fetch the paper first"):
            fulltext.figure(str(d.parent), d.name, "1")
        d.joinpath("paper.pdf").write_bytes(b"%PDF")
        import subprocess
        saved = fulltext.subprocess.run

        def fail(cmd, check):
            raise subprocess.CalledProcessError(99, cmd)
        fulltext.subprocess.run = fail
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(fulltext.main(["page", str(d.parent), d.name, "999"]), 1)
        finally:
            fulltext.subprocess.run = saved
        self.assertIn("pdftoppm could not render page 999", out.getvalue())

    def test_eps_panels_use_safer_ghostscript(self):
        runs = []
        saved = fulltext.subprocess.run
        fulltext.subprocess.run = lambda cmd, check: runs.append(cmd)
        try:
            fulltext._png("a.eps", "out/f.png", 150)
        finally:
            fulltext.subprocess.run = saved
        self.assertEqual(runs[0][:4], ["gs", "-q", "-dSAFER", "-dBATCH"])


class FloatEdgeCases(unittest.TestCase):
    """LaTeX layouts and PDF text layouts seen in real papers."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name, "src")
        self.src.mkdir()
        for name in ("a.png", "b.png", "c.png"):
            (self.src / name).write_bytes(b"png")
        Path(self.tmp.name, "secret.png").write_bytes(b"png")

    def tearDown(self):
        self.tmp.cleanup()

    def tex(self, body, **files):
        (self.src / "main.tex").write_text("\\documentclass{article}\n\\begin{document}\n" + body + "\n\\end{document}\n")
        for name, text in files.items():
            (self.src / f"{name}.tex").write_text(text)
        return fulltext.tex_floats(str(self.src))

    def test_two_captions_in_one_float_get_their_own_panels(self):
        fl = self.tex(r"""\begin{figure}
\begin{minipage}{.5\textwidth}\includegraphics{a}\caption{Left figure of muons.}\end{minipage}
\begin{minipage}{.5\textwidth}\includegraphics{b}\caption{Right figure of electrons.}\end{minipage}
\includegraphics{c}
\end{figure}""")
        self.assertEqual([(f["caption"], f["files"]) for f in fl],
                         [("Left figure of muons.", ["src/a.png"]), ("Right figure of electrons.", ["src/b.png", "src/c.png"])])

    def test_subtable_and_subfigure_captions_are_not_the_float_caption(self):
        fl = self.tex(r"""\begin{table}\caption{Main yields.}
\begin{subtable}{.5\textwidth}\caption{Muons}\end{subtable}\end{table}
\begin{figure}\caption{Main figure.}\begin{subfigure}{1in}\includegraphics{a}\caption{Panel}\end{subfigure}
\end{figure}""")
        self.assertEqual([(f["caption"], f["files"]) for f in fl], [("Main yields.", []), ("Main figure.", ["src/a.png"])])

    def test_input_inside_a_float_and_tex_primitive_input_are_followed(self):
        fl = self.tex(r"""\input sec
\begin{table}\caption{Yields.}\input{rows}\end{table}""", sec=r"\begin{figure}\input{figs/f1}\end{figure}",
                      rows=r"Total & 0.0114 \\")
        (self.src / "figs").mkdir()
        (self.src / "figs" / "f1.tex").write_text(r"\includegraphics{a}\caption{From an input file.}")
        fl = fulltext.tex_floats(str(self.src))
        self.assertEqual([(f["caption"], f["files"], f["includes"]) for f in fl],
                         [("From an input file.", ["src/a.png"], ["src/figs/f1.tex"]), ("Yields.", [], ["src/rows.tex"])])

    def test_graphics_outside_the_source_are_not_used(self):
        fl = self.tex(r"\begin{figure}\includegraphics{../secret}\includegraphics{/etc/hostname}\caption{x}\end{figure}")
        self.assertEqual(fl[0]["files"], ["../secret (missing)", "/etc/hostname (missing)"])

    def test_escaped_percent_is_not_a_comment(self):
        fl = self.tex(r"\begin{table}\caption{Limits at 95\% CL. % a comment" + "\n" + r"on the mass.}\end{table}")
        self.assertEqual(fl[0]["caption"], r"Limits at 95\% CL. on the mass.")

    def test_caption_with_figure_labels_inside_still_matches(self):
        pdf = ("Figure 6: The distribution of the statistic\n0\n\n5.1.1\n\n−10\n−5\n0\n\n"
               "q = −2 ln(Ls+b /Lb ) under the hypotheses\nof µ = 0 and µ = 1 (see text).\n\nBody text.\n")
        caps = fulltext.pdf_captions(pdf)
        self.assertEqual(caps[0][3], "The distribution of the statistic 0")
        self.assertTrue(caps[0][4].endswith("of µ = 0 and µ = 1 (see text). Body text."))
        self.tex(r"\begin{figure}\caption{The distribution of the statistic $q = -2\ln(L_{s+b}/L_b)$ under the "
                 r"hypotheses of $\mu = 0$ and $\mu = 1$ (see text).}\end{figure}")
        fl = fulltext.floats(pdf, str(self.src))
        self.assertEqual((fl[0]["number"], fl[0]["tex"]["line"]), ("6", 3))

    def test_cms_topcaption_tables_are_captions(self):
        fl = self.tex(r"""\begin{table}\topcaption{Event yields in the signal region.}
\begin{subtable}{1in}\topcaption{Muons}\end{subtable}\end{table}""")
        self.assertEqual([f["caption"] for f in fl], ["Event yields in the signal region."])
        fl = fulltext.floats("Table 1: Event yields in the signal region.\n", str(self.src))
        self.assertEqual(fl[0]["tex"]["line"], 3)

    def test_a_body_sentence_repeating_a_caption_does_not_take_it(self):
        self.tex(r"""\begin{figure}\includegraphics{a}\caption{Leading-order Feynman diagrams for the signal.}\end{figure}
\begin{figure}\includegraphics{b}\caption{Display of a candidate event with two jets.}\end{figure}""")
        pdf = ("Figure 1: Leading-order Feynman diagrams for the signal.\n\nThe signal is produced as shown.\n"
               "Figure 2: Display of a candidate event with\n\n120\n\n"
               "two jets. The leading-order Feynman diagrams for the signal are discussed above.\n")
        fl = fulltext.floats(pdf, str(self.src))
        self.assertEqual([(e["number"], e["tex"]["files"]) for e in fl], [("1", ["src/a.png"]), ("2", ["src/b.png"])])

    def test_a_file_that_inputs_itself_is_read_once(self):
        fl = self.tex(r"\begin{figure}\input{me}\end{figure}", me=r"\includegraphics{a}\caption{Once.}\input{me}")
        self.assertEqual([(f["caption"], f["files"], f["includes"]) for f in fl], [("Once.", ["src/a.png"], ["src/me.tex"])])
        fl = self.tex(r"\input{loop}", loop=r"\begin{figure}\caption{In loop.}\input{loop}\end{figure}")
        self.assertEqual([f["caption"] for f in fl], ["In loop."])

    def test_fan_out_inputs_are_read_once_per_float(self):
        files = {f"f{i}": rf"\input{{f{i + 1}}}\input{{f{i + 1}}}" for i in range(12)}
        files["f12"] = r"\includegraphics{a}"
        fl = self.tex(r"\begin{figure}\input{f0}\input{f0}\caption{Fan.}\end{figure}", **files)
        self.assertEqual(fl[0]["files"], ["src/a.png"])
        self.assertEqual(fl[0]["includes"], [f"src/f{i}.tex" for i in range(13)])

    def test_match_text_stops_after_match_lines(self):
        pdf = "Figure 1: start\n" + "x\n" * 60
        self.assertEqual(len(fulltext.pdf_captions(pdf)[0][4].split()), fulltext.MATCH_LINES)

    def test_numbers_on_one_page_sort_numerically_and_html_text_has_no_pages(self):
        pdf = "Figure 10: ten\nFigure 9: nine\nFigure A.2: app\n"
        fl = fulltext.floats(pdf, str(self.src))
        self.assertEqual([e["number"] for e in fl], ["9", "10", "A.2"])
        fl = fulltext.floats(pdf, str(self.src), paged=False)
        self.assertEqual(fl[0]["pages"], [])
        self.assertIn("## Figure 9 (no PDF: page unknown)", fulltext.render_floats("x", fl))


if __name__ == "__main__":
    unittest.main()
