---
name: 2-spec-duty-skill
description: 按实际需求补全原卡端侧职责和协作边界。原文复制之后执行。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 2-spec-duty-skill

按需求文件补充端侧职责和协作边界。

## 调用

```text
spec-duty-skill --module <module>
```

`--module` 缺省读 `run/change.yaml.game_info.game_id`；`<profile>` 取 `xc_spce_info.json.project_profile`，与 `run/change.yaml.project_profile` 不一致时停止。

## 执行

1. 读取 `references/yaml/duty.yaml`，展开 `{input_files}` 和各文件的 `output` 为完整路径；缺必需输入时停止。
2. 按 `stages` 中的文件派 `agents/duty-completer.md`，每个文件一名 Agent。注入该文件和展开后的输入，末尾贴该角色卡的「收尾硬卡」。
   - 单批不超过 `max_agents_per_stage`，且不超过 16，超出分批。
   - 每批前按 `flow-log-spec.md` 单独运行带身份参数的 `wave-start --name 端侧分责`，记下返回的波次 ID；该批完成后单独运行 `wave-end --wave-id <波次ID>`。缺身份只记未采集，不阻断本批。
   - 每次派出前运行 `py -3 <技能包根>/scripts/common/tool-common-dispatch-budget.py take --module-dir run/<module> --stage brief --key duty:<文件名> --limit 5`，非 0 即停。同一文件累计派出达到 5 次即停，本步失败。
   - 创建失败因为并发上限、且子 Agent 未启动时，运行同一脚本的 `release --key duty:<文件名>` 退回本次计数，结束本轮；下一轮再派剩余文件。禁止立刻重派整批。
   - 派出后结束本轮，等子 Agent 回传。禁止 sleep、poll、反复 wait。
   - 某个子 Agent 返回时，若本批还有未回传的，只核对该文件已写入四个职责槽，立刻结束本轮。不要重读全部卡片，不要写长进度。
   - 子 Agent 返回后核对该文件已写入四个职责槽。缺失可重派，但同一文件累计派出不得超过 5 次。职责槽写入了原卡和已沿用基线都没有的规则时，只重派该文件，不手改其它文件。
3. 汇总子 Agent 返回的缺口供最终报告使用。配置编号、房规表行不是缺卡，不记入缺口。运行 `py -3 <技能包根>/skills/lock-brief/brief-source-skill/scripts/tool-sc-cards.py check --module <module> --scope duty`。只核对原文保真、卡号顺序，以及四个分析槽已追加且非空。非 0 时记录缺口，只修相应分析槽并复验。

本 skill 无 `scripts/`。

## 禁止

禁止修改源需求和原卡槽位；不得仅凭 Agent 回包判定完成。禁止一次派出超过 16 个子 Agent。禁止同一文件累计派出超过 5 次。禁止 sleep、poll、反复 wait。
