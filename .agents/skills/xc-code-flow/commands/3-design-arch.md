> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把 `agents/<role>.md` 全文写入任务。

# 3-design-arch

> 按 `xc/knowledge/template/<profile>/design-arch/` 与 `skills/design-arch-skill/SKILL.md` 执行；子代理用 `agents/xc_architect.md`（仅本阶段；4/5/6 禁止再用这份 Prompt）。

## 角色

确认参数后 `read` `skills/design-arch-skill/SKILL.md`。把校验放行后的需求转为 `hld.md`（双端唯一参考）。
**章节、输入、phase、Phase B 顺序、附加产物**一律由
`xc/knowledge/template/<profile>/design-arch/bundle.yaml` + `rules/` 决定；本命令与编排不写 profile 业务口径。

不产技术架构报告。不做需求提取/校验、单端详细设计、编码。

## 参数

```text
3-design-arch --module <module> [--profile <profile>] [--docs <doc_id,...>]
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--module` | 是 | `xc/xtemp/<module>/` |
| `--profile` | 否 | 缺省读 `change.yaml.project_profile` |
| `--docs` | 否 | 子集生成；缺省按 bundle 默认 |

## 执行

1. 闸门：`py -3 xc/tools/tool-common-check-phase.py checked`（非 0 则退出，提示先跑 `2-spec-check`）
   随后过期 WARN（**不阻断、不回退 phase**）：
   `py -3 xc/tools/common/tool-common-check-artifact-freshness.py --module <module>`
2. 确认 module / profile；校验存在 `design-arch/bundle.yaml`
3. `read` `skills/design-arch-skill/SKILL.md`，透传参数。prompt 注入 `agents/xc_architect.md`；**禁止**把 `rules`/`shared_rules`/spec 全文贴进子任务；`input_files` **必须 Read**（禁止只扫标题交差）；收尾硬卡贴 prompt 最后；有 `closing_card` 则再贴其原文。
   （附属落盘见 **profile Phase B**：顺序与闸门以该 profile `design-arch/rules` 为准；本命令不另列业务步骤）
4. Phase B 附属项按 profile 声明执行（通常含登记 / 脚手架 / proto 校验与 sync / hld 冻结表）；任一步非 0 则停
5. **原则校验（本阶段 P0 硬拦）**：写 phase **之前**跑
   `py -3 xc/tools/common/tool-common-principle-run.py --module <module> --mode all --block-on-p0 --expect-phase architected`
   非 0 ⇒ 缺 hld / 无冻结表 / 空壳 proto 乱 import 等本阶段 P0，**禁止** mark_phase。编号未贯穿此时为 P1，不挡。
6. 全部通过后写 phase：
   `py -3 xc/tools/design-arch/tool-da-mark-phase.py --path xc/xtemp/change.yaml --module <module>`
   → `phase=architected`
   禁止 `--skip-gates` 交差。

## 输出

- 以 bundle `main_artifact` 为准（通常 `hld.md`）
- 其它产物见该 profile `design-arch/bundle.yaml` + `rules/`
- 返回字段见 `skills/design-arch-skill/SKILL.md` §2

## 约束

- 不回写 `spec_*.md`；不写单端业务实现（profile 明确允许的骨架/协议路径除外）
- 不硬编码 profile 章节；**禁止**把「从零写 `.proto` / 手搓空工程」留给 `5-task` / `6-code-implement`

## 重跑清理（可选）

若需从本节点整段重来（保留 1/2 的 `spec_*`）：

```bash
py -3 xc/tools/design-arch/tool-da-clean-from-arch-artifacts.py \
  --module-dir xc/xtemp/<module> \
  --series-dir <code_root>/src/game_<series> \
  --game-id <id> \
  --reset-phase checked
```

先备份到 `xc/xtemp/_archive/<module>-from-arch-*`，再清 hld/protocol/design/task/runtime + 系列代码。
保留 `spec_*` / 澄清预览 / `_meta` / `ref_compare`（模块本地对照工具，不随 3 重跑删除）。
