# completeness-check scripts

麻将通用完整度探针。分三个维度：落点覆盖 / 实现深度 / 逻辑对齐（本脚本不算对照）。不写死某一玩法。

```bash
py -3 .xflow/xc/tools/common/tool-common-completeness-run.py --module <module>
```

可选：`--series` `--game` `--code-root` `--no-ai-report`。

| 文件 | 作用 |
| --- | --- |
| `tpl-cc-score.py` | 计分：设计符号落点 + 实现深度；缺口不进平均 |
| `tpl-cc-script-run.py` | CLI，写 `runtime/completeness_check/` |
| `test_tpl_cc_score.py` | 计分单测（含注释/子串/stub 负例） |
| `test_tpl_cc_run.py` | CLI 单测 |

测试：

```bash
py -3 test_tpl_cc_score.py
py -3 test_tpl_cc_run.py
```
