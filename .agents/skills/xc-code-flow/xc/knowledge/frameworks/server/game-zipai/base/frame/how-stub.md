# 空壳与最小派生（how-stub）

见对照。

## 1. 对照

- 对照：玩法类默认写成什么样、哪些口必须实现、什么算“已落盘”。
- 不对照：具体规则实现。

## 2. 做法

1. **最小派生**：玩法类默认 `public CommGameXxx {}` / `public XxxStep`，只写构造与确实需要的 override。
2. **必须实现**：`ServerConfig` 的 `InitConfigByBox` / `InitConfigByGold`（纯虚）；`GameInit` 的四个静态入口；`GameLogic` 的宿主接口。
3. **Step 构造**：所有派生 Step 必须 `Xxx(IGameInterface*)` 并调父类构造。
4. **协议**：玩法协议头必须 `#include "protocol/<key>_protocol.pb.h"`；消息类型写 `package::MsgXxxC`。
5. **判定“已落盘”**：文件存在 + 非空 + 无占位 + 关键符号齐 + 与父类差异能由需求解释；空实现/`TODO`/只有 `return true` 不算。
6. **无差异不造类**：父类已满足时不要为对齐文件名造空派生。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `public CommGameXxx {}` | 最小派生 |
| `InitConfigByBox` / `InitConfigByGold` | 纯虚必须实现 |
| `Xxx(IGameInterface*)` | Step 构造 |
| `package::MsgXxxC` | 协议类型 |

## 4. 反例

1. 生成只有 `{}` 且无需要的 `ServerConfig` 实现。
2. `TODO` / 空函数当完成。
3. Step 无参构造。
4. 为对齐模板造父类已有的空派生。

## 5. RC-*

一类：`RC-ZIPAI-STUB-EMPTY`。一类：`RC-ZIPAI-STUB-CTOR`。
