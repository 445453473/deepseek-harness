---
name: schedule
user-invocable: true
description: "创建或管理 DSH 定时任务：如 /schedule 每天 9 点检查队列、/schedule list"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# schedule

用户输入：$ARGUMENTS

只解析意图并调用 DSH 定时任务工具。不要自己写 cron 文件，也不要另开外部进程。

## 意图 1：创建定时任务

句式特征：包含"每 N 分钟/每小时/每天 HH 点/每周 X"等定时描述 + 要执行的指令。

把自然语言定时翻译成 RFC 5545 的 `DTSTART` + `RRULE`：

- "每 N 分钟" -> `RRULE:FREQ=MINUTELY;INTERVAL=N`
- "每小时" -> `RRULE:FREQ=HOURLY`
- "每天 HH 点" -> `RRULE:FREQ=DAILY;BYHOUR=HH;BYMINUTE=0`
- "每周一" -> `RRULE:FREQ=WEEKLY;BYDAY=MO;BYHOUR=9;BYMINUTE=0`（未说时间默认 9 点，并向用户确认）

`DTSTART` 用当前本地时间对应的 UTC。然后调用 `schedule_create`，参数为：

- `title`：不超过 120 字，用用户的语言命名动作与对象
- `prompt`：每个发生时点投递的指令
- `rrule`：一行 `DTSTART` 加一行 `RRULE`
- `target`：默认 `this_session`

把工具返回的结果原样展示给用户。

## 意图 2：管理操作

- "list / 列表 / 有哪些定时任务" -> 调用 `schedule_list` 并原样展示结果
- "看下 xxx / 详情 / 最近执行" -> 调用 `schedule_view`（参数 id）
- "删除 xxx" -> 先向用户确认，再调用 `schedule_edit`（`id` + `action: delete`）
- "改成每天 10 点 / 更新时间或指令" -> 调用 `schedule_edit`（`id` + 要改的 `title` / `prompt` / `rrule` / `target` / `active`）

用户给的 id 不确定时，先 `schedule_list` 再确认。

## 边界提醒（创建成功后必须保留在回复里）

- DSH 关闭期间任务不执行
- 错过的时间点不补跑，下一个未来时间点正常执行
