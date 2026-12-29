---
name: 5-code-ai-skill
description: >
  读 packs/<profile>/stage-yaml/<本skill目录名>/ai.yaml，并行派 ai-implementer 与 test-client-implementer。
  AI 写回放 / 场景；C++ 测试客户端只写 proj_win32/simulator，TS 无头测试客户端只写 local-dev 游戏目录。用于 land-source AI 模块；触发：ai / 回放 / 场景 / 测试客户端。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 5-code-ai-skill

读 `packs/<profile>/stage-yaml/<本skill目录名>/ai.yaml` 的 `modules[]`（`type: ai` / `test_client` / `test_client_ts`），按 type 并行派发。AI 写回放 / 场景；C++ 测试客户端写 `proj_win32/simulator`；TS 无头测试客户端写对应游戏测试目录。编译与回放验证由后续 `6-code-analyze-compile-skill` 负责。

## 调用

```text
5-code-ai-skill --module <module> [--profile <profile>]
```

`--module` 缺省读 `run/change.yaml.game_info.game_id`；`--profile` 缺省读 `run/change.yaml.project_profile`；`series` / `game` 读 `run/change.yaml.game_info`。参数未传入直接用默认项，禁止反问。

> `<profile>` 取 `req/xc_spce_info.json` 的 `project_profile`；须与 `run/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `packs/<profile>/stage-yaml/<本skill目录名>/ai.yaml`。

## 执行

1. 读 `packs/<profile>/stage-yaml/<本skill目录名>/ai.yaml`，展开路径（替换 `<module>` / `<series>` / `<game>` / `<profile>`；`<...>` 路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` / `test_client_root` / `test_client_core_dir` 取；`knowledge/` → `packs/<project_profile>/`）。`input_files` 整份注入。`lookup_paths` 只检索，不整份注入：旁边详设按 `dd_ai.md` 点到的符号查，协议按消息短名查，专题卡在详设写到该题时再查。六份 AI 头文件整份读，同名 `.cpp` 只按函数名查。
2. 缺对应 `input_files` 或 `lookup_paths`：停手并注明，禁止编造。`lookup_paths` 存在也不整份注入。
3. 按 `modules[].type` 并行派发，互不依赖：
   - `type: ai` → 1 个 `ai-implementer`，prompt 填 `agents/ai-implementer.md`，只改 AI 目录，禁止改 `interface/`。
   - `type: test_client` → 1 个 `test-client-implementer`，prompt 填 `agents/test-client-implementer.md`，只改 `proj_win32/simulator/`。
   - `type: test_client_ts` → 1 个 `test-client-ts-implementer`，prompt 填 `agents/test-client-ts-implementer.md`，只写 `<test_client_root>` 下对应游戏的测试客户端。
   各 Agent 在同一轮并行发起；各自返回后再统一校验。
4. 校验落点文件存在、非空、无占位；`dd_ai.md` §3 列出的类 / 方法必须出现在代码里；C++ 测试客户端校验 `auto_client.h/.cpp`、配置、分区目录；TS 测试客户端校验本游戏 `protocol.ts` / `<game>-robot.ts`（含 `robotWhen` 与 default 类）和 `npx tsc --noEmit`。
5. 回放 / 场景交叉 include、`EndGame` 当上报钩子、改 interface：任一命中 = 未落盘，只重派该条 1 次；第二次仍红停手。
6. 不跑 C++ 编译；TS 测试客户端只跑 `npx tsc --noEmit`。完成后打印：`✅ code-ai 已完成`，提示后续 `6-code-analyze-compile-skill`。

## 输出

- `profile.yaml` 的 `ai.common_ai_dir` / `ai.game_ai_dir` 对应目录
- `proj_win32/simulator/main/generated/<series>/<game>/` 与 `config/<series>/<game>/`
- `<test_client_root>` 下对应 family 的 `test-client/<game>/`（`protocol.ts` 与 `<game>-robot.ts`）

## 禁止

- 不改 `ai_model/*/interface/`、`ai_model/interface/external_interface.h`。
- 回放 / 场景禁止互相 include 实现头。
- 禁止把回放 / 场景逻辑写进 Step / Context。
- 禁止 `mark_phase`；本 skill 无 scripts。
