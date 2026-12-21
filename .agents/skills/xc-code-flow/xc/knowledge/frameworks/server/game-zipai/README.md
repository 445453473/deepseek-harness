# 字牌逻辑知识库（game-zipai）

> 给人读。模型入口：[spec-index.md](spec-index.md)。单份沿用通用 fact/how/ref 约定。
> 对局事实在 `base/`。总则：①用父类 → ②继承重写 → ③最后自建。
> `base/frame/how-test-client.md` 暂沿用麻将卡，字牌适用性待源码核对。
> 机器索引：`xtemp/stable/<series>/<module>/baseline_manifest.yaml`（扫描生成，禁止手改；不进知识库）。覆盖层：`baseline/`。

## 1. 目录别名

| 夹 | 别名 | 对照什么 | 不是什么 |
| --- | --- | --- | --- |
| `frame/` | 类地图与工程纪律 | 类落哪一层；牌值编码；CMake；日志 | 开局谁先跑 |
| `special/` | 过手 / 起胡 | 过牌限制、胡息门槛 | 特例垃圾桶 |
| `arch/` | Logic / Init 开局序、名册与不变量 | 谁先跑、焊环、名册归类 | 架构 / 定宽整数 |
| `ai/` | AI 旁路 | 回放 / 场景 | 对局 Step |
| `config/` | Data / Config | 创房字段、运行时数据 | 过手语义 |
| `protocol/` | 协议契约 | 分层、XYID、Relink、失败码 | 类怎么 `Send*` |
| `algo/` | 番 | 挂哪、加成、谓词 vs 合成 | 胡息 / 拆牌 |
| `steps/` | 阶段机 | FLOW + OP + HU 一台机 | 开局焊环细节 |
| `settle/` | 结算 | 能发什么、总分封顶 | Result 环怎么挂 |

## 2. 目标树

```
frameworks/server/game-zipai/
  README.md
  spec-index.md
  baseline/
    aliases.yaml                    # 需求词 → 能力
    manual_overrides.yaml           # 扫描未覆盖说明
    regress/cases.yaml              # 识别回归集
  base/
    frame/                          # 类地图与工程纪律
      fact-frame.md  fact-gold-mode.md
      how-inherit-priority.md  how-readonly.md  how-stub.md  how-delta.md
      how-define.md  how-int-width.md  how-log.md  how-cmake.md  how-tile-encode.md  how-test-client.md
      ref-enums.md
    special/                        # 过手 / 起胡
      fact-special.md  how-guoshou.md  how-min-fan.md
    arch/                           # Logic / Init / 名册
      fact-registry.md
      how-logic.md  how-init.md  how-registry.md
      how-room-boundary.md  ref-design-route.md
    ai/                             # 回放 / 场景
      fact-ai.md  how-replay.md  how-scenario.md
    config/                         # Data / Config
      fact-cfg.md  how-data.md  how-config.md
    protocol/                       # 协议契约
      fact-protocol.md  how-proto.md  how-context.md  how-play-affix.md
      ref-error-code.md  ref-protocol-render.yaml
    algo/                           # 番
      fact-fan.md  how-fan-add.md  how-fantype.md
    steps/                          # 阶段机
      fact-steps.md  fact-zhuang.md
      how-action.md  how-hu.md  how-result.md  how-step-api.md
      how-step-hook.md  how-step-pick.md  how-id-claim.md
      ref-step-map.yaml
    settle/                         # 结算
      fact-settle.md  how-assemble.md
```
