import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "research-novelty-advisor", "scripts")
sys.path.insert(0, SCRIPTS)
import code_scan as cs

def fx(n): return os.path.join(HERE, "fixtures", n)
def rd(n):
    with open(fx(n), encoding="utf-8") as fh:
        return fh.read()
def guard(*args):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, "code_guard.py"), *args], capture_output=True, text=True)
def ids(src): return {f["id"] for f in cs.scan(src)}

class Scan(unittest.TestCase):
    def test_magics_and_syntax(self):
        ok, _ = cs.syntax_check(rd("sample_train.py"))
        self.assertTrue(ok)
        ok, msg = cs.syntax_check("def f(:\n  pass")
        self.assertFalse(ok); self.assertIn("line 1", msg)
        self.assertEqual(len(cs.neutralize_magics("!pip x\nprint(1)").splitlines()), 2)

    def test_expected_findings(self):
        got = ids(rd("sample_train.py"))
        want = {"epochs-tiny", "no-eval", "no-f1", "no-seed", "unpinned-install", "cuda-only", "from-scratch",
                "no-baseline", "time-time", "fixed-conf", "no-mot-metrics", "detector-only-latency",
                "hardcoded-path", "no-results-saved", "env-not-recorded", "small-batch", "unused-import"}
        self.assertEqual(want - got, set(), f"missing: {want - got}")
        self.assertNotIn("yaml-index", got)  # valid yaml in the sample

    def test_clean_code_has_no_findings(self):
        f = cs.scan(rd("sample_clean.py"))
        self.assertEqual(f, [], f)

    def test_yaml_index_error(self):
        f = [x for x in cs.scan(rd("sample_bad_yaml.py")) if x["id"].startswith("yaml")]
        self.assertTrue(any(x["id"] == "yaml-index" for x in f))
        self.assertTrue(all(x["severity"] == "high" for x in f))

    def test_configurable_epochs_not_flagged_and_case_insensitive(self):
        src = 'import os\nEPOCHS = 1 if os.getenv("SMOKE") else int(os.getenv("EPOCHS", "100"))\nmodel.train(epochs=EPOCHS)\n'
        self.assertNotIn("epochs-tiny", ids(src))
        self.assertIn("epochs-tiny", ids("model.train(epochs=3)\n"))
        self.assertIn("epochs-tiny", ids("EPOCHS = 3\n"))  # upper-case literal must not crash the scanner

    def test_cli_exit_codes(self):
        run = lambda *a: subprocess.run([sys.executable, os.path.join(SCRIPTS, "code_scan.py"), *a], capture_output=True, text=True)
        self.assertEqual(run(fx("sample_train.py"), "--syntax-only").returncode, 0)
        self.assertEqual(run(fx("sample_train.py"), "--fail-on", "high").returncode, 3)
        self.assertEqual(run(fx("sample_clean.py"), "--fail-on", "low").returncode, 0)
        bad = os.path.join(tempfile.mkdtemp(), "bad.py")
        with open(bad, "w") as fh:
            fh.write("def f(:\n")
        self.assertEqual(run(bad).returncode, 1)

class Guard(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.g = os.path.join(self.d, "guard.json")
        self.orig = fx("sample_train.py")
        r = guard("protect", self.orig, "--out", self.g, "--block", "architecture=11-20")
        self.assertEqual(r.returncode, 0, r.stderr)

    def write(self, text):
        p = os.path.join(self.d, "new.py")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def test_identical_and_moved_pass(self):
        src = rd("sample_train.py")
        self.assertEqual(guard("check", self.write(src), "--guard", self.g).returncode, 0)
        lines = src.split("\n")
        moved = "\n".join(["# new header", "import json", ""] + lines)  # block shifted down
        r = guard("check", self.write(moved), "--guard", self.g)
        self.assertEqual(r.returncode, 0, r.stdout)
        trailing = src.replace("# 2\n", "# 2   \n")  # trailing whitespace only
        self.assertEqual(guard("check", self.write(trailing), "--guard", self.g).returncode, 0)

    def test_changed_block_fails(self):
        changed = rd("sample_train.py").replace("[256, False]", "[512, False]")
        r = guard("check", self.write(changed), "--guard", self.g)
        self.assertEqual(r.returncode, 1)
        self.assertIn("CHANGED", r.stdout); self.assertIn("512", r.stdout)

    def test_missing_block_fails(self):
        r = guard("check", self.write("print('hi')\n" * 30), "--guard", self.g)
        self.assertEqual(r.returncode, 1); self.assertIn("MISSING", r.stdout)

    def test_markers_and_bad_ranges(self):
        g2 = os.path.join(self.d, "g2.json")
        r = guard("protect", fx("sample_markers.py"), "--out", g2, "--markers")
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("architecture", r.stdout)
        self.assertEqual(guard("check", fx("sample_markers.py"), "--guard", g2).returncode, 0)
        self.assertNotEqual(guard("protect", self.orig, "--out", g2, "--block", "x=900-950").returncode, 0)

    def test_diff_counts(self):
        new = self.write(rd("sample_train.py").replace("epochs=1", "epochs=100"))
        r = guard("diff", self.orig, new)
        self.assertIn("+1 / -1", r.stdout)

if __name__ == "__main__":
    unittest.main(verbosity=2)
