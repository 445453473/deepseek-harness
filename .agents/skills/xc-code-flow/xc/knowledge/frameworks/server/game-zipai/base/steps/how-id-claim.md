# 状态号与 ID 认领（how-id-claim）

见对照。

## 1. 对照

- 对照：新增阶段状态号、协议号、番型 ID 时怎么认领、怎么校验唯一。
- 不对照：某个 ID 的业务含义。

## 2. 做法

1. **阶段状态号**：只加在 `GameStateEx`，从 `kGameStateCount` 起顺序追加；同步 `kStepExNameStrings` 同下标。
2. **基础状态**：`GameState` 在 `base_define.h`，只读，不追加。
3. **协议号**：
   - 框架号段 `768..851` 只读；
   - 公共 `1280..1536` 只读；
   - 玩法从 `1536` 起，在玩法 proto 的 `*_XYID` 内顺序追加。
4. **番型 ID**：`HengYangShiHuFanType` 在 `kHyFanMingTangCount` 前追加，不复用。
5. **唯一性校验**：枚举值唯一；名称数组长度 = 枚举 count；协议号不跨层重复。
6. 并行生成多个玩法时先认领号段，冲突即停。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `GameStateEx` / `kStepExNameStrings` | 状态号 |
| `*_XYID` | 协议号 |
| `HengYangShiHuFanType` | 番型号 |
| `kHyFanMingTangCount` | 番型上界 |

## 4. 反例

1. 两个新阶段用同一个 `GameStateEx` 值。
2. 协议号从 `1000` 起与公共层冲突。
3. 名称数组漏一项。
4. 番型 ID 复用已删除值。

## 5. RC-*

一类：`RC-ZIPAI-ID-CLAIM`。一类：`RC-ZIPAI-ID-ALIGN`。
