import copy, json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "research-novelty-advisor", "scripts")
sys.path.insert(0, SCRIPTS)
import build_report as br

def sample():
    with open(os.path.join(HERE, "..", "examples", "sample_report.json"), encoding="utf-8") as fh:
        return json.load(fh)

def gaps(d):
    return br.trace_report(d)[1]

def cov(d, ref):
    return next(c for c in d["code_review"]["coverage"] if c["ref"] == ref)

class Trace(unittest.TestCase):
    def test_sample_is_fully_connected(self):
        self.assertEqual(gaps(sample()), [])

    def test_change_without_disposition(self):
        d = sample(); d["code_review"]["coverage"] = [c for c in d["code_review"]["coverage"] if c["ref"] != "C2"]
        self.assertTrue(any("C2" in g and "no code disposition" in g for g in gaps(d)))

    def test_pending_is_a_gap(self):
        d = sample(); cov(d, "C1")["status"] = "pending"
        self.assertTrue(any("C1" in g and "pending" in g for g in gaps(d)))

    def test_method_change_cannot_be_default_behaviour(self):
        d = sample(); cov(d, "C1")["status"] = "implemented"
        self.assertTrue(any("C1" in g and "method" in g for g in gaps(d)))

    def test_optin_needs_where_and_skips_need_reason(self):
        d = sample(); cov(d, "C2").pop("where")
        self.assertTrue(any("C2" in g and "where" in g for g in gaps(d)))
        d = sample(); cov(d, "C3").pop("reason")
        self.assertTrue(any("C3" in g and "reason" in g for g in gaps(d)))

    def test_protocol_code_change_must_cite_box3(self):
        d = sample()
        for f in d["code_review"]["findings"]:
            if f["id"] == "epochs-tiny": f.pop("box3_ref")
        self.assertTrue(any("epochs-tiny" in g and "box3_ref" in g for g in gaps(d)))
        d = sample()
        for f in d["code_review"]["findings"]:
            if f["id"] == "epochs-tiny": f["box3_ref"] = "C99"
        self.assertTrue(any("C99" in g for g in gaps(d)))

    def test_unknown_coverage_ref_and_missing_ids(self):
        d = sample(); d["code_review"]["coverage"].append({"ref": "C42", "status": "declined", "reason": "x"})
        self.assertTrue(any("C42" in g for g in gaps(d)))
        d = sample(); d["improvements"]["changes"][0].pop("id")
        self.assertTrue(any("no id" in g for g in gaps(d)))
        d = sample(); d["improvements"]["changes"][0].pop("class")
        self.assertTrue(any("needs a class" in g for g in gaps(d)))

    def test_no_code_means_nothing_to_trace(self):
        d = sample(); d.pop("code_review")
        rows, g = br.trace_report(d)
        self.assertEqual(g, []); self.assertEqual(len(rows), 5)

    def test_gaps_reach_validate_warnings(self):
        d = sample(); cov(d, "C1")["status"] = "pending"
        _, warnings = br.validate(d, 6)
        self.assertTrue(any("C1" in w and "pending" in w for w in warnings))

class Cli(unittest.TestCase):
    def run_check(self, d):
        p = os.path.join(tempfile.mkdtemp(), "r.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "build_report.py"), p, "--check", "--min-papers", "6"],
                              capture_output=True, text=True)

    def test_check_exit_codes(self):
        ok = self.run_check(sample())
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("fully connected", ok.stdout)
        d = sample(); cov(d, "C1")["status"] = "pending"
        bad = self.run_check(d)
        self.assertEqual(bad.returncode, 4)
        self.assertIn("TRACEABILITY GAPS", bad.stdout)

    def test_markdown_has_traceability_table(self):
        md = br.build_markdown(sample())
        self.assertIn("Box 3 to code", md)
        self.assertIn("| C1 |", md)
        self.assertIn("opt-in", md)
        self.assertIn("Code status", md)

if __name__ == "__main__":
    unittest.main(verbosity=2)
