# 协议文件写法（how-proto）

见对照。

## 1. 对照

- 对照：新增/修改协议时，文件放哪、号段怎么取、import 怎么连。
- 不对照：消息字段的业务规则、客户端 Cmd。

## 2. 做法

1. **文件落点**：本玩法 `games/<game>_server/protocol/<key>_protocol.proto`；公共能力才进 `common_game/protocol/gm_protocol.proto`。
2. **syntax/package**：`syntax = "proto3";`，`package <key>_protocol;`。
3. **号段**：
   - 框架 `base_protocol`：`768..851`；
   - 公共 `gm_protocol`：`1280..1536`；
   - 玩法：从 `1536` 起，`GMXY_FIRST` / `GMXY_LAST` 包围。
4. **import**：玩法协议可 `import "game_paohuzi/common_game/protocol/gm_protocol.proto";`；不要反向 import 玩法协议。
5. **消息 ID**：每个 message 内 `enum MSGID { NONE = 0; ID = <号>; }`，与枚举常量一致。
6. **生成**：`*.pb.cc/.pb.h` 由根 CMake `GLOB_RECURSE` 自动编译；新增文件无需改 CMake。
7. **重连**：新增有状态阶段时，在 `gm_protocol` 的 `GMXY_RELINK_ON_*` 追加并同步 `SendSceneOnRelink*`。
8. **硬卡**：① 复用 → ② 系列只加系列增量；消息与回包一对一：一只 S→C 配请求/成功/失败；流水袋与局终袋分袋，不共袋；字段宽度保持 `int32`，不改 `uint`；已冻结阶段宏只追加不改号；② Relink 只嵌本层或 ①，不嵌 ③。

### 上游协议复用（硬卡）

1. 系列已有协议：复用已有消息、号段、枚举；单条消息/字段缺失 → 在玩法 `protocol/<game>_protocol.proto` 追加，禁止补 common、禁止按首款重写、禁止重定义/重编号/覆盖。
2. 系列协议从基类那一只拿来，系列自己落一只，只加基类没有的字段。禁止把脚手架或模板工程当这只协议。
3. 基类也没有：只在缺口那一层补。模板只读，禁止用模板覆盖已有代码，禁止整份另起。
4. 号段仍从 `xyid_window`；禁止因复用另开平行袋或换名。

### 重连协议归属（硬卡）

1. 字牌：框架 Idle 850（只 `flag`）继承不重写。系列自己一只 Relink，从基类那一只拿来，再加系列差量。玩法从系列那一只拿来，有差量才另建。不另起号段。
2. 可引用父类/系列 Relink 内容；玩法层只补缺失消息/字段。
3. 对 common/系列 Relink 的任何改动必须有本轮变更单 / waiver，否则判失败。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `syntax = "proto3"` | 协议版本 |
| `package <key>_protocol` | 包名 |
| `MSGID.ID` | 消息号 |
| `GMXY_RELINK_ON_*` | 重连号段 |
| `.pb.cc/.pb.h` | 生成物 |

## 4. 反例

1. 玩法协议号从 0 或 1000 开始。
2. 两个 message 用同一个 `ID`。
3. 在 `base_protocol` 加玩法专用消息。
4. 只加协议不生成/不编译。

## 5. RC-*

一类：`RC-ZIPAI-PROTO-NEW`。一类：`RC-ZIPAI-PROTO-ID-DUP`。
