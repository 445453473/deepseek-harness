<!--
@xc.asset id: tpl-tk-xspec-01-server
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-xspec-01-server
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 抽取要点：服务端任务清单（lane=server）

只从 `design_server.md` + `hld.md` + 相关 `spec_*.md` 抽取。**禁止**读/抄 `design_client.md` 进本清单。
零件卡**只**从 `design_server` 各增量清单展开（Step/Config/Data/Algorithm/Fan/Context/Logic/define）；缺表则阻断并回详细设计。

## 多 Agent 填卡（强制）

1. 先 `py -3 .xflow/xc/tools/task/tool-tk-plan-parallel-waves.py --module-dir … --lane server`
2. **W0**：`scaffold_task_server --apply`
3. **W1 并行**：各 Agent **只写** `runtime/tasks/server/shards/<shard>.md`（有 L1 时 shard=`M-*`；禁止并行直改 `task_server.md`）
4. **W2**：`merge_task_shards.py --ensure-markers` 焊入 `BEGIN/END FILL` → 主 Agent 补焊装/收尾 → 核对 **design FN 全覆盖** + 闸门
退化加 `--serial`。

### shard 文件格式

```markdown
# shard: M-context

- [ ] T020a P0 实现系列袋 Send/Fill `…/common_game_context.cpp`
  depends: T020
  设计锚点: FN-…
  完成标准: …
  约束: …
```

- 文件名 = `shard_id`（与 `parallel_waves` 一致，如 `M-context.md`）
- 只写任务卡正文；禁止改 `task_server.md`
- 映射：`M-data-config/P0-b`→`FILL:M-data-config`；`M-context`→`FILL:M-context`；`M-flow|algorithm|fantype`→`FILL:P0-d`；`M-step-*`→`FILL:P0-e`；`M-settle|M-step-result`→`FILL:M-settle`

## 必须遵守

1. 先读 `rules/server/tpl-tk-rule-01-server-hard-constraints.md`、`rules/tpl-tk-rule-02-weak-model-split.md`（后者双端共用，位于 `rules/` 根目录）。
2. **窄读**：`spec_index` + 相关 1～2 份 spec；design 按章节锚点（并行时再收窄到本 shard `design_anchors`）。
3. **阶段顺序（写码排期权威 · 见 rules §0.1）**：
   `P0-a ID/proto确认 → P0-b define/data/config → P0-c Context → P0-d Logic/Init/Algorithm/Fan → P0-e Step → P0-f 焊装 → P0-g CMake(新系列) → 冒烟/收尾`
   卡级用 `P0`/`P1` + `depends`；**禁止**在 design 再抄排期。
   不含客户端 UI/表现任务；联调 `I*` 不进本文件。
   **新建系列**必须有 `CMakeLists.txt` 卡（扫描目录 + common 源收集 + `add_game_targets`；`fw-mah-cmake-short` / rules §5.5）。
4. **分层（落实 §0 总则）**：① server stub → ②仅差异覆写 → ③ common 实装；禁止双实装、跳过父类自建。
   **脚手架路径硬映射**：Logic/Init → `common_game/common_game_*`（禁进 `com_game/`）；Step → `com_game/`（禁 `steps/`）；stub Data/Config → `server_data`/`server_config`；Chi→`ChowStep`；HuChoose→`HuChooseStep`。
5. 全模块标准写法纠偏（rules §0 / §2–§5.2）：①用父类 → ②继承重写 → ③最后自建。
   **InitSuits**：完成标准须验收 `WallAll`=本玩法 BASE 总量 + 按花色 `AddWallAll(本花色 COUNT)`（API 见 `fw-mah-logic-short` §3.9；张数来自 design/spec，勿抄他玩法）。
6. **细拆（弱模型默认）**：完成标准 ≤5 且 ≤180 字；覆盖 ≤5；禁范围省略；**主行禁止同时 \`a.h\` + \`b.cpp\`**。
   同 path 多卡须 depends 链；同 `.cpp` 建议 ≤6 / 硬 ≤8（`fan_type` 分组可更高）；LoadBox 按配置域组拆，禁止逐 key 十余张。
   InitStep **任意**焊装直依 ≤10；番注册直依 ≤6（勿挂满每一张 IsFanType*）。
   **P0/P1**：主路径+契约+焊装=P0；牢庄/承包/跟庄/禁手/组包边角等=**P1**；密集域≥6 卡时 P1≥max(3, dense//8)。
   **FN 覆盖**：`design/server/M-*.md` 每个 `FN-*` 须挂到某卡「设计锚点/完成标准/goal」（rules/01 §0.1b）。
   **Step 契约**（`com_game/*.h`）：`depends` 必须可达 Context（通常 `depends: T020`）；禁止空 depends（rules/01 §0.1c）。
7. **Data/Config**：有 `common_game_server_data.h` / `config.h` 则必须另有对应 `.cpp` 实现卡。
8. **番 ID**：本系列登记段（读 `id_registry.yaml` 该 series）；禁抄他系列段交差。
   **FAN 覆盖**：`spec_index` 全部 `FAN-*`（除 `FAN-001`/`002`）挂到 `common_game_fan_type` 分组卡；禁漏杠飘/七客高档。
   **禁范围省略**：完成标准/覆盖不得写 `FAN-003~FAN-056`（须拆卡或写「已分组注册，见 T033*」不带 `~`）。
9. **Chi + 特色 Step 焊装**：有吃 ⇒ common Chi +（通常）server `game_com_chi`；焊装并集 depends 必须含 Chi。
   清单若有 `CaiShen`/`Piao`/`Tan`/`GenZhuang`/`MixCard` 零件卡，焊装并集 **必须** depends 到这些卡（完成标准写了挂接却不 depends 也失败）。直依超 10 **再拆焊装卡**，禁止为压预算漏挂。
   server Chi 契约须 `: public CommonGame*ChiStep`，禁裸 `: public Step`。
10. **覆盖域**：Wait 禁挂 OP-034/035；Context 禁挂 FLOW-021~026；server Step 覆写约束写「仅覆写差异」。
    **覆盖追溯（§5.4）**：`覆盖:` 字段必须挂上 `spec_index` 的 OP/HU/SETTLE/BASE/FLOW（仅豁免实现功能含入座/码牌/准备开始的 FLOW，按语义不按死号）。
    完成标准写了拷响/闲铳/付双倍/流局等 ⇒ **必须**把对应编号写入「覆盖:」；名词 BASE 挂到落地 Step，勿另拆空卡。未挂覆盖=追溯缺口（闸门失败），≠再发明一套任务。
11. **CFG**：Config 卡覆盖区间内不得跳号漏 `spec_index` 中的 CFG；禁 fanList/54 行当番真相源。
12. **协议措辞**：玩法 proto / Start·Op **完成标准**禁写 `1001-1009` / `按 proto 1003 路由`（约束写纠偏不能豁免）；写登记段增量 XYID + lml。
    验收写「**符合 proto-short**」即可——能力→框架类型（财神/`MsgJoker`、得失分/`WinLost`、胡明细/`MsgHuItem`…）在短卡 §0.1 蒸馏强制，**禁止**在任务卡写死某一玩法专用协议金句。
    完成标准若出现自建 `MsgCaiShenUnveil*` / `ScoreItem` 袋 / 用 `FanItem` 替代 HuEx → 闸门失败。
13. **冒烟**：具体 `.cpp`/`.h` + `depends`；禁止目录 path。
14. **depends**：仅本清单 `Tnnn`；禁 `@client`。
15. 交付（顺序强制，缺一不可）：
    `check_task_md --lane server` →
    `mark_lane_status --lane server --status tasked --write-index`（**禁止** `completed`）→
    `check_task_md --require-delivery` →
    `mark_phase --path …/change.yaml --module <module>`（内置再跑 delivery；不得跳过）。
    重生成：`clean_task_artifacts.py --module-dir … --lane server --reset-phase detailed`。
16. 格式对照 `publish/server/tpl-tk-pub-01-server.md`。
