import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from matrix_check import exact, verify

ROOT = Path(__file__).parent


class CheckTest(unittest.TestCase):
    def test_example(self):
        matrix = [[1, 1, 1, 3], [2, 2, 2, 6]]
        report = dict(status="affine", rank_A=1, particular=[3,0,0],
                      nullspace=[[-1,1,0], [-1,0,1]])
        self.assertEqual(verify(matrix, report)["status"], "affine")
        with self.assertRaisesRegex(ValueError, "not independent"):
            verify(matrix, {**report, "nullspace": [[-1,1,0], [-1,1,0]]})
        with self.assertRaisesRegex(ValueError, "rank"):
            verify(matrix, {**report, "rank_A": 2, "nullspace": [[-1,1,0]]})

    def test_unique_rational(self):
        report = dict(status="unique", rank_A=2, particular=["1/3", "6e-1"], nullspace=[])
        self.assertEqual(verify([[3,0,1],[0,"5/2","1.5"]], report)["rank_A"], 2)
        with self.assertRaisesRegex(ValueError, "rank"):
            verify([[1,1,3],[2,2,6]], {**report, "particular":[3,0]})

    def test_contradiction(self):
        matrix = [[1,1,2],[2,2,5]]
        good = dict(status="inconsistent", rank_A=1, left_witness=[-2,1])
        self.assertEqual(verify(matrix, good)["status"], "inconsistent")
        with self.assertRaisesRegex(ValueError, "annihilate"):
            verify(matrix, {**good, "left_witness":[-1,1]})
        with self.assertRaisesRegex(ValueError, "exactly 1"):
            verify(matrix, {**good, "left_witness":[-4,2]})

    def test_zero_rank_and_skipped_columns(self):
        report = dict(status="affine", rank_A=0, particular=[0,0], nullspace=[[1,0],[0,1]])
        self.assertTrue(verify([[0,0,0]], report)["verified"])
        swapped = dict(status="affine", rank_A=1, particular=[0,1], nullspace=[[1,0]])
        self.assertTrue(verify([[0,0,0],[0,3,3]], swapped)["verified"])

    def test_invalid_exact_values(self):
        for entry in (True, 0.1, "1e999999", "9"*320, "nan"):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                exact(entry)

    def test_trace_not_certified(self):
        report = dict(status="unique", rank_A=1, particular=[2], nullspace=[], row_operations=["ignored"])
        self.assertTrue(verify([[1,2]], report)["verified"])

    def test_cli_and_invalid_json(self):
        def run(report):
            return subprocess.run([sys.executable, str(ROOT/"matrix_check.py"),
                                   str(ROOT/"examples/matrix.json"), str(report)],
                                  capture_output=True, text=True, check=False)
        good = run(ROOT/"examples/affine.json")
        self.assertEqual(good.returncode, 0)
        self.assertTrue(json.loads(good.stdout)["verified"])
        bad = run(ROOT/"examples/duplicate.json")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("not independent", bad.stderr)
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/"bad.json"
            for body, message in [('{"rank_A":1,"rank_A":2}', "Duplicate JSON key"),
                                  (' '*262145, "256 KiB")]:
                p.write_text(body)
                bad = run(p)
                self.assertEqual(bad.returncode, 1)
                self.assertEqual(bad.stdout, "")
                self.assertIn(message, bad.stderr)


if __name__ == "__main__":
    unittest.main()
