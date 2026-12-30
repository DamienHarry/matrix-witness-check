import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from matrix_check import diagnose, exact, verify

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

class DiagnosticTest(unittest.TestCase):
    def setUp(self):
        self.board = [[1, 2], [10, 20]]
        self.report = json.loads((ROOT / "examples/four-steps.json").read_text())

    def test_four_different_traces_fit_and_a_pair_of_readings_is_decisive(self):
        from copy import deepcopy
        saved = deepcopy(self.report)
        result = diagnose(self.board, self.report)
        self.assertTrue(result["solution_verified"])
        self.assertFalse(result["verified"])
        self.assertEqual(result["trace"]["first_difference"],
                         dict(row=1, column=0, replayed="-1", stated="0"))
        data = result["diagnosis"]
        self.assertEqual(data["before_observations"], 4)
        self.assertEqual([c["replacement"] for c in data["candidates"]], ["-2", "2/3", "-1", "-1"])
        self.assertEqual(data["question"], dict(after=2, row=1, column=0, choices=[
            dict(value="3", steps=[3, 4]), dict(value="4", steps=[1, 2])]))
        for first, second, step in ((3, 1, 4), (3, 2, 3), (4, 6, 2), (4, 8, 1)):
            known = [[2, 1, 0, first]]
            mid = diagnose(self.board, self.report, known)["diagnosis"]
            query = mid["question"]
            self.assertEqual(query["after"], 3 if first == 3 else 1)
            known.insert(0, [query["after"], 1, 0, second])
            end = diagnose(self.board, self.report, known)["diagnosis"]
            self.assertIsNone(end["question"])
            self.assertEqual(end["case"], "single_candidate")
            candidate, = end["candidates"]
            self.assertEqual(candidate["step"], step)
            trial = deepcopy(self.report)
            trial["row_operations"][step - 1][-1] = candidate["replacement"]
            self.assertTrue(verify(self.board, trial, trace=True)["verified"])
            self.assertTrue(diagnose(self.board, trial, known)["verified"])
        self.assertEqual(self.report, saved)
        self.assertEqual(self.board, [[1, 2], [10, 20]])

    def test_observations_including_rhs_can_conflict_with_the_whole_model(self):
        for known in ([[2, 1, 0, 9]], [[1, 1, 0, 8], [2, 1, 0, 3]], [[4, 1, 1, -2]]):
            result = diagnose(self.board, self.report, known)
            self.assertFalse(result["verified"])
            self.assertEqual(result["diagnosis"]["case"], "observations_conflict")
            self.assertEqual(result["diagnosis"]["candidates"], [])
        got = diagnose(self.board, self.report, [[2, 1, 1, "8.0"], [1, 1, 1, "12/1"]])
        self.assertEqual(got["diagnosis"]["candidates"][0]["step"], 2)

    def test_matching_final_state_with_different_written_cell_fails(self):
        self.report["row_operations"][0][-1] = -2
        self.assertTrue(diagnose(self.board, self.report)["verified"])
        result = diagnose(self.board, self.report, [[2, 1, 1, 6]])
        self.assertIsNone(result["trace"]["first_difference"])
        self.assertFalse(result["verified"])
        self.assertEqual(result["diagnosis"]["case"], "observations_conflict")

    def test_bad_observations_never_coerce_bool_or_ignore_bad_coordinates(self):
        for cells in (None, False, 0, {}, "1", [None], [1], [[1, 2]], [[0, 1, 0, 3]],
                      [[True, 0, 0, 4]], [[1, False, 0, 3]], [[1, 0, 1.0, 3]],
                      [[1, -1, 1, "1"]], [[1, 2, 0, 2]], [[2, 1, 2, 3]],
                      [[5, 1, 0, 4]], [[1, 1, 1, 3.0]], [[1, 1, 1, "1e200"]],
                      [[1, 0, 0, 1]]*2, [[1, 0, 0, 1]]*257):
            with self.subTest(cells=str(cells)[:40]), self.assertRaises(ValueError):
                diagnose(self.board, self.report, cells)

    def test_no_repair_for_bad_solution_or_bad_reduced_form(self):
        for update in (dict(rank_A=0), dict(particular=[1]), dict(pivot_columns=[1]),
                       dict(reduced_augmented_rows=[[2, 4], [0, 0]]),
                       dict(row_operations=[["scale", 1, "0"]])):
            with self.subTest(update=update), self.assertRaises(ValueError):
                diagnose(self.board, {**self.report, **update})
        # A coefficient-only match would miss the independent error in the RHS.
        wrong_rhs = dict(self.report, reduced_augmented_rows=[[1, 2], [0, 1]])
        self.assertEqual(diagnose(self.board, wrong_rhs)["diagnosis"]["case"], "no_single_multiplier")

    def test_swap_cannot_be_changed_and_a_zero_multiplier_cannot_scale(self):
        for ops in ([["swap", 0, 1]], [["scale", 1, "1/10"]], [], [["add", 0, 1, 0]]):
            result = diagnose(self.board, dict(self.report, row_operations=ops))
            self.assertEqual(result["diagnosis"]["case"], "no_single_multiplier")
        # A zero addend is valid, and can restore the stated matrix.
        a = dict(self.report, row_operations=[["add", 1, 0, 2]])
        ans = diagnose([[1, 2], [0, 0]], a)
        self.assertEqual(ans["diagnosis"]["candidates"][0]["replacement"], "0")

    def test_reverse_moves_and_independent_error_in_two_rows(self):
        operations = [["add", 1, 0, -9], ["add", 0, 1, "1/2"], ["swap", 0, 1], ["swap", 1, 0]]
        ans = diagnose(self.board, dict(self.report, row_operations=operations))
        choice, = ans["diagnosis"]["candidates"]
        self.assertEqual((choice["step"], choice["replacement"]), (1, "-10"))
        operations.append(["scale", 0, 3])
        ans = diagnose(self.board, dict(self.report, row_operations=operations))
        self.assertFalse(ans["diagnosis"]["candidates"])

    def test_unreplayable_tentative_fix_excluded_without_losing_later_fixes(self):
        # Inverting the stated result through step 9 grows past the bit cap.
        # Changing that very step remains possible. Editing steps 1–8 does not.
        ops = ([["scale", 0, 2**500]]*7 + [["scale", 0, 2**300], ["scale", 0, "1/"+str(2**50)]]
               + [["scale", 0, "1/"+str(2**500)]]*8 + [["scale", 0, "1/"+str(2**90)]])
        report = dict(self.report, row_operations=ops, reduced_augmented_rows=[[1, 2]])
        choices = diagnose([[1, 2]], report)["diagnosis"]["candidates"]
        self.assertEqual([c["step"] for c in choices], list(range(9, 19)))
        for c in choices:
            trial = [op[:] for op in ops]
            trial[c["step"]-1][-1] = c["replacement"]
            self.assertTrue(verify([[1, 2]], dict(report, row_operations=trial), trace=True)["verified"])

    def test_zero_coefficient_row_and_only_rhs_can_be_informative(self):
        report = dict(status="inconsistent", rank_A=0, left_witness=["1/5"],
                      reduced_augmented_rows=[[0, 5]], pivot_columns=[],
                      row_operations=[["scale", 0, 2], ["scale", 0, 3]])
        d = diagnose([[0, 5]], report)["diagnosis"]
        self.assertEqual(d["question"]["column"], 1)
        self.assertEqual([c["replacement"] for c in d["candidates"]], ["1/3", "1/2"])

    def test_long_trace_question_splits_every_possibility_in_half(self):
        ops = [["add", 1, 0, -1]] * 2048
        d = diagnose(self.board, dict(self.report, row_operations=ops))["diagnosis"]
        self.assertEqual(len(d["candidates"]), 2048)
        self.assertEqual(d["question"]["after"], 1024)
        self.assertEqual([len(c["steps"]) for c in d["question"]["choices"]], [1024, 1024])

    def test_diagnosis_exit_code_never_approves_an_inferred_change(self):
        cli = [sys.executable, "-B", str(ROOT / "matrix_check.py")]
        files = ROOT / "examples"
        cmd = cli + [str(files / "board.json"), str(files / "four-steps.json")]
        end = ["--observe", str(files / "two-readings.json")]
        run = subprocess.run(cmd + ["--diagnose"] + end, capture_output=True)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(json.loads(run.stdout)["diagnosis"]["case"], "single_candidate")
        self.assertFalse(json.loads(run.stdout)["verified"])
        self.assertEqual(subprocess.run(cmd + end, capture_output=True).returncode, 2)
        passed = subprocess.run(cli + [str(files / "matrix.json"), str(files / "affine.json"),
                                      "--diagnose"], capture_output=True)
        self.assertEqual(passed.returncode, 0)
        self.assertEqual(json.loads(passed.stdout)["diagnosis"]["case"], "verified")


class WorksheetTest(unittest.TestCase):
    def test_two_clicks_reach_each_explanation_no_unknown_fields_or_original_notes(self):
        from trace_review import render, read_json, worksheet
        import base64
        import hashlib
        import re
        matrix = read_json(ROOT / "examples/board.json")
        report = read_json(ROOT / "examples/four-steps.json")
        content = render(matrix, report)
        html = content.decode()
        self.assertEqual(content, (ROOT / "examples/trace.html").read_bytes())
        injected = dict(report, private_note="</script><img src='https://invalid.test/'>")
        self.assertEqual(content, render(matrix, injected))
        self.assertIn((ROOT / "LICENSE").read_text().strip(), html)
        self.assertNotIn("invalid.test", html)
        self.assertIn("connect-src 'none'", html)
        script = html.split("<script>")[1].split("</script>")[0]
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + digest + "'", html)
        self.assertNotRegex(script, re.compile(r"\b(fetch|XMLHttpRequest|localStorage|eval|innerHTML)\b"))
        sheet = worksheet(matrix, report)
        self.assertEqual(sheet["candidates"][1]["cell"]["fixed"], "4")
        first = sheet["tree"]["question"]["choices"]
        leaves = [p["next"]["steps"] for x in first for p in x["next"]["question"]["choices"]]
        self.assertEqual(sorted(leaves), [[1], [2], [3], [4]])

    def test_worksheet_respects_limit_and_never_replaces_an_existing_file(self):
        from trace_review import read_json, worksheet
        files = ROOT / "examples"
        report = read_json(files / "four-steps.json")
        with self.assertRaisesRegex(ValueError, "64 candidates"):
            worksheet([[1, 2], [10, 20]], dict(report, row_operations=[["add", 1, 0, -1]] * 65))
        base = [sys.executable, "-B", str(ROOT / "trace_review.py"),
                str(files / "board.json"), str(files / "four-steps.json")]
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "report.html"
            for flag in ("--out", "--check"):
                self.assertEqual(subprocess.run(base + [flag, str(dest)], capture_output=True).returncode, 0)
            dest.write_bytes(b"keep")
            for flag in ("--out", "--check"):
                self.assertEqual(subprocess.run(base + [flag, str(dest)], capture_output=True).returncode, 1)
                self.assertEqual(dest.read_bytes(), b"keep")

    def test_reports_without_an_ambiguous_trace(self):
        from trace_review import read_json, worksheet
        matrix = read_json(ROOT / "examples/matrix.json")
        for name, correct, number in [("affine.json", True, 0), ("wrong-step.json", False, 1)]:
            report = read_json(ROOT / "examples" / name)
            data = worksheet(matrix, report)
            self.assertEqual(data["verified"], correct)
            self.assertNotIn("question", data["tree"])
            self.assertEqual(len(data["candidates"]), number)
            self.assertFalse(data["example"])


if __name__ == "__main__":
    unittest.main()
