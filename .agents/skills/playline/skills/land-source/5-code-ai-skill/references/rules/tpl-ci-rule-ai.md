# AI 写码规则

1. **只改 AI 目录**：`common_ai_model/{replay,scenario}` 与 `ai_model_game/{replay,scenario}`；另按场景卡只改系列 `InitStep` 里定庄、骰子、发牌三处 `CreateStep`。`ai_model/*` 骨架、`interface/`、`external_interface.h` 只读。其余 Step 不改。
2. **三层**：系列写 `CommonGameAIModelLogic` / `CommonGameScenarioLogic` 增量；玩法 `GameAIModelLogic` / `GameScenarioLogic` 默认空继承，只有 `dd_ai.md` 明确要求才 override。
3. **回放**：按注入的回放知识卡四类路由 + `InitProtocolRegistry` + 字段校验；LML 分类在构造里注册，禁止塞系列号；C→S 走 `EnqueuePendingAutoReply` / `DriveNextClientEvent`，禁止 `SendMessage` 栈内同步注入。
4. **场景**：按注入的场景知识卡。`dd_ai.md` §2.1 有声明行时，`GetDeclarationAnswers` 按 §3 落点补写，路径只跟落点，和本模块其他符号同一套。一行抄表里的询问、应答和构造；不占 `MsgPower`。表空不覆写，沿用基类空表，不猜消息，不猜层。出牌 flag 只认系列哨兵；开局初值只读 `GetInitialData`，不在 `SetInitialData` 改 `BaseData`；结算按 `RecordHuSettlement` 记一次；C→S 走 `EnqueueClientMessage` / `DrivePendingClientMessages`。
5. **上报**：`FinalizeAndReport` 只在 `MsgEndGame` 后；禁止 `EndGame` 钩子。
6. **硬卡**：回放 / 场景禁止互相 include 实现头；禁止把回放或场景分支写进普通 Step 函数体。开局换步只改系列 `InitStep` 那三处创建。不改 interface 虚函数。
7. **字段**：消息名、字段名从 `dd_ai.md` 取。协议按消息短名在 `lookup_paths` 的 `hld_proto.md` 检索，禁止整份读取。编译以 `6-code-analyze-compile-skill` 为准。
8. **不新起**：不新增协议名、类名、宏；只补 `dd_ai.md` 列出的符号。`GetDeclarationAnswers` 以 §2.1 有行为准，落点只认 §3。有行且 §3 标了落点就补写。没行禁止补。有行但 §3 没落点：停这一口，不猜层。
