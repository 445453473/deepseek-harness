---
name: 0-design-detail-unit-skill
description: 按编号原卡和概要 HLD 把原卡分拣到单元。用于 design-detail server 第 0 步。只写路由，不写单元详设。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# 0-design-detail-unit-skill

读 `references/yaml/<profile>/unit.yaml`，按原卡 ID 分片路由、合并，跑闸门。失败即停。不写 `unit_<type>.md`。

> `<profile>` 取 `doc/xc_spce_info.json` 的 `project_profile`；须与 `xtemp/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `references/yaml/<profile>/unit.yaml`。

## 执行

1. 读 yaml，展开路径；注入 `3-design/runtime/code_ownership.yaml`，缺输入即停。

计时起点：

```text
py -3 <技能包根>/xc/tools/common/tool-common-pipeline-timer.py start \
    --module <module> --stage 3 --step server-0-design-detail-unit-skill
```
2. 准备分片：

```bash
py -3 <技能包根>/skills/3-design-detail/0-design-detail-unit-skill/scripts/prepare_unit_input.py \
  --module-dir xtemp/<module> \
  --chunk-size 20
```

3. 读 `3-design/runtime/unit_input/manifest.json`，每个 chunk 派 1 个 `unit-router`：
**调度硬卡**：按预估体量从大到小排序，`prompt` 按 `agents/unit-router.md` 标准模板填写。`runner=main` 或单独调用时直接并发派子 Agent，每批最多 8；`runner=workflow` 且条目数 > 8 时调用 `plugins/index/workflow/sdd_pool.js`，`args={phase:"design-detail-unit",concurrency:8,items:[{key,prompt,files}]}`，等待结果并检查 `failed`。并行或 workflow 不可用时停止并报告，禁止串行代跑。

   - 注入展开后的本片 JSON、unit.yaml、publish / rules、本条 yaml 的 `input_files`（必读）和 `lookup_paths`（只检索）；每片只修改自己的路由
   - 写 `3-design/runtime/unit_routes/<chunk>.yaml`
   - 并发上限 8；同文件禁止并发写

4. 合并路由：

```bash
py -3 <技能包根>/skills/3-design-detail/0-design-detail-unit-skill/scripts/merge_unit_routes.py \
  --module-dir xtemp/<module>
```

合并会回填 `3-design/runtime/bindings.yaml` 的 `units` / `no_code`。消息引用从 `hld_proto.md` 需求承接表抄入，不读、不写概要名册或 `2-arch/runtime/bindings.yaml`。同时生成 `units.yaml` 和 `unit_inputs/<unit>.json`。输入变化时准备脚本重建分片并清掉 `unit_routes`，必须重跑本步路由。

4.0 **阶段承接**：合并后逐项对照已注入的阶段链、路由和基线；每个阶段明确已有基座、对应单元或不需独立实现及依据。并入其他单元时核实该单元有实际承担的原子与行为；无法承接或依据不足即停，回对应路由分片补充并重新合并，不猜结论。确需独立步骤但词表未列时，由 Agent 依据阶段链和基线在 `unit_overrides.yaml` 的 `additional_units` 增加实际单元，并让对应原子路由到该单元；若无原子，登记有依据的 `default_units`，再重跑路由合并；禁止按阶段名机械建单元。若路由决策改变了已展开输入的事实，重新核对本阶段关联单元与引用后再交卷。
4.0.1 **Step 落点**：只在 `units.yaml` 的 `step_landings` 登记已核实的基线类及真实文件；待设计的新类不预定。无基线类时登记空映射。重跑合并后重新核对。新增类由后续设计对照基线确定，同类多单元由主 Agent 协调唯一落点。
4.1 **玩法级承接**：原卡先按 `ref-design-route` 分到详设落点；步骤单元再按 `how-step-pick` 从本局焊环推导，不在家族 yaml 预制名单。推导名对不上、且焊环里确有的步骤，才把 `additional_units`（单元为键，每项 `step` / `reason` / `evidence`；`step` 必须是焊环里的步骤 token，单元名必须由该 token 推导或以其为前缀）/ `step_waivers` / `default_units` 写入 `3-design/runtime/unit_overrides.yaml`，禁止写回家族 yaml。新增后重派对应分片再合并。干净重跑时该文件需重新生成。
5. 本步到路由为止，不派单元详设，不写 `unit_<type>.md`。原卡正文和知识卡留到 data / core / step / logic，按各步 `input_files` 与 `lookup_paths` 读取。闸门：

```bash
py -3 <技能包根>/skills/3-design-detail/0-design-detail-unit-skill/scripts/tool-dd-check-units.py \
  --module-dir xtemp/<module>
```

6. 非 0 只按 `3-design/runtime/unit_check.md` 修路由或详设 `bindings.yaml`，禁止改 1-spec、概要 HLD、客户端。
   - `no_code` 理由不足的项会进 `3-design/runtime/no_code_review.md`；必须补 unit 或在 `no_code_review.done` 逐条确认（一行一个原子项 + 理由）后才能过。

6.0 闸门报「无实现单元」时，先生成草稿再补 reason：

```bash
py -3 <技能包根>/skills/3-design-detail/0-design-detail-unit-skill/scripts/tool-dd-seed-unit-waivers.py \
  --module-dir xtemp/<module>
```

输出 `3-design/runtime/unit_overrides.seed.yaml`（`reason` 留空）；补完 reason 后另存为 `unit_overrides.yaml` 再跑闸门。

7. 收计时：

```text
py -3 <技能包根>/xc/tools/common/tool-common-pipeline-timer.py end \
    --module <module> --stage 3 --step server-0-design-detail-unit-skill
```

## 阶段豁免（强制）

无原子承载的框架阶段，用**模块临时文件**声明，禁止改家族 yaml：

```yaml
# 3-design/runtime/unit_overrides.yaml
step_waivers:
  <step>:
    reason: <由谁承接>
```

`load_unit_config()` 会把该文件合并进家族配置。动 `skills/**/references/yaml/**` 视为越界。

完成后打印：`✅ 单元分拣已完成`。

## 输出

- `3-design/server/units.yaml`
- `3-design/runtime/bindings.yaml`：只记原卡到单元的路由，并回填协议冻结表里的短消息名
- `3-design/runtime/unit_check.md`

## 禁止

- 不按能力名新建单元；不设 `UNIT-*-LIANGDAO`。
- 一个 Agent 不读全部原子项/全部名册。
- 不写需求原文。
- 不新起概要之外的消息、配置键、番型、阶段、错误码、重连字段。消息名只取 `hld_proto.md`「协议冻结」表的短名，不取「协议清单」里的全限定名。

> 派发前核对每条写入路径，同一文件同一时刻只允许一个任务；池化 `items` 必须带 `files`，`sdd_pool` 对重叠直接拒派。
