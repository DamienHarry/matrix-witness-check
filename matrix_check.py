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


def verify(matrix, report):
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
    return {"verified": True, "status": status, "rank_A": actual_rank}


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
    return json.loads(data.decode("utf-8"),
                      object_pairs_hook=no_duplicate_keys, parse_constant=bad_constant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", help="Path to augmented matrix JSON")
    parser.add_argument("report", help="Path to solver report JSON")
    args = parser.parse_args()
    try:
        summary = verify(read_json(args.matrix), read_json(args.report))
    except (OSError, ValueError, ZeroDivisionError, RecursionError) as e:
        parser.exit(1, f"Not verified: {e}\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
