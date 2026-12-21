---
name: 0-code-input-check-skill
description: 校验服务端写码输入只含详设、名册、绑定和框架；禁止 1-spec。用于 4-code server 第 0 步。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# 0-code-input-check-skill

读 `references/yaml/check.yaml`，跑 `scripts/tool-ci-check-dd-proto-fields.py`（输入边界 + 详设↔proto 字段两段一并校验）。缺文件、缺冻结表非 0 阻断写码。详设字段和 proto 对不上只写报告，不阻断写码；写码按需求改代码。

失败只阻断写码和依赖该输入的动作；继续前置齐全的独立输入检查并汇总卡点，禁止把诊断当作闸门通过。

> 统一入口：本段闸门用一条命令按清单顺序跑（单查仍可用 `--check <name>`）：
>
> ```bash
> py -3 <技能包根>/xc/tools/common/tool-common-stage-gate.py \
>   --manifest skills/4-code/0-code-input-check-skill/references/yaml/gate.yaml --group input --module-dir xtemp/<module> --code-root <code_root> --series <logic_series>
> ```
>
## 检查（脚本第一段）

- 服务端 4-code 的 YAML `input_files` 不含 `1-spec` / `spec_*`。
- `2-arch/hld_proto.md`、`3-design/runtime/bindings.yaml` 存在。
- `3-design/server/units.yaml` 存在。
- 每个已路由的 Step 在 `3-design/server/units.yaml` 有对应单元。写码读 `dd_step_<type>.md`，不读 `unit_<type>.md`。

报告：`4-code/runtime/input_check.md`（由同一脚本写出）。

## 详设 → proto 字段对账（必跑）

写码前核对详设里对 proto 消息的取值口是否在本轮 `.proto` 真实存在。对不上写入报告，不阻断写码，不改详设、不改 proto。写码按需求改代码：

```bash
py -3 <技能包根>/skills/4-code/0-code-input-check-skill/scripts/tool-ci-check-dd-proto-fields.py \
  --module-dir xtemp/<module> \
  --code-root <code_root> --series <logic_series>
```

- 扫描 `3-design/server/dd_*.md` 里 `var.set_/mutable_/add_/has_/clear_xxx(`，按文档内的类型声明对照 proto 字段。
- 报告：`4-code/runtime/dd_proto_fields_check.md`。

完成后打印：`✅ code 输入检查通过`。

## 禁止

- 不放宽 `1-spec` 检查。
- 不改客户端。

## 详设焊装前置

写码不再自建 IR 计划。`3-design/server/dd_init.md` 的焊装、直接跳转与可达性已在 3-design structure 组 `wiring` 交卷；本阶段只接受已交卷详设，缺失即停，不进入 1-code-data。


## 存量代码快照（强制）

写码前记录现有源码哈希，收口时用同一脚本校验未被改动：

```bash
py -3 <技能包根>/skills/4-code/6-code-analyze-compile-skill/scripts/tool-ci-check-existing-code.py \
  --module-dir xtemp/<module> --code-root <code_root> --series <series> --game <game> --snapshot
```

写码前先读 `4-code/runtime/code_ownership.yaml`（缺则 `2-arch/runtime/code_ownership.yaml`）判定归属：

- `writable`：可改；改已有文件前逐文件写 `4-code/runtime/code_auth_allow.yaml`（path/action/evidence）。
- `readonly` / `unknown`：禁止改；写 `4-code/runtime/compile_escalation.md`、记 `status=upstream_blocked`。不接受授权 / waiver。
- 禁止用 `access_audit.jsonl` 代替归属判定。
