# m04 · Profile、Bundle、启动

**阶段 B。** 把「`dsh web` 之后到底装了谁」从黑盒变成可对账。

## 目标

对着 `--dump-config` 指出每一行来自哪一层；知道 `dsh plugin add` 改的是 Home 里的 profile，不是 git 仓库。

## 知识点

### 1. 一次运行 = 一棵插件树

没有「启动内核再加载插件」。`dsh` 从空入口列表开始，按层 **patch** 出最终 entry 列表，再 `boot()` 挂上。

官方地图：[`docs/architecture.zh.md`](../docs/architecture.zh.md) 的 Profiles and bundles；实现：[`packages/boot/app-boot`](../packages/boot/app-boot/README.md)。

### 2. Profile

一个 **profile** 是 Home 下的目录 `$DSH_HOME/profiles/<name>`：

- `package.json` 里 `dsh.profile.bundles`：有序列表
- 用户自己的 `cordis.patch.yml`
- 该 profile 额外 `pnpm`/`npm` 装的包（社区插件）

内置模板：`web`、`headless`。第一次用会自动 init。其它名字必须先 `initProfile` / `dsh plugin` 路径创建，否则 fail-loud。

### 3. Bundle

一个 **bundle** 是带

```json
"dsh": { "bundle": { "patch": "./cordis.patch.yml" } }
```

的 npm 包。它提供一层可被上层整行替换的 Cordis 配置。

默认层：

| 包 | 作用 |
|---|---|
| `@deepseek-ai/dsh-base` | 所有 profile 的第一层：模型、工具、持久化、沙箱、审批、设置、凭证 |
| `@deepseek-ai/dsh-web-app` | 浏览器应用（HTTP + 前端） |
| `@deepseek-ai/dsh-headless` | 一次性 runner，无 server |

源码在 `packages/bundle/`。看默认挂了谁：[`packages/bundle/base/cordis.patch.yml`](../packages/bundle/base/cordis.patch.yml)。

### 4. 叠层顺序（必须能默写）

从空列表开始，按这次顺序 apply：

1. profile 声明的 **每个 bundle**（按 `bundles` 数组序）
2. 该 profile 的 **`cordis.patch.yml`**
3. Home 级 patch（若有）
4. 命令行 **`--patch`** overlay

后层按 **id** 整行替换 config，或 `insert` 新行。匹配不到的 patch 会警告。

`--dump-config` 用同一套 `composeEntries` / `applyEntryPatches`，和真 boot 不应漂移。输出里 `# ==` 注释标出来源文件和层。

```ts
// packages/boot/app-boot/src/profile.ts
export function composeEntries(layers: readonly PatchOptions[][]): EntryOptions[] {
  return applyEntryPatches([], structuredClone(layers.flat()), warn)
}
```

空列表 `[]` 起步，各层 flatten 后一次 apply。所以 dump 和真启动是同一条算法，不是两套配置。

`dsh-base` 的第一层是整段 `insert`（节选）：

```yaml
# packages/bundle/base/cordis.patch.yml
- insert:
    - id: llm
      name: '@deepseek-ai/dsh-llm'
    - id: session
      name: '@deepseek-ai/dsh-session'
    - id: agent
      name: '@deepseek-ai/dsh-agent'
    - id: settings
      name: '@deepseek-ai/dsh-settings-file'
```

后层按 **id** 整行替换。用户 patch 写 `id: llm` 再带一份 `config`，会换掉整份 config，不是 merge 某个字段。

### 5. `dsh plugin` 做什么

```sh
pnpm dsh plugin --profile web add <包名>
```

本质：在该 profile 目录里装 npm 依赖，并改它的 patch，使新行出现在树里。

- 这是 **Cordis 插件**（新工具、新 UI、新模型适配）。
- **不是** Skill 的安装方式。Skill 靠已经在 `dsh-base` 里的 `dsh-skill-filesystem` 扫描磁盘。

### 6. app-boot 你需要认识的几个名字

不必读完 README，先认这些：

| 符号 | 作用 |
|---|---|
| `boot()` | 建 root ctx、装 Loader、挂 include、断言 entry 已加载且已激活 |
| `composeEntries` | 空列表 + 各层 patch → 最终行 |
| `renderConfigDump` | dump-config 的实现 |
| `installFailLoud` | 启动失败一条 stderr + exit 1；终端面先恢复终端再退 |
| `assertEntriesLoaded` / `Activated` | 启用了但没 fiber / 服务没注入 → 启动失败，点名插件 |
| `!!js` + `dshHomePath` | 配置表达式能读到 Home |

误配置要响：缺参照物不能默默 skip。这是仓库不变式。

### 7. isolate 与 preset

一个会话想要不同能力集：用 **agent preset**（另一份 `cordis.yml`），相关行放进 `cordis:group` 的 `isolate` realm。这是「同一进程、不同 Agent 能力」的组合方式，不是再开一个 profile。见 `packages/preset/` 与 architecture 扩展表。

## 必读

- [`docs/architecture.zh.md`](../docs/architecture.zh.md) Profiles 整节
- [`packages/bundle/base/cordis.patch.yml`](../packages/bundle/base/cordis.patch.yml) 扫 id / name，不求读懂每个 config
- [`packages/boot/app-boot/README.md`](../packages/boot/app-boot/README.md) 的 Profiles 节
- 生成的 [`docs/config-catalog.zh.md`](../docs/config-catalog.zh.md) 当字典，不要通读

## 动手

1. `pnpm dsh --profile web --dump-config` 存成文件。
2. 在输出里找到：`skill-filesystem`、`llm-deepseek`、以及 m02 里你在用户 patch 看到的社区插件 id。
3. 对每一行标注：来自 `dsh-base` / `dsh-web-app` / 用户 `cordis.patch.yml`。
4. 写一份最小 `--patch`，只改一个无害 config（或 `disabled`），dump 一次对照，再删掉，不要留在常用启动里。

## 自检

- [ ] 能默写四层叠层顺序。
- [ ] 能解释「按 id 整行替换」和「只改一个字段」的差别（答案：patch 替换整份 config）。
- [ ] 能说明为什么社区插件卸载后 dump 里还在：用户 patch 行没删。
