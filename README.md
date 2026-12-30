# Matrix Witness Check

**A correct answer can hide a wrong calculation.** Check a solution to a small rational linear system, replay row operations and find which multiplier changes could explain a discrepancy.

[**Try a four-step example**](https://damienharry.github.io/DamienHarry/projects/matrix-witness/examples/trace.html#en) · [Save the offline worksheet](examples/trace.html) · [中文指南](README.zh-CN.md)

[![The recorded steps give minus one instead of zero. A reading of 3 or 4 separates the possible changes into two groups.](docs/trace.png)](https://damienharry.github.io/DamienHarry/projects/matrix-witness/examples/trace.html#en)

## Four possible corrections. Which one fits your notes?

The equations `x = 2` and `10x = 20` have the same solution. Elimination should leave a zero second row. In this [recorded calculation](examples/four-steps.json), the first entry of that row goes from `10` to `6`, `3`, `1` and finally `−1`.

| Evidence available | Steps still possible |
| --- | --- |
| Only the final matrix | 1, 2, 3, 4 |
| After step 2 you wrote `4` | 1, 2 |
| After step 1 you wrote `6` as well | 2 |

Choose **4**, then **6** in the [worksheet](https://damienharry.github.io/DamienHarry/projects/matrix-witness/examples/trace.html#en). Replacing `1/2` with `2/3` in step 2 gives `6 × 2/3 = 4`. Both later subtractions now leave the intended zero. Go back and try **8** for the second reading. A different step fits.

### Reproduce the example

Use Python 3.9+ from this directory. The checker and worksheet generator use the standard library.

```sh
python matrix_check.py examples/board.json examples/four-steps.json --diagnose
python matrix_check.py examples/board.json examples/four-steps.json --diagnose --observe examples/after-two.json
python matrix_check.py examples/board.json examples/four-steps.json --diagnose --observe examples/two-readings.json
```

All three commands print JSON and **exit 1**. The mathematical conclusion is correct. The written trace still fails, even when only one possible correction remains. Edit a copy and rerun `--trace` to check the change.

To make a local worksheet, supply a new output filename.

```sh
python trace_review.py examples/board.json examples/four-steps.json --out review.html
```

Open `review.html` offline. You can undo readings or switch languages. Reload to clear choices. The page includes numbers from the calculation, including proposed factors. Inspect them before sharing. It omits filenames, free text and full solution vectors. Generating a worksheet checks that a page could be created. Use `matrix_check.py` for a pass or fail signal.

### What the diagnosis assumes

- The input, final rows, pivots, operation order and row indices are fixed. Exactly one **add** or **scale** multiplier may change. A scale must remain nonzero. Multiple mistakes, a missing swap or a copied row number fall outside the model.
- `--diagnose` checks the conclusion first. It accepts well-formed, invertible steps and a reduced coefficient block. A bad solution, malformed input or unsupported step fails with a message on stderr. A well-formed disagreement prints JSON on stdout.
- `--observe FILE` accepts up to 256 distinct cells as `[after, row, column, value]` entries in a JSON array. Steps start at 1. Rows and columns start at 0. The last column is the right-hand side. Use independent notes from **the same sequence of operations**.
- A change at step *j* must agree with the written steps up to *j − 1*. From *j* onward, undoing the unchanged suffix of the trace from the stated result determines every cell. The checker tests each possible join using exact fractions, including the right-hand side.
- Each intermediate cell can therefore have at most two values across the candidates. The suggested cell minimizes the larger group left by either reading. If no distinguishing cell fits the input limits, the question is empty. Missing evidence leaves multiple possibilities. A candidate does not establish what the author intended.
- The HTML writer supports up to 64 candidates. The command line supports the full trace limit. [See the reasoning and the independent test](docs/diagnosis.md).

## Check a solution without a worksheet

```sh
python matrix_check.py examples/matrix.json examples/affine.json
python matrix_check.py examples/matrix.json examples/duplicate.json
python -m unittest -v
```

The second command rejects a plausible-looking report that lists two valid directions but uses the same direction twice. Success prints a JSON object and returns 0; rejected or unreadable input gives a reason on stderr and returns 1.

## Would the calculation on the page produce those rows?

```sh
python matrix_check.py examples/matrix.json examples/affine.json --trace
python matrix_check.py examples/matrix.json examples/wrong-step.json --trace
```

[The second report](examples/wrong-step.json) has a correct answer. The line
`["add", 1, 0, "-3"]` should have used `"-2"`. The default check accepts
the mathematical conclusion. With `--trace` the checker finds a disagreement
at row 1, column 0 in the resulting matrix (zero-based). A mismatch identifies
a differing final cell. Run `--diagnose` on the same files to find the sole one-multiplier change that fits this example.

Trace mode additionally requires `row_operations`, `pivot_columns` and
`reduced_augmented_rows`. Each instruction must be an invertible swap, a
nonzero scale or the addition of a multiple of a different row. The resulting
coefficient block must be in reduced row echelon form. The rightmost column
is carried along in full, including contradictions like `0 = 5`. The method
does not require the same pivot choices as a particular solver.

Row indices are zero-based. Malformed instructions report one-based step
numbers. Limits are 2,048 operations and 4,096 bits per intermediate
numerator or denominator. The usual input bounds still apply to saved fields.

## Accepted reports

The matrix file is a JSON array of augmented rows. The last entry of each row is the right-hand side. Numbers are JSON integers or quoted exact rationals, such as `"1/3"`, `"0.1"`, or `"2e-3"` (not JSON floats).

- For a **unique or affine** solution, the report contains `status`, `rank_A`, `particular`, and a list of `nullspace` vectors. The checker computes the actual coefficient rank, checks the solution and every homogeneous direction, and verifies that the independent directions span the full nullspace by rank–nullity. Unique reports have an empty direction list.
- For an **inconsistent** system, the report contains `status: "inconsistent"`, `rank_A`, and `left_witness`. Multiplying the rows by these weights must give zero coefficients and a right-hand side of exactly 1.
- The default mode verifies the mathematical conclusion alone. Only `--trace` or `--diagnose` checks the recorded work. Limits are 32 rows and variables, 256 KiB per JSON file, 512 bits per reduced numerator or denominator, a 4096-bit row denominator LCM, at most 320 characters per quoted number, and exponent magnitude at most 150.

Compatible with reports from the [Matrix Witness solver in DamienHarry’s catalog](https://github.com/DamienHarry/DamienHarry/tree/main/projects/matrix-witness). This standalone verifier was written independently and includes no solver code. The positive example was generated using the catalog solver.

MIT, see [LICENSE](LICENSE).
