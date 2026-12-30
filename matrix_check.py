"""Independently check the mathematical claims in a Matrix Witness JSON report."""
from fractions import Fraction
import argparse
import json
from math import lcm
import re
import stat


MAX_BYTES = 256 * 1024
MAX_BITS = 512
MAX_ROW_BITS = 4096
EXACT_NUMBER = re.compile(
    r"[+-]?(?:[0-9]+/[0-9]+|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE](?P<exp>[+-]?[0-9]+))?)"
)


def exact(value):
    if type(value) is str:
        text = value.strip()
        match = EXACT_NUMBER.fullmatch(text) if len(text) <= 320 else None
        if not match or (match["exp"] and abs(int(match["exp"])) > 150):
            raise ValueError("Expected a bounded integer, fraction, or quoted decimal")
    elif type(value) is int and value.bit_length() <= MAX_BITS:
        text = value
    else:
        raise ValueError("Use exact integers or rational strings within the size limit")
    out = Fraction(text)
    if max(out.numerator.bit_length(), out.denominator.bit_length()) > MAX_BITS:
        raise ValueError("An exact value is larger than 512 bits")
    return out


def parse_row(values, width):
    if not isinstance(values, list) or len(values) != width:
        raise ValueError("Expected a list of length " + str(width))
    return [exact(value) for value in values]


def rank(rows, width):
    """Clear denominators row by row and use fraction-free elimination."""
    mat = []
    for row in rows:
        scale = lcm(*(value.denominator for value in row))
        if scale.bit_length() > MAX_ROW_BITS:
            raise ValueError("Row denominator LCM exceeds the 4096-bit limit")
        mat.append([value.numerator * (scale // value.denominator) for value in row])
    i = 0
    last = 1
    for j in range(width):
        k = next((k for k in range(i, len(mat)) if mat[k][j]), None)
        if k is None:
            continue
        mat[i], mat[k] = mat[k], mat[i]
        pivot = mat[i][j]
        for r in range(i + 1, len(mat)):
            factor = mat[r][j]
            for c in range(j + 1, width):
                numerator = mat[r][c] * pivot - factor * mat[i][c]
                mat[r][c], remainder = divmod(numerator, last)
                if remainder:
                    raise ArithmeticError("Internal non-exact elimination step")
            mat[r][j] = 0
        last = pivot
        i += 1
        if i == len(mat):
            break
    return i


def _steps(report, count):
    """Validate once. Store exact multipliers so both directions use the same steps."""
    raw = report.get("row_operations")
    if not isinstance(raw, list) or len(raw) > 2048:
        raise ValueError("Expected row_operations with at most 2048 steps")

    def index(value):
        if type(value) is not int or not 0 <= value < count:
            raise ValueError("Row index must be a zero-based integer in range")
        return value

    steps = []
    for number, op in enumerate(raw, 1):
        try:
            if not isinstance(op, list) or not op or op[0] not in ("swap", "scale", "add"):
                raise ValueError("Unknown row operation")
            kind = op[0]
            if len(op) != (4 if kind == "add" else 3):
                raise ValueError("Wrong number of operands")
            target = index(op[1])
            source = None if kind == "scale" else index(op[2])
            if target == source:
                raise ValueError("Use two distinct rows")
            factor = None if kind == "swap" else exact(op[-1])
            if kind == "scale" and not factor:
                raise ValueError("Scale factor must be nonzero")
            steps.append((kind, target, source, factor))
        except (ValueError, ZeroDivisionError) as error:
            raise ValueError(f"Trace step {number}: {error}") from None
    return steps


def _fits(value, bits):
    return max(value.numerator.bit_length(), value.denominator.bit_length()) <= bits


class _TooWide(ValueError):
    pass


def _apply(work, step, inverse=False):
    """All three operations replace or exchange rows, never edit a shared row in place."""
    kind, target, source, factor = step
    if kind == "swap":
        work[target], work[source] = work[source], work[target]
        return
    if kind == "scale":
        k = 1 / factor if inverse else factor
        row = [x * k for x in work[target]]
    else:
        k = -factor if inverse else factor
        row = [x + k * y for x, y in zip(work[target], work[source])]
    if any(not _fits(value, MAX_ROW_BITS) for value in row):
        raise _TooWide("Intermediate fraction exceeds 4096 bits")
    work[target] = row


def _forward(rows, steps, observations):
    # If a saved cell disagrees after step i, a single repair has to be at or before i.
    work = rows.copy()
    missed = []
    for i, step in enumerate(steps, 1):
        try:
            _apply(work, step)
        except _TooWide as error:
            raise ValueError(f"Trace step {i}: {error}") from None
        for row, col, value in observations.get(i, ()):
            if work[row][col] != value:
                missed.append(i)
    return work, missed


def _claimed(rows, report):
    stated = report.get("reduced_augmented_rows")
    if not isinstance(stated, list) or len(stated) != len(rows):
        raise ValueError("Expected reduced_augmented_rows matching the input dimensions")
    return [parse_row(row, len(rows[0])) for row in stated]


def _first_difference(actual, wanted):
    for i, (row, claim) in enumerate(zip(actual, wanted)):
        for j, (value, saved) in enumerate(zip(row, claim)):
            if value != saved:
                return {"row": i, "column": j, "replayed": str(value), "stated": str(saved)}
    return None


def _pivots(work, report):
    pivots = []
    m = len(work)
    for i, row in enumerate(work):
        # Reduce only the coefficient columns. An inconsistent system can
        # retain arbitrary right-hand sides in a trailing zero-coefficient row.
        pivot = next((j for j, value in enumerate(row[:-1]) if value), None)
        if pivot is not None:
            if len(pivots) != i or (pivots and pivot <= pivots[-1]):
                raise ValueError("Leading coefficient positions are not in echelon order")
            if row[pivot] != 1 or any(work[k][pivot] for k in range(m) if k != i):
                raise ValueError(f"Coefficient column {pivot} is not reduced")
            pivots.append(pivot)
    claim = report.get("pivot_columns")
    if not isinstance(claim, list) or any(type(x) is not int for x in claim) or claim != pivots:
        raise ValueError("Claimed pivot_columns disagree with the replayed rows")
    return pivots


def replay(rows, report):
    """Verify an elementary row trace without making the solver's pivot choices."""
    steps = _steps(report, len(rows))
    work, _ = _forward(rows, steps, {})
    diff = _first_difference(work, _claimed(rows, report))
    if diff:
        raise ValueError(f"Trace result disagrees at row {diff['row']}, column {diff['column']} (zero-based)")
    return {"operations": len(steps), "pivot_columns": _pivots(work, report)}


def verify(matrix, report, *, trace=False):
    if not isinstance(matrix, list) or not 1 <= len(matrix) <= 32:
        raise ValueError("Expected 1–32 equations")
    if not isinstance(matrix[0], list) or not 2 <= len(matrix[0]) <= 33:
        raise ValueError("Expected 1–32 variables and a right-hand side")
    if not isinstance(report, dict):
        raise ValueError("Expected a JSON object report")
    n = len(matrix[0]) - 1
    rows = [parse_row(row, n + 1) for row in matrix]
    coefficients = [r[:-1] for r in rows]
    rhs = [r[-1] for r in rows]
    actual_rank = rank(coefficients, n)
    if type(report.get("rank_A")) is not int or report["rank_A"] != actual_rank:
        raise ValueError("Claimed rank does not match the coefficient matrix")
    status = report.get("status")
    if status == "inconsistent":
        if "particular" in report or "nullspace" in report:
            raise ValueError("An inconsistent report must not contain solution fields")
        y = parse_row(report.get("left_witness"), len(rows))
        if any(sum(x * w for x, w in zip(col, y)) for col in zip(*coefficients)):
            raise ValueError("Contradiction witness must annihilate every coefficient column")
        if sum(x * w for x, w in zip(rhs, y)) != 1:
            raise ValueError("Contradiction witness must give exactly 1 on the right-hand side")
    else:
        nullity = n - actual_rank
        if status != ("affine" if nullity else "unique"):
            raise ValueError("Status does not match the nullity")
        if "left_witness" in report:
            raise ValueError("Consistent report cannot include a contradiction witness")
        x = parse_row(report.get("particular"), n)
        if any(sum(a * b for a, b in zip(row, x)) != target for row, target in zip(coefficients, rhs)):
            raise ValueError("Particular solution does not solve the system")
        basis = report.get("nullspace")
        if not isinstance(basis, list) or len(basis) != nullity:
            raise ValueError("Incorrect number of basis directions")
        basis = [parse_row(v, n) for v in basis]
        if any(sum(a * b for a, b in zip(row, v)) for row in coefficients for v in basis):
            raise ValueError("A basis direction is not in the kernel")
        if rank(basis, n) != nullity:
            raise ValueError("Basis directions are not independent")
    summary = {"verified": True, "status": status, "rank_A": actual_rank}
    if trace:
        summary["trace"] = replay(rows, report)
    return summary


def _observations(entries, count, height, width):
    # Coordinates are checked even if the unedited trace already agrees.
    if not isinstance(entries, list) or len(entries) > 256:
        raise ValueError("Use a list of at most 256 observations")
    grouped, seen = {}, set()
    for number, item in enumerate(entries, 1):
        if not isinstance(item, list) or len(item) != 4:
            raise ValueError(f"Observation {number}: use [after, row, column, value]")
        after, row, col, value = item
        if (any(type(x) is not int for x in (after, row, col)) or
                not 1 <= after <= count or not 0 <= row < height or not 0 <= col < width):
            raise ValueError(f"Observation {number}: step or cell out of range")
        key = (after, row, col)
        if key in seen:
            raise ValueError(f"Observation {number}: duplicate cell at the same step")
        seen.add(key)
        grouped.setdefault(after, []).append((row, col, exact(value)))
    return grouped


def _replacement(before, required, step):
    """At most one multiplier can turn this target row into the required row."""
    kind, target, source, factor = step
    if kind == "swap":
        return None
    if kind == "scale":
        base, change = before[target], required[target]
    else:
        base = before[source]
        change = [b - a for a, b in zip(before[target], required[target])]
    column = next((i for i, value in enumerate(base) if value), None)
    if column is None:
        return None
    k = change[column] / base[column]
    if k == factor or (kind == "scale" and not k) or not _fits(k, MAX_BITS):
        return None
    if any(x * k != y for x, y in zip(base, change)):
        return None
    return {"operation": kind, "target": target, "source": source,
            "recorded": str(factor), "replacement": str(k)}


def _readable_cell(actual, required, different):
    # Ask about a small value when possible. Either reply must round-trip via exact().
    best = None
    for i in different:
        for j, (a, b) in enumerate(zip(actual[i], required[i])):
            if a == b or not (_fits(a, MAX_BITS) and _fits(b, MAX_BITS)):
                continue
            size = max(a.numerator.bit_length(), a.denominator.bit_length(),
                       b.numerator.bit_length(), b.denominator.bit_length())
            if best is None or (size, i, j) < best[:3]:
                best = (size, i, j, a, b)
            if size <= 1:
                return best
    return best


def _question(candidates, cells):
    """Minimize the larger of the two groups a single cell reading can leave."""
    ids = [c["step"] for c in candidates]
    best, k = None, len(ids)
    for at, (size, row, col, actual, required) in cells:
        # Boundaries arrive in descending order from the backward pass.
        while k and ids[k - 1] > at:
            k -= 1
        if k == 0 or k == len(ids):
            continue
        score = (max(k, len(ids) - k), size, at, row, col)
        if best is None or score < best[0]:
            best = (score, at, row, col, k, actual, required)
    if best is None:
        return None
    _, at, row, col, k, actual, required = best
    return {"after": at, "row": row, "column": col,
            "choices": [{"value": str(actual), "steps": ids[k:]},
                        {"value": str(required), "steps": ids[:k]}]}


def diagnose(matrix, report, observations=()):
    """Test every one-multiplier repair with the input, final rows and other steps fixed.

    A repair at j follows the recorded trajectory before j and the unique inverse
    trajectory from the stated result at and after j. Only the join needs solving.
    The supplied data is never modified. A possible repair never verifies bad work.
    """
    return _analyze(matrix, report, observations)[0]


def _analyze(matrix, report, observations=()):
    """Expose possible checkpoints to the local HTML writer as well as the CLI."""
    answer = verify(matrix, report)
    rows = [parse_row(row, len(matrix[0])) for row in matrix]
    steps = _steps(report, len(rows))
    seen = _observations([] if observations == () else observations, len(steps), len(rows), len(rows[0]))
    actual, missed = _forward(rows, steps, seen)
    required = _claimed(rows, report)
    pivots = _pivots(required, report)
    diff = _first_difference(actual, required)
    correct = diff is None and not missed
    answer.update(verified=correct, solution_verified=True,
                  trace={"operations": len(steps), "pivot_columns": pivots,
                         "first_difference": diff, "observations": len(observations),
                         "disagreements": len(missed)})
    candidates, cells = [], []
    earliest, latest = 1, min(missed, default=len(steps))
    if diff is not None:
        for i in range(len(steps), 0, -1):
            # A value that disagrees with the inverse trajectory forces the edit later.
            if any(required[r][c] != value for r, c, value in seen.get(i, ())):
                earliest = max(earliest, i + 1)
            different = [r for r in range(len(rows)) if actual[r] != required[r]]
            if i < len(steps):
                cell = _readable_cell(actual, required, different)
                if cell is not None:
                    cells.append((i, cell))
            step = steps[i - 1]
            _apply(actual, step, inverse=True)
            if different == [step[1]]:
                fix = _replacement(actual, required, step)
                if fix is not None:
                    candidates.append({"step": i, **fix})
            try:
                _apply(required, step, inverse=True)
            except _TooWide:
                # Every earlier change would pass through this out-of-bounds row.
                break

    remaining = [c for c in reversed(candidates) if earliest <= c["step"] <= latest]
    if correct:
        case = "verified"
    elif not remaining:
        case = "observations_conflict" if candidates or not diff else "no_single_multiplier"
    else:
        case = "single_candidate" if len(remaining) == 1 else "ambiguous"
    answer["diagnosis"] = {"case": case, "before_observations": len(candidates),
                           "candidates": remaining, "question": _question(remaining, cells)}
    return answer, cells


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key[:60])
        result[key] = value
    return result


def bad_constant(value):
    raise ValueError("Non-JSON numeric value: " + value)


def read_json(path):
    import os

    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as source:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Expected a regular JSON file")
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Each input JSON file is limited to 256 KiB")
    return json.loads(data.decode("utf-8-sig"),
                      object_pairs_hook=no_duplicate_keys, parse_constant=bad_constant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", help="Path to augmented matrix JSON")
    parser.add_argument("report", help="Path to solver report JSON")
    parser.add_argument("--trace", action="store_true",
                        help="also replay row operations and check the final rows and coefficient pivots")
    parser.add_argument("--diagnose", action="store_true",
                        help="test single multiplier changes and suggest a cell to inspect")
    parser.add_argument("--observe", metavar="FILE",
                        help="with --diagnose, supply saved [after, row, column, value] cells as JSON")
    args = parser.parse_args()
    if args.observe is not None and not args.diagnose:
        parser.error("--observe requires --diagnose")
    try:
        matrix, report = read_json(args.matrix), read_json(args.report)
        if args.diagnose:
            cells = read_json(args.observe) if args.observe is not None else []
            summary = diagnose(matrix, report, cells)
        else:
            summary = verify(matrix, report, trace=args.trace)
    except (OSError, ValueError, ZeroDivisionError, RecursionError) as e:
        parser.exit(1, f"Not verified: {e}\n")
    print(json.dumps(summary, indent=2 if args.diagnose else None))
    if not summary["verified"]:
        parser.exit(1)


if __name__ == "__main__":
    main()
