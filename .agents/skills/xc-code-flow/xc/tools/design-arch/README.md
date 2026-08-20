# tools/design-arch

通用 CLI（规范名 `tool-da-*`；旧文件名为 CLI shim）。玩法规则 / 脚手架 jobs / hld 闸门实现在：

`knowledge/template/<profile>/design-arch/`

| 入口 | 说明 |
| --- | --- |
| `tool-da-mark-phase.py` | `phase=architected`；闸门经 `bundle.yaml.validation.tools` + `tool-common-bundle-gate-runner.py` 驱动，不硬编码检查脚本/默认 code_root |
| `tool-da-ensure-id-registry.py` | 系列 ID 段登记（引擎；号段预设 + 全新系列命名模板 + 内嵌 skill 领域名都是数据，在 `knowledge/template/<profile>/design-arch/series_id_presets.yaml`） |
| `tool-da-scaffold-game.py` | 转发 profile `tpl-da-script-scaffold-game.py` |
| `tool-da-validate-proto-artifacts.py` | 转发 profile `tpl-da-script-validate-proto-artifacts.py` |
| `tool-da-sync-proto-to-code-root.py` | 转发 profile `tpl-da-script-sync-proto-to-code-root.py` |
| `tool-da-check-hld-md.py` | 转发 profile `tpl-da-script-check-hld-md.py` |
| `tool-da-validate-config-xlsx.py` | 活动类 excel（若 profile 启用） |
| `tool-da-clean-from-arch-artifacts.py` | **从概要设计起重跑**（引擎；保留规则不写死具体切片名，见下）：先备份到 `xtemp/_archive/`，再清 hld/protocol/design/task/runtime + 系列代码，phase→`checked` |

`tool-da-clean-from-arch-artifacts.py` 保留判定用 `spec_` 前缀（各 profile 的 1-spec-clarify 切片
数量/命名不同，不在 tools/ 里逐一枚举）；`--game-id` 兜底的 `active_games.json` 路径读
`<profile>/design-arch/bundle.yaml.scaffold.active_games_path`（未传 `--profile` 时读
`change.yaml.project_profile`），不再是 Python 字面量兜底。

```bash
# 保留 spec_* / 澄清预览 / _meta；清掉 3-design-arch 及下游产物
py -3 .xflow/xc/tools/design-arch/tool-da-clean-from-arch-artifacts.py \
  --module-dir .xflow/xc/xtemp/<module> \
  --series-dir .xflow/xc/xcodeDev/game-mahjong/server/Logic/mahjong_server/src/game_<series> \
  --game-id 42320 --profile game-mahjong \
  --reset-phase checked
```
