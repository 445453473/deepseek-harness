---
name: reset-run
user-invocable: true
description: "横切清理入口：按 SDD 清除表只删除指定阶段自己的 run 产物，并把 phase 回退到上一阶段。不删下游、不进入主链阶段、不改 G1–G10。"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# reset-run

> 横切能力，**不是**主链阶段节点。
> 不调 skill；主 Agent **只跑脚本**，不手删文件。清除表只认 `skills/reset-run/clean-artifact-skill/references/yaml/stages.yaml`。

清掉**指定阶段自己的**模块产物，并把 `run/change.yaml.phase` 回退到上一阶段完成态，便于重跑该阶段。
**不删下游产物**。默认不备份；`--backup` 才写仓库外 `archive_root`（由 `XFLOW_ARCHIVE_ROOT` 或 `profile.yaml` 的 `archive_root` 指定）。`_meta/`、`ref_compare/` 永不删。

## 参数

```text
reset-run --from <stage> [--module <module>] [--type <子步>] [--lane server|client]
            [--dry-run] [--backup] [--keep-game-code] [--with-client]
reset-run --all [--module <module>] [--keep-code] [--series-dir <dir>]
```

| 参数          | 必填 | 说明 |
| ------------- | ---- | ---- |
| `--from`      | 是   | 只清这一阶段。接受 `1`～`6`、命令名（`contract` / `replay-table` / `accept-build`）或 phase（`contract_frozen`） |
| `--module`    | 否   | 缺省读 `run/change.yaml.game_info.game_id` |
| `--type`      | 否   | 只清该子步，不回退 phase |
| `--lane`      | 否   | 仅 `write-blueprint`：`server` 清 `blueprint/server/`，`client` 清客户端详设 |
| `--dry-run`   | 否   | 只打印将删路径，不写盘、不改 phase |
| `--backup`    | 否   | 写入仓库外 `archive.root`；不传就不备份 |
| `--keep-game-code` | 否 | 仅 `--from 2` / `--type scaffold`：用户明确说保留代码时才加 |
| `--with-client` | 否 | 仅 `--from 2` / `--type scaffold`：连客户端骨架一起清 |

`--from` 与回退 phase：

| `--from` | 只删除 | 保留（举例） | phase 回退到 |
| --- | --- | --- | --- |
| `1` / `brief` | 整棵 `brief/`（含旧 `2-spec-check/`） | `contract/`、`blueprint/`、`land-source/`、`replay-table/`、`accept-build/` | 清除 `phase` 字段 |
| `2` / `contract` | 整棵 `contract/`；默认按归属清本局代码 | `blueprint/` 及之后阶段产物 | `brief_locked` |
| `3` / `write-blueprint` | 整棵 `blueprint/`，含 `blueprint/test/` 与 `blueprint/runtime/test/` | `land-source/`、`replay-table/`、`accept-build/` | `contract_frozen` |
| `4` / `land-source` | 整棵 `land-source/`，并剥写码、保留 proto | `replay-table/`、`accept-build/` | `blueprint_ready` |
| `5` / `replay-table` | 整棵 `replay-table/`（含 `runtime/`、`1-so/`、造数/夹具/回放） | `accept-build/` | `source_landed` |
| `6` / `accept-build` | 整棵 `accept-build/`（含 IR / verify 报告） | 以上全部 | `source_landed` |

`4` 默认只剥写码，不整棵删系列骨架。下游文件清完后可能过期，需自行决定是否重跑。

## 执行

1. 确认 `--from`。`--module` 缺省读 `run/change.yaml`。
2. 跑（解释器一律 `py -3`）：

```bash
py -3 <技能包根>/skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py \
  --from <stage> [--module <module>] [--type <子步>] [--lane server|client] [--dry-run] [--backup]
```

需要连脚手架目录一起清时（仅 `--from 2`）：

```bash
py -3 <技能包根>/skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py \
  --from 2 --module <module> --with-code \
  --series-dir <code_root>/src/game_<series>
```

3. 把脚本输出的删除清单、archive 路径（若 `--backup`）、回退后的 phase 返回给用户。
4. 非 0 则停止，禁止手删补救。

## 输出

- 备份：`<archive_root>/<module>/<stage>/<YYYYMMDD-HHMMSS>/`（`archive_root` 取 profile.yaml；旧名目录用 `--migrate-legacy` 归一）
- `run/change.yaml.phase` 回退（或 `--from 1` 时去掉 `phase`）
- 下游产物与 `_meta/`、`ref_compare/` 保留

## 约束

- 禁止 Agent 直接 `rm` / 手改 run；只许调本脚本。
- 不进 `flow.yaml`，不写下游阶段产物，不改 G1–G10。
- 清 3 必须连带删掉测试设计目录；清 5 只删 `replay-table/`，不得误删 `accept-build/`。
- `--with-code` 只对 `--from 2` / `--type scaffold` 有效；删整个系列才传 `--series-dir`。
