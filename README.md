# Matrix Witness Check · 解空间验真

**A valid solution is not proof that you found every solution.** This offline checker verifies saved certificates for small rational linear systems. It rechecks the original equations and distinguishes a correct particular solution from a complete description of the solution set.

给它原增广矩阵和求解报告，它会检验解是否正确、自由方向是否漏掉或重复，以及所谓“无解”是否真的能推出矛盾。所有运算使用精确有理数，不以浮点误差阈值判断。

## Try it (Python 3.9+, no dependencies)

```sh
python matrix_check.py examples/matrix.json examples/affine.json
python matrix_check.py examples/matrix.json examples/duplicate.json
python -m unittest -v
```

The second command rejects a plausible-looking report that lists two valid directions but uses the same direction twice. Success prints a JSON object and returns 0; rejected or unreadable input gives a reason on stderr and returns 1.

## Accepted reports

The matrix file is a JSON array of augmented rows: the last entry of each row is the right-hand side. Numbers are JSON integers or quoted exact rationals, such as `"1/3"`, `"0.1"`, or `"2e-3"` (not JSON floats).

- **Unique or affine:** The report contains `status`, `rank_A`, `particular`, and a list of `nullspace` vectors. The checker computes the actual coefficient rank, checks the solution and every homogeneous direction, and verifies that the independent directions span the full nullspace by rank–nullity. Unique reports have an empty direction list.
- **Inconsistent:** The report contains `status: "inconsistent"`, `rank_A`, and `left_witness`. Multiplying the rows by these weights must give zero coefficients and a right-hand side of exactly 1.
- **Scope:** The certificate validates the mathematical conclusion, not its origin or the solver’s intermediate row-operation log. Optional trace and reduced-row fields are ignored. Limits: 32 rows and variables, 256 KiB per JSON file, 512 bits per reduced numerator or denominator, a 4096-bit row denominator LCM, at most 320 characters per quoted number, and exponent magnitude at most 150.

Compatible with reports from the [Matrix Witness solver in DamienHarry’s catalog](https://github.com/DamienHarry/DamienHarry/tree/main/projects/matrix-witness). This standalone verifier was written separately; no solver code is bundled. The positive example was generated using the catalog solver.

MIT, see [LICENSE](LICENSE).
