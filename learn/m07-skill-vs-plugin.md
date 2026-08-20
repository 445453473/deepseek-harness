# m07 · Skill 与 Cordis 插件

**阶段 E。** 迁自原 `PROJECT_GUIDE` 第八节（含 `xc-code-flow` 与外置工作区）。

## 目标

分清 Skill / Cordis 插件 / `dsh plugin add`；能在本仓库 Web 里用 `/xc-code-flow`，并说清产物为什么不该写进技能目录。

## 知识点

### 1. 两层东西

| | Cordis 插件 | Skill |
|---|---|---|
| 是什么 | TS 包，挂 `ctx` | `SKILL.md` + 资源目录 |
| 装法 | bundle / 用户 patch / `dsh plugin add` | 被 filesystem provider 扫到 |
| 换它 | 改组合，运行时能力变 | 改模型读到的指令，运行时 API 不变 |
| 例子 | `dsh-tool-skill`、`dsh-better-sidebar` | `xc-code-flow` |

「把代码生成变成插件」**不会**改聊天口令，只改发现范围和分发方式。

### 2. 加载 Skill 的插件在哪

能力族：[`packages/skill/`](../packages/skill/README.md)。`dsh-base` 已挂进默认 profile。

| 包 | 角色 |
|---|---|
| `@deepseek-ai/dsh-skill` | Definition：`ctx.skills` |
| `@deepseek-ai/dsh-skill-filesystem` | Provider：扫 `SKILL.md` / `<name>.md` |
| `@deepseek-ai/dsh-tool-skill` | Consumer：注入目录 + 模型侧 `skill` 工具 + 识别 `/技能名` |
| `@deepseek-ai/dsh-skill-badge` | 示例：把 Skill 打进 npm；默认 `disabled` |

官方：[`docs/subsystems/skills.zh.md`](../docs/subsystems/skills.zh.md)。

`register()` 返回 disposer：卸载插件或 HMR 时按 effect 撤掉，同名 runtime 后注册的会被忽略（first-wins）：

```ts
// packages/skill/skill/src/index.ts
register(skill: SkillRegistration): () => void {
  validateRuntimeSkill(skill)
  if (existingLayer !== undefined && existingLayer.runtime.has(skill.name)) {
    this.ctx.logger.warn(`runtime skill "${skill.name}" ignored because it is already registered`)
    return () => {}
  }
  return this.layers.effect(this.ctx, (layer) => {
    layer.runtime.set(definition.name, definition)
    return () => { layer.runtime.delete(definition.name) }
  }, { label: 'skills.register()' })
}
```

这就是路径 C（badge / npm 包）的挂点：`apply()` 里 `ctx.skills.register({ name, content, resourceBase })`。

### 3. 发现 rank（数字越小越优先，同名低 rank 赢）

| Rank | Source | 根 |
|---|---|---|
| 100 | `project-dsh` | `<projectRoot>/.dsh/skills` |
| 200 | `project-agents` | `<projectRoot>/.agents/skills` |
| 300 | `custom` | `customSkillDirs` |
| 400 | `user-dsh` | `<dshHome>/skills` |
| 500 | `user-agents` | `<agentsHome>/skills` |
| 600 | `bundled` | 配置了 `bundledSkillDir` 时 |

`projectRoot` = 会话 cwd 向上最近的 `.git` 祖先，找不到就用 cwd。**Web 里选的 workspace 决定看不看得到仓库级 Skill。**

### 4. 两种调用，一块指令

1. 用户输入 `/xc-code-flow`（可带后文）。`dsh-tool-skill` 注入完整 `<skill_content>`，不必再调 `skill` 工具。
2. 用户只说「跑玄武流水线」。模型先调 `skill`，`name: xc-code-flow`，再按返回块执行。

`resourceBase.path` = 技能根（`SKILL.md` 所在目录）。之后 `pwsh` / `py -3` 的 cwd **必须是这个目录**，不要用会话 git 根，也不要把业务代码写进 harness 的 `packages/`。

### 5. `xc-code-flow` 落点

```text
.agents/skills/xc-code-flow/
├── SKILL.md
├── phases/                 # 0–6 + 横切检查
├── agents/ standards/ templates/ references/ docs/
└── xc/
    ├── tools/              # 闸门与脚手架（技能本体）
    ├── knowledge/          # 知识库与阶段模板（技能本体）
    └── workspace.root      # 相对 xc/ 的工作区根指针
```

走 `project-agents`（200）。workspace 必须是本仓库或其子目录。选成 `E:\deepseek` 或其它 git 根，列表里不会出现 `/xc-code-flow`。

### 6. 工作区数据必须在技能外

输入、阶段产物、代码 clone、对照源码与技能源码无关。本机指定根（不要把盘符写进技能代码）：

```sh
py -3 xc/tools/set_xtemp.py <工作区根>
```

只写 `xc/workspace.root`。四个子目录按该根推算，技能里不建目录、不做 junction：

| 实目录 | 内容 |
|---|---|
| `<工作区>/doc` | 需求 / 玩法规则（输入） |
| `<工作区>/xtemp` | `source_doc.md`、各阶段产物 |
| `<工作区>/xcodeDev` | 麻将 / 活动代码 clone |
| `<工作区>/xref` | 线上对照源码（可选） |

脚本参数里的 `xc/xtemp/...` 由 bootstrap 换算到工作区。`--input` 用 `<工作区>/doc/<玩法>`。

Headless：

```sh
pnpm dsh --profile headless "/xc-code-flow 从 workspace.root 下 doc/ 的需求做到 0-init-env"
```

### 7. 若要把流水线「变成插件」

聊天入口仍是 `/xc-code-flow` 或 `skill` 工具。

| 做法 | 你要做的 | 之后 |
|---|---|---|
| A. 用户级 Skill | 拷或 junction 到 `%USERPROFILE%\.dsh\skills\xc-code-flow` | 任意 workspace 可用 |
| B. 自定义扫描根 | overlay：`skill-filesystem.config.customSkillDirs` | 技能可单独放在固定盘符 |
| C. npm Cordis 插件（badge 模式） | 新包 `apply()` 时 `ctx.skills.register`，`resourceBase` 指包内 `xc/` | `dsh plugin add` 后任意 workspace |
| D. 真能力插件 | 为阶段/闸门注册 `ctx.tools` | 模型改调你的工具名；工作量大 |

推荐：本仓库 8.3 跑通 → 跨仓库用 A/B → 给别人安装再 C。C 之后用法仍是选业务仓库当 workspace + `/xc-code-flow`，产物仍走 `workspace.root`，除非你改技能指令。

路径 B 示例：

```yaml
- id: skill-filesystem
  name: '@deepseek-ai/dsh-skill-filesystem'
  config:
    customSkillDirs:
      - E:/deepseek/deepseek-harness/.agents/skills
```

```sh
pnpm dsh --profile web --patch ./my-skill-overlay.yml
```

## 必读

- [`docs/subsystems/skills.zh.md`](../docs/subsystems/skills.zh.md)
- [`.agents/skills/xc-code-flow/SKILL.md`](../.agents/skills/xc-code-flow/SKILL.md) 路径约定段
- 本模块即可覆盖原第八节；阶段正文在 `phases/*.md`，用到再读

## 动手

1. Web workspace 选本仓库根，新会话输入 `/xc-code-flow`，确认技能正文被注入。
2. 读 `xc/workspace.root`（若已有），确认四个子目录在指针指向的根下，而不是技能目录里。
3. 在 dump-config 里找到 `skill` / `skill-filesystem` / `tool-skill` 三行。

## 自检

- [ ] 能默写 rank 表的前四档。
- [ ] 能解释 workspace 选错为什么看不到 `/xc-code-flow`。
- [ ] 能说明 `dsh plugin add` 装不到一个纯 Skill 目录。
