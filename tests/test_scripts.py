import json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "research-novelty-advisor", "scripts"))
import scholar_check as sc
import quartile_lookup as ql

def fx(name):
    return os.path.join(HERE, "fixtures", name)

class ScholarCheck(unittest.TestCase):
    def test_abstract_rebuild(self):
        self.assertEqual(sc.rebuild_abstract({"b": [1], "a": [0]}), "a b")
        self.assertEqual(sc.rebuild_abstract(None), "")

    def test_openalex_parse_and_rank(self):
        hits = sc.parse_openalex(json.load(open(fx("openalex_sample.json"), encoding="utf-8")), "q1")
        self.assertEqual(len(hits), 3)
        self.assertIn("Kalman", hits[0]["abstract"])
        groups = sc.parse_groups(["LSTM|recurrent", "OC-SORT|OCSORT", "UAV|drone", "Kalman"])
        ranked = sc.rank(hits, groups, "LSTM replaces Kalman in OC-SORT for UAV tracking")
        self.assertEqual(ranked[0]["flag"], "strong-overlap-candidate")
        self.assertEqual(ranked[0]["coverage"], 1.0)
        self.assertEqual(ranked[-1]["coverage"], 0.0)

    def test_serpapi_parse(self):
        hits = sc.parse_serpapi(json.load(open(fx("serpapi_sample.json"), encoding="utf-8")), "q")
        self.assertEqual(hits[0]["year"], 2025)
        self.assertEqual(hits[0]["venue"], "Example Drones Letters")
        self.assertEqual(hits[0]["cited_by"], 9)
        self.assertIsNone(hits[1]["cited_by"])

    def test_dedup_across_providers(self):
        a = sc.parse_openalex(json.load(open(fx("openalex_sample.json"), encoding="utf-8")), "q1")
        b = sc.parse_serpapi(json.load(open(fx("serpapi_sample.json"), encoding="utf-8")), "q2")
        ranked = sc.rank(a + b, sc.parse_groups(["LSTM", "OC-SORT"]), "")
        titles = [r["title"] for r in ranked]
        self.assertEqual(len(titles), len(set(titles)))
        top = ranked[0]
        self.assertEqual(sorted(top["providers"]), ["openalex", "serpapi"])

    def test_short_term_needs_word_boundary(self):
        cov, _ = sc.coverage("A study of P2P networks", [["P2"]])
        self.assertEqual(cov, 0.0)
        cov, _ = sc.coverage("A P2 detection head", [["P2"]])
        self.assertEqual(cov, 1.0)
        cov, _ = sc.coverage("OC SORT tracker", [["OC-SORT"]])
        self.assertEqual(cov, 1.0)

    def test_unreachable_host_raises(self):
        with self.assertRaises(RuntimeError):
            sc.http_get_json("http://127.0.0.1:9/none", timeout=2, retries=0)

class QuartileLookup(unittest.TestCase):
    def setUp(self):
        self.j = ql.load(fx("scimago_sample.csv"))

    def test_load(self):
        self.assertEqual(len(self.j), 4)
        self.assertEqual(self.j[0]["sjr"], 2.345)
        self.assertEqual(self.j[0]["categories"][0], {"category": "Computer Vision and Pattern Recognition", "quartile": "Q1"})
        self.assertEqual(len(self.j[0]["categories"]), 2)

    def test_lookup_modes(self):
        j, how = ql.lookup(self.j, issn="2233-4455")
        self.assertEqual((j["title"], how), ("Example Drones Letters", "issn"))
        j, how = ql.lookup(self.j, name="sample access journal")
        self.assertEqual(how, "exact")
        j, how = ql.lookup(self.j, name="Journal of Example Vison")  # typo
        self.assertEqual(how, "fuzzy")
        j, how = ql.lookup(self.j, name="Totally Unknown Journal")
        self.assertIsNone(j)

if __name__ == "__main__":
    unittest.main(verbosity=2)
