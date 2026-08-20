# game-mahjong · design-arch/scripts

| 文件 | 职责 |
| --- | --- |
| `tpl-da-script-scaffold-game.py` | **麻将脚手架规则**：`build_scaffold_jobs` / 命名简写 / 替换表（**不含** CMake；见 `fw-mah-cmake-short`） |
| `tpl-da-script-check-hld-md.py` | **hld 冻结闸门**：§4.1/§3/§5/§6 + 未决表 + SPEC 追溯 + MsgGameConfig 对齐 + §5⊆§4.1 + `DA_FAN_ID_SEGMENT` + `DA_SCORE_TYPE_ENUM` / `DA_SCORE_FLOW_SEQ` / `DA_KEEP_LAYER` |
| `tpl-da-script-validate-proto-artifacts.py` | **proto 规范闸门**：proto3/package/lml 引用/禁平行 ID/禁平行财神揭晓/可选 code_root 同步校验 |
| `tpl-da-script-sync-proto-to-code-root.py` | **proto→code_root 落盘**：`game_<series>/...` 目录布局（麻将系列专属假设） |

以上三个 `tpl-da-script-*.py` 均由 `tools/design-arch/tool-da-*.py`（通用 launcher）转发调用，也被
`bundle.yaml.validation.tools` + `tool-common-bundle-gate-runner.py` 驱动的 `mark_phase` 间接调用。

```bash
py -3 .xflow/xc/tools/design-arch/tool-da-check-hld-md.py --module-dir .xflow/xc/xtemp/<module>
```

**执行引擎**（拷贝/改名/改写）在：

`.xflow/xc/tools/common/tool-common-scaffold-engine.py`（旧名 `scaffold_engine.py` 为 import shim）

**CLI 入口**：

```bash
py -3 .xflow/xc/tools/design-arch/tool-da-scaffold-game.py \
  --profile game-mahjong \
  --code-root .xflow/xc/xcodeDev/game-mahjong/server/Logic/mahjong_server \
  --series hzmj --game std --mode auto
```

勿在本目录写完整 argparse/拷贝循环；换牌类 profile 只换 `build_scaffold_jobs`。

命名/分类不确定时：Agent 先向用户确认 `series`、`game`、`mode(new|existing)`，再跑 CLI（见 `rules/tpl-da-rule-01-overview.md`「空工程确认」）。
