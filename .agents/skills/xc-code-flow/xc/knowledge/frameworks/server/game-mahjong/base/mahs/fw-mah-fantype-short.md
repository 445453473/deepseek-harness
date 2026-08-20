<!--
@xc.asset id: fw-mah-fantype-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: fantype short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

<!-- weak-model card；细则见 fantype-full.md（默认不挂） -->

# 番型（弱模型短卡 · 只改 may_edit）

写 `*_fan_type.*` / Init 注册时强制。本卡**不管** `MakeFanFuncParams`/`TestFan` 实现细节（见 algorithm 卡），但管**分层共置**与判定质量底线。
总则：①用父类 → ②重写差异 → ③最后自建（`fw-mah-inherit-priority-short`）。

## 必须（9）

1. 纯静态 `static bool IsFanTypeXxx(const TFanFuncParams*)`；无实例业务状态
2. 无副作用：不发包、不读写 ServerData、**无** fan_type 内全局注册表当模块本体
3. 注册在 **Init `AddFanType`**：`GetFanMult>0`（或系列约定）才 `GetAlgorithm()->AddFan(..., IsFanTypeXxx)`
4. Logic 入口调 **`GetGameInit().InitAlgorithm(this)`**（内含 Algorithm::Init + AddFanType）；**禁止**自造 `RegisterAllFans` 代替（见 `fw-mah-logic-short` §1）
5. 番 ID 用系列绝对段（见 id-segments / `id_registry.yaml`）；禁 `0..N-1` 表行当框架 fan_id
6. **分层 · 调用方共置（强制）**
   - 系列共享原子番：`common_game_fan_type.h`（`enum` 在类前，与 `IsFanType*` 同文件）
   - **路径 B** `Get*FanId` + 组合番 enum：**与 `TestFan` 合成代码同层**
     - `CommonGameAlgorithm::TestFan` 合成 → 落 **`common_game_fan_type`**（首款/系列共享默认如此）
     - 仅某玩法 `GameAlgorithm::TestFan` override 才合成 → 才落 **`<game>_server/game_fan_type`**
   - `<game>_server/game_fan_type` **默认空 stub**（`class GameFanType : public CommonGameFanType {};`）；禁止「声明了 Get* 却无人调用」的孤儿文件；父类 ctor/dtor `= delete` 时禁写子类可构造/`~GameFanType() override`
   - **禁止**把 `*FanTypeId` / `kFT*` 整表塞进 `*_define.h`
7. **单一 fan_id 真相源**：每系列一套登记段；禁 `kGftid*` 旁路与登记段并行
8. **焊装闭环**：原子 `IsFanType*` 必须 `AddFanType` 注册；组合番路径二选一（见下）
9. **判定质量（强制 · 对齐成熟系列习惯）**
   - 优先用框架/`TFanFuncParams` 结构证据：`sep_type_` / `all_states_` / `hu_type_` / `combs_` 等（如杠开看状态链，而非只读一个业务 bool）
   - 档位番（飘档/连杠档/豪华档）用 **精确 `==`**，禁止 `>=` 导致同组多档同时命中
   - 「杠上开花/杠补胡」类须有 **杠后摸** 证据（如 `gang_bu` 或 `all_states_` 杠→摸），**禁止**只用 `gang_level==1` 当杠开
   - 扩展字段（`bao_tou`/`piao_level`…）只作 `MakeFanFuncParams` 已填好的输入；`IsFanType*` 只读不发明语义
   - `static_cast` 到系列 Params 后不要写无意义的 null 判断（cast 不产生空指针）；先判 `params==nullptr`
   - **胡资格门 vs 番型谓词（强制 · RC-FAN-WELD）**：SPEC 声明的「能否胡」前置（座位态、定缺/缺门花色已清、已胡/破产等）进 **`TestHu`** / 对应 `Judge`（发权）；**禁止**写进 `CheckHu`（Execute 落地）。`IsFanType*` **只**判牌型/状态链结构。禁止在单个 `IsFanType*`（尤其只拦平胡）里做资格拦截——反例：平胡体内扫 `ding_que_suit`/`IsHaveQueSuit`/`IsDingQueMah`
   - **展示向叠乘必须番型化（强制 · RC-FAN-WELD）**：客户端经 `MsgHuEx.fan_ids` / 番表展示的叠乘项必须 `enum`+`IsFanType*`+`AddFan`，进 `TestFan` 点数与 `fan_ids`。多档倍乘精确 `==` 各一档、各一登记段 ID（一行一倍率）。**禁止**在结算侧旁路乘倍且 `fan_ids` 空 / 塞 `extra_items` 规避——反例形：注释「××不进 fan_ids」却仍乘倍展示

## 禁止（勿抄反例骨架）

- `.h` 已 `= default` 时 `.cpp` 再写空构造/析构
- 空 stub `.h` 写成 `class X : public Y {};`，却在 `.cpp` 定义未声明的 `X::X`/`X::Reset`（头源不同步）
- 对纯静态父类（`~CommonGameFanType() = delete`）写 `~GameFanType() override`
- fan_type 内自建取高引擎替代 `TestFan`
- Logic 调 `RegisterAllFans` / 其它自造名代替 `InitAlgorithm`
- server `game_fan_type` 堆满 `Get*FanId`，而 common `TestFan` 从不调用（孤儿映射）
- **`HuTypeEx` / `kHtEx*` 承载番语义名** → 只走 `fan_id` + `IsFanType*`
- **组合番双路径**：既写 `IsFanTypeGangBao*`… **又** `TestFan` 手搓同名 → 禁止。二选一：
  - A）`AddFan(IsFanType*)`；或
  - B）仅 `TestFan` 调 `XxxFanType::Get*FanId` 合成（**不**声明同名 `IsFanType*`）
- **路径 B 映射双份**：`*_fan_type` 已有 `Get*FanId` 时，`*_algorithm` 禁平行静态表；`TestFan` 只调 `Get*`
  组合番须把 `Get*` 倍数登记进 `ft_defs_`（`AddFan(..., 恒 false)` 或等价）
- 把「只读 `hp->flag`」当完整判定、且与牌型/状态无关（缺 MakeFanFuncParams 契约时必炸）
- **胡资格写进 `IsFanType*`**（定缺/缺门/已胡/破产等）→ 资格进 `TestHu`/`Judge`（§9；**G6** `G6_FAN_ELIGIBILITY_IN_ISFAN`）；**禁**把同一资格写进 `CheckHu`（**G6** `G6_HU_POWER_IN_CHECKHU`）
- **展示向叠乘旁路**（「不进 fan_ids」+ 结算旁路乘 / 多档未拆行）→ 各档 `IsFanType*`+`AddFan`（§9；**G6** `G6_FAN_DISPLAY_BYPASS`；hld：**DA_FAN_DISPLAY_BYPASS**）

## 闸门

- **G6**：单一 ID / 注册闭环 / 组合番路径 / `InitAlgorithm` / 孤儿 `Get*FanId` / Phase2 跳过合成 / Params cast 静默失败 / 弱杠开 / `IsFanType*` 内胡资格形 / 展示向叠乘旁路形 / 发权须 `TestHu`（`G6_HU_NEW_FAN_PARAMS`）/ `Judge*` 禁调 `CheckHu`（`G6_HU_POWER_IN_CHECKHU`）
- **design-arch hld**：§6 须声明展示向→`fan_ids`；禁「附加叠乘一律进扩展袋」；多档倍未拆行 → `DA_FAN_DISPLAY_BYPASS`；`kFT…=N` 错段/错前缀/整表只占 next → `DA_FAN_ID_SEGMENT`
- 详见 `gate-g6-fan-weld.py` · `tool-da-check-hld-md.py`

细则：`fantype-full.md`（主 Agent 勿默认塞进 prompt）。
