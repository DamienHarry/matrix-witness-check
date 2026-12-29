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



    def test_trace_mode_is_opt_in_and_checks_pivots_and_final_coordinates(self):
        matrix = json.loads((ROOT/"examples/matrix.json").read_text())
        report = json.loads((ROOT/"examples/affine.json").read_text())
        self.assertEqual(verify(matrix, report, trace=True)["trace"],
                         {"operations":1,"pivot_columns":[0]})
        changed = {**report, "row_operations":[["add",1,0,"-3"]]}
        self.assertTrue(verify(matrix, changed)["verified"])
        with self.assertRaisesRegex(ValueError, "row 1, column 0"):
            verify(matrix, changed, trace=True)
        for pivots in [[True], [1], [], None]:
            with self.assertRaisesRegex(ValueError, "pivot_columns"):
                verify(matrix, {**report, "pivot_columns":pivots}, trace=True)

    def test_trace_requires_invertible_steps_and_a_reduced_coefficient_block(self):
        matrix = [[2,4],[0,0]]
        base = dict(status="unique", rank_A=1, particular=[2],nullspace=[],pivot_columns=[0],
                    reduced_augmented_rows=[[1,2],[0,0]],row_operations=[["scale",0,"1/2"]])
        self.assertTrue(verify(matrix, base, trace=True)["verified"])
        for op in (["swap",0,0], ["swap",True,1], ["scale",0,0], ["add",1,1,3],
                   ["scale",2,"-1"], ["add",0,1], ["multiply",0,1], None):
            with self.assertRaisesRegex(ValueError, "Trace step 1"):
                verify(matrix, {**base,"row_operations":[op]}, trace=True)
        with self.assertRaisesRegex(ValueError, "not reduced"):
            verify(matrix, {**base, "row_operations":[],"reduced_augmented_rows":matrix}, trace=True)

    def test_contradiction_trace_accepts_nonunit_rhs_in_zero_rows(self):
        matrix = [[0,0,5], [2,4,0], [2,4,0]]
        report = dict(status="inconsistent",rank_A=1,left_witness=["1/5",0,0],pivot_columns=[0],
                      row_operations=[["swap",0,1],["scale",0,"1/2"],["add",2,0,-2]],
                      reduced_augmented_rows=[[1,2,0],[0,0,5],[0,0,0]])
        self.assertEqual(verify(matrix,report,trace=True)["trace"]["operations"],3)

    def test_trace_limits_work_and_fraction_growth(self):
        matrix = [[1,1]]
        base = dict(status="unique", rank_A=1, particular=[1],nullspace=[],pivot_columns=[0],
                    reduced_augmented_rows=matrix)
        for ops, message in [([["scale",0,1]]*2049,"2048"), ([["scale",0,2**500]]*9,"4096")]:
            with self.assertRaisesRegex(ValueError, message):
                verify(matrix,{**base,"row_operations":ops},trace=True)

    def test_cli_reports_success_and_declines_a_correct_answer_with_bad_work(self):
        args = [sys.executable, str(ROOT/"matrix_check.py"),str(ROOT/"examples/matrix.json")]
        for fname, status in [("affine.json",0),("wrong-step.json",1)]:
            result = subprocess.run(args+[str(ROOT/"examples"/fname),"--trace"],capture_output=True,text=True)
            self.assertEqual(result.returncode,status)
            if status:
                self.assertEqual(result.stdout,"")
                self.assertIn("row 1, column 0",result.stderr)
            else:
                self.assertEqual(json.loads(result.stdout)["trace"]["operations"],1)

if __name__ == "__main__":
    unittest.main()
