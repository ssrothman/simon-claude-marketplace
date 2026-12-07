import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills", "hep-sources", "tools"))
import inspire  # noqa: E402
import inspire_bib as ib  # noqa: E402

META = {"control_number": 1359451, "titles": [{"title": "Angular coefficients of Z bosons"}],
        "first_author": {"full_name": "Khachatryan, Vardan", "last_name": "Khachatryan"},
        "texkeys": ["CMS:2015cyj", "Khachatryan:2015paa"], "dois": [{"value": "10.1016/J.PhysLetB.2015.08.061"}],
        "arxiv_eprints": [{"value": "1504.03512"}], "earliest_date": "2015-04-13"}


class Provider(unittest.TestCase):
    def setUp(self):
        self.queries, self.hits = [], [META]
        self.orig = inspire._get
        inspire._get = lambda params: self.queries.append(params["q"]) or \
            {"hits": {"total": len(self.hits), "hits": [{"metadata": m} for m in self.hits]}}

    def tearDown(self):
        inspire._get = self.orig

    def test_record_fields(self):
        r = ib._record(META)
        self.assertEqual(r, {"id": "recid:1359451", "key": "CMS:2015cyj", "title": "Angular coefficients of Z bosons",
                             "surname": "khachatryan", "year": 2015, "doi": "10.1016/j.physletb.2015.08.061",
                             "eprint": "1504.03512"})
        r = ib._record(dict(META, publication_info=[{"year": 2016}], first_author={"full_name": "Aad, G."}, dois=[]))
        self.assertEqual((r["year"], r["surname"], r["doi"]), (2016, "aad", ""))
        r = ib._record(dict(META, first_author={"full_name": "Höche, Stefan", "last_name": "Höche"}))
        self.assertEqual(r["surname"], "hoche")

    def test_bibtex_failure_is_an_error_and_paced(self):
        import urllib.request
        orig = urllib.request.urlopen
        calls = []

        def fail(url, timeout):
            calls.append(inspire._last_call[0])
            raise OSError("down")
        urllib.request.urlopen = fail
        try:
            with self.assertRaisesRegex(RuntimeError, "INSPIRE unreachable for recid:7"):
                ib.bibtex({"id": "recid:7"})
            first = inspire._last_call[0]
            self.assertGreater(first, 0)
            with self.assertRaises(RuntimeError):
                ib.bibtex({"id": "recid:7"})
            self.assertGreaterEqual(inspire._last_call[0] - first, 0.5)
        finally:
            urllib.request.urlopen = orig

    def test_lookup_queries_and_ambiguity(self):
        self.assertEqual(ib.lookup("texkey", "Khachatryan:2015paa")["key"], "CMS:2015cyj")
        ib.lookup("eprint", "1504.03512")
        ib.lookup("doi", "10.1016/j.physletb.2015.08.061")
        self.assertEqual(self.queries, ['texkeys.raw:"Khachatryan:2015paa"', "arxiv:1504.03512",
                                        "doi:10.1016/j.physletb.2015.08.061"])
        self.hits = [META, META]
        self.assertIsNone(ib.lookup("doi", "10.1/x"))
        self.hits = []
        self.assertIsNone(ib.lookup("doi", "10.1/x"))

    def test_search_query_and_key_format(self):
        ib.search("Angular coefficients of $Z$ bosons at $\\sqrt{s}$ = 8 TeV", "khachatryan", 2015)
        self.assertEqual(self.queries[-1], "t Angular and t coefficients and t bosons and t TeV and a khachatryan")
        self.assertEqual(ib.search("$\\mu$", "", None), [])
        self.assertTrue(ib.key_ok("CMS:2015cyj") and ib.key_ok("Collins:1977iv"))
        self.assertFalse(ib.key_ok("smith2016") or ib.key_ok("CMS:2015") or ib.key_ok("CMS:2015cyjx2"))


if __name__ == "__main__":
    unittest.main()
