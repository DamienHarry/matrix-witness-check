# Checking a single multiplier against a written calculation

The conclusion, the list of recorded operations and the claimed final matrix are three separate claims. The checker verifies the solution certificate first. Diagnosis additionally requires a valid operation list and a reduced coefficient block with the claimed pivot columns. A nonzero right-hand side can remain in a zero-coefficient row of an inconsistent system.

## The two matrices at a step

Let `A[i]` be the matrix after replaying the first `i` recorded operations. Let `B[i]` be the matrix obtained by starting at the claimed result and undoing steps from the end through `i + 1`. The original matrix is `A[0]`. The stated result is `B[n]`.

All the allowed operations are invertible. If we change only step `j`, the only possible history follows `A[i]` for `i < j` and `B[i]` for `i ≥ j`. At that step, the new operation has to carry `A[j-1]` to `B[j]`. This condition is necessary and sufficient, including the right-hand side.

- Only the target row can change. Any disagreement in a different row rules out the step.
- For a scaling, the desired row must equal `k` times the original target row, with `k ≠ 0`.
- For an addition, the desired row minus the original target row must equal `k` times the source row.
- A nonzero entry determines the only possible multiplier. Test it on every column. Multiplying an all-zero row by a different number cannot repair a discrepancy.

A forward pass obtains `A[n]`. A backward pass walks both matrices in reverse. The program stores the current matrices, validated steps, observations, candidate records and one potential question per boundary. It never stores a full matrix per step. With `n` operations on `m` rows of width `w`, the diagnosis after checking the solution takes `O(nmw)` rational comparisons and operations in the worst case. The cost of each depends on the size of the fractions.

If an inverse step on the claimed-result side exceeds the intermediate bit limit, every earlier repair would have to pass through that same oversized state. Stop looking earlier while retaining the current and later candidates.

## Choosing one cell

After step `i`, all remaining changes at steps `1…i` require the value in `B[i]`. Every later change preserves the value in `A[i]`. A saved observation therefore limits the step to a prefix, a suffix, all steps or none.

For a candidate set of size `N`, a differing entry splits it into groups of sizes `k` and `N − k`. The checker minimizes `max(k, N − k)` over all intermediate cells whose two readings fit the numerical input limits. It favors smaller values when choosing between equal splits. This is a one-question guarantee. It makes no prediction about what the author actually wrote. If neither reading matches, review the assumptions.

## Reproduce the tests

Run from the repository root with a standard Python installation.

```sh
python -m unittest -v
python dev/check_choices.py --full
python trace_review.py examples/board.json examples/four-steps.json --check examples/trace.html
```

The independent check changes one factor at a time and runs the entire calculation forward with factors 1 and 2. The final value of each cell is affine in that one factor. The two forward runs determine its slope. The program solves for a possible factor and replays it from the original matrix. It also tries every intermediate cell on all surviving paths to check the suggested split.

Across 9,324 small traces with one to four steps, this test covers 550 matching traces, 900 with a single candidate, 533 ambiguous traces and 7,341 with no possible one-factor repair. It rechecks 2,232 candidate reports through the regular trace verifier. These finite examples exercise the implementation. They do not cover every input.

For optional browser checks, install Playwright and a browser engine in a development environment. Run `python dev/browser.py` with `TEST_ENGINE` set to `chromium`, `firefox` or `webkit`. Chromium serves the file in memory. Firefox and WebKit use local files. The tests block external requests. Set `AXE_SOURCE` to a local copy of axe-core for accessibility checks in Chromium.
