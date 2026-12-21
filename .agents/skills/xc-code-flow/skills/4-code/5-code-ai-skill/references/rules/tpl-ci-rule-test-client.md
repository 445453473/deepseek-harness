# 测试客户端规则

## C++ 模拟器

- 只生成 C++ 测试客户端；不改服务端代码、AI 目录、Cocos 客户端。
- 只写 `proj_win32/simulator/`；协议回复只来自 `Rec/C` 或 `S<-->C` 映射；无映射登记缺口，不伪造。
- 生成器：`<code_root>/tool/simulator/generate_client_auto.py`。
- 工程校验：`<code_root>/tool/simulator/manage_simulator_project.py --validate`。
- `simulator_client.json` 只写 `proj_win32/simulator/config/<series>/<game>_server/`。禁止写到 `src/game_*/common_game/`，禁止写进别的玩法目录（如 `simple/simple_server`）。
- `game_rule_config.cpp` 不写死当前玩法的名字、系列和 game id。规则只放 `config/<series>/<game>_server/simulator_rule.json`。禁止多游戏共用一份写死的规则函数。
- 自动化校验：`proj_win32/simulator/automation/run_game_checks.py --game <game> --generate-client`。

## TS 无头客户端

- 只写 `<test_client_root>` 下的测试客户端；不改服务端 `src/`、C++ 模拟器、`protocol-bot`。
- 通用层只放 `test-client-core`；本游戏 `protocol.ts` 与 `<game>-robot.ts` 放 `test-client/<game>/`。
- `<game>-robot.ts` 导出 `robotWhen` 与 default Robot 类，同系列 Robot 只写差异；禁止多个游戏共用。
- 禁止改 `<test_client_core_dir>/src/robot-manager.ts`；`robotWhen.series` 用运行时系列值，禁止加别名分支。新增 family 才改 Dockerfile 目录。
- 覆盖本游戏配置、结算、`MsgPower`、`MsgPlayS`、`MsgActionNotify`；无 proto 依据不伪造。
- 操作按 Power 位分发；手牌在 `MsgPlayS` 后同步，被拒后在 `MsgActionNotify` 换牌重试。
- 验证以 `npx tsc --noEmit`、选择日志 `[test-client] robot=<Class>` 和单局 `GAME DONE` 为准；未跑到的项写入 `unverified`。
