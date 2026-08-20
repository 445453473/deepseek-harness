# game-mahjong · design-detail/scripts

> **归属标注（强制 · 见 `../rules/tpl-dd-rule-00-file-ownership.md` §1.1）**：脚本命名受 `AGENTS.md §5.2` 的 `tool-dd-*` ↔ `tpl-dd-script-*` 机器映射约束，文件名本身不套 `-server`/`-client` 后缀；改用**目录**区分归属——只服务一端的脚本放对应 `server/` / `client/` 子目录，双端共用脚本留在本目录（扁平）。**逻辑侧专用**脚本禁止被客户端 lane 改动，反之亦然；**双端共用**脚本改动前须确认不破坏另一端行为。

## 目录结构

```text
scripts/
  tpl-dd-script-check-design-md.py       # 双端共用（--lane 参数化）
  tpl-dd-script-ensure-design-dirs.py    # 双端共用
  server/
    tpl-dd-script-plan-parallel-waves.py     # 逻辑侧专用
    tpl-dd-script-scaffold-l0-from-hld.py    # 逻辑侧专用
  client/
    README.md                                # 预留，当前无客户端专属脚本
```

| 文件 | 归属 | 职责 |
| --- | --- | --- |
| `tpl-dd-script-check-design-md.py` | 双端共用（`--lane` 参数化） | **profile 详细设计闸门**：薄 L0 + L1；Step/焊装优先 `M-flow`；**②/③ FN ≥5 行步骤**；HC-A9；**手牌依赖序**（发牌前选手牌 FAIL）；**轴 B**（hld 已写续打则禁「胡后即终局+①」）；**RC-POWER-LAYER**（SPEC 已声明→②/③ Judge FN，① 内联不算）；**RC-TILE-SUIT**（mah↔suit 钉编码，禁 `+1==`）；**HC-G6** 触发用结构不绑玩法；见 rules §12/§13/§15b |
| `tpl-dd-script-ensure-design-dirs.py` | 双端共用 | **麻将 design 目录骨架**：README/`code_tree.md` 文案（模块名清单 + `mahjong_server` 目录布局） |
| `server/tpl-dd-script-scaffold-l0-from-hld.py` | 逻辑侧专用 | **麻将 L0 投影**：`MODULE_SHELLS` 清单 + hld §4.1/§3.1 解析假设 |
| `server/tpl-dd-script-plan-parallel-waves.py` | 逻辑侧专用 | **麻将并行分片**：`PARALLEL_UNITS`（M-* 模块依赖拓扑/输出互斥表） |

**通用 launcher 的 lane 解析**（`tools/design-detail/tool-dd-plan-parallel-waves.py` / `tool-dd-scaffold-l0-from-hld.py`）：先找 `scripts/<lane>/<脚本名>`，找不到再退回扁平 `scripts/<脚本名>`（向后兼容未拆分的 profile）。`check-design-md` / `ensure-design-dirs` 是双端共用，不参与 lane 子目录解析，始终读扁平路径。

**CLI 入口**：

```bash
# 创建逻辑/客户端设计目录（server 必做）
py -3 .xflow/xc/tools/design-detail/tool-dd-ensure-design-dirs.py \
  --module-dir .xflow/xc/xtemp/<module>

py -3 .xflow/xc/tools/design-detail/tool-dd-plan-parallel-waves.py \
  --module-dir .xflow/xc/xtemp/<module> --lane server

py -3 .xflow/xc/tools/design-detail/tool-dd-check-design-md.py \
  --module-dir .xflow/xc/xtemp/<module> --lane server|client|both
```

| lane | 校验 |
| --- | --- |
| server | `design_server.md` + `design/server/**`（L1 FN）+ `design/client/README.md` 预留 |
| client | `design_client.md`（`rules/client/tpl-dd-rule-02-client-overview.md`；函数级后置） |
| both | 两端 |

模板：`../publish/server/`、`../publish/client/`（含 `tpl-dd-pub-server-module.md`）；选型：`bundle.lanes`。
