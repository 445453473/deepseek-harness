
<!--
@xc.asset id: fw-meta-asset-naming-rename-map
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: 资产命名旧→新对照表（随迁移波次更新 status）
@consumers: fw-meta-asset-naming.md
@note: 迁移完成后改名为 fw-meta-asset-naming-rename-map.md
-->

# 资产命名 Rename Map（game-mahjong）

> 规范正文：[fw-meta-asset-naming.md](fw-meta-asset-naming.md)
> `status`: `planned` | `done` | `frozen` | `n/a`
> 路径均相对仓库根（或标注的根）。

## 0. 冻结（不改）

| legacy | status | note |
| --- | --- | --- |
| `commands/**` | frozen | **全部** 阶段入口，含 3～6 |
| `skills/**` | frozen | **全部** 编排正文 |
| `knowledge/template/game-mahjong/**/bundle.yaml` | frozen | 各 stage bundle 文件名不动 |
| `knowledge/template/game-mahjong/spec-clarify/**` | frozen | 阶段 1 |
| `knowledge/template/game-mahjong/spec-check/**` | frozen | 阶段 2 |
| `xtemp/<module>/hld.md` | frozen | 概要设计产物名 |
| `xtemp/<module>/spec_*.md` 等 1/2 产物 | frozen | |
| `xtemp/<module>/design_server.md` 等 4+ 产物契约名 | frozen | 产物不套资产前缀 |

> W4 仅更新 `commands/` / `skills/` **内部路径引用**，不改其文件/目录名。

## 1. Frameworks — base 主题分册（W1）

根：`.xflow/xc/knowledge/frameworks/server/game-mahjong/base/`


| legacy             | new                      | status  |
| ------------------ | ------------------------ | ------- |
| `fw-mah-class-map.md`     | `fw-mah-class-map.md`    | done |
| `fw-mah-config.md`        | `fw-mah-config.md`       | done |
| `fw-mah-rule.md`          | `fw-mah-rule.md`         | done |
| `fw-mah-flow.md`          | `fw-mah-flow.md`         | done |
| `fw-mah-play.md`          | `fw-mah-play.md`         | done |
| `fw-mah-fan.md`           | `fw-mah-fan.md`          | done |
| `fw-mah-hu.md`            | `fw-mah-hu.md`           | done |
| `fw-mah-settle.md`        | `fw-mah-settle.md`       | done |
| `fw-mah-protocol.md`      | `fw-mah-protocol.md`     | done |
| `fw-mah-protocol-lml.md`  | `fw-mah-protocol-lml.md` | done |
| `../fw-mah-spec-index.md` | `fw-mah-spec-index.md`   | done |




## 2. Frameworks — mahs 短卡 / 详版（W1）

根：`.../base/mahs/`


| legacy                      | new                                | status  |
| --------------------------- | ---------------------------------- | ------- |
| `fw-mah-inherit-priority-short.md` | `fw-mah-inherit-priority-short.md` | done |
| `fw-mah-frame-readonly-short.md`   | `fw-mah-frame-readonly-short.md`   | done |
| `frame-readonly.md`         | `fw-mah-frame-readonly.md`         | done |
| `fw-mah-architecture-short.md`     | `fw-mah-architecture-short.md`     | done |
| `fw-mah-stub-layer-short.md`       | `fw-mah-stub-layer-short.md`       | done |
| `fw-mah-naming-layer-short.md`     | `fw-mah-naming-layer-short.md`     | done |
| `naming-layer.md`           | `fw-mah-naming-layer.md`           | done |
| `fw-mah-proto-short.md`            | `fw-mah-proto-short.md`            | done |
| `fw-mah-mid-state-short.md`        | `fw-mah-mid-state-short.md`        | done |
| `fw-mah-context-short.md`          | `fw-mah-context-short.md`          | done |
| `fw-mah-logic-short.md`            | `fw-mah-logic-short.md`            | done |
| `fw-mah-data-config-short.md`      | `fw-mah-data-config-short.md`      | done |
| `fw-mah-api-signatures-short.md`   | `fw-mah-api-signatures-short.md`   | done |
| `fw-mah-step-types-short.md`       | `fw-mah-step-types-short.md`       | done |
| `fw-mah-step-no-send-short.md`     | `fw-mah-step-no-send-short.md`     | done |
| `step-no-send.md`           | `fw-mah-step-no-send.md`           | done |
| `fw-mah-tile-encode-short.md`      | `fw-mah-tile-encode-short.md`      | done |
| `fw-mah-fantype-short.md`          | `fw-mah-fantype-short.md`          | done |
| `fw-mah-algorithm-short.md`        | `fw-mah-algorithm-short.md`        | done |
| `fw-mah-cmake-short.md`            | `fw-mah-cmake-short.md`            | done |
| `fw-mah-common-mistakes-short.md`  | `fw-mah-common-mistakes-short.md`  | done |
| `fw-mah-symbol-index-short.md`     | `fw-mah-symbol-index-short.md`     | done |
| `fw-mah-fantype-full.md`      | `fw-mah-fantype-full.md`           | done |
| `fw-mah-algorithm-full.md`    | `fw-mah-algorithm-full.md`         | done |




## 3. Frameworks — meta（W1）

根：`.../meta/`


| legacy                                 | new                                  | status  |
| -------------------------------------- | ------------------------------------ | ------- |
| `fw-meta-impl-baseline.md`                     | `fw-meta-impl-baseline.md`           | done |
| `fw-meta-error-code.md`                        | `fw-meta-error-code.md`              | done |
| `fw-meta-service-boundary.md`                  | `fw-meta-service-boundary.md`        | done |
| `fw-meta-rule-class-map.md`                    | `fw-meta-rule-class-map.md`          | done |
| `fw-meta-global-hard-constraints.md` | `fw-meta-global-hard-constraints.md` | done |
| `fw-meta-change-propagation.md`      | `fw-meta-change-propagation.md`      | done |
| `fw-meta-asset-naming.md`                      | `fw-meta-asset-naming.md`            | done |
| `fw-meta-asset-naming-rename-map.md`           | `fw-meta-asset-naming-rename-map.md` | done |




## 4. Template — design-arch（W2）

根：`knowledge/template/game-mahjong/design-arch/`


| legacy                           | new                                  | status  |
| -------------------------------- | ------------------------------------ | ------- |
| `rules/tpl-da-rule-01-overview.md`               | `tpl-da-rule-01-overview.md`         | done |
| `publish/tpl-da-pub-01-overview.md`             | `tpl-da-pub-01-overview.md`          | done |
| `extract-spec/tpl-da-xspec-01-shared-contract.md`   | `tpl-da-xspec-01-shared-contract.md` | done |
| `extract-spec/delta/tpl-da-xspec-delta-index.md`   | `tpl-da-xspec-delta-index.md`        | done |
| `extract-spec/delta/tpl-da-xspec-delta-protocol.md` | `tpl-da-xspec-delta-protocol.md`     | done |
| `publish/delta/tpl-da-pub-delta-index.md`        | `tpl-da-pub-delta-index.md`          | done |
| `publish/delta/tpl-da-pub-delta-protocol.md`      | `tpl-da-pub-delta-protocol.md`       | done |
| `scripts/tpl-da-script-scaffold-game.py`       | `tpl-da-script-scaffold-game.py`     | done |
| `scripts/tpl-da-script-check-hld-md.py`        | `tpl-da-script-check-hld-md.py`      | done |

> `bundle.yaml` / 产物 `hld.md`：**冻结，不在此表改名**。

## 5. Template — design-detail（W2）

根：`.../design-detail/`


| legacy                            | new                                 | status  |
| --------------------------------- | ----------------------------------- | ------- |
| `rules/tpl-dd-rule-01-overview.md`              | `tpl-dd-rule-01-overview.md`        | done |
| `rules/tpl-dd-rule-02-client-overview.md`           | `tpl-dd-rule-02-client-overview.md` | done |
| `publish/tpl-dd-pub-01-server.md`           | `tpl-dd-pub-01-server.md`           | done |
| `publish/tpl-dd-pub-02-client.md`           | `tpl-dd-pub-02-client.md`           | done |
| `publish/tpl-dd-pub-server-module.md` | `tpl-dd-pub-server-module.md`       | done |
| `extract-spec/tpl-dd-xspec-01-server.md`      | `tpl-dd-xspec-01-server.md`         | done |
| `extract-spec/tpl-dd-xspec-02-client.md`      | `tpl-dd-xspec-02-client.md`         | done |
| `scripts/tpl-dd-script-check-design-md.py`      | `tpl-dd-script-check-design-md.py`  | done |

> `bundle.yaml`：**冻结**。

### 5.1 追加：逻辑侧独占文件强制加 `-server` 后缀（2026-08-12）

`rules/` 下原有两个逻辑侧独占文件缺 `-server` 语义片段，按 `tpl-dd-rule-00-file-ownership.md` 的强制命名约定补齐：

| legacy | new | status |
| --- | --- | --- |
| `rules/tpl-dd-rule-01-overview.md` | `rules/tpl-dd-rule-01-server-overview.md` | done |
| `rules/tpl-dd-rule-01b-parallel-waves.md` | `rules/tpl-dd-rule-01b-server-parallel-waves.md` | done |
| （新增）— | `rules/tpl-dd-rule-00-file-ownership.md` | done |

`scripts/` 因 `AGENTS.md §5.2` 的 tool↔tpl 机器映射约束不套此后缀。

### 5.2 追加：`scripts/` 按 lane 拆子目录（2026-08-12）

文件名不变（仍受 §5.2 机器映射约束），**路径**改用 `scripts/<lane>/` 子目录区分归属：

| legacy | new | status |
| --- | --- | --- |
| `scripts/tpl-dd-script-plan-parallel-waves.py` | `scripts/server/tpl-dd-script-plan-parallel-waves.py` | done |
| `scripts/tpl-dd-script-scaffold-l0-from-hld.py` | `scripts/server/tpl-dd-script-scaffold-l0-from-hld.py` | done |
| `scripts/tpl-dd-script-check-design-md.py` | `scripts/tpl-dd-script-check-design-md.py`（不动，双端共用） | done |
| `scripts/tpl-dd-script-ensure-design-dirs.py` | `scripts/tpl-dd-script-ensure-design-dirs.py`（不动，双端共用） | done |
| （新增）— | `scripts/client/README.md`（预留） | done |

对应通用 launcher `tools/design-detail/tool-dd-plan-parallel-waves.py` / `tool-dd-scaffold-l0-from-hld.py` 新增 `--lane` 参数：先找 `scripts/<lane>/<脚本名>`，找不到退回扁平路径（向后兼容未拆分的 profile，如 `activity-go`）。

### 5.3 追加：`rules/`、`extract-spec/`、`publish/` 统一按 lane 拆子目录（2026-08-12）

与 `scripts/` 对齐，物理目录也按 lane 拆分（文件名后缀保留，双重区分）：

| legacy | new | status |
| --- | --- | --- |
| `rules/tpl-dd-rule-01-server-overview.md` | `rules/server/tpl-dd-rule-01-server-overview.md` | done |
| `rules/tpl-dd-rule-01b-server-parallel-waves.md` | `rules/server/tpl-dd-rule-01b-server-parallel-waves.md` | done |
| `rules/tpl-dd-rule-02-client-overview.md` | `rules/client/tpl-dd-rule-02-client-overview.md` | done |
| `rules/tpl-dd-rule-00-file-ownership.md` | `rules/tpl-dd-rule-00-file-ownership.md`（不动，双端共用） | done |
| `extract-spec/tpl-dd-xspec-01-server.md` | `extract-spec/server/tpl-dd-xspec-01-server.md` | done |
| `extract-spec/tpl-dd-xspec-02-client.md` | `extract-spec/client/tpl-dd-xspec-02-client.md` | done |
| `publish/tpl-dd-pub-01-server.md` | `publish/server/tpl-dd-pub-01-server.md` | done |
| `publish/tpl-dd-pub-server-module.md` | `publish/server/tpl-dd-pub-server-module.md` | done |
| `publish/tpl-dd-pub-02-client.md` | `publish/client/tpl-dd-pub-02-client.md` | done |

`bundle.server.yaml`/`bundle.client.yaml` 的 `rules:`/`extract_template`/`publish_template` 字段已同步改为新路径；无对应 launcher 做 lane 子目录解析（这三个目录靠 bundle 里的显式路径，不像 `scripts/` 靠 launcher 探测）。

## 6. Template — task（W2）

根：`.../task/`


| legacy                       | new                                          | status  |
| ---------------------------- | -------------------------------------------- | ------- |
| `rules/tpl-tk-rule-01-mahjong-hard-constraints.md`        | `tpl-tk-rule-01-mahjong-hard-constraints.md` | done |
| `rules/tpl-tk-rule-02-weak-model-split.md`   | `tpl-tk-rule-02-weak-model-split.md`         | done |
| `rules/tpl-tk-rule-03-client-constraints.md`        | `tpl-tk-rule-03-client-constraints.md`       | done |
| `publish/tpl-tk-pub-01-server.md`      | `tpl-tk-pub-01-server.md`                    | done |
| `publish/tpl-tk-pub-01-client.md`      | `tpl-tk-pub-01-client.md`                    | done |
| `publish/tpl-tk-pub-01-task-index.md`         | `tpl-tk-pub-01-task-index.md`                | done |
| `publish/tpl-tk-pub-02-integration.md`         | `tpl-tk-pub-02-integration.md`               | done |
| `extract-spec/tpl-tk-xspec-01-server.md` | `tpl-tk-xspec-01-server.md`                  | done |
| `extract-spec/tpl-tk-xspec-01-client.md` | `tpl-tk-xspec-01-client.md`                  | done |
| `extract-spec/tpl-tk-xspec-01-task-index.md`    | `tpl-tk-xspec-01-task-index.md`              | done |
| `extract-spec/tpl-tk-xspec-02-integration.md`    | `tpl-tk-xspec-02-integration.md`             | done |
| `scripts/tpl-tk-script-check-task-md.py`   | `tpl-tk-script-check-task-md.py`             | done |

### 6.1 追加：`bundle.yaml` 按 lane 拆分 + `rules`/`extract-spec`/`publish`/`scripts` 拆子目录（2026-08-12）

与 `design-detail` 同款 `bundle_file` 约定：顶层 `bundle.yaml` 不再含 `docs[]`，拆到 `bundle.server.yaml`（`task-server`/`task-list`）/ `bundle.client.yaml`（`task-client`）/ `bundle.both.yaml`（跨端专属 `integration`）。目录同步按 lane 拆分（文件名后缀保留，双重区分；`scripts/` 仍只靠目录）：

| legacy | new | status |
| --- | --- | --- |
| `bundle.yaml`（含全部 docs） | `bundle.yaml`（纯路由：`lanes`/`validation`/`main_artifact`） + `bundle.server.yaml` + `bundle.client.yaml` + `bundle.both.yaml` | done |
| `rules/tpl-tk-rule-01-mahjong-hard-constraints.md` | `rules/server/tpl-tk-rule-01-server-hard-constraints.md` | done |
| `rules/tpl-tk-rule-02-weak-model-split.md` | `rules/tpl-tk-rule-02-weak-model-split.md`（不动，双端共用） | done |
| `rules/tpl-tk-rule-03-client-constraints.md` | `rules/client/tpl-tk-rule-03-client-constraints.md` | done |
| （新增）— | `rules/tpl-tk-rule-00-file-ownership.md`（不动，双端共用） | done |
| `extract-spec/tpl-tk-xspec-01-server.md` | `extract-spec/server/tpl-tk-xspec-01-server.md` | done |
| `extract-spec/tpl-tk-xspec-01-client.md` | `extract-spec/client/tpl-tk-xspec-01-client.md` | done |
| `extract-spec/tpl-tk-xspec-01-task-index.md`、`extract-spec/tpl-tk-xspec-02-integration.md` | 不动（已废弃兼容壳 / 跨端专属，留根目录） | done |
| `publish/tpl-tk-pub-01-server.md` | `publish/server/tpl-tk-pub-01-server.md` | done |
| `publish/tpl-tk-pub-01-client.md` | `publish/client/tpl-tk-pub-01-client.md` | done |
| `publish/tpl-tk-pub-01-task-index.md`、`publish/tpl-tk-pub-02-integration.md` | 不动（已废弃兼容壳 / 跨端专属，留根目录） | done |
| `scripts/tpl-tk-script-scaffold-task-server.py` | `scripts/server/tpl-tk-script-scaffold-task-server.py` | done |
| `scripts/tpl-tk-script-merge-task-shards.py` | `scripts/server/tpl-tk-script-merge-task-shards.py` | done |
| `scripts/tpl-tk-script-plan-parallel-waves.py` | `scripts/server/tpl-tk-script-plan-parallel-waves.py` | done |
| `scripts/tpl-tk-script-check-task-md.py` | 不动（扁平，双端共用，`--lane` 参数化） | done |
| （新增）— | `scripts/client/README.md`（预留） | done |

对应通用 launcher `tools/task/tool-tk-scaffold-task-server.py` / `tool-tk-merge-task-shards.py` / `tool-tk-plan-parallel-waves.py` 新增 `--lane` 参数：先找 `scripts/<lane>/<脚本名>`，找不到退回扁平路径；后两者原本已各自消费 `--lane` 转发给 profile 脚本，launcher 同时读取该值做路径解析，不改变转发行为。

## 7. Template — code-implement / gates（W2）

根：`.../code-implement/`


| legacy                                 | new                                 | status  |
| -------------------------------------- | ----------------------------------- | ------- |
| `scripts/gate-g1-placement.py`              | `gate-g1-placement.py`              | done |
| `scripts/gate-g2-forbidden-paths.py`        | `gate-g2-forbidden-paths.py`        | done |
| `scripts/gate-g3-context-shape.py`          | `gate-g3-context-shape.py`          | done |
| `scripts/gate-g5-config-parent-fields.py`   | `gate-g5-config-parent-fields.py`   | done |
| `scripts/gate-g6-fan-weld.py`               | `gate-g6-fan-weld.py`               | done |
| `scripts/gate-g7-const-accessors.py`        | `gate-g7-const-accessors.py`        | done |
| `scripts/gate-g8-codegen-hygiene.py`        | `gate-g8-codegen-hygiene.py`        | done |
| `scripts/gate-g9-final-feature-coverage.py` | `gate-g9-final-feature-coverage.py` | done |
| `scripts/gate-g10-power-layer.py`           | `gate-g10-power-layer.py`           | done |
| `scripts/tpl-ci-script-run-gates.py`                 | `tpl-ci-script-run-gates.py`        | done |
| `tpl-ci-pack.md`                              | `tpl-ci-pack.md`                    | done |
| `tpl-ci-blood-flow-vs-xz.md`                  | `tpl-ci-blood-flow-vs-xz.md`        | done |
| `tpl-ci-weak-model-batches.md`                | `tpl-ci-weak-model-batches.md`      | done |
| `series/tpl-ci-id-segments.md`                | `tpl-ci-id-segments.md`             | done |

### 7.1 追加：`scripts/` 按 lane 拆子目录（2026-08-12）

`code-implement` 当前仅逻辑侧（server）落地；G1–G10 全部为服务端 C++ 写码闸门，迁入 `scripts/server/` 为客户端预留位置。文件名不变（`gate-g*`/`tpl-ci-script-run-gates` 均无端后缀，机器映射同 `AGENTS.md §5.2`），**路径**改用 `scripts/<lane>/` 子目录区分归属：

| legacy | new | status |
| --- | --- | --- |
| `scripts/gate-g1-placement.py` … `scripts/gate-g10-power-layer.py`（含 g9） | `scripts/server/gate-g1-placement.py` … `scripts/server/gate-g10-power-layer.py` | done |
| `scripts/_proto_outlet_layer.py`、`scripts/_settle_proto_layer.py` | `scripts/server/_proto_outlet_layer.py`、`scripts/server/_settle_proto_layer.py` | done |
| `scripts/g8_com_game_filename_allow.txt` | `scripts/server/g8_com_game_filename_allow.txt` | done |
| `scripts/tpl-ci-script-run-gates.py` | `scripts/server/tpl-ci-script-run-gates.py` | done |
| `scripts/tpl-ci-script-export-task-cards.py` | 不动（扁平，双端共用，`--lane` 参数化） | done |
| （新增）— | `scripts/client/README.md`（预留） | done |

`bundle.yaml` 的 `checkers_dir` / `gates_entry` 已显式改指 `scripts/server/`；`tools/code-implement/tool-ci-check-gates.py`（convention 兜底分支）/ `tool-ci-check-final-coverage.py`（`gate-g9-final-feature-coverage.py`）新增 `--lane` 参数：先找 `scripts/<lane>/`，找不到退回扁平路径，默认 `lane=server`。`tool-ci-export-task-cards.py` / `tool-ci-plan-parallel-waves.py` 解析的是双端共用脚本，路径未变，未受影响。`series/`、`templates/`、`domain_cards_map.yaml` 等当时因经 `bundle.yaml` 显式路径引用、暂无双端差异证据判断为不拆——**该结论已在 7.3 订正并完成拆分**，此处保留作历史记录。

### 7.2 追加：`bundle.yaml` 按 lane 拆分 + 新增 `rules/` 归属说明 + skill 改名（2026-08-12）

与 `design-detail`/`task` 同款 `bundle.<lane>.yaml` 约定，但**不走** `bundle_file`/`docs[]` 合并机制——`code-implement` 的 bundle 不经 `bundle-orchestrator-skill`，由 `code-implement-skill` 自身与各 `tool-ci-*` 脚本直接读字段：

| legacy | new | status |
| --- | --- | --- |
| `bundle.yaml`（含 `domain_pack*`/`domain_cards_map`/`id_registry`/`checkers_dir`/`gates_entry`/`gates`/`default_domain_cards`/`fantype_extra_card`/`verify_hints`/`rewrite`） | `bundle.yaml`（纯路由：`version`/`profile`/`stage`/`lanes`/`inputs`/`runtime`/`parallel`/`validation`/`code_root`/`task_md` 默认值） + `bundle.server.yaml`（原字段整体搬入） + `bundle.client.yaml`（占位注释） | done |
| （新增）— | `rules/tpl-ci-rule-00-file-ownership.md`（归属总规则；说明 `domain_cards_map.yaml`/`series/id_registry.yaml`/`tpl-ci-blood-flow-vs-xz.md` 三个文件因被 `tool-common-knowledge-paths.py` 硬编码路径、暂不能物理挪进 `server/`，并给出客户端落地时的迁移步骤） | done |
| 旧编排名 `logic-implement` | `workflows/code-implement.md`（`name`/标题/正文引用同步；全仓库 `logic-implement` 字面量批量替换为 `code-implement`） | done |

`tools/code-implement/tool-ci-check-gates.py` 的 `_read_bundle_entry` 新增 lane 兜底：给定 `--bundle <path>`（含 `--profile` convention 分支内部构造的路径）读不到 `gates_entry`/`checkers_dir` 时，自动退回同目录 `bundle.<lane>.yaml`（默认 `lane=server`），再退回 lane-aware `scripts/<lane>/` 扫描。`validation.tools`（G9 终检声明）固定留顶层 `bundle.yaml`，因为 `tool-common-bundle-gate-runner.py` 只读 stage 顶层 `bundle.yaml`、不感知 lane 拆分，此约束与 `design-detail`/`task` 一致。`agents/implementer.md` 同步剔除了直接嵌入的麻将业务反例（`AddWallAll`/`INVALID_SEAT`/`gzmj`/`Zhuang`/`Joker` 等具体命名），改为统一指向 `domain_cards` 短卡，避免与短卡产生双真源。

### 7.3 追加：`series/`、`templates/`、根级知识文件补拆 lane 子目录（2026-08-12）

订正 7.2 的结论——`domain_cards_map.yaml`/`series/id_registry.yaml`/`tpl-ci-blood-flow-vs-xz.md` 并非真的无法物理挪动：逐一核对后发现 `tool-common-knowledge-paths.py` 里对应的三个 convention 函数（`domain_cards_map_path`/`id_registry_path`/`blood_flow_card_path`）改成与 `scripts/` 同款「先探 `<lane>/`，找不到退回扁平」逻辑即可，且其中两个函数在全仓库实际零调用方（死代码），风险极低；`templates/task_card.yaml` 的唯一硬编码消费方 `tpl-ci-script-export-task-cards.py` 本身就是 profile 侧脚本（非共享基础设施），一并改造即可。已完成迁移：

| legacy | new | status |
| --- | --- | --- |
| `series/id_registry.yaml` | `series/server/id_registry.yaml` | done |
| `series/tpl-ci-id-segments.md` | `series/server/tpl-ci-id-segments.md` | done |
| `templates/task_card.yaml` | `templates/server/task_card.yaml` | done |
| `domain_cards_map.yaml` | `server/domain_cards_map.yaml` | done |
| `tpl-ci-blood-flow-vs-xz.md` | `server/tpl-ci-blood-flow-vs-xz.md` | done |
| `tpl-ci-pack.md` | `server/tpl-ci-pack.md` | done |
| `tpl-ci-weak-model-batches.md` | `server/tpl-ci-weak-model-batches.md` | done |
| `feature_coverage_map.example.yaml` | `server/feature_coverage_map.example.yaml` | done |

`tool-common-knowledge-paths.py` 新增 `_lane_aware()` helper（`domain_cards_map_path`/`id_registry_path`/`blood_flow_card_path` 三个函数复用）+ 新增 `task_card_template_path()`；均默认 `lane=server`，向后兼容未拆 lane 的旧 profile。`bundle.server.yaml` 的 `domain_cards_map`/`id_registry`/`code_implement_pack`/`rewrite.batches` 字段、`tpl-ci-script-export-task-cards.py` 的模板加载逻辑、`gate-g4-id-registry.py`/`tool-da-ensure-id-registry.py` 的文案均已同步改指新路径。`rules/tpl-ci-rule-00-file-ownership.md` 已重写，不再有「暂留扁平」章节——`code-implement/` 下已无因硬编码路径而无法归属拆分的例外。

### 7.4 订正：7.3 的裸 `server/` 改名为 `pack/server/`（2026-08-12）

7.3 把根级知识文件直接挪进 `code-implement/server/`——但 `design-detail`/`task` 的约定
是「先归到一个具名用途目录（`rules`/`extract-spec`/`publish`/`scripts`），再在目录内部拆
`server`/`client`」，从没有在 stage 根下开裸的 `server/`/`client/` 目录。`server` 单独当
目录名，看起来像是一个「用途」而非「lane」，与既有约定不一致。订正为 `pack/`（对应
`tpl-ci-pack.md` 自身「写码知识包」的定位，和 `series`/`templates` 一样是具名用途目录）：

| legacy（7.3 版本） | new（本次订正） | status |
| --- | --- | --- |
| `server/domain_cards_map.yaml` | `pack/server/domain_cards_map.yaml` | done |
| `server/tpl-ci-blood-flow-vs-xz.md` | `pack/server/tpl-ci-blood-flow-vs-xz.md` | done |
| `server/tpl-ci-pack.md` | `pack/server/tpl-ci-pack.md` | done |
| `server/tpl-ci-weak-model-batches.md` | `pack/server/tpl-ci-weak-model-batches.md` | done |
| `server/feature_coverage_map.example.yaml` | `pack/server/feature_coverage_map.example.yaml` | done |

`domain_cards_map_path()`/`blood_flow_card_path()` 的 base 目录从 `code_implement_dir()`
改为 `code_implement_dir()/"pack"`；`id_registry_path()`/`task_card_template_path()`（分别
落 `series/`、`templates/`）不受影响，本身命名已经正确。`bundle.server.yaml`、
`pack/server/tpl-ci-pack.md` 自身相对链接（该文件现比之前深一层）、`scripts/README.md`、
`SKILL.md`、`weak-model-regen.md`、`tpl-ci-script-export-task-cards.py` 注释均已同步。
`rules/tpl-ci-rule-00-file-ownership.md` 补了一条"教训记录"提醒不要再犯（新增用途目录
一律用描述用途的名字，不能用 `server`/`client` 本身当目录名）。

### 7.5 追加：`code-implement-skill` 自身 `agents/`/`process/` 按 lane 补后缀 + SKILL.md 编排壳通用化（2026-08-12）

订正：SKILL.md 的 Workflow 各 Step（Context/Cards/波次规划/派发/终检）调用的 tools
（`tool-ci-export-task-cards.py`/`tool-ci-prepare-regen.py`/`tool-ci-plan-parallel-waves.py`/
`tool-ci-check-gates.py`/`tool-ci-mark-phase.py`）**本身早已 `--lane` 参数化**（同
`task-skill`），但 SKILL.md 正文一直把 `server` 写死在步骤描述和命令示例里，且
`agents/implementer.md`、`process/gate-protocol.md`、`process/weak-model-regen.md`
三个文件内容 100% 是 server lane 专属（写码约束、G1–G10 闸门协议、重生成流程），却没有
按 `-server`/`server/` 约定命名——与 `template/<profile>/code-implement/` 那边已经做
的 lane 拆分不一致。本次订正：

| legacy | new | status |
| --- | --- | --- |
| `agents/implementer.md` | `agents/server/implementer-server.md` | done |
| `process/gate-protocol.md` | `process/server/gate-protocol-server.md` | done |
| `process/weak-model-regen.md` | `process/server/weak-model-regen-server.md` | done |
| `process/budgets.md` | 不动（双端共用：弱模型上下文预算与 lane 无关） | done |

`SKILL.md` 正文改为 lane 通用写法（`--lane <lane>`、`task_<lane>.md`、
`runtime/tasks/<lane>/`），并显式说明：`--lane client` 当前在 Step 2b/3 阻断是因为
`bundle.client.yaml` 与 `agents/client/` 还是占位，**不是编排层硬写死不支持**——
`agents/client/`、`bundle.client.yaml` 补上后自动可跑，不需要再改 SKILL.md。
`agents/implementer.md`、`phases/06-code-implement.md`、
`.xflow/xc/AGENTS.md`、`bundle.server.yaml`（`rewrite.doc`）、`pack/server/tpl-ci-pack.md`、
`fw-meta-change-propagation.md` 的指针路径均已同步。

### 7.6 订正：Step 1 任务文件名写死、Step 2 补充「Cards 是通用机制」说明（2026-08-12）

用户质疑 7.5 通用化后 `SKILL.md` 里仍有两处可能的 profile 泄漏，实测 `activity-go`
（非游戏、无 lane 拆分的 activity profile）核对后确认：

- **Step 1**：正文把任务文件写死成 `` `task_server.md`/`task_client.md` ``，与文档其它
  地方（Overview/Input-Output）已用的 `` `task_<lane>.md`（或兼容旧单体 `task.md`）``
  口径不一致。核实 `tool-common-lane-lib.py::resolve_task_file()`
  （跨 profile 共用，非 game-mahjong 专属）：先找 `task_<lane>.md`，`server` lane 找不到
  则退回未拆 lane 的旧单体 `task.md`——`activity-go`（`task/bundle.yaml.main_artifact:
  task.md`，无 `lanes` 拆分）就是靠这条 legacy 分支跑通的，不是游戏专属假设。Step 1
  文案改为显式描述这条通用解析规则，不再单独写死 game-mahjong 的两个文件名。
- **Step 2 — Cards**：确认 `tool-ci-export-task-cards.py` 是纯 launcher（转发到
  `profile_scripts_dir()` 下 profile 自己的 `tpl-ci-script-export-task-cards.py`），
  Card 的 schema（`domain_cards`/`forbidden`/`may_edit`）完全由该 profile 的
  `templates/<lane>/task_card.yaml` 决定；`activity-go` 目前没有 `code-implement/
  templates|scripts` 任何文件，因此 Step 2 对它暂不可用（按单文件 `task.md` 顺序实现
  即可）。补充说明到 Step 2 正文，明确"机制通用、内容 profile 自选，未接入不算偏离
  本 SKILL"，呼应 Step 2b 已有的"当前仅 server lane 有内容"同款措辞。

两处均为文案订正，未改动任何 tool/bundle 字段。

## 8. Tools（W3）

根：`.xflow/xc/tools/`（目录名暂不改）


| legacy                                       | new                                    | status  |
| -------------------------------------------- | -------------------------------------- | ------- |
| `common/lane_lib.py`                         | `tool-common-lane-lib.py`              | done |
| `common/task_id_lib.py`                      | `tool-common-task-id-lib.py`           | done |
| `common/knowledge_paths.py`                  | `tool-common-knowledge-paths.py`       | done |
| `common/bootstrap.py`                        | `tool-common-bootstrap.py`             | done |
| `common/scaffold_engine.py`                  | `tool-common-scaffold-engine.py`       | done |
| `design-arch/check_hld_md.py`                | `tool-da-check-hld-md.py`              | done |
| `design-arch/plan_parallel_waves.py`（若有）     | `tool-da-plan-parallel-waves.py`       | done |
| `design-arch/scaffold_game.py`               | `tool-da-scaffold-game.py`             | done |
| `design-arch/ensure_id_registry.py`          | `tool-da-ensure-id-registry.py`        | done |
| `design-arch/validate_proto_artifacts.py`    | `tool-da-validate-proto-artifacts.py`  | done |
| `design-arch/sync_proto_to_code_root.py`     | `tool-da-sync-proto-to-code-root.py`   | done |
| `design-arch/validate_config_xlsx.py`        | `tool-da-validate-config-xlsx.py`      | done |
| `design-arch/clean_from_arch_artifacts.py`   | `tool-da-clean-from-arch-artifacts.py` | done |
| `design-arch/mark_phase.py`                  | `tool-da-mark-phase.py`                | done |
| `design-detail/check_design_md.py`           | `tool-dd-check-design-md.py`           | done |
| `design-detail/plan_parallel_waves.py`       | `tool-dd-plan-parallel-waves.py`       | done |
| `design-detail/ensure_design_dirs.py`        | `tool-dd-ensure-design-dirs.py`        | done |
| `design-detail/scaffold_l0_from_hld.py`      | `tool-dd-scaffold-l0-from-hld.py`      | done |
| `design-detail/mark_phase.py`                | `tool-dd-mark-phase.py`                | done |
| `task/check_task_md.py`                      | `tool-tk-check-task-md.py`             | done |
| `task/plan_parallel_waves.py`                | `tool-tk-plan-parallel-waves.py`       | done |
| `task/scaffold_task_server.py`               | `tool-tk-scaffold-task-server.py`      | done |
| `task/merge_task_shards.py`                  | `tool-tk-merge-task-shards.py`         | done |
| `task/clean_task_artifacts.py`               | `tool-tk-clean-task-artifacts.py`      | done |
| `task/mark_phase.py`                         | `tool-tk-mark-phase.py`                | done |
| `task/mark_lane_status.py`                   | `tool-tk-mark-lane-status.py`          | done |
| `task/migrate_legacy_task_md.py`             | `tool-tk-migrate-legacy-task-md.py`    | done |
| `code-implement/export_task_cards.py`        | `tool-ci-export-task-cards.py`         | done |
| `code-implement/check_gates.py`              | `tool-ci-check-gates.py`               | done |
| `code-implement/plan_parallel_waves.py`      | `tool-ci-plan-parallel-waves.py`       | done |
| `code-implement/prepare_regen.py`            | `tool-ci-prepare-regen.py`             | done |
| `code-implement/backup_codegen_artifacts.py` | `tool-ci-backup-codegen-artifacts.py`  | done |
| `code-implement/check_unit_smoke.py`         | `tool-ci-check-unit-smoke.py`          | done |
| `code-implement/mark_phase.py`               | `tool-ci-mark-phase.py`                | done |


> 根级 `change_phase.py` / `check_phase.py`：跨阶段闸门，建议 `tool-common-change-phase.py` / `tool-common-check-phase.py`（W3 确认后执行）。



## 9. 短卡 id 双写（W1 同步）

`domain_cards_map.yaml`：`cards` 新值 = 上表 `fw-mah-*-short` stem；保留 `legacy_ids` 或兼容解析旧短名（`fw-mah-proto-short` → `fw-mah-proto-short`）。具体字段形状在 W1 实施时定一版，禁止静默丢旧 id。

## 10. W4/W5 收尾

| 项 | status | note |
| --- | --- | --- |
| skill/command 内路径改为 tool-*/tpl-*/fw-* | done | 文件名本身仍冻结 |
| tools/template/frameworks README 索引对齐 | done | |
| domain_cards / knowledge_paths 别名 | done | W1 |
| 旧 tools 文件名 shim | done | 兼容期保留 |

## 11. `design-arch-skill` 变薄（不拆 lane）（2026-08-12）

`workflows/design-arch.md` 移除麻将专属硬编码业务口径，改为指针：

- Overview 段落（原写死章节骨架细节）改为「章节骨架、质量硬约束、闸门脚本一律见该 profile
  `design-arch/publish/` + `rules/` + `scripts/`；跨阶段条目见
  `meta/fw-meta-global-hard-constraints.md` 的 `HC-A*`」。
- §6 完成条件（原写死 `check_hld_md` 的具体校验项：未决表/兜底出处/字段对齐等）改为
  「额外校验项只在该 profile 的 `rules/` + `scripts/` 维护，本 SKILL 不复述、也不假设所有
  profile 都有同类校验」。

`design-arch-skill` **明确不按 lane 拆**：`hld.md` 是双端公共契约，单端深化从
`4-design-detail` 才开始按 `--lane` 分叉；这是"两端独立"原则下刻意保留的例外，不是遗漏。

## 12. `task-skill` 变薄：补 `lane_hooks`，对齐 `design-detail-skill`（2026-08-12）

**问题**：`workflows/task.md` 的 Workflow 直接写死 server 服务端的多 Agent 波次编排细节
（`plan_parallel_waves.py`/`scaffold_task_server.py --apply`/`T000–T002`/`T010–T012`/
`T020`/`W0`/`W1.*`/`W2` 等），而 `4-design-detail` 早已把同类内容收进
`bundle.server.yaml` 的 `lane_hooks` + `rules/server/tpl-dd-rule-01b-server-parallel-waves.md`，
造成 `5-task` 与 `4-design-detail` 的薄化程度不对称。

**改动**：

1. `template/game-mahjong/task/bundle.server.yaml` 新增
   `lane_hooks.pre_tools`（`tool-tk-scaffold-task-server.py --apply` →
   `tool-tk-plan-parallel-waves.py --lane server`）+
   `lane_hooks.wave_plan: runtime/tasks/server/parallel_waves.yaml`；两个
   `docs[]` 条目的 `rules[]` 补上新规则文件（见下）。
2. 新建 `template/game-mahjong/task/rules/server/tpl-tk-rule-01b-server-parallel-waves.md`
   （命名/结构对齐 `design-detail` 的 `tpl-dd-rule-01b-server-parallel-waves.md`），承接：
   前置工具、`W0/W1.*/W2` 波次表、并行硬规则（禁止并行改 `task_server.md`/FN 覆盖闸门）、
   `lane=both` 时与 client 的并行关系、生成期降 token 建议。
3. `workflows/task.md` 重写 Workflow：删除 `Step 2b`/`Step 2c` 等写死
   server 波次细节的行，改为通用 `Step 4「可选 lane 前置 hook」+ §4.1`（与
   `design-detail-skill` §5.1 同款文案：识别 `lane_hooks.pre_tools`/`lane_hooks.wave_plan`
   两个字段，具体内容不在本 SKILL 枚举）；`### 并行拆任务（lane=both）`、
   `### 生成期降 Token` 两节同步改写为不点名 `W1`/`scaffold_task_server` 的通用表述。
4. 顺带订正 `## Input / Output` 表：产物文件名（`task_server.md`/`task_client.md` vs
   `activity-go` 的单文件 `task.md`）不写死本 SKILL，改为"由 profile bundle `docs[].output`
   决定"（与 `code-implement-skill` §7.6 已修的 Step 1 措辞口径一致）。

`task-skill` 目前无独立 `scripts/`（表格已声明），故本轮未新增 launcher；`lane_hooks` 字段
本身已由 `bundle-orchestrator-skill` 通用识别（打开 `bundle_file` 时透传），无需改
`bundle-orchestrator-skill` 或 `bundle_loader.py`。

## 13. `code-implement-skill` Step 2b 下沉到 `lane_hooks`（2026-08-12）

**问题**：`workflows/code-implement.md` 的 `Step 2b`（协议 / ID 登记预检）直接在编排正文
正文写死两条 `tool-da-ensure-id-registry.py` / `tool-da-validate-proto-artifacts.py`
调用，属于服务端专属的工程细节，未走 `lane_hooks` 通用机制。

**改动**：

1. `template/game-mahjong/code-implement/bundle.server.yaml` 新增 `lane_hooks.pre_tools`
   承接这两条工具调用（`<series>`/`<code-root>`/`<module>` 占位符，`<code-root>` 沿用
   `bundle.yaml.validation.tools` 已有的占位符约定）。
2. `SKILL.md` 的 `Step 2b` 改写为通用条件句（"若该 lane 的 `bundle.<lane>.yaml` 声明了
   `lane_hooks.pre_tools` 则执行，未声明则跳过"），`game-mahjong` 当前仅 server 声明，
   `client` 暂无。
3. 同步订正「核心闭环」摘要图与 Overview/frontmatter 里两处 `Step 2b/3` 阻断描述——
   `client` lane 实际阻断点是 `Step 2/3`（`bundle.client.yaml` 缺字段导致 export 本身
   跑不动），`Step 2b` 本身对无 `lane_hooks` 的 lane 只是静默跳过，不是阻断点。

## 14. 架构文档补 `frameworks/{server,client}` 双端视图（2026-08-12）

`docs/xc-flow-architecture-guide.md` §3 三层视图、§4.1 顶层目录树、§6.4、§8 此前只写
`frameworks/server/<profile>/`，与仓库现状（`frameworks/client/<profile>/`、
`frameworks/client/host-integration/`、`frameworks/gm/config/` 均已存在）不一致。改为：

- §3/§4.1：目录树同时列出 `frameworks/server/<profile>/`、`frameworks/client/<profile>/`
  及两个跨 profile 目录。
- §6.4：拆成 a) server（不变）b) client（当前仅 `naming.md`/`spec-index.md`，短卡机制未搬）
  c) 跨 profile 的 `host-integration/`（宿主 App 对接）与 `gm/config/`（GM 配置格式）——
  说明这两个目录不按 `<profile>/` 分层是有意为之（服务所有 client profile）。
- §6.4 附注：`meta/` 目前仍挂在 `frameworks/server/<profile>/` 下但跨端共用，短期可接受，
  client 内容变厚后再评估是否迁到 `frameworks/shared/<profile>/meta/`（本轮**未**执行迁移，
  仅记录待办，避免大范围引用改动仓促出错）。
- §8 扩展新 profile 步骤：新增 `frameworks/client/<new-profile>/` 骨架提示（客户端写码开工
  时再建，不要求与 server 同步落地）。

## 15. 措辞收尾：过期路径指针 + 麻将示例中性化（2026-08-12）

用户复核发现两处"非阻断但值得再抠"的措辞问题，均为纯文案订正，未改任何 tool/bundle 行为：

1. **`workflows/task.md` 里的 `task/rules/01`/`task/rules/02` 是过期指针**——这两个写法沿用
   了改名前 `tpl-tk-rule-01-mahjong-hard-constraints.md` 时代的简写，改名后既没带
   `server/`/`client/` 子目录也没写全文件名。全部改成两种准确写法之一：
   - 需要具体示例时：「该 lane 的 profile rules（如 `game-mahjong` 的
     `task/rules/server/tpl-tk-rule-01-server-hard-constraints.md`）」
   - 双端共用规则（原 `rules/02`）改用真实路径
     `task/rules/tpl-tk-rule-02-weak-model-split.md`（该文件本就在 `rules/` 根目录，不属于
     任一 lane）。
   - 同时把「焊装」「组包/焊装」等麻将专属术语标注为"举例"（如"收尾/集成（收尾形态如麻将的
     「组包/焊装」，具体由 profile 定义）"），避免读起来像通用切法的强制术语。
2. **`workflows/code-implement.md` 里 `game_<series>`/`mahs/`/`.h/.cpp` 双胞胎偏麻将化**——
   核实 `tool-ci-plan-parallel-waves.py` 的 `_path_keys()`/`_path_conflict()` 本身按
   `(parent, stem)` 通用比对，并不硬编码 `.h`/`.cpp` 扩展名（docstring 里的 `.h/.cpp` 只是
   举例），因此**不需要改工具代码**；只改 `SKILL.md` 措辞：
   - `--series-dir <code_root>/src/game_<series>` 类示例改成
     `<code_root>/<series-dir>` + 旁注「`<series-dir>` 由该 profile 定义（如 game-mahjong 的
     `src/game_<series>`），本 SKILL 不写死」。
   - `frameworks/.../base/mahs/` 改成「该 profile 的短卡目录（如 `game-mahjong` 的
     `frameworks/server/game-mahjong/base/mahs/`）」。
   - 「同目录同 stem 的 `.h/.cpp` 双胞胎」改成「同目录同 stem 的『双胞胎』文件（不同扩展名但
     同源，如 C++ 的 `.h/.cpp`；工具按 stem 通用比对，不限定语言/扩展名）」。

未触碰 `pack/` 目录结构本身——这些字面量只出现在 SKILL 正文的说明性示例里，不是真正需要「下沉」
的配置数据，改措辞已经消除了"看起来像麻将专属硬编码"的误读。
