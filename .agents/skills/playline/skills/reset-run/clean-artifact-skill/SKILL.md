---
name: clean-artifact-skill
description: >
  按 SDD 阶段 / 子步清除 run 产物。用于 reset-run、清产物、重跑某步。
  触发：清除产物 / 清 write-blueprint / 清 dd_logic / reset-run。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# clean-artifact-skill

横切清理：按 `references/yaml/stages.yaml` 只删**指定阶段（或子步）自己的产物**，默认回退 `run/change.yaml.phase`。
**默认不备份。** 不是 1～4 节点。主 Agent **只跑脚本**，禁止手删。

清单只覆盖最新 SDD 落点：`brief/`（需求含检查；旧目录 `2-spec-check/` 当残留一并清）、`contract/`（整阶段默认连第 1 步系列骨架一起清；含 `runtime/coverage_disposition.yaml`）、`blueprint/`（`server/dd_*.md`、`steps/`、`runtime/metrics_*.json`）、`land-source`（run 只有 `land-source/.orchestration/`、`lane-*.done` 以及 `runtime/gates/proto-refs/` 校验结果；写码叠在 contract 骨架上。清 4 整阶段删 run `land-source/`、剥写码、还原骨架、保留 proto，不整棵删 `src/game_*`。只清编排：`--type orchestration`，不回退 phase）。**不清**旧产物（`design_*.md`、`task*.md`、implement / verify 过程物）。

## 调用

```text
clean-artifact-skill --from <stage> [--module <module>] [--type <子步>] [--lane server|client]
                     [--dry-run] [--backup] [--keep-game-code] [--with-client]
clean-artifact-skill --all [--module <module>] [--keep-code] [--series-dir <dir>]
                     [--backup-dir <dir>] [--dry-run]
clean-artifact-skill --migrate-legacy [--apply] [--archive-root <dir>]
clean-artifact-skill --from <stage> --backup-only [--module <module>] [--type <子步>]
```

--module 缺省读 run/change.yaml.game_info.game_id。
`--from` 接受 `1`～`6`、阶段名（`write-blueprint` / `replay-table` / `accept-build`）或 phase（`contract_frozen`）。`1` = 需求含检查，`2` = `contract`，`3` = `blueprint`，`4` = `land-source`，`5` = `replay-table`，`6` = `accept-build`。
`--type` 只清该子步（如 `logic` / `proto` / `delta` / `check`），**不回退 phase**。
`--from 3 --type unit` 清单元路由、输入、单元详设及其校验，保留流程日志。
`--lane` 仅 `write-blueprint`：`server` 清 `blueprint/server/`，`client` 清客户端详设。
`--backup` 才写仓库外 `archive.root`；不传就不备份。禁止写当前仓库。
`--with-client` 仅 `2` / `--type scaffold` 有效：连客户端骨架一起清；**默认不清客户端框架**。
`--from 2` 默认清代码：按 code_ownership 删可写的本局目录和 `common_game`，不动同系列其它游戏。`--keep-game-code` 仅 `2` / `--type scaffold` 有效，且只有用户明确说保留代码时才加；没说就禁止加。
`--from 2` 整阶段同时清当前模块临时 `proto_baseline.json`；豁免清单保留，系列基线不归档。子步清理不删临时基线。
`--all`：一次清整个模块全部阶段产物 + runtime + 旧 `run/_archive` + `run/stable/<series>/<module>/` + 全局 `run/_rules/` + `run/logs/<game_id>/`，并清 phase；**默认连系列代码一起清**（`--series-dir <code_root>/src/game_<series>` 指定目录），`--keep-code` 才保留代码。基线与稳定产物放 `run/stable/<series>/<module>/`，全局清理时连带删除对应模块目录。

流程日志在 `run/logs/<game_id>/`，与模块目录并列。`--all` 和 `--from 1`（不带 `--type`）删除该目录，并删掉模块里旧的 `runtime/logs`。`--from 1` 同时清模块 `runtime/` 里的闸门报告、`flow_index.yaml`、空的 `run/logs` 和 `run/governance`。只清后面阶段或子步时保留流程日志。

**增量/变种模块**（`run/change.yaml` 有 `delta_of`）：`--all` 必须加 `--keep-code`，只清当前模块的 run；基类模块和系列代码保留。单游戏代码按独立清理命令和 profile 的 `layout.game_dir` 处理。

稳定产物快照直接放 `run/stable/<series>/<module>/`（可提交 git；不建版本子目录，重复执行直接覆盖；版本由 git 管理），只含 `brief` / `contract` / `blueprint`，不含 `land-source`；由 `tool-common-stable-snapshot.py` 生成。先按 series、再按 module 隔离；`--all` 清掉对应 `<series>/<module>/`，基类模块的保留。
`--backup-dir <dir>`（reset-run）：覆盖 `archive.root`；默认备份到 `archive.root`，`--no-backup` 跳过。

清理后重生成：删除的是该阶段全部产物；**禁止从 `archive.root` / `*.bak` / 旧产物目录读取或回填任何内容**，只能从 brief、源码和 `run/change.yaml` 重新生成。备份只供人工回看。删树前脚本会对目标 `chmod -R u+w`，避免只读生成物半删残留。

参数未传入直接使用默认项。禁止反问！

## 备份规则

规则写在 `profile.yaml` 的 `archive_root`（按游戏分目录），`stages.yaml` 的 `archive.root` 仅兜底。**必须是仓库外绝对路径。**

| 项   | 规则                                                                                          |
| ---- | --------------------------------------------------------------------------------------------- |
| 默认 | 不备份                                                                                        |
| 只备份 | `--backup-only`（隐含 `--backup`）按同一规范落盘，不清任何产物、不回退 phase                  |
| 根目录 | 由 `XFLOW_ARCHIVE_ROOT` 或 `profile.yaml` 的 `archive_root` 指定（仓库外绝对路径）            |
| 路径 | `<archive.root>/<module>/<stage>[/<type 或 lane>]/<YYYYMMDD-HHMMSS>/`                        |
| 内容 | 只拷本次删的 targets；清 4 另拷当前 `src/game_<series>`                                       |
| 旁挂 | 整阶段清时，工作区 `<dir>-bak` 一并删；禁止在仓库内 / `run/` 旁挂或写 `_archive`            |
| 比对 | `review/review_svr compare` 只从 `archive.root` 取上一轮产物                                          |
| 生成 | 备份只给人工回看和 compare，禁止当 input / 冻结源                                             |

唯一规范：`<archive.root>/<module>/<stage>[/<type 或 lane>]/<YYYYMMDD-HHMMSS>/`。`stage` 取 `stages.yaml` 的 key，整模块用 `all`。禁止再产生 `<module>-clean-<stage>-<stamp>`、`<module>-<stage>-<stamp>`、`<module>_round_<stamp>` 等旧名。

历史目录归一只改 `archive.root` 内的目录层级，默认干跑；确认后加 `--apply`。不认识的目录名只报 `[skip]`，不动：

```bash
py -3 <技能包根>/skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py --migrate-legacy
py -3 <技能包根>/skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py --migrate-legacy --apply
```

旧名映射：`<module>-clean-<stage>-<stamp>` / `<module>-<stage>-<stamp>` → `<module>/<stage>/<stamp>`；`<module>-clean-all-<stamp>` / `<module>-<stamp>` → `<module>/all/<stamp>`；`<module>_round_<stamp>` → `<module>/round/<stamp>`。

例：`--from 2 --type proto --backup --module 42272`
→ `<archive.root>/42272/contract/proto/<stamp>/`

## 执行

1. 确认 `--from`。`--module` 缺省读 `run/change.yaml`
2. 跑：

```bash
py -3 <技能包根>/skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py \
  --from <stage> [--module <module>] [--type <子步>] [--lane server|client] [--dry-run] [--backup]
```

`--from 2` 整阶段清代码时先读 `contract/runtime/code_ownership.yaml`（没有这份文件就调用 `tool-common-code-ownership.py` 的 `build`，不另写判断）。`series_state=new` 删可写的本局目录和 `common_game`，系列目录里只剩这些时连目录一起删。`series_state=existing` 只删本局，系列目录只读，其它玩法不动。路径从 profile 和当前身份解析，禁止手猜。`--type proto` / `delta` / `other` 不清骨架。`--with-code` 或 `--series-dir` 仍是整系列强制删除，不看归属。
本局代码与模拟器产物由 `contract.clean_game_code` 控制，默认清。上面的命令就是默认命令，禁止自行追加 `--keep-game-code`。用户明确说保留代码时才加；加上后本局和系列代码都留着。

只清骨架：

```bash
py -3 <技能包根>/skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py \
  --from 2 --type scaffold --module <module>
```

清 3 不要拆骨架。`--from 4` 按 profile `reference_root` 剥写码：已有实质实现的系列只还原当前玩法目录，系列公共目录保持不动；显式 `--series-dir` 才按模板还原整个系列。删写码多出来的文件，**保留** `.proto` / `.pb.h` / `.pb.cc`，再回退 phase。`--backup` 先备份实际清理目标。`--with-code` 只对 `--from 2` / `--type scaffold` 有效，清 4 禁止整棵删系列。

3. 把脚本输出的删除清单、archive 路径（若 `--backup`）、回退后的 phase 返回给用户
4. 非 0 则停止，禁止手删补救

完成后打印：`✅ clean <from> 已完成`。

## 禁止

- 禁止 Agent 直接 `rm` / 手改 run；只许调本脚本
- 不进 `flow.yaml`，不写下游阶段产物
- `_meta/`、`ref_compare/` 永不删
- 系列骨架路径从 profile 的 `layout.series_dir` / `--series-dir` 解析，禁止手猜
- 新增/改落点只改 `references/yaml/stages.yaml`，禁止只改脚本
- 禁止把备份丢在当前仓库 / `run/` / 工作区旁（`contract-bak`、`run/_archive` 这类）
- 系列骨架只属于 contract；清 3 禁止删 `src/game_*`；清 4 禁止整棵删，只剥写码
- 系列是否脚手架按与 profile 的 `reference_root` 比较；已有实质业务实现的系列禁止整目录删或覆盖
- contract 清代码只按 code_ownership 的 writable/readonly：`new` 可删本局和 `common_game`，`existing` 禁止删系列目录和其它玩法
- 用户没明确说保留代码时，禁止加 `--keep-game-code` / `--keep-code`。默认就是清可写代码

## IR 产物清理

IR 与其他阶段产物同一张清除表（`references/yaml/stages.yaml`）：

- `--from <stage>` 整阶段清理会删 `<stage>/ir`。
- `--type ir` 只删该阶段 IR，不动同阶段其它产物。
- `replay-table` 已加入 stages；`--from 5` 整阶段清理会删 `replay-table/`。
- `accept-build` 已加入 stages；`--from 6` 整阶段清理会删 `accept-build/`（含 `ir/actual.yaml`）。
- 禁止手删；新增 IR 目录只改 `stages.yaml`。
## 单游戏代码与测试客户端清理

按 `run/change.yaml` 的 `logic_series` / `logic_game` 清单游戏生成物，默认清代码：

```bash
py -3 <技能包根>/skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-game-code.py \
  --module <module> [--dry-run] [--backup-dir <仓库外目录>] [--with-shared]
```

默认清 profile 的 `layout.game_dir` 与 `clean.code_targets` / `clean.code_globs` 指定的目标；未配置的目录不猜测。

`layout.common_dir` 不单独猜测。阶段清理按 code_ownership：`new` 时它在 writable 里，一并删除；`existing` 时它在只读系列里，保留。本脚本的 `--with-shared` 仍是手动强制连共享目录一起删。

客户端生成物（`xcodeDev/game/client` 下 `assets/<module>`、`fgui/uideclare`、`fgui_game/fgui_game_<module>` 等）**默认不清理**；本脚本只覆盖服务端与测试客户端（simulator）。

## 共享客户端清理

先由 Agent 或人确定文件及精确修改，写 JSON 清单；脚本不判断代码归属。路径相对 `--root`，每项填写文件 `sha256`，动作是 `delete` 或 `replace`（`replacements` 为 `old` / `new` 文本数组，逐项唯一匹配）。先预检，再加 `--apply` 执行；执行前自动备份到仓库外目录。

```text
py -3 <技能包根>/skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-client.py --root <客户端目录> --plan <清单.json> --backup-dir <仓库外已有目录> [--apply]
```

清单格式：`{"version":1,"items":[{"path":"相对路径","sha256":"文件SHA256","action":"delete"}]}`；共享文件修改用 `action: "replace"` 与 `replacements`。指纹不符、路径越界或替换不唯一即停止。
