"""Make a self-contained English/Chinese worksheet for a saved row-operation trace."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

from matrix_check import _analyze, _apply, _question, _steps, exact, parse_row, read_json

HERE = Path(__file__).resolve().parent
MAX_CANDIDATES = 64


def _questions(candidates, cells):
    result = {"steps": [c["step"] for c in candidates]}
    if len(candidates) < 2:
        return result
    question = _question(candidates, cells)
    if question is not None:
        for choice in question["choices"]:
            allowed = set(choice.pop("steps"))
            selected = [c for c in candidates if c["step"] in allowed]
            choice["next"] = _questions(selected, cells)
        result["question"] = question
    return result


def _explain(matrix, steps, candidates):
    """Include one changed cell per possible step, never the entire report."""
    by_step = {c["step"]: c for c in candidates}
    work = [parse_row(row, len(matrix[0])) for row in matrix]
    for i, step in enumerate(steps, 1):
        kind, target, source, factor = step
        if i in by_step:
            c = by_step[i]
            k = exact(c["replacement"])
            base = work[target] if kind == "scale" else work[source]
            col = next(j for j, x in enumerate(base) if x)
            initial = work[target][col]
            operand = base[col]
            fixed = k * operand + (0 if kind == "scale" else initial)
            c["cell"] = dict(column=col, before=str(initial), operand=str(operand), fixed=str(fixed))
        _apply(work, step)
        if i in by_step:
            by_step[i]["cell"]["observed"] = str(work[target][col])


def worksheet(matrix, report):
    result, cells = _analyze(matrix, report)
    trial = result["diagnosis"]
    candidates = trial["candidates"]
    if len(candidates) > MAX_CANDIDATES:
        raise ValueError("The worksheet supports up to 64 candidates. Use --diagnose for longer lists.")
    tree = _questions(candidates, cells)
    _explain(matrix, _steps(report, len(matrix)), candidates)
    # No input filenames, free-text fields or solution vectors are copied into the JSON.
    demo = (matrix == [[1, 2], [10, 20]] and report["row_operations"] ==
            [["add", 1, 0, "-4"], ["scale", 1, "1/2"], ["add", 1, 0, "-2"], ["add", 1, 0, "-2"]]
            and report["reduced_augmented_rows"] == [[1, 2], [0, 0]])
    return {"example": demo, "height": len(matrix), "variables": len(matrix[0]) - 1,
            "verified": result["verified"], "count": result["trace"]["operations"],
            "difference": result["trace"]["first_difference"],
            "candidates": candidates, "tree": tree}


def render(matrix, report):
    template = (HERE / "worksheet.html").read_text(encoding="utf-8")
    license_text = (HERE / "LICENSE").read_text(encoding="utf-8").strip()
    assert "--" not in license_text and template.count("__LICENSE__") == 1
    template = template.replace("__LICENSE__", license_text)
    data = json.dumps(worksheet(matrix, report), ensure_ascii=True, separators=(",", ":"))
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0].encode("utf-8")
    digest = base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
    assert template.count("__TRACE_DATA__") == template.count("__SCRIPT_DIGEST__") == 1
    return template.replace("__TRACE_DATA__", data).replace("__SCRIPT_DIGEST__", digest).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix")
    parser.add_argument("report")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="write a new HTML file with numerical details")
    group.add_argument("--check", type=Path, help="compare an existing worksheet with a fresh build")
    args = parser.parse_args()
    try:
        content = render(read_json(args.matrix), read_json(args.report))
        if args.out is not None:
            with args.out.open("xb") as f:
                f.write(content)
            print("Worksheet written. Check the numbers before sharing.")
        else:
            with args.check.open("rb") as f:
                if f.read(len(content) + 1) != content:
                    raise ValueError("Worksheet does not match")
            print("Worksheet matches.")
    except (OSError, ValueError, ZeroDivisionError, RecursionError) as error:
        parser.exit(1, f"Cannot prepare worksheet: {error}\n")


if __name__ == "__main__":
    main()
