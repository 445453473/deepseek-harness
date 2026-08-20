# m02 · Home、密钥、设置

**阶段 A。** 迁自原 `PROJECT_GUIDE` 第六节。

## 目标

说清配置和密钥**不在 git 仓库里**，而在 Harness home；能改 key / baseURL 且知道谁覆盖谁。

## 知识点

### 1. Home 在哪

`dsh` 的用户数据在 **Harness home**：

- Linux / macOS：`~/.dsh`
- Windows：`%USERPROFILE%\.dsh`
- 覆盖：环境变量 `DSH_HOME`（本仓库本机常用 `E:\deepseek\deepseek-harness\.dshhome`，见 `tool/*.bat`）

```text
$DSH_HOME/
├── .credentials.yaml    # 密钥，权限按 0600 设计
├── settings.yaml        # 按插件命名空间分节
├── .anonymous-user-id
├── profiles/            # 每个 profile 的依赖与 cordis.patch.yml
├── sessions/            # 会话日志
└── storages/            # 非会话持久化
```

解析实现：`packages/util/home-paths`。凭证：`dsh-credentials-local`。设置：`dsh-settings-file`。

### 2. 凭证四层（高到低）

1. **进程环境变量**（`DEEPSEEK_API_KEY=... pnpm dsh ...`）只读，启动时最高。
2. **`$DSH_HOME/.credentials.yaml`**（`file` 层，Web UI Settings → Models 写这里）。
3. **运行目录 `.env`**（`project-env`）。
4. **`$DSH_HOME/.env`**（`user-env`）。

仓库根默认没有 `.env`。你在仓库根自建 `.env` 属于第 3 层，**会被**第 2 层的 `.credentials.yaml` 盖住。

对照 `dsh-credentials-local` 的 `resolve()`（进程环境在实现里标成 `source: 'env'`）：

```ts
// packages/credentials/credentials-local/src/index.ts
override resolve(ref: CredentialRef): Promise<ResolvedCredential | undefined> {
  const inherited = this.inherited(ref)          // 1. 进程环境
  if (inherited !== undefined) return Promise.resolve({ value: inherited, source: 'env' })
  const stored = this.values.get(ref)            // 2. $DSH_HOME/.credentials.yaml
  if (stored !== undefined) return Promise.resolve({ value: stored, source: 'file' })
  const fallback = this.dotenvFallback(ref)      // 3. project-env，再 4. user-env
  if (fallback !== undefined) return Promise.resolve({ value: fallback.value, source: fallback.source })
  return Promise.resolve(undefined)
}
```

所以「仓库根写了 `.env` 但 Web Settings 里也存过 key」时，file 层赢。

示例 `.credentials.yaml`：

```yaml
DEEPSEEK_API_KEY: sk-xxxxxxxx
```

`settings.yaml` 示例：

```yaml
llm-deepseek:
  baseURL: https://api.deepseek.com/v1
```

### 3. 安全边界（必须记住）

文件只靠 OS 权限（属主读写）保护。**同一用户下的 bash / 读文件工具理论上仍可读到密钥。** Harness 的保证是：不把该路径主动喂给模型，不是 OS 密钥链隔离。

### 4. 和「仓库配置」的分工

| 东西 | 在哪 | 谁改 |
|---|---|---|
| 插件默认组合 | bundle 的 `cordis.patch.yml`（仓库里） | 改框架的人 |
| 你本机多装的社区插件 | `$DSH_HOME/profiles/web/cordis.patch.yml` | 你 / `dsh plugin add` |
| 密钥与模型 endpoint | Home 的 credentials / settings | 你 |
| 某次启动的临时覆盖 | `--patch` 文件 | 你 |

不要把 key 写进仓库或 Skill 源码。CI e2e 无 key 会自跳过。

### 5. Profile 目录也在 Home

`$DSH_HOME/profiles/web/` 持有该 profile 的 `package.json`（`dsh.profile.bundles`）和用户 `cordis.patch.yml`。第一次 `dsh --profile web` 会按模板初始化。细节放到 [m04](m04-profile-bundle.md)。

## 必读

- [`docs/subsystems/credentials.zh.md`](../docs/subsystems/credentials.zh.md)
- [`docs/subsystems/settings.zh.md`](../docs/subsystems/settings.zh.md)
- [`packages/boot/app-boot/README.zh.md`](../packages/boot/app-boot/README.zh.md) 里 Profiles / Home 段（若存在中文页；否则英文 README 的 Profiles）

## 动手

1. 打开本机 `settings.yaml` 与 `.credentials.yaml`（不要把内容贴进聊天或提交）。
2. 确认 Web 能连上模型：Settings → Models 保存后开一轮极短对话。
3. 看 `$DSH_HOME/profiles/web/cordis.patch.yml` 里有哪些 **id**，带去 m04 / m08。

## 自检

- [ ] 能按优先级说出四层凭证，并举一个「为什么仓库根 `.env` 没生效」的例子。
- [ ] 能区分 bundle 里的 patch 和 Home 里的用户 patch。
- [ ] 不把 `.dshhome` / `.credentials.yaml` 加进 commit。
