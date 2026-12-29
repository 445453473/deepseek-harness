---
name: 0-code-input-check-skill
description: 校验服务端写码输入只含详设、名册、绑定和框架；禁止 brief。用于 land-source server 第 0 步。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 0-code-input-check-skill

读 `references/yaml/check.yaml`，跑 `scripts/tool-ci-check-dd-proto-fields.py`（输入边界 + 详设↔proto 字段两段一并校验）。缺文件、缺冻结表非 0 阻断写码。详设字段和 proto 对不上只写报告，不阻断写码；写码按需求改代码。

失败只阻断写码和依赖该输入的动作；继续前置齐全的独立输入检查并汇总卡点，禁止把诊断当作闸门通过。

> 统一入口：本段闸门用一条命令按清单顺序跑（单查仍可用 `--check <name>`）：
>
> ```bash
> py -3 <技能包根>/scripts/common/tool-common-stage-gate.py \
>   --manifest skills/land-source/0-code-input-check-skill/references/yaml/gate.yaml --group input --module-dir run/<module> --code-root <code_root> --series <logic_series>
> ```
>
## 检查（脚本第一段）

- 服务端 land-source 的 YAML `input_files` 不含 `brief` / `spec_*`。
- `contract/hld_proto.md`、`blueprint/runtime/bindings.yaml` 存在。
- `blueprint/server/units.yaml` 存在。
- 每个已路由的 Step 在 `blueprint/server/units.yaml` 有对应单元。写码读 `dd_step_<type>.md`，不读 `unit_<type>.md`。

报告：`land-source/runtime/input_check.md`（由同一脚本写出）。

## 详设 → proto 字段对账（必跑）

写码前核对详设里对 proto 消息的取值口是否在本轮 `.proto` 真实存在。对不上写入报告，不阻断写码，不改详设、不改 proto。写码按需求改代码：

```bash
py -3 <技能包根>/skills/land-source/0-code-input-check-skill/scripts/tool-ci-check-dd-proto-fields.py \
  --module-dir run/<module> \
  --code-root <code_root> --series <logic_series>
```

- 扫描 `blueprint/server/dd_*.md` 里 `var.set_/mutable_/add_/has_/clear_xxx(`，按文档内的类型声明对照 proto 字段。
- 报告：`land-source/runtime/dd_proto_fields_check.md`。

完成后打印：`✅ code 输入检查通过`。

## 禁止

- 不放宽 `brief` 检查。
- 不改客户端。

## 详设焊装前置

写码不再自建 IR 计划。`blueprint/server/dd_init.md` 的焊装、直接跳转与可达性已在 blueprint structure 组 `wiring` 交卷；本阶段只接受已交卷详设，缺失即停，不进入 1-code-data。


## 存量代码快照（强制）

写码前记录现有源码哈希，收口时用同一脚本校验未被改动：

```bash
py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-check-existing-code.py \
  --module-dir run/<module> --code-root <code_root> --series <series> --game <game> --snapshot
```

写码前先读 `land-source/runtime/code_ownership.yaml`（缺则 `contract/runtime/code_ownership.yaml`）判定归属：

- `writable`：可改；改已有文件前逐文件写 `land-source/runtime/code_auth_allow.yaml`（path/action/evidence）。
- `readonly` / `unknown`：禁止改；写 `land-source/runtime/compile_escalation.md`、记 `status=upstream_blocked`。不接受授权 / waiver。
- 禁止用 `access_audit.jsonl` 代替归属判定。
