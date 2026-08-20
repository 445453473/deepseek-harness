# m03 · Cordis 与一切皆插件

**阶段 B。** 原速览只留了一句口号，本章补机制。

## 目标

用五个观念解释任意一个 `packages/` 插件如何挂上、如何卸下、如何和其他插件说话。

## 知识点

### 1. 五个观念（背这五条就够入门）

来源：[`docs/cordis-primer.zh.md`](../docs/cordis-primer.zh.md)。

1. **插件是实现 Service 的对象。** 可以是带 `inject` + `apply(ctx)` 的函数，或 `Service` 子类。
2. **Context 是服务仓库。** 能力挂在稳定的 `ctx.<key>`（`ctx.tools`、`ctx.llm`、`ctx.sessions`），调用方按 key 找，不 import 具体实现类。
3. **依赖用 `inject` 声明。** 需要的服务还没出现时，本插件会等；启动顺序由服务依赖表达，不靠手写 boot 序列。
4. **类型事件通信。** 用 declaration merging 扩事件表；派发分 `emit` / `waterfall` / `parallel` / `serial`。
5. **注册是可逆 effect。** prompt 段、工具 schema、适配器、监听一律 `ctx.effect()` / `ctx.on()`。插件卸载时按 disposer 撤掉。

仓库纪律（根 `AGENTS.md`）：`register()` 必须返回 disposer。

最小 Consumer 长这样（`dsh-tool-todo`）：声明 `inject`，在 `apply` 里往 `ctx.tools` 登记，卸载时 effect 撤掉：

```ts
// packages/todo/tool-todo/src/index.ts
export const name = 'tool-todo'
export const inject = ['tools']

export function apply(ctx: Context, config: Config): void {
  ctx.tools.register(defineTool({
    name: 'todo_write',
    description: describe(config.allowParallelInProgress),
    parameters: { /* … */ },
    async execute(args) { /* 追加 todo/write 事件 */ },
  }))
}
```

调用方只认 `ctx.tools`，不 `import` 这个文件里的类。换掉 todo 插件，其它插件不用改 import。

### 2. 四种派发

| 模式 | 等待？ | 返回值 | 典型用途 |
|---|---|---|---|
| `emit` | 否 | 无 | 通知：日志已追加、chunk 到了 |
| `waterfall` | 否（链上同步委托） | 有 | 包装决策：`agent/pre-step`、`tools/execute`、`llm/stream` |
| `parallel` | 是 | 无 | 同时观察 |
| `serial` | 是 | 有 | 按序执行；`agent/turn-stopping` 是 serial 且**没有** `next()` |

新事件 JSDoc 必须标 `@mode`。生成目录会核对声明和派发点。

### 3. Waterfall 的硬规则

监听器签名是 `(...args, next)`。

- **必须调用 `next()`** 才能把（可能被改过的）结果交给下一个服务。
- **不调用 `next()` 直接 return** = 短路，下游看不到这次委托。
- 策略监听器可以短路（它拥有决定权）；只做标注/观察的监听器必须委托。
- `prepend: true` 只在必须先于普通注册时用。

这是本仓库里最容易写错的 Cordis 语义。

```ts
// 协作：改完必须 next()，否则下游（审批、超时、真正执行）全看不到
ctx.on('tools/pre-execute', async (exec, next) => {
  if (blocked(exec)) return { decision: 'deny', reason: 'policy' } // 故意短路
  return next() // 把（可能被改过的）exec 交给下一层
})

// 只观察：忘了 next() = 静默吞掉整次工具调用
ctx.on('tools/pre-execute', async (exec, next) => {
  log(exec.name)
  // return  // ← 错：短路
  return next()
})
```

### 4. 配置里的 `!!js`

`cordis.yml` / patch 里，**只有**插件 `config` 和条目 `disabled` 可以写 `!!js`（注意是两个 `!`）。其它元数据保持字面量。环境条件组合用 overlay，不要在任意字段塞表达式。

`boot()` 会把 `dshHomePath(...)` 暴露给 Loader 表达式。

### 5. 和「写一个 npm 包」的差别

一个 `@deepseek-ai/dsh-*` 包通常还要：

- `peerDependency` + `devDependency` 上的 `@deepseek-ai/cordis`
- `"type": "module"`
- 通过 `ctx` 贡献，而不是 export 一个给别人 new 的单例
- 若它是能力缝的一角，还要补齐另外两角（[m06](m06-capability-seams.md)）

Vendored 包在 `vendor/`，改动走同步流程，不直接当业务功能入口。

## 必读

1. [`docs/cordis-primer.zh.md`](../docs/cordis-primer.zh.md) 全文（短）
2. [`docs/cordis-tutorial/index.zh.md`](../docs/cordis-tutorial/index.zh.md) 动手走一遍（阶段 B 可只做 01–04）
3. [`docs/event-producer-consumer.zh.md`](../docs/event-producer-consumer.zh.md) 只扫目录，知道事件能查

## 动手

- 打开任意一个小 Consumer，例如 `packages/todo/` 或 `packages/skill/tool-skill/`，找出：`inject` 了谁、`apply` 里 `ctx.effect` 注册了什么、卸载时什么会消失。
- 在 primer 里找到 waterfall 段，用自己的话写一个「监听器忘了 `next()`」会导致什么。

## 自检

- [ ] 能不看文档说出五个观念。
- [ ] 能解释为什么 UI 插件应该依赖 `ctx.agents` 而不是 import `dsh-agent-loop`。
- [ ] 能指出一条 waterfall 事件，并说出短路意味着什么。
