# 麻将逻辑知识库（game-mahjong）

> 给人读。模型入口：[spec-index.md](spec-index.md)。单份怎么写：[spec-format.md](spec-format.md)。

对局事实在 `base/`。总则：①用父类 → ②继承重写 → ③最后自建。槽 C：`how-inherit-priority` + `how-readonly`。

| 层 | 写什么 |
| --- | --- |
| 基线 `fact-*.md` | 有 / 没有 / 禁止 |
| 写法 `how-*.md` | 类怎么写 |

各知识点自己写完，不要互相指路。概要按需注入基线与本阶段写法；写码派 `how-*`。
**不拆主题文件。** 问法拆细只写在 [spec-index.md](spec-index.md)，不新开 `fact-flow` / 每动作 Step 卡。

## 1. 目录别名

磁盘夹名先不动。人读用右列，不要按夹名字面猜。

| 夹 | 别名 | 对照什么 | 不是什么 |
| --- | --- | --- | --- |
| `frame/` | 类地图与工程纪律 | 类落哪一层；槽 C；CMake / define / 定宽；运行日志；牌张编码 | 开局谁先跑 |
| `special/` | BASE 横切 | 只过手 / 起胡 | 各种特例垃圾桶 |
| `arch/` | Logic / Init 开局序、名册与处置 | 谁先跑、焊环、名册归类 | 架构 / 定宽整数 |
| `ai/` | AI 旁路 | 回放 / 场景 | 对局 Step |
| `config/` | Data / Config | 创房字段对谁、运行时 vs 配置 | 过手语义 |
| `protocol/` | 协议契约 | 分层、XYID、Relink、中态、失败码 | 类怎么 `Send*`（那是写法） |
| `algo/` | 番 | 挂哪、加成、谓词 vs 合成 | 听牌 / 拆牌 / 能不能胡 |
| `steps/` | 阶段机 | FLOW + OP + HU 一台机 | 开局焊环细节 |
| `settle/` | 结算 | 能发什么、总分封顶、跨局累计 | Result 环怎么挂 |

`how-int-width` 在 `frame/`：正文是**定宽整数与局部 const**，不是架构。

## 2. 目标树

```
frameworks/server/game-mahjong/
  README.md                         # 本文件
  spec-index.md                     # 一问一行（真索引）
  spec-format.md                    # 单份怎么写
  baseline/                         # 手写覆盖层
    aliases.yaml                    # 需求词 → 能力
    manual_overrides.yaml           # 扫描未覆盖说明
    regress/cases.yaml              # 识别回归集
  base/
    frame/                          # 类地图与工程纪律
      fact-frame.md                 # 类落哪一层、头文件在哪
      how-delta.md                  # 需求差异怎么落基线（复用/覆盖/新增/禁用）
      fact-gold-mode.md             # 金币场 / 好友房双模式基线
      how-gold-mode.md              # 金币场差异实现写法
      how-inherit-priority.md       # ①父类 → ②重写 → ③自建
      how-readonly.md               # 源码能搜哪、能改哪（mah_frame 只读）
      how-define.md                 # 业务枚举落哪个 define.h
      how-int-width.md              # 定宽整数、局部值不要 const（不是架构）
      how-log.md                    # 业务 cpp 打 LOGD / LOGI / LOGE
      how-stub.md                   # 首款写 common；玩法默认空壳
      how-cmake.md                  # CMake / 工程接入
      how-tile-encode.md            # 牌值 = 花色×16+点数（BASE-）
    special/                        # BASE 横切：只过手 / 起胡
      fact-special.md               # 过手 / 起胡；其它 base_config 开关不另开主题
      how-guoshou.md                # 过手 / XunLimit*
      how-min-fan.md                # 起胡 / min_fan
    arch/                           # Logic / Init 开局序（不是架构）
      fact-arch.md                  # 谁先跑
      how-logic.md                  # Logic 生命周期
      how-init.md                   # 开局焊环、组墙、挂番
      ref-design-route.md           # 需求分类 → 概要/详设/写码落点与冻结点
    ai/                             # AI 旁路
      fact-ai.md                    # 回放 / 场景，不对局
      how-replay.md                 # 回放
      how-scenario.md               # 场景
      how-scenario-fixture.md       # 场景测试输入 JSON
      how-test-client.md            # C++ 模拟器 / TS 无头测试客户端
    config/                         # Data / Config
      fact-cfg.md                   # 父类字段对哪、Init vs JSON
      how-data.md                  # Data 运行时
how-config.md                # Config 创房
    protocol/                       # 协议契约
      fact-protocol.md              # 分层 / 主路径号 / Relink / 中态 / 失败码
      ref-error-code.md             # ActionFlag 对表定位（不列码表）
      how-proto.md                  # .proto 怎么改；提交口选型
      how-play-affix.md              # 出牌附带值计算 / 登记 / 回放
      how-context.md                # C++ Send* / Fill* / Relink
    algo/                           # 番（不是全部算法）
      fact-fan.md                   # 番挂哪、点数怎么加成
      how-fan-add.md                # 番加成与推荐（TestFan / Recommend*）
      how-fantype.md                # IsFanType* 谓词
    steps/                          # 阶段机（FLOW+OP+HU 不拆文件）
      fact-steps.md                 # §1–§2 FLOW / §3 OP / §4 HU
      how-step-pick.md              # 选基类 / 文件名 / StepKey
      how-step-hook.md              # 需求落哪个入口
      how-id-claim.md               # 未点名号进不进本篇主写编号列
      how-hu.md                     # 胡权分层
      how-action.md                 # Action 只分发；行牌 C→S 只在这收
      how-result.md                 # Result 只排顺序
      how-step-api.md               # 签名 / accessor
    settle/                         # 结算
      fact-settle.md                # 能发什么、总分怎么封、跨局累计
      how-assemble.md               # 分项各自算、总分封一次
      how-score-module.md           # 行中杠分 / 胡分在计分模块，可只改一种
```
