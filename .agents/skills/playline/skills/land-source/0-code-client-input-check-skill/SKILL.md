---
name: 0-code-client-input-check-skill
description: >
  客户端写码前校验 blueprint 交卷与 proto 是否齐全，缺口落 land-source/runtime。
  用于 land-source 客户端第 0 步（写码前置）；不通过禁止进入写码。
  触发：客户端输入校验 / client-input-check。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 0-code-client-input-check-skill
> 归属规则唯一来源：`../code-skill/references/ownership-matrix.md`。

只校验输入，不生成代码、不改详设。

## 调用

```text
py -3 <技能包根>/skills/land-source/0-code-client-input-check-skill/scripts/tool-ci-client-input-check.py \
    --module-dir run/<module>
```

`--module-dir` 必填。报告：`land-source/runtime/client_input_check.md`。

没有 `runtime/lane_done/blueprint.client.json`，或其中 `artifacts_snapshot` 与当前 blueprint 客户端产物哈希不一致，本步失败，并且不拍 `client_pre_code_snapshot.json`。服务端写码不看这份收口。

## 检查口径

1. `blueprint/client/M-client-define.md`、`M-client-game-data.md`、`M-client-protocol.md`、`M-client-cmd.md`、`M-client-interaction.md` 存在、非空、无真实占位。交互 §1 按可赋值的 `FGUI交付` 写步骤卡。
2. `blueprint/client/cmd/*.md` 至少一份；若 `M-client-protocol.md` §4.1 局内 Cmd 清单为空，则不要求 `cmd/`。
3. `contract/protocol/*.proto` 至少一份。
4. 编译就绪：`py -3 <技能包根>/scripts/client/tool-client-compile-ready.py --module-dir run/<module> --strict` 必须 0 阻断；检查 `compile.config.json` 的 `includePath` 含 `assets/<client_res_id>`、`assets/<client_res_id>.meta` 为 `isBundle`、生成协议有 `dts/protobuf-global.d.ts` type shim、生成协议无运行时 `protobuf` import、`tsconfig` 含 `dts/*.d.ts`；splash 配置为空/`db://` 提前阻断。
5. 本步不维护、不校验知识库。写码步骤各自按所属 skill 的 `input_files` 读取编码规则卡。代码事实（符号归属、基线清单）以 `client_baseline_index.json` 为准。
6. 0-stage：`blueprint/client/stages/spec_stage_*.md`、`.stage-done` 必须存在且未过期；stage check / module-check 必须 0 缺口。
7. 变更集：`blueprint/runtime/client_change_set.yaml` 必须存在且 `changes` 非空；客户端行必须有 `atom/stage/fp`；`action != no-change` 必须有 `target`；`no-change` 禁止写。
8. 动作/基线：`client_scope.yaml`、`client_baseline_index.json` 必须存在；`client_action_plan.json` 的详设一致性错误为 0。动作冲突与 `facts_unavailable` 已在 blueprint 交卷阻断；本步再验一次，防止交卷后产物被改。本步拍下的快照会写入 `client_input_snapshot.json`，作为「写码开始前」的对照，协议步 `--reset` 不得覆盖它。协议步重拍的 `client_pre_code_snapshot.json` 只给后续 prewrite 对字节。
9. blocked：`status=blocked` 的符号不写假实现。其它符号继续进入写码，不因 blocked 回 blueprint 停掉本步。

## 执行

1. 跑脚本。
2. 退出码 0：打印 `[完成] 客户端输入无缺口`，停手。
3. 非 0：Read 报告，把缺口贴出；回 `write-blueprint --lane client` 补齐后重跑。禁止在 land-source 补详设。

## 禁止

- 不写客户端代码、不改 `blueprint/`、`contract/`。
- 不拿「文件存在」当通过，必须退出码 0。
