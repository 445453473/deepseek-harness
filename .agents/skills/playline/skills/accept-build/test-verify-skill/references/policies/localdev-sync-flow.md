# localdev Sync Flow（协议适配）

server lane Phase 1.7。服务端协议与逻辑由 land-source 按需求动态生成，消息名 / MSGID / 字段每轮都可能变化；
local-dev 三端（mock-server / logic-host / protocol-bot）持有可能过期的引用，**不写死任何替换表**，一律由大模型比对当轮源码后适配。

## 触发条件

| 条件 | 说明 |
|---|---|
| `lane` | server 或 both |
| `--sync-mock` | 默认 true；false 时整段跳过（status=skip） |
| 前置 | Phase 1 编译前；proto_verify 之后 |
| 前置检查（P0，强烈建议） | 服务端协议引用一致性：`py -3 <技能包根>/scripts/common/tool-common-check-proto-refs.py --series-dir <server>/src/game_scmj --extra-proto-dir <server>/src/mah_frame/protocol --scan-subdir common_game --scan-subdir <logic_game>_server --module-dir <module>`；退出码 1 表示交付物内部协议引用已失效（共享层未随 proto 换代迁移），应在 land-source 阶段修完再进验证 |

> 本阶段的适配范围只覆盖 local-dev 三端；服务端业务层（`common_game` 等）的引用失效属交付物问题，由上面的检查拦在 land-source / 编译阶段。

## 三步闭环

```mermaid
flowchart LR
    A[matcher 只读分析] --> B[applier 按清单最小改]
    B --> C[verifier 自检与报告]
    C -->|有缺口| D[回报主 Agent 决定补跑]
    C -->|全通过| E[进入 Compile]
```

| 步 | Agent | 模板 | 动作 | 产物 |
|---|---|---|---|---|
| 1 | localdev-sync-matcher | `agents/localdev-sync-matcher.md` | 只读比对，输出三组 gap | 无（结果回传） |
| 2 | localdev-sync-applier | `agents/localdev-sync-applier.md` | 按清单最小改 + `npm run build` | 改动文件清单 |
| 3 | localdev-sync-verifier | `agents/localdev-sync-verifier.md` | 逐条复核 + 快照一致性 + 编译证据 + 越界检查 | `sync-adapt-report.md` + `sync-result.json` |

无人工 checkpoint：第 2 步直接执行；第 3 步自检 + 报告留痕（决策 2）。

## 产物

| 产物 | 路径 |
|---|---|
| 人读适配报告 | `runtime/gates/localdev/sync/sync-adapt-report.md` |
| 机器可读结果 | `runtime/gates/localdev/sync/sync-result.json` |

报告骨架：`## 结论` / `## 三端逐条 gap 与落地情况` / `## 改动文件与改动前后` / `## 快照一致性` / `## 编译证据` / `## 未消化项` / `## 越界检查`。

## 判定与闸门

| 情形 | status | hard_block | 后续 |
|---|---|---|---|
| needs_sync=false（三端已一致） | pass | false | 继续 Compile |
| 适配通过且自检无缺口 | pass | false | 继续 Compile |
| matcher 失败 | fail | true | 停后续 server 步骤，进 Report / Phase |
| applier 失败或 `build_ok=false` | fail | true | 同上 |
| 自检 `gap_unresolved` / `out_of_scope` 非空 | fail | true | 同上 |
| 自检 `snapshot_mismatch` 非空 | fail | false | 继续 Compile，问题进报告 |

> sync 未通过时编译 / 自测结果不可信，故按 Hard Block 处理；Hard Block 永远不跳 Report / Phase / profiler finalize。

## 禁止项

- 不改 `docker-compose.yml` 的 services；不动其它 stack 的 `.env`
- 不碰 `mah_frame`、不碰服务端 `game_scmj`（它是本轮验收对象）、不碰 Cocos 客户端
- 不写死替换表；不为凑数报透传层（mock 对局内消息是 cmdId 透传）
- 不伪造编译证据（拿不到 tsc 输出即 `build_ok=false`）

## 历史参考

适配缺口与失败项写入 `sync-adapt-report.md`；report-aggregator 汇总进 `report_meta.json` 的 `protocol_sync` 节，
供后续轮次比对（本项目暂不纳入 `references/fixs/` 归档）。
