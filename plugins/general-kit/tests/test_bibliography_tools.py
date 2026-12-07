import contextlib
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills", "bibliography", "tools"))
import bibcheck as bc  # noqa: E402

COLLINS = {"id": "recid:1", "key": "Collins:1977iv", "title": "Angular Distribution of Dileptons in High-Energy Hadron Collisions",
           "surname": "collins", "year": 1977, "doi": "10.1103/physrevd.16.2219", "eprint": ""}
LAM = {"id": "recid:2", "key": "Lam:1980uc", "title": "A Parton Model Relation Sans QCD Modifications in Lepton Pair Productions",
       "surname": "lam", "year": 1980, "doi": "10.1103/physrevd.21.2712", "eprint": ""}
ZCOEF = {"id": "recid:3", "key": "ATLAS:2016rnf",
         "title": "Measurement of the angular coefficients in $Z$-boson events using electron and muon pairs from data taken at $\\sqrt{s}=8$ TeV with the ATLAS detector",
         "surname": "aad", "year": 2016, "doi": "10.1007/jhep08(2016)159", "eprint": "1606.00689"}
TT78 = {"id": "recid:4", "key": "ATLAS:2014nxi", "title": "Measurement of the $t\\bar{t}$ production cross-section using $e\\mu$ events with b-tagged jets in pp collisions at $\\sqrt{s}$=7 and 8 TeV with the ATLAS detector",
        "surname": "aad", "year": 2014, "doi": "10.1140/epjc/s10052-014-3109-7", "eprint": "1406.5375"}
BIBTEX = {
    "recid:1": '@article{Collins:1977iv,\n    author = "Collins, John C. and Soper, Davison E.",\n    title = "{Angular Distribution of Dileptons in High-Energy Hadron Collisions}",\n    doi = "10.1103/PhysRevD.16.2219",\n    year = "1977"\n}',
    "recid:3": '@article{ATLAS:2016rnf,\n    author = "Aad, Georges and others",\n    title = "{Measurement of the angular coefficients in $Z$-boson events using electron and muon pairs from data taken at $\\sqrt{s}=8$ TeV with the ATLAS detector}",\n    eprint = "1606.00689",\n    archivePrefix = "arXiv",\n    doi = "10.1007/JHEP08(2016)159",\n    year = "2016"\n}',
    "recid:4": '@article{ATLAS:2014nxi,\n    author = "Aad, Georges and others",\n    title = "{Measurement of the $t\\bar{t}$ production cross-section using $e\\mu$ events with b-tagged jets in pp collisions at $\\sqrt{s}$=7 and 8 TeV with the ATLAS detector}",\n    eprint = "1406.5375",\n    year = "2014"\n}',
}
ZTITLE = BIBTEX["recid:3"].split("title = ")[1].split(",\n")[0]


def read(path):
    with open(path) as f:
        return f.read()


def fake_provider(records=(COLLINS, LAM, ZCOEF, TT78), fail=()):
    p = types.SimpleNamespace(NAME="INSPIRE", calls=[])

    def lookup(kind, value):
        p.calls.append(("lookup", kind, value))
        if fail is True or kind in fail:
            raise RuntimeError("INSPIRE unreachable for test")
        field = {"texkey": "key", "eprint": "eprint", "doi": "doi"}[kind]
        hits = [r for r in records if r[field] and r[field].lower() == value.lower()]
        return hits[0] if len(hits) == 1 else None

    def search(title, surname, year):
        p.calls.append(("search", title))
        return [r for r in records if bc.identity({"title": title, "surname": surname, "year": year}, r)[0] == bc.SAME]

    p.lookup, p.search = lookup, search
    p.bibtex = lambda r: BIBTEX.get(r["id"], "")
    p.key_ok = lambda k: bool(re.fullmatch(r"[^\s:]+:\d{4}[a-z]{2,3}", k))
    return p


class Parse(unittest.TestCase):
    def test_fields_braces_quotes_concatenation_and_skipped_blocks(self):
        text = ('@string{jhep = "JHEP"}\n@comment{ignored}\n'
                '@Article{a:2020ab,\n  title = {A {Nested} "quoted" title},\n  journal = jhep,\n'
                '  note = "x" # {y},\n  author = "B. {\\"o}rn and C. D",\n}\n'
                '@misc(b, title = "T", year = 2001)\n')
        es = bc.parse_bib(text)
        self.assertEqual([e.key for e in es], ["a:2020ab", "b"])
        a = es[0]
        self.assertEqual(a.type, "article")
        self.assertEqual(a.get("title"), 'A {Nested} "quoted" title')
        self.assertEqual(a.get("journal"), "jhep")
        self.assertEqual(a.get("note"), "xy")
        self.assertEqual(a.get("author"), 'B. {\\"o}rn and C. D')
        self.assertEqual(es[1].get("year"), "2001")
        self.assertEqual(text[a.start:a.end], a.text)
        self.assertEqual(a.raw("title"), '{A {Nested} "quoted" title}')
        self.assertEqual(a.raw("note"), '"x" # {y}')
        self.assertEqual(es[1].raw("year"), "2001")
        self.assertEqual(a.problems, [])

    def test_repeated_field_and_broken_entry_are_problems_and_the_next_entry_survives(self):
        es = bc.parse_bib('@article{a, title = "x", title = "y"}\n@article{b, title = "x" year = "1"}\n@article{c, title = "z"}\n')
        self.assertEqual([e.key for e in es], ["a", "b", "c"])
        self.assertIn("field title repeated", es[0].problems)
        self.assertTrue(es[1].problems and es[1].problems[0].startswith("cannot parse"))
        self.assertEqual(es[2].get("title"), "z")

    def test_fix_lines_directly_above_an_entry(self):
        es = bc.parse_bib('% fix: title: math restored from arXiv\n%fix: Year: published 2023\n@article{a, title = "x"}\n'
                          '% fix: title: not for b\n\n@article{b, title = "y"}\n')
        self.assertEqual(es[0].fixes, {"title", "year"})
        self.assertEqual(es[1].fixes, set())

    def test_normalisation(self):
        self.assertEqual(bc.norm_doi("https://doi.org/10.1007/JHEP08(2016)159"), "10.1007/jhep08(2016)159")
        self.assertEqual(bc.norm_doi("doi:10.1/X"), "10.1/x")
        self.assertEqual(bc.norm_eprint("arXiv:1606.00689v3"), "1606.00689")
        self.assertEqual(bc.norm_eprint("hep-ph/9905221v1"), "hep-ph/9905221")
        self.assertEqual(bc.first_surname("Collins, John C. and Soper, D."), "collins")
        self.assertEqual(bc.first_surname("John C. Collins and D. Soper"), "collins")
        self.assertEqual(bc.first_surname("{\\\"O}zt{\\\"u}rk, A."), "ozturk")
        self.assertEqual(bc.first_surname("H{\\\"o}che, S."), "hoche")
        self.assertEqual(bc.first_surname("CMS Collaboration"), "")
        self.assertEqual(bc.year_of("Oct 1977"), 1977)
        e = bc.parse_bib("@article{a, date = {1977-10-01}, title = {T}}")[0]
        self.assertEqual(bc.entry_identity(e)["year"], 1977)
        self.assertEqual(bc.title_tokens("in<mml:math><mml:mi>p</mml:mi></mml:math> &amp; W±Z"), ["p", "w", "pm", "z"])


class Identity(unittest.TestCase):
    T = "Angular distribution of dileptons in high-energy hadron collisions"

    def v(self, title, record=COLLINS, surname="collins", year=1977):
        return bc.identity({"title": title, "surname": surname, "year": year}, record)[0]

    def test_same_needs_the_same_words_but_one_that_is_no_number(self):
        self.assertEqual(self.v(self.T), bc.SAME)
        self.assertEqual(self.v("{Angular Distribution of Dileptons in {High-Energy} Hadron Collisions}"), bc.SAME)
        self.assertEqual(self.v("Angular distribution of the dileptons in high-energy hadron collisions"), bc.SAME)
        self.assertEqual(self.v("Angular distribution of dileptons in high-energy hadron collisions revisited"), bc.SAME)
        self.assertEqual(self.v("Angular distribution of dileptons in high-energy hadron collisions at 13 TeV"), bc.UNSURE)
        self.assertEqual(self.v("Angular distribution of dileptons in high-energy hadron collisions 13"), bc.UNSURE)
        self.assertEqual(self.v("Polar angular distribution of dileptons in high-energy hadron collisions revisited"), bc.UNSURE)
        rec = dict(ZCOEF, title="Measurement of the angular coefficients in Z-boson events using electron and muon pairs "
                                "from data taken at √s=8 TeV with the ATLAS detector")
        self.assertEqual(self.v(ZCOEF["title"], rec, "aad", 2016), bc.SAME)

    def test_sibling_papers_and_short_titles_are_unsure(self):
        self.assertEqual(self.v(TT78["title"].replace("7 and 8", "13"), TT78, "aad", 2016), bc.UNSURE)
        self.assertEqual(self.v("Measurement of the angular coefficients in Z-boson events at 8 TeV", ZCOEF, "aad", 2016), bc.UNSURE)
        self.assertEqual(self.v(self.T.replace("dileptons", "dimuons")), bc.UNSURE)

    def test_spelling_differences_between_sources_are_the_same_work(self):
        t = "Measurement of $WZ$ production in $pp$ collisions at $\\sqrt{s}$ = 13TeV with $\\mu^+\\mu^-$ final states"
        variants = ['Measurement of W Z production in <mml:math xmlns:mml="m"><mml:mi>p</mml:mi><mml:mi>p</mml:mi></mml:math> '
                    'collisions at sqrt(s) = 13 TeV with mu+mu- final states',
                    "Measurement of WZ production in pp collisions at s = 13 TeV with \u03bc+\u03bc\u2212 final states"]
        for rt in variants:
            self.assertEqual(self.v(t, dict(COLLINS, title=rt), year=1977), bc.SAME, rt)
        # Greek letters, ± and ∓ tell particles apart
        for a, b in (("\u03c4e", "\u03c4\u03bc"), ("\\Xi_c", "\\Lambda_c"), ("\u03a9b", "\u039eb"), ("$D^{*+}D^{*-}$", "D*\u00b1D\u2213"), ("e", "\\mu")):
            self.assertEqual(self.v(f"Search for B0 to K {a} decays", dict(COLLINS, title=f"Search for B0 to K {b} decays")), bc.UNSURE, (a, b))
        self.assertEqual(self.v("Search for $B^0\\to K^{*0}\\tau\\mu$", dict(COLLINS, title="Search for B0→K*0τμ")), bc.SAME)
        self.assertEqual(self.v("Study of $\\Lambda_b$ decays", dict(COLLINS, title="Study of Λb decays")), bc.SAME)
        self.assertEqual(self.v("$Z\\rightarrow ee$ decays at $\\sqrt{s}$ = 13 TeV",
                                dict(COLLINS, title="Z rightarrow ee decays at sqrt(s) = 13 TeV")), bc.SAME)
        self.assertEqual(self.v("Search for $4\\ell$ final states", dict(COLLINS, title="Search for 4l final states")), bc.SAME)
        # the one word allowed to differ is a real word, never a symbol, a short token or a number
        base = "Search for B to K decays in jets"
        for extra in ("tau", "bb", "2016", "$K^*$"):
            rt = base.replace("K", extra) if extra.startswith("$") else base + " " + extra
            self.assertEqual(self.v(base, dict(COLLINS, title=rt)), bc.UNSURE, extra)
        self.assertEqual(self.v(base, dict(COLLINS, title=base + " revisited")), bc.SAME)
        mml = "".join(f"<mml:mi>{c}</mml:mi>" for c in "ttbb")
        self.assertEqual(self.v("Measurement of ttbb production", dict(COLLINS, title=f"Measurement of <mml:math>{mml}</mml:math> production")), bc.SAME)
        # a joined word is not a free pass for a real difference
        self.assertEqual(self.v(t, dict(COLLINS, title=variants[0].replace("13 TeV", "8 TeV")), year=1977), bc.UNSURE)
        self.assertEqual(self.v(t, dict(COLLINS, title=variants[0].replace("W Z", "W W")), year=1977), bc.UNSURE)

    def test_collaboration_first_authors_are_no_author(self):
        rec = bc._crossref_record({"DOI": "10.1/x", "title": ["T"], "author": [{"family": "CMS Collaboration"}], "issued": {"date-parts": [[2020]]}})
        self.assertEqual(rec["surname"], "")
        rec = bc._crossref_record({"DOI": "10.1/x", "title": ["T"], "author": [{"name": "The ATLAS Collaboration"}]})
        self.assertEqual(rec["surname"], "")
        rec = bc._crossref_record({"DOI": "10.1/x", "title": ["T"], "author": [{"family": "Höche", "given": "S."}]})
        self.assertEqual(rec["surname"], "hoche")
        saved = bc._get
        atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1504.03512v2</id><title>T</title>'
                '<published>2015-04-13</published>{}</entry></feed>')
        try:
            for names, want in ((["CMS"], ""), (["CDF Collaboration"], ""), (["The CDF", "D0 Collaborations"], ""),
                                (["Tevatron Electroweak Working Group", "CDF and D0 Collaborations"], ""),
                                (["Vardan Khachatryan", "Albert Tumasyan"], "khachatryan")):
                xml = "".join(f"<author><name>{n}</name></author>" for n in names)
                bc._get = lambda url, accept=None, x=xml: (200, atom.format(x).encode())
                self.assertEqual(bc.arxiv_record("1504.03512")["surname"], want, names)
        finally:
            bc._get = saved

    def test_errata_are_never_the_original(self):
        self.assertEqual(self.v("Erratum: " + self.T), bc.DIFFERENT)
        self.assertEqual(self.v(self.T, dict(COLLINS, title="Publisher's Note: " + self.T)), bc.DIFFERENT)
        self.assertEqual(self.v("Erratum: " + self.T, dict(COLLINS, title="Erratum: " + self.T)), bc.SAME)

    def test_different_and_author_year(self):
        self.assertEqual(self.v(self.T, LAM), bc.DIFFERENT)
        self.assertEqual(self.v(self.T, surname="lam"), bc.UNSURE)
        self.assertEqual(self.v("Angular distribution of dileptons at the LHC in pp collisions", surname="lam", year=2016), bc.DIFFERENT)
        self.assertEqual(self.v("Angular distribution of dileptons at the LHC in pp collisions", surname="collins", year=1977), bc.UNSURE)
        self.assertEqual(self.v("Angular distribution of muons in collisions of hadrons at the LHC", LAM, surname=""), bc.DIFFERENT)
        # a short record title contained in a much longer entry title: unsure, not different
        self.assertEqual(self.v(self.T + " with polarized beams and target nucleons measured", dict(COLLINS, title="Angular distribution of dileptons"), surname=""), bc.UNSURE)
        self.assertEqual(self.v(self.T, year=1979), bc.SAME)
        self.assertEqual(self.v(self.T, year=1980), bc.UNSURE)
        self.assertEqual(self.v(self.T, surname=""), bc.SAME)
        self.assertEqual(self.v(""), bc.UNSURE)


class Network(unittest.TestCase):
    def test_failed_responses_are_not_cached(self):
        import urllib.request
        calls = []

        class Resp:
            status = 200

            def read(self):
                return b"ok"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def urlopen(req, timeout):
            calls.append(req.full_url)
            if len(calls) == 1:
                raise OSError("down")
            return Resp()
        saved = (urllib.request.urlopen, dict(bc.PAUSE), bc.DEFAULT_PAUSE)
        urllib.request.urlopen, bc.DEFAULT_PAUSE = urlopen, 0
        try:
            self.assertEqual(bc._get("https://example.invalid/x")[0], 0)
            self.assertEqual(bc._get("https://example.invalid/x"), (200, b"ok"))
            self.assertEqual(bc._get("https://example.invalid/x"), (200, b"ok"))
            self.assertEqual(len(calls), 2)
        finally:
            urllib.request.urlopen, bc.DEFAULT_PAUSE = saved[0], saved[2]
            bc._cache.pop(("https://example.invalid/x", None), None)


class Runner:
    def setUp(self):
        self.net = []
        self.saved = {n: getattr(bc, n) for n in ("arxiv_record", "crossref_record", "doi_registered", "arxiv_search",
                                                  "crossref_search", "doi_bibtex", "load_provider")}
        self.arxiv, self.crossref, self.registered, self.bibtex = {}, {}, {}, {}
        self.arxiv_hits, self.crossref_hits, self.down = [], [], set()
        self.provider = None

        def net(src, value, result):
            self.net.append((src, value))
            if src.split("-")[0] in self.down:
                raise bc.Unreachable(f"{src} unreachable (HTTP 503)")
            return result

        bc.arxiv_record = lambda e: net("arxiv", e, self.arxiv.get(bc.norm_eprint(e)))
        bc.crossref_record = lambda d: net("crossref", d, self.crossref.get(bc.norm_doi(d)))
        bc.doi_registered = lambda d: self.registered.get(bc.norm_doi(d), False)

        def asearch(t, s):
            net("arxiv-search", t, None)
            yield from self.arxiv_hits
        bc.arxiv_search = asearch
        bc.crossref_search = lambda t, s: net("crossref-search", t, self.crossref_hits)
        bc.doi_bibtex = lambda d: net("doi", d, self.bibtex.get(bc.norm_doi(d), ""))
        bc.load_provider = lambda path: self.provider

    def tearDown(self):
        for n, f in self.saved.items():
            setattr(bc, n, f)

    def run_check(self, bib, tex=None, extra=(), d=None, today=datetime.date(2026, 12, 7)):
        if d is None:
            d = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, d)
            with open(os.path.join(d, "refs.bib"), "w") as f:
                f.write(bib)
            for name, text in (tex or {}).items():
                os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
        argv = ["check", os.path.join(d, "refs.bib")] + (["--tex", os.path.join(d, "main.tex")] if tex else []) + list(extra)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = bc.main(argv, today=today)
        patch = os.path.join(d, "refs.bib.patch")
        self.last_out = out.getvalue()
        return code, out.getvalue(), (read(patch) if os.path.exists(patch) else ""), d

    def apply(self, patch, d):
        out = self.last_out.splitlines()[-1]
        self.assertTrue(out.startswith(f"apply with: cd {d} && patch -p0 < "), out)
        subprocess.run(["patch", "-s", "-p0"], input=patch, text=True, cwd=d, check=True)
        return read(os.path.join(d, "refs.bib"))


class Offline(Runner, unittest.TestCase):
    def test_duplicates_by_key_doi_eprint_and_title(self):
        bib = ('@article{a, title="One", doi="10.1/X", eprint="1"}\n@article{b, title="Two", doi="https://doi.org/10.1/x"}\n'
               '@article{c, title="Three", eprint="arXiv:1v2", archivePrefix="arXiv"}\n@article{a, title="Four", doi="10.9/z"}\n'
               '@article{d, title="{T}he One!", doi="10.5/q"}\n')
        code, out, patch, _ = self.run_check(bib)
        self.assertEqual((code, patch), (1, ""))
        self.assertIn("ERROR    a: same doi as b", out)
        self.assertIn("ERROR    a: same eprint as c", out)
        self.assertIn("ERROR    a: same key as a", out)
        self.assertIn("WARN     a: same title as d", out)
        self.assertIn("WARN     c: eprint arXiv:1v2 has a version suffix", out)
        self.assertIn("WARN     a: eprint without archivePrefix/eprinttype", out)
        self.assertNotIn("c: eprint without", out)
        self.assertIn("WARN     b: doi https://doi.org/10.1/x is written as a URL", out)
        self.assertNotIn("a: doi", out)

    def test_markup_and_empty_author_warnings(self):
        bib = ('@article{m, title={Search in<mml:math xmlns:mml="x"><mml:mi>p</mml:mi></mml:math>}, author={Aad, G. and }, doi="10.1/m"}\n'
               '@article{n, title={$p_T < 5$ and $m>3$}, author={Aad, G. and Abbott, B.}, doi="10.1/n"}\n'
               '@article{o, title={T}, author={and Aad, G.}, doi="10.1/o"}\n')
        _, out, _, _ = self.run_check(bib)
        self.assertIn("WARN     m: the title contains markup tags", out)
        self.assertIn("WARN     m: the author list contains an empty name", out)
        self.assertIn("WARN     o: the author list contains an empty name", out)
        self.assertNotIn("n: the", out)

    def test_cited_and_unused_keys_through_inputs_capitals_multicites_and_comments(self):
        bib = "".join(f'@article{{{k}, title="{k}", doi="10.1/{k}"}}\n' for k in "abcdefgu")
        tex = {"main.tex": "\\input{sec/one}\n\\cite[p.~3]{a}% \\cite{u}\n\\Citet{b}\\Textcite*{c}\n",
               "sec/one.tex": "\\autocites[e.g.][12]{d}[3]{e, missing}(post){f}\n\\input{sec/two}\n",
               "sec/two.tex": "\\parencites{g}\\citestyle{numeric}\n"}
        code, out, _, _ = self.run_check(bib, tex)
        self.assertEqual(code, 1)
        self.assertIn("ERROR    missing: cited but not defined", out)
        self.assertIn("WARN     u: never cited", out)
        self.assertNotIn("numeric", out)
        for k in "abcdefg":
            self.assertNotIn(f" {k}: never cited", out)
        code, out, _, _ = self.run_check(bib, {"main.tex": "\\cite{a}\\nocite{*}"})
        self.assertEqual(code, 0)
        self.assertNotIn("never cited", out)

    def test_rename_cites(self):
        t = "\\cite[see][p.~2]{a, b}\\Citet*{b}\\nocite{c}\\cites{a}[5]{d}% \\cite{a}"
        self.assertEqual(bc.rename_cites(t, {"a": "x", "b": "x"}),
                         "\\cite[see][p.~2]{x}\\Citet*{x}\\nocite{c}\\cites{x}[5]{d}% \\cite{x}")
        self.assertEqual(bc.cited_keys(t), ["a", "b", "b", "c", "a", "d"])
        self.assertEqual(bc.rename_cites("\\cite{p, q}\\cite{a}", {"a": "x"}), "\\cite{p, q}\\cite{x}")

    def test_clean_bibliography_exits_zero_and_writes_no_patch(self):
        code, out, patch, d = self.run_check('@article{a, title="A", doi="10.1/a"}\n', {"main.tex": "\\cite{a}"})
        self.assertEqual((code, patch), (0, ""))
        self.assertIn("patch=none", out)
        self.assertFalse(os.path.exists(os.path.join(d, "refs.bib.search-ledger.json")))


class SetFields(unittest.TestCase):
    def test_replaces_whatever_the_delimiters_and_adds_the_rest(self):
        cases = ['@article{a,\n    title = "T",\n    year = 2022\n}',
                 '@article{a, title = {T}, year = {{2022}},}',
                 '@article{a, title={T}, journal = {Phys.\\ Rev.\\ {D}}, year="2022"}']
        for t in cases:
            out = bc.set_fields(t, {"year": '"2023"', "doi": '"10.1/x"', "Journal": '"JHEP"'})
            e = bc.parse_bib(out)[0]
            self.assertEqual((e.get("year"), e.get("doi"), e.get("title"), e.get("journal")), ("2023", "10.1/x", "T", "JHEP"), t)
            self.assertEqual((e.problems, e.end), ([], len(out)), out)
        out = bc.set_fields('@article{a, title = {T}, year = {2022}}', {"title": '"A much longer title"', "year": '"2023"'})
        self.assertEqual(out, '@article{a, title = "A much longer title", year = "2023"}')
        self.assertEqual(bc.delimit('a"b'), '{a"b}')
        self.assertEqual(bc.delimit('ab'), '"ab"')


class Online(Runner, unittest.TestCase):
    BIB = ('@article{smith2016,\n    author = "Aad, Georges and others",\n'
           '    title = "{Measurement of the angular coefficients in Z-boson events at 8 TeV}",\n    eprint = "1606.00689",\n'
           '    year = "2016"\n}\n\n'
           '@article{Collins:1977iv,\n    author = "Collins, John C. and Soper, Davison E.",\n'
           '    title = "{Angular Distribution of Dileptons in High-Energy Hadron Collisions}",\n'
           '    doi = "10.1103/PhysRevD.21.2712",\n    year = "1977"\n}\n\n'
           '@misc{zdup,\n    author = "ATLAS Collaboration",\n    title = "Measurement of the angular coefficients in Z-boson events",\n'
           '    eprint = "1606.00689v1",\n    year = "2016"\n}\n')
    TEX = {"main.tex": "\\cite{smith2016,zdup} and \\Cite{Collins:1977iv}\n"}

    def test_provider_needs_the_same_work_or_an_accept_and_never_fixes_a_wrong_doi(self):
        self.provider = fake_provider()
        code, out, patch, d = self.run_check(self.BIB, self.TEX, ["--online"])
        self.assertEqual(code, 1)
        self.assertIn("ERROR    Collins:1977iv: doi 10.1103/PhysRevD.21.2712 belongs to a different work: 'A Parton", out)
        self.assertIn("appears to be Collins:1977iv", out)
        self.assertIn("WARN     smith2016: INSPIRE eprint record", out)
        self.assertIn("rerun with --accept smith2016=recid:3 if it is", out)
        self.assertNotIn("PROPOSE", out)
        self.assertEqual(patch, "")
        code, out, patch, d = self.run_check(self.BIB, self.TEX, ["--online", "--accept", "smith2016=recid:3", "--accept", "zdup=recid:3"])
        self.assertIn("PROPOSE  smith2016: replaced by the verbatim INSPIRE entry ATLAS:2016rnf", out)
        self.assertIn("PROPOSE  zdup: merged into ATLAS:2016rnf (same work: 10.1007/jhep08(2016)159, 1606.00689, recid:3)", out)
        new = self.apply(patch, d)
        es = bc.parse_bib(new)
        self.assertEqual([e.key for e in es], ["ATLAS:2016rnf", "Collins:1977iv"])
        self.assertEqual(es[0].text, BIBTEX["recid:3"])
        self.assertIn("PhysRevD.21.2712", es[1].text)
        self.assertNotIn("\n\n\n", new)
        self.assertTrue(new.endswith("}\n"))
        self.assertEqual(read(os.path.join(d, "main.tex")), "\\cite{ATLAS:2016rnf} and \\Cite{Collins:1977iv}\n")
        self.assertEqual(self.net, [])

    def test_accept_applies_only_to_the_named_entry(self):
        self.provider = fake_provider()
        bib = ('@article{s1, author = "Aad, G.", title = "{Measurement of the angular coefficients in Z-boson events at 8 TeV}", '
               'eprint = "1606.00689", archivePrefix = "arXiv", year = "2016"}\n\n'
               '@article{s2, author = "Collins, J.", title = "{Angular distribution of dileptons}", doi = "10.1103/PhysRevD.16.2219", year = "1977"}\n')
        # s2's record is recid:1: an id accepted for another entry, or another id for this entry, accepts nothing
        _, out, patch, _ = self.run_check(bib, None, ["--online", "--accept", "s1=recid:3", "--accept", "s2=recid:3",
                                                      "--accept", "s1=recid:1"])
        self.assertIn("PROPOSE  s1: replaced by the verbatim INSPIRE entry ATLAS:2016rnf", out)
        self.assertIn("WARN     s2: INSPIRE doi record", out)
        self.assertNotIn("PROPOSE  s2", out)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_check(bib, None, ["--online", "--accept", "s1"])

    def test_an_unsure_search_candidate_is_shown_retried_and_acceptable(self):
        bib = ('@article{z, author = "Khachatryan, V.", title = "{Angular coefficients of Z bosons in pp collisions}", '
               'doi = "10.1/z", journal = "PLB", year = "2015"}\n')
        self.crossref["10.1/z"] = {"id": "doi:z", "title": "Angular coefficients of Z bosons in pp collisions", "surname": "khachatryan",
                                   "year": 2015, "doi": "10.1/z", "type": "journal-article"}
        self.arxiv_hits = [{"id": "arXiv:1504.03512", "title": "Angular coefficients of Z bosons produced in pp collisions at 8 TeV",
                            "surname": "", "year": 2015, "eprint": "1504.03512", "primary": "hep-ex"}]
        code, out, patch, d = self.run_check(bib, None, ["--discover"])
        self.assertIn("WARN     z: eprint search candidate arXiv:1504.03512", out)
        self.assertIn("rerun with --accept z=arXiv:1504.03512 if it is", out)
        self.assertNotIn("found nothing", out)
        self.assertEqual(patch, "")
        ledger = json.loads(read(os.path.join(d, "refs.bib.search-ledger.json")))["entries"]
        self.assertEqual(ledger["z"]["searches"][0]["result"], "unsure arXiv:1504.03512")
        # the accepted candidate is taken even when another unsure candidate now comes first
        self.arxiv_hits.insert(0, dict(self.arxiv_hits[0], id="arXiv:1504.00001", eprint="1504.00001"))
        _, out, patch, _ = self.run_check(None, None, ["--discover", "--accept", "z=arXiv:1504.03512"], d=d)
        self.assertNotIn("skipped", out)
        self.assertIn("candidate arXiv:1504.03512 'Angular coefficients of Z bosons produced in pp collisions at 8 TeV' (? 2015) "
                      "accepted as this work by hand", out)
        self.assertIn('eprint = "1504.03512"', patch)
        _, out, patch, _ = self.run_check(None, None, ["--discover", "--accept", "z=arXiv:1504.99999", "--ledger",
                                                       os.path.join(d, "fresh.json")], d=d)
        self.assertIn("WARN     z: eprint search candidate arXiv:1504.00001", out)
        self.assertEqual(patch, "")

    def test_a_merged_entry_takes_its_fix_lines_along(self):
        self.provider = fake_provider()
        bib = ('@article{Collins:1977iv, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", year = "1977"}\n\n'
               '% fix: title: shortened by hand\n'
               '@article{cs2, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1103/PhysRevD.16.2219", year = "1977"}\n\n'
               '@article{Lam:1980uc, author = "Lam, C. S.", title = "{' + LAM["title"] + '}", year = "1980"}\n')
        _, out, patch, d = self.run_check(bib, None, ["--online"])
        new = self.apply(patch, d)
        self.assertNotIn("% fix", new)
        self.assertEqual([e.key for e in bc.parse_bib(new)], ["Collins:1977iv", "Lam:1980uc"])
        self.assertEqual(bc.parse_bib(new)[1].fixes, set())

    def test_a_sibling_paper_identifier_is_not_proposed(self):
        self.provider = fake_provider()
        bib = ('@article{tt13,\n author = "Aad, Georges and others",\n title = "{' + TT78["title"].replace("7 and 8", "13")
               + '}",\n eprint = "1406.5375",\n archivePrefix = "arXiv",\n year = "2016"\n}\n')
        code, out, patch, _ = self.run_check(bib, {"main.tex": "at 13 TeV~\\cite{tt13}"}, ["--online"])
        self.assertIn("WARN     tt13: INSPIRE eprint record", out)
        self.assertIn("only in the entry: 13; only in the record: 7", out)
        self.assertEqual(patch, "")
        self.assertNotIn("PROPOSE", out)

    def test_two_works_sharing_a_key_are_never_merged_or_deleted(self):
        self.provider = fake_provider()
        bib = ('@article{Smith:2020ab, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1103/PhysRevD.16.2219", year = "1977"}\n\n'
               '@article{Smith:2020ab, author = "Lam, C. S.", title = "{' + LAM["title"] + '}", doi = "10.1103/PhysRevD.21.2712", year = "1980"}\n')
        code, out, patch, _ = self.run_check(bib, None, ["--online"])
        self.assertIn("ERROR    Smith:2020ab: same key as Smith:2020ab", out)
        self.assertEqual(patch, "")

    def test_same_work_twice_is_merged(self):
        self.provider = fake_provider()
        bib = ('@article{Collins:1977iv, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", year = "1977"}\n\n'
               '@article{cs2, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1103/PhysRevD.16.2219", year = "1977"}\n')
        code, out, patch, d = self.run_check(bib, {"main.tex": "\\cite{cs2}"}, ["--online"])
        self.assertIn("PROPOSE  cs2: merged into Collins:1977iv (same work: 10.1103/physrevd.16.2219, recid:1)", out)
        self.assertEqual([e.key for e in bc.parse_bib(self.apply(patch, d))], ["Collins:1977iv"])
        self.assertEqual(read(os.path.join(d, "main.tex")), "\\cite{Collins:1977iv}")

    def test_an_arxiv_record_confirms_only_the_eprint(self):
        self.arxiv["1606.00689"] = dict(ZCOEF, id="arXiv:z", doi="10.1/claimed")
        self.crossref["10.1/own"] = dict(ZCOEF, id="doi:own", doi="10.1/own")
        self.crossref["10.1/claimed"] = dict(ZCOEF, id="doi:claimed", doi="10.1/claimed")
        bib = ('@article{a, author = "Aad, G.", title = ' + ZTITLE + ', eprint = "1606.00689", archivePrefix = "arXiv", doi = "10.1/own", journal = "J", year = "2016"}\n\n'
               '@article{b, author = "Aad, G.", title = ' + ZTITLE + ', doi = "10.1/claimed", journal = "J", year = "2016"}\n')
        _, out, patch, _ = self.run_check(bib, None, ["--online"])
        self.assertNotIn("merged", out)
        self.assertEqual(patch, "")

    def test_same_work_under_one_repeated_key_or_with_an_error_is_not_merged(self):
        self.provider = fake_provider()
        one = '@article{Smith:2020ab, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1103/PhysRevD.16.2219", year = "1977"}\n\n'
        _, out, patch, _ = self.run_check(one + one, None, ["--online"])
        self.assertNotIn("merged", out)
        self.assertEqual(patch, "")
        bib = ('@article{Collins:1977iv, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1103/PhysRevD.21.2712", year = "1977"}\n\n'
               '@article{cs2, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1103/PhysRevD.16.2219", year = "1977"}\n')
        _, out, patch, _ = self.run_check(bib, None, ["--online"])
        self.assertIn("ERROR    Collins:1977iv: doi 10.1103/PhysRevD.21.2712 belongs to a different work", out)
        self.assertNotIn("merged", out)

    def test_a_provider_that_knows_the_doi_but_not_the_eprint_sends_the_eprint_to_arxiv(self):
        self.provider = fake_provider()
        bib = ('@article{Collins:1977iv, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1103/PhysRevD.16.2219", '
               'eprint = "9999.0001", archivePrefix = "arXiv", year = "1977"}\n')
        _, out, _, _ = self.run_check(bib, None, ["--online"])
        self.assertIn("ERROR    Collins:1977iv: eprint 9999.0001 is not on arXiv", out)

    def test_an_unreachable_handle_system_is_a_warning_not_an_error(self):
        self.registered["10.9/maybe"] = None
        bib = '@article{x, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.9/maybe", year = "1977"}\n'
        code, out, _, _ = self.run_check(bib, None, ["--online"])
        self.assertIn("WARN     x: doi.org unreachable: DOI 10.9/maybe not checked", out)
        self.assertEqual(code, 0)

    def test_one_unreachable_lookup_stops_the_proposal(self):
        self.provider = fake_provider(fail=("doi",))
        self.crossref["10.1007/jhep08(2016)159"] = dict(ZCOEF, id="doi:y")  # the registry confirms the DOI
        bib = ('@article{z, author = "Aad, G.", title = ' + ZTITLE + ', eprint = "1606.00689", archivePrefix = "arXiv", '
               'doi = "10.1007/JHEP08(2016)159", year = "2015"}\n')
        _, out, patch, _ = self.run_check(bib, None, ["--online"])
        self.assertIn("WARN     z: INSPIRE unreachable for test: doi 10.1007/jhep08(2016)159 not checked", out)
        self.assertNotIn("ERROR", out)
        self.assertEqual(patch, "")
        self.provider = fake_provider()
        _, out, patch, _ = self.run_check(bib, None, ["--online"])
        self.assertIn("PROPOSE  z: replaced by the verbatim INSPIRE entry ATLAS:2016rnf", out)

    def test_fixed_fields_are_not_changed_by_a_publication_update(self):
        self.crossref["10.1007/jhep08(2016)159"] = dict(ZCOEF, id="doi:y", type="journal-article")
        self.bibtex["10.1007/jhep08(2016)159"] = '@article{X, journal={JHEP}, volume={08}, pages={159}, year={2017}}'
        bib = '% fix: year: the conference year\n@misc{z, author = {Aad, G.}, title = ' + ZTITLE + ', doi = {10.1007/JHEP08(2016)159}, year = 2016}\n'
        _, out, patch, d = self.run_check(bib, None, ["--online"])
        e = bc.parse_bib(self.apply(patch, d))[0]
        self.assertEqual((e.get("journal"), e.get("year")), ("JHEP", "2016"))

    def test_no_merge_through_an_identifier_reported_as_wrong(self):
        self.crossref["10.1103/physrevd.21.2712"] = dict(LAM, id="doi:lam")
        bib = ('@article{Lam:1980uc, author = "Lam, C. S.", title = "{' + LAM["title"] + '}", doi = "10.1103/PhysRevD.21.2712", year = "1980"}\n\n'
               '@article{Collins:1977iv, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1103/PhysRevD.21.2712", year = "1977"}\n')
        code, out, patch, _ = self.run_check(bib, {"main.tex": "\\cite{Collins:1977iv,Lam:1980uc}"}, ["--online"])
        self.assertIn("ERROR    Collins:1977iv: doi 10.1103/PhysRevD.21.2712 belongs to a different work", out)
        self.assertNotIn("merged", out)
        self.assertEqual(patch, "")

    def test_a_rename_onto_a_key_that_stays_is_dropped(self):
        self.provider = fake_provider()
        bib = ('@article{ATLAS:2016rnf, author = "Lam, C. S.", title = "{' + LAM["title"] + '}", year = "1980"}\n\n'
               '@article{z, author = "Aad, G.", title = ' + ZTITLE + ', eprint = "1606.00689", archivePrefix = "arXiv", year = "2016"}\n')
        code, out, patch, _ = self.run_check(bib, None, ["--online"])
        self.assertIn("ERROR    z: would be renamed to ATLAS:2016rnf, the key of ATLAS:2016rnf", out)
        self.assertEqual(patch, "")
        first, second = bib.split("\n\n")
        code, out, patch, _ = self.run_check(second + "\n" + first + "\n", None, ["--online"])
        self.assertIn("ERROR    z: would be renamed to ATLAS:2016rnf, the key of ATLAS:2016rnf", out)
        self.assertEqual(patch, "")

    def test_fixed_fields_are_kept_and_math_loss_is_flagged(self):
        self.provider = fake_provider()
        saved = BIBTEX["recid:3"]
        BIBTEX["recid:3"] = saved.replace("$Z$", "Z").replace("$\\sqrt{s}=8$", "s=8")
        self.addCleanup(BIBTEX.__setitem__, "recid:3", saved)
        bib = saved + "\n"
        code, out, patch, d = self.run_check(bib, None, ["--online"])
        self.assertIn("WARN     ATLAS:2016rnf: the INSPIRE title drops math markup", out)
        self.assertIn("-    title = \"{Measurement of the angular coefficients in $Z$-boson", patch)
        code, out, patch, d = self.run_check("% fix: title: math lost on INSPIRE\n" + bib, None, ["--online"])
        self.assertEqual(patch, "")
        self.assertNotIn("drops math", out)
        code, out, patch, d = self.run_check("% fix: title: math lost on INSPIRE\n" + bib.replace('"2016"', '"2015"'), None, ["--online"])
        self.assertIn("(kept the fixed title)", out)
        self.assertNotIn("drops math", out)
        new = bc.parse_bib(self.apply(patch, d))[0]
        self.assertEqual((new.get("year"), new.raw("title")), ("2016", ZTITLE))
        self.assertEqual(new.fixes, {"title"})

    def test_identifiers_of_two_different_provider_records_are_an_error(self):
        self.provider = fake_provider()
        bib = ('@article{Collins:1977iv,\n author = "Collins, J.",\n title = "{' + COLLINS["title"] + '}",\n'
               ' eprint = "1606.00689",\n year = "1977"\n}\n')
        code, out, patch, _ = self.run_check(bib, None, ["--online"])
        self.assertEqual(code, 1)
        self.assertIn("lead to different INSPIRE records: recid:1, recid:3", out)
        self.assertEqual(patch, "")

    def test_identifiers_unknown_to_the_provider_go_to_the_registries(self):
        self.provider = fake_provider()
        bib = ('@article{x, author = "Lam, C.", title = "{' + COLLINS["title"] + '}", doi = "10.9/nope", year = "1977", '
               'eprint = "9999.0001", archivePrefix = "arXiv"}\n@article{h, title = "{H}", eprint = "hal-1", eprinttype = "hal"}\n')
        code, out, _, _ = self.run_check(bib, None, ["--online"])
        self.assertIn(("crossref", "10.9/nope"), self.net)
        self.assertIn("DOI 10.9/nope is not registered (doi.org)", out)
        self.assertIn("ERROR    x: eprint 9999.0001 is not on arXiv", out)
        self.assertNotIn(("arxiv", "hal-1"), self.net)
        self.assertEqual(code, 1)
        self.registered["10.9/nope"] = True
        _, out, _, _ = self.run_check(bib, None, ["--online"])
        self.assertNotIn("not registered", out)

    def test_unreachable_sources_are_warnings_with_no_proposal_and_no_ledger_entry(self):
        self.provider = fake_provider(fail=True)
        code, out, patch, d = self.run_check(self.BIB, self.TEX, ["--online", "--discover", "--accept", "smith2016=recid:3"])
        self.assertIn("WARN     smith2016: INSPIRE unreachable for test: eprint 1606.00689 not checked", out)
        self.assertEqual(patch, "")
        self.provider = None
        self.down = {"arxiv", "crossref", "doi"}
        bib = ('@article{c, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", year = "1977"}\n'
               '@article{w, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", doi = "10.1/w", year = "1977"}\n')
        code, out, patch, d = self.run_check(bib, None, ["--discover"])
        self.assertIn("WARN     c: arxiv-search unreachable (HTTP 503): eprint search not made", out)
        self.assertIn("WARN     w: crossref unreachable (HTTP 503): doi 10.1/w not checked", out)
        self.assertEqual(json.loads(read(os.path.join(d, "refs.bib.search-ledger.json")))["entries"], {})
        self.assertEqual(patch, "")

    def test_without_provider_registries_check_identity_and_add_publication(self):
        short = "Measurement of the angular coefficients in Z-boson events at 8 TeV"
        self.arxiv["1606.00689"] = dict(ZCOEF, id="arXiv:1606.00689", surname="", title=short, doi="10.1007/JHEP08(2016)159", primary="hep-ex")
        self.crossref["10.1103/physrevd.21.2712"] = dict(LAM, id="doi:x")
        self.crossref["10.1007/jhep08(2016)159"] = dict(ZCOEF, id="doi:y", surname="", title=short)
        self.bibtex["10.1007/jhep08(2016)159"] = '@article{X, journal={Journal of High Energy Physics}, volume={2016}, number={8}, pages={159–160}, year={2016}}'
        bib = self.BIB.split("@misc")[0].rstrip() + "\n"
        code, out, patch, d = self.run_check(bib, {"main.tex": "\\cite{smith2016,Collins:1977iv}"}, ["--online"])
        self.assertEqual(code, 1)
        self.assertIn("ERROR    Collins:1977iv: doi 10.1103/PhysRevD.21.2712 belongs to a different work", out)
        es = bc.parse_bib(self.apply(patch, d))
        self.assertEqual([e.key for e in es], ["smith2016", "Collins:1977iv"])
        self.assertEqual(es[0].get("doi"), "10.1007/JHEP08(2016)159")
        self.assertEqual(es[0].get("pages"), "159--160")
        self.assertEqual(es[0].get("journal"), "Journal of High Energy Physics")
        self.assertEqual(es[0].problems, [])
        self.assertEqual(es[1].get("doi"), "10.1103/PhysRevD.21.2712")
        self.assertFalse(any(n[0].endswith("search") for n in self.net))
        self.assertNotIn("SUGGEST", out)

    def test_a_doi_without_journal_fields_gets_the_publication(self):
        self.crossref["10.1007/jhep08(2016)159"] = dict(ZCOEF, id="doi:y", type="journal-article")
        self.bibtex["10.1007/jhep08(2016)159"] = '@article{X, journal={JHEP}, volume={08}, pages={159}, year={2016}}'
        bib = '@misc{z, author = {Aad, G.}, title = ' + ZTITLE + ', doi = {10.1007/JHEP08(2016)159}, year = 2016}'
        code, out, patch, d = self.run_check(bib, None, ["--online"])
        new = self.apply(patch, d)
        e = bc.parse_bib(new)[0]
        self.assertEqual((e.get("journal"), e.get("volume"), e.get("year"), e.get("doi"), e.problems),
                         ("JHEP", "08", "2016", "10.1007/JHEP08(2016)159", []))
        self.assertEqual(e.type, "article")
        self.assertIn("type @misc -> @article", out)
        self.assertTrue(new.endswith("}"))
        # a DOI whose own BibTeX is not an article keeps the type
        self.bibtex["10.1007/jhep08(2016)159"] = '@inproceedings{X, booktitle={Proc.}, pages={159}, year={2016}}'
        _, out, patch, d = self.run_check(bib, None, ["--online"])
        self.assertEqual(bc.parse_bib(self.apply(patch, d))[0].type, "misc")
        # a preprint's DOI (not a journal article) brings no publication
        self.crossref["10.1007/jhep08(2016)159"]["type"] = "posted-content"
        _, out, patch, _ = self.run_check(bib, None, ["--online"])
        self.assertEqual(patch, "")

    def test_an_erratum_found_by_search_is_not_the_publication(self):
        title = COLLINS["title"]
        self.crossref_hits = [dict(COLLINS, id="doi:err", doi="10.1103/physrevd.17.2000", title="Erratum: " + title, type="journal-article"),
                              dict(COLLINS, id="doi:c", type="journal-article")]
        self.bibtex["10.1103/physrevd.16.2219"] = '@article{X, journal={Phys. Rev. D}, volume={16}, pages={2219}, year={1977}}'
        bib = '@article{c, author = "Collins, J.", title = "{' + title + '}", year = "1977"}\n'
        code, out, patch, d = self.run_check(bib, None, ["--discover"])
        self.assertIn('doi = "10.1103/physrevd.16.2219"', patch)
        self.assertNotIn("17.2000", patch)

    def test_a_wrong_doi_gets_a_suggested_replacement_but_no_patch(self):
        bib = self.BIB.split("@misc")[0].split("\n\n", 1)[1]
        self.crossref["10.1103/physrevd.21.2712"] = dict(LAM, id="doi:x")
        self.crossref_hits = [dict(LAM, id="doi:x"), dict(COLLINS, id="doi:c", type="journal-article")]
        code, out, patch, _ = self.run_check(bib, None, ["--discover"])
        self.assertEqual(code, 1)
        self.assertIn("SUGGEST  Collins:1977iv: DOI 10.1103/physrevd.16.2219 is this work", out)
        self.assertEqual(patch, "")

    def test_discovery_proposes_only_same_work_candidates_and_the_ledger_stops_repeats(self):
        bib = ('@article{CMS:2015cyj,\n    author = "Khachatryan, Vardan and others",\n'
               '    title = "{Angular coefficients of Z bosons produced in pp collisions}",\n    doi = "10.1016/j.physletb.2015.08.061",\n'
               '    year = "2015"\n}\n\n'
               '@article{old,\n    author = "Collins, John C.",\n    title = "{' + COLLINS["title"] + '}",\n'
               '    doi = "10.1103/PhysRevD.16.2219",\n    year = "1977"\n}\n')
        self.crossref["10.1016/j.physletb.2015.08.061"] = {"id": "doi:a", "title": "Angular coefficients of Z bosons produced in pp collisions",
                                                           "surname": "khachatryan", "year": 2015, "doi": "10.1016/j.physletb.2015.08.061",
                                                           "type": "journal-article"}
        self.crossref["10.1103/physrevd.16.2219"] = dict(COLLINS, id="doi:b")
        near = {"id": "arXiv:9", "title": "Angular coefficients of W bosons produced in pp collisions", "surname": "", "year": 2015, "eprint": "9", "primary": ""}
        right = {"id": "arXiv:1504.03512", "title": "Angular coefficients of Z bosons produced in pp collisions at",
                 "surname": "", "year": 2015, "eprint": "1504.03512", "primary": "hep-ex"}
        self.arxiv_hits = [near, right]
        code, out, patch, d = self.run_check(bib, None, ["--discover"])
        self.assertEqual(code, 0)
        self.assertIn("PROPOSE  CMS:2015cyj: eprint 1504.03512 found on arXiv", out)
        self.assertIn("eprint = \"1504.03512\"", patch)
        self.assertIn("primaryClass = \"hep-ex\"", patch)
        self.assertNotIn("\"9\"", patch)
        self.assertIn("INFO     old: eprint search found nothing (arXiv); recorded in the ledger", out)
        ledger = json.loads(read(os.path.join(d, "refs.bib.search-ledger.json")))["entries"]
        self.assertEqual(ledger["old"]["searches"][0]["result"], "not found")
        self.assertEqual(ledger["CMS:2015cyj"]["searches"][0]["result"], "found arXiv:1504.03512")
        searches = lambda: sum(1 for c in self.net if c[0] == "arxiv-search")  # noqa: E731
        self.assertEqual(searches(), 2)
        _, out2, _, _ = self.run_check(None, None, ["--discover"], d=d, today=datetime.date(2026, 12, 8))
        self.assertIn("INFO     old: eprint search skipped: not found on 2026-12-07 (arXiv)", out2)
        self.assertEqual(searches(), 3)
        self.run_check(None, None, ["--discover", "--retry-after", "0"], d=d, today=datetime.date(2026, 12, 8))
        self.assertEqual(searches(), 5)

    def test_ledger_fingerprint_change_and_age(self):
        e = bc.parse_bib('@article{k, title = "A title", author = "Doe, J."}')[0]
        led = bc.Ledger(None, 30, datetime.date(2026, 12, 7))
        led.record(e, "eprint", ["arXiv"], "not found")
        self.assertIsNotNone(led.skip(e, "eprint"))
        self.assertIsNone(led.skip(e, "doi"))
        led.today = datetime.date(2027, 1, 5)
        self.assertIsNotNone(led.skip(e, "eprint"))
        led.today = datetime.date(2027, 1, 6)
        self.assertIsNone(led.skip(e, "eprint"))
        led.today = datetime.date(2026, 12, 7)
        e2 = bc.parse_bib('@article{k, title = "Another title", author = "Doe, J."}')[0]
        self.assertIsNone(led.skip(e2, "eprint"))
        led.record(e, "doi", ["Crossref"], "found doi:x")
        self.assertIsNone(led.skip(e, "doi"))

    def test_discovery_with_provider_finds_records_by_search(self):
        self.provider = p = fake_provider()
        bib = '@article{cs, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", year = "1977"}\n'
        code, out, patch, d = self.run_check(bib, {"main.tex": "\\cite{cs}"}, ["--discover"])
        self.assertIn(("search", "{" + COLLINS["title"] + "}"), p.calls)
        self.assertIn("PROPOSE  cs: replaced by the verbatim INSPIRE entry Collins:1977iv", out)
        self.assertIn("+\\cite{Collins:1977iv}", patch)
        ledger = json.loads(read(os.path.join(d, "refs.bib.search-ledger.json")))["entries"]
        self.assertEqual(ledger["cs"]["searches"][0]["result"], "found recid:1")
        self.provider = p2 = fake_provider()
        _, out, _, _ = self.run_check(bib, None, ["--online"])
        self.assertFalse(any(c[0] == "search" for c in p2.calls))
        self.assertIn("WARN     cs: no INSPIRE record found", out)


class Patch(Runner, unittest.TestCase):
    def test_no_final_newline_and_relative_paths_apply(self):
        self.provider = fake_provider()
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        os.makedirs(os.path.join(d, "doc"))
        with open(os.path.join(d, "doc", "refs.bib"), "w") as f:
            f.write('@article{cs, author = "Collins, J.", title = "{' + COLLINS["title"] + '}", year = "1977"}')
        with open(os.path.join(d, "doc", "main.tex"), "w") as f:
            f.write("\\cite{cs}")
        run = os.path.join(d, "run")
        os.makedirs(run)
        cwd = os.getcwd()
        os.chdir(run)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                bc.main(["check", "../doc/refs.bib", "--tex", "../doc/main.tex", "--discover"], today=datetime.date(2026, 12, 7))
        finally:
            os.chdir(cwd)
        patch = read(os.path.join(d, "doc", "refs.bib.patch"))
        self.assertIn("\\ No newline at end of file", patch)
        self.assertIn("+++ refs.bib\n", patch)
        self.assertIn("+++ main.tex\n", patch)
        cmd = out.getvalue().splitlines()[-1]
        self.assertEqual(cmd, f"apply with: cd {os.path.join(d, 'doc')} && patch -p0 < {os.path.join(d, 'doc', 'refs.bib.patch')}")
        subprocess.run(cmd.split(": ", 1)[1], shell=True, check=True, stdout=subprocess.DEVNULL)
        self.assertEqual(read(os.path.join(d, "doc", "refs.bib")), BIBTEX["recid:1"])
        self.assertEqual(read(os.path.join(d, "doc", "main.tex")), "\\cite{Collins:1977iv}")


class Add(Runner, unittest.TestCase):
    def test_add_appends_verbatim_and_exists_only_for_the_same_work(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        bib = os.path.join(d, "r.bib")
        with open(bib, "w") as f:
            f.write("@article{Collins:1977iv, doi = {10.1103/PhysRevD.16.2219}}\n@article{ATLAS:2016rnf, doi = {10.1/other}}\n")
        self.provider = p = fake_provider()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = bc.main(["add", bib, "arXiv:1606.00689v2", "10.1103/physrevd.16.2219", "Nobody:2020xx", "1606.00689"])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue().splitlines(), ["ADDED    arXiv:1606.00689v2: cite ATLAS:2016rnfa (key ATLAS:2016rnf is taken by another work)",
                                                       "EXISTS   10.1103/physrevd.16.2219: cite Collins:1977iv",
                                                       "FAILED   Nobody:2020xx: no entry found",
                                                       "EXISTS   1606.00689: cite ATLAS:2016rnfa"])
        self.assertIn(("lookup", "eprint", "1606.00689"), p.calls)
        text = read(bib)
        self.assertTrue(text.endswith(BIBTEX["recid:3"].replace("{ATLAS:2016rnf,", "{ATLAS:2016rnfa,") + "\n"))
        self.assertEqual([e.key for e in bc.parse_bib(text)], ["Collins:1977iv", "ATLAS:2016rnf", "ATLAS:2016rnfa"])
        self.provider = fake_provider(fail=True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(bc.main(["add", bib, "10.1/q"]), 1)
        self.assertIn("FAILED   10.1/q: INSPIRE unreachable for test", out.getvalue())


if __name__ == "__main__":
    unittest.main()
