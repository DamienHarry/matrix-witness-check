"""Independent forward-only test for single multiplier diagnoses on small traces.

Run with Python 3.9+ from any directory. No third-party dependencies.
"""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import argparse
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from matrix_check import diagnose, verify  # noqa: E402


def history(rows, steps):
    current = [row[:] for row in rows]
    states = []
    for kind, dst, *args in steps:
        if kind == "swap":
            current[dst], current[args[0]] = current[args[0]], current[dst]
        elif kind == "add":
            for column in range(len(rows[0])):
                current[dst][column] += F(args[1]) * current[args[0]][column]
        elif kind == "scale":
            current[dst] = [x * F(args[0]) for x in current[dst]]
        else:
            raise AssertionError(kind)
        states.append([row[:] for row in current])
    return states


def cells(state):
    return [x for row in state for x in row]


def with_factor(steps, position, value):
    return steps[:position] + [steps[position][:-1] + [str(value)]] + steps[position+1:]


def reference(matrix, steps, goal):
    # The final cells depend affinely on any one multiplier with the others fixed.
    # Run from scratch with 1 and 2 to determine the line for every cell.
    if history(matrix, steps)[-1] == goal:
        return {}
    valid = {}
    for i, op in enumerate(steps):
        if op[0] == "swap":
            continue
        a, b = (cells(history(matrix, with_factor(steps, i, k))[-1]) for k in (1, 2))
        factors = {1 + (w - x) / (y - x) for w, x, y in zip(cells(goal), a, b) if x != y}
        if len(factors) != 1:
            continue
        value = factors.pop()
        if value == 0 and op[0] == "scale":
            continue
        path = history(matrix, with_factor(steps, i, value))
        if path[-1] == goal:
            valid[i+1] = (str(value), path)
    return valid


def strings(rows):
    return [list(map(str, row)) for row in rows]


def check(matrix, steps, goal, template):
    matrix = [[F(x) for x in row] for row in matrix]
    goal = [[F(x) for x in row] for row in goal]
    report = dict(template, row_operations=steps, reduced_augmented_rows=strings(goal))
    expected = reference(matrix, steps, goal)
    original = strings(matrix)
    result = diagnose(original, report)
    data = result["diagnosis"]
    assert result["verified"] == (history(matrix, steps)[-1] == goal)
    assert {c["step"]: c["replacement"] for c in data["candidates"]} == {
        k: v for k, (v, _) in expected.items()
    }, (matrix, steps, goal, data)
    for k, (value, _) in expected.items():
        trial = dict(report, row_operations=with_factor(steps, k-1, value))
        assert verify(original, trial, trace=True)["verified"]

    q = data["question"]
    if len(expected) < 2:
        assert q is None
    else:
        # Brute force every cell of every intermediate matrix, even the RHS.
        at, r, c = q["after"], q["row"], q["column"]
        votes = {}
        for k, (_, path) in expected.items():
            key = str(path[at-1][r][c])
            votes.setdefault(key, []).append(k)
        assert len(votes) == 2 and {x["value"]: x["steps"] for x in q["choices"]} == votes
        for key, ids in votes.items():
            reply = diagnose(original, report, [[at, r, c, key]])
            assert [t["step"] for t in reply["diagnosis"]["candidates"]] == ids
        from collections import Counter
        best = min(max(Counter(path[i][j][k] for _, path in expected.values()).values())
                   for i in range(len(steps)) for j in range(len(matrix))
                   for k in range(len(matrix[0])))
        assert best == max(map(len, votes.values()))
    return data["case"], len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="include traces up to four steps")
    opts = parser.parse_args()
    alphabet = [["add", 1, 0, -1], ["add", 0, 1, "1/2"], ["scale", 1, 2],
                ["scale", 0, -1], ["swap", 0, 1], ["add", 1, 0, 0]]
    fixtures = [
        ([[1, 2], [0, 0]], dict(rank_A=1, pivot_columns=[0], status="unique",
                                 particular=[2], nullspace=[])),
        ([[1, 1, 2], [0, 0, 0]], dict(rank_A=1, pivot_columns=[0], status="affine",
                                      particular=[2, 0], nullspace=[[-1, 1]])),
        ([[1, 2], [0, 1]], dict(rank_A=1, pivot_columns=[0], status="inconsistent")),
    ]
    total = count = 0
    categories = {}
    for goal, template in fixtures:
        for size in range(1, 5 if opts.full else 4):
            for prefix in product(alphabet, repeat=size):
                # Two independent starting matrices per operation list. One starts
                # at the goal. The other needs the second row to be reduced.
                for first, second in ((1, 0), (2, 3)):
                    matrix = [[first*x for x in goal[0]],
                              [y + second*x for x, y in zip(*goal)]]
                    witness = dict(template)
                    if template["status"] == "inconsistent":
                        witness["left_witness"] = [str(F(-second, first)), 1]
                    name, number = check(matrix, list(prefix), goal, witness)
                    categories[name] = categories.get(name, 0) + 1
                    total += 1
                    count += number
    assert {"verified", "no_single_multiplier", "single_candidate", "ambiguous"} <= categories.keys()
    print(total, "traces,", count, "candidate replays,", categories)


if __name__ == "__main__":
    main()
