# Matrix Witness Check · 矩阵演算核对

**答案正确，演算过程也可能有错。** 用精确分数核对解集，逐步回放行变换。若最终矩阵对不上，程序会列出只改一个倍数就能解释结果的所有候选，并提示再看笔记里的哪一格。

[**打开四步示例**](https://damienharry.github.io/DamienHarry/projects/matrix-witness/examples/trace.html#zh) · [保存离线页面](examples/trace.html) · [English](README.md)

## 从四种可能缩小到一种

第 0 行是 `x = 2`，第 1 行是 `10x = 20`。消元后第 1 行应当全为零。[这份记录](examples/four-steps.json)把第 1 行的第一个数从 `10` 依次变成 `6、3、1、−1`。

| 手上的证据 | 仍有可能出错的步骤 |
| --- | --- |
| 只有最后的结果 | 1、2、3、4 |
| 第 2 步后这一格是 `4` | 1、2 |
| 同时确认第 1 步后是 `6` | 2 |

在[交互页面](https://damienharry.github.io/DamienHarry/projects/matrix-witness/examples/trace.html#zh)依次选 **4** 和 **6**。第 2 步的倍数如果是 `2/3`，就有 `6 × 2/3 = 4`，再减两次 2 正好归零。撤销一次，把第二个答案改成 **8**，看看结果怎样变化。

[![手机上的矩阵核对页面。选择第 2 步后的数值 3 或 4，各能排除两种改法。](docs/trace-zh.png)](https://damienharry.github.io/DamienHarry/projects/matrix-witness/examples/trace.html#zh)

## 在本机复现

使用 Python 3.9 或更高版本，无需安装额外依赖。在项目目录中逐条运行。

```sh
python matrix_check.py examples/board.json examples/four-steps.json --diagnose
python matrix_check.py examples/board.json examples/four-steps.json --diagnose --observe examples/after-two.json
python matrix_check.py examples/board.json examples/four-steps.json --diagnose --observe examples/two-readings.json
```

以上三条都输出 JSON，退出码均为 **1**。结论正确，但原始过程仍有错误。即使只剩一个候选，程序也不会自动通过。请在副本上修改，再用 `--trace` 回放核对。

```sh
python trace_review.py examples/board.json examples/four-steps.json --out review.html
```

使用尚不存在的输出文件名。打开 `review.html`，点右上角「中文」。可以撤销读数，刷新后清空选择。文件包含演算中的数字与建议倍数，分享前请先查看。不复制输入文件名、自由文本或完整解向量。生成页面成功仅代表文件写入成功，判断演算是否通过请用 `matrix_check.py`。

## 使用范围

- 只允许把一次行加法或行缩放的倍数换掉。原始矩阵、行号、顺序、主元位置与报告中的最终矩阵保持不变。行缩放的倍数不能为零。若漏写了行交换、抄错行号或多步同时出错，这个模型无法判断真实原因。
- `--observe` 使用来自**同一套步骤**的独立记录。JSON 文件是一个数组，最多写 256 个不同位置。每条写成 `[步骤, 行, 列, 数值]`。步骤从 1 开始，表示做完该步之后。行列从 0 开始，最后一列是等号右侧。例如 `[[2,1,0,"4"]]`。
- 若只改第 *j* 步，则这一步之前与原始回放一致。之后的操作都可逆，从报告所写结果倒推即可知道修改后应出现的数值。因此每一格最多有两个读数。程序会选取能让最坏情况下剩余候选数最少的一格。
- 如果无可区分且符合输入范围的单元格，程序不再提问。符合当前记录的改法仍有可能并非原作者的真实计算。交互报告最多展示 64 个候选，超过时请用命令行。
- 仅检查结论时，用 `python matrix_check.py examples/matrix.json examples/affine.json`。加 `--trace` 检查行变换。加 `--diagnose` 可定位候选。结论错误、数据格式不合要求时直接报错。

[矩阵和报告格式](README.md#accepted-reports) · [推导与独立验证](docs/diagnosis.md) · [MIT 许可](LICENSE)
