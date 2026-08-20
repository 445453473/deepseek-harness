# AgActivitySvr Go 服务端生成规范索引

当前目录是玄武活动 Go 服务端规范入口。所有服务端设计、任务拆解和实现阶段都应以 `server/go` 的真实工程结构为准，不再引用旧服务端 Go 文件体系。

## 1. 基础规范

- 涉及 go-zero API 路由、handler、logic、`.api` 文件、生成路由和入口边界时，读 [entry-arch.md](modules/entry-arch.md)
- 涉及 `types.Request` / `types.Response`、protobuf base64、JSON 调试返回、错误码和响应包装时，读 [protocol-response.md](modules/protocol-response.md)
- 涉及通用报文（`Prop` / `BizCfg` / `CurrencyChange`）复用时，读 [proto-common.md](modules/proto-common.md)（通用报文唯一定义源，design-arch §3.2 事实源）
- 涉及错误码分配、公共错误码复用、新活动业务码登记时，读 [error-code.md](modules/error-code.md)（错误码唯一登记表，design-arch §4 事实源）
- 涉及公共能力复用、`base.Logic`、`ServiceContext`、配置、DAO、中间件和上下文时，读 [capability-reuse.md](modules/capability-reuse.md)
- 涉及 Redis key、锁、TTL、状态存储和幂等时，读 [redis-state.md](modules/redis-state.md)
- 涉及奖励、扣费、资产变化、DAO 写入和 `CurrencyChange` 回包时，读 [award-callback.md](modules/award-callback.md)
- 涉及新增活动落地步骤、接口扩展、代码生成、文件骨架和自检命令时，读 [dev-workflow.md](modules/dev-workflow.md)
- 涉及 Go 代码风格、命名、错误处理、生成文件边界、测试和提交前检查时，读 [go-style.md](modules/go-style.md)

## 2. 使用方式

1. 先判断当前需求属于接口入口、协议响应、状态存储、配置消费、奖励资产变更，还是新增活动落地。
2. 直接读取对应手册中的约束、推荐写法、禁止写法和真实锚点。
3. 所有设计输出必须落到 Go 服务端真实文件结构：`agactivitysvr.api`、`internal/handler`、`internal/logic`、`internal/proto`、`internal/svc`、`internal/bizcfg`、`internal/dao`、`internal/constant`。
4. 只有当前手册无法覆盖时，才围绕 `server/go` 真实相邻代码做最小补充扫描。

## 3. 推荐阅读顺序

1. 先读本文，确认需求属于哪一类。
2. 再读 [dev-workflow.md](modules/dev-workflow.md)，确认新增或修改活动的落地模式。
3. 按需补读入口、协议、公共能力、Redis、奖励和 Go 风格规范。

## 4. 特别说明

- `AgActivitySvr` 是 Go 服务端，不是脚本拼装式架构。
- 新增服务端活动默认优先复用现有 API、protobuf、handler、logic、配置和 DAO 模式。
- 设计文档不得虚构抽象服务层；必须写出真实 Go 包、结构体、方法、配置表、DAO 或 Redis key 落点。
