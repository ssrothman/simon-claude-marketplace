import contextlib
import io
import json
import os
import sys
import tarfile
import tempfile
import gzip
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "hep-sources" / "tools"))
import arxiv_text  # noqa: E402
import hepdata_table  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "hepdata_ins1466778_table12.json"

PAGE = """<html><head><style>p {x}</style><script>var a = "hidden";</script></head><body>
<nav>Navigation</nav><h2 class="ltx_title">2 Angular coefficients</h2>
<p class="ltx_p">The <math alttext="z" display="inline"><mi>z</mi></math>-axis is the external
   bisector &amp; more.</p><table><tr><td>A0</td><td>0.96</td></tr></table></body></html>"""


class ArxivText(unittest.TestCase):
    def test_html_to_text_keeps_visible_text_and_math_alttext(self):
        t = arxiv_text.html_to_text(PAGE)
        self.assertEqual(t, "2 Angular coefficients\nThe $z$ -axis is the external bisector & more.\n| A0 | 0.96\n")

    def test_coverage_flags_truncated_html(self):
        self.assertAlmostEqual(arxiv_text.coverage("a b", "a b c d"), 0.5)
        self.assertEqual(arxiv_text.coverage("a", ""), 0.0)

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
            kind, skipped = arxiv_text.unpack_source(body, dest)
            self.assertEqual((kind, sorted(skipped)), ("tar", sorted(["../escape.tex", "link.tex", outside])))
            self.assertEqual(sorted(os.listdir(dest)), ["figs", "main.tex"])
            self.assertEqual(sorted(os.listdir(d)), ["src"])

    def test_unpack_source_single_gzipped_tex(self):
        with tempfile.TemporaryDirectory() as d:
            kind, _ = arxiv_text.unpack_source(gzip.compress(b"\\documentclass{article}"), d)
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
    """arxiv_text.fetch with the network and pdftotext replaced."""

    FULL = "<html><body><p class='ltx_p'>" + " ".join(["word"] * 100) + "</p></body></html>"
    SHORT = "<html><body><p class='ltx_p'>" + " ".join(["word"] * 10) + "</p></body></html>"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.calls = []
        self.html, self.pdf_ok, self.has_pdftotext = self.FULL, True, True
        self.saved = (arxiv_text._get, arxiv_text.shutil.which, arxiv_text.subprocess.run)

        def get(url):
            self.calls.append(url)
            if "/html/" in url:
                return (200, self.html.encode(), "text/html") if self.html else (404, b"", "")
            if "/pdf/" in url:
                return (200, b"%PDF-1.4", "application/pdf") if self.pdf_ok else (404, b"", "")
            return 404, b"", ""

        def run(cmd, check):
            Path(cmd[-1]).write_text(" ".join(["word"] * 100))

        arxiv_text._get = get
        arxiv_text.shutil.which = lambda name: "/usr/bin/pdftotext" if self.has_pdftotext else None
        arxiv_text.subprocess.run = run

    def tearDown(self):
        arxiv_text._get, arxiv_text.shutil.which, arxiv_text.subprocess.run = self.saved
        self.tmp.cleanup()

    def fetch(self, aid="1606.00689v2"):
        return arxiv_text.fetch(self.tmp.name, aid)

    def test_pdf_text_with_complete_html(self):
        st = self.fetch()
        self.assertEqual(st, ["ok", "text.txt from PDF", "html.txt 100% of the PDF's words"])
        self.assertEqual(Path(self.tmp.name, "1606.00689", "text.source").read_text(), "pdf\n")

    def test_truncated_html_is_flagged(self):
        self.html = self.SHORT
        self.assertEqual(self.fetch()[2], "html.txt 10% of the PDF's words (INCOMPLETE: use text.txt)")

    def test_html_only_is_not_ok_and_is_redone_from_the_pdf_later(self):
        self.html, self.has_pdftotext = self.SHORT, False
        self.assertEqual(self.fetch()[0], "html-only")
        self.has_pdftotext = True
        self.assertEqual(self.fetch(), ["ok", "text.txt from PDF", "html.txt 10% of the PDF's words (INCOMPLETE: use text.txt)"])
        self.calls.clear()
        self.assertEqual(self.fetch()[:2], ["ok", "text.txt kept"])
        self.assertEqual(self.calls, [])

    def test_non_latexml_html_is_ignored_and_no_text_is_reported(self):
        self.html = "<html><body>" + " ".join(["word"] * 100) + "</body></html>"
        self.pdf_ok = False
        self.assertEqual(self.fetch(), ["no-text", "PDF HTTP 404"])
        self.assertFalse(Path(self.tmp.name, "1606.00689", "html.txt").exists())

    def test_corrupt_pdf_is_removed_and_refetched(self):
        import subprocess

        def bad(cmd, check):
            raise subprocess.CalledProcessError(1, cmd)
        arxiv_text.subprocess.run = bad
        self.html = ""
        self.assertEqual(self.fetch(), ["no-text", "pdftotext failed (paper.pdf removed)"])
        self.assertFalse(Path(self.tmp.name, "1606.00689", "paper.pdf").exists())
        arxiv_text.subprocess.run = self.saved[2]
        self.calls.clear()
        arxiv_text.subprocess.run = lambda cmd, check: Path(cmd[-1]).write_text("word")
        self.assertEqual(self.fetch()[:2], ["ok", "text.txt from PDF"])
        self.assertIn("https://arxiv.org/pdf/1606.00689v2", self.calls)

    def test_network_errors_become_a_status_not_an_exception(self):
        import urllib.error
        arxiv_text._get = self.saved[0]
        real = arxiv_text.urllib.request.urlopen
        arxiv_text.urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("down"))
        try:
            self.assertEqual(arxiv_text._get("https://arxiv.org/html/x")[0], 0)
        finally:
            arxiv_text.urllib.request.urlopen = real

    def test_old_style_id_cache_name_and_main_exit_status(self):
        self.assertEqual(arxiv_text.cache_dir_name("hep-ph/9705404v3"), "hep-ph_9705404")
        self.pdf_ok, self.html = False, ""
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(arxiv_text.main([self.tmp.name, "hep-ph/9705404"]), 1)
            self.pdf_ok = True
            self.assertEqual(arxiv_text.main([self.tmp.name, "1606.00689"]), 0)


if __name__ == "__main__":
    unittest.main()
