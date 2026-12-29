# TS 无头测试客户端产物

- 协议：`本游戏 test-client/<game>/protocol.ts`
- Robot：`本游戏 test-client/<game>/<game>-robot.ts`（导出 `robotWhen` + default Robot 类）
- 选择：自动发现，不产出；不改 `src/robot-manager.ts`
- 构建：`<test_client_root>/<test_client_core_dir>/Dockerfile`（仅新增 family 时改）
- 不改 `test-client-core` 的通用协议、Robot 基类和启动器。
- 产物不得留占位、TBD 或空实现。
