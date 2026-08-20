# m08 · 本机社区插件

**阶段 E。** 从根目录 `插件说明.md` 和 `.dshhome/plugins-guide.md` 整合迁入。这是**本机笔记**，会过时；以各插件仓库和你 Home 里的 `cordis.patch.yml` 为准。

学习上只抓三点：它们是 Cordis 插件（或独立客户端）、装在 profile 里、**不是** `packages/` 里的官方包。

`dsh plugin add` 改的是 Home 里这份 patch，dump-config 会标来源。社区行看起来像：

```yaml
# $DSH_HOME/profiles/web/cordis.patch.yml（本机示例，会过时）
- id: better-sidebar
  name: dsh-better-sidebar
- id: vision-toolkit
  name: '@anionex/dsh-vision-toolkit'
- id: ui-web-ui-compat
  name: '@linxin666/dsh-web-ui-all'
- id: web-search-pro
  name: dsh-web-search-pro
- id: dsh-library
  name: dsh-library
- id: deepread
  name: dsh-deepread
- id: dsh-memory
  name: dsh-memory-vault
```

`dsh-tui` 是独立客户端，**不该**出现在这份 patch 里。

## 和框架的关系

- 改这些包不会教你 harness 内核；它们演示「用户 patch 如何长出 UI / 工具」。
- 对照 [m04](m04-profile-bundle.md)：在 dump-config 里按 id 找到它们。
- 维护：继续改**本文件**。官方说明以各插件 README 为准。

---

## 1. dsh-better-sidebar — 类 VSCode 右侧边栏工作台

- **npm 包名**：`dsh-better-sidebar`（已装 v0.12.2）
- **仓库**：https://github.com/omdsh-dev/DSH-better-sidebar
- **干什么**：在 Web GUI 里加「右侧边栏 + 底部面板」，按会话隔离。内置：
  - 文件管理器（懒加载目录树）+ CodeMirror；图片 / Markdown / HTML / PDF / Office 内联预览
  - 内嵌浏览器（多标签；HTTP 走沙箱 iframe，HTTPS 走系统浏览器）
  - 真实终端（xterm.js + node-pty），可选把 `terminal_*` 注入给模型
  - Git 面板（diff、历史、暂存/提交/还原）
  - 后台任务页（subagent 拓扑、退出码、实时输出、强制终止）
  - API：`ctx.betterSidebar`（`registerTab` / `registerFileViewer`）
- **本机状态**：已在 `cordis.patch.yml` 启用（id: `better-sidebar`）
- **入口**：GUI 右侧边栏；设置页「侧边卡片」可逐项关

## 2. modlens — 纯文本模型的外挂视觉

- **npm 包名**：`@liustack/modlens`（曾装 v3.16.7）
- **仓库**：https://github.com/liustack/modlens
- **干什么**：图片 → 结构化 JSON（OCR、版面、语义）。工具名曾为 `modlens_read_image`。
- **本机状态**：已卸载（2026-08-14 从 patch 移除并删包）
- **备注**：有 vision-toolkit 的 `vision_glance` 后不必再装

## 3. dsh-vision-toolkit — 视觉工具包

- **npm 包名**：`@anionex/dsh-vision-toolkit`（已装 v0.1.7）
- **仓库**：https://github.com/Anionex/dsh-vision-toolkit
- **干什么**：给纯文本 agent 一组视觉工具（含 Python runtime，比 modlens 重）：
  - `vision_glance` / `vision_ground` / `vision_detect` / `vision_crop` / `vision_trace`
  - `vision_pixel_diff` / `vision_long_screenshot_ocr` / `vision_extract_foreground`
  - `vision_dominant_colors` / `vision_html_screenshot`
- **本机状态**：已启用（id: `vision-toolkit`）；会话里的 `vision-tools` skill 对应它
- **用法**：对话里直接说需求，模型调工具。上传/粘贴图片后由模型选择工具。

| 你说 | 工具 |
|---|---|
| 这张图是什么 | `vision_glance` |
| 按钮在图的哪 | `vision_ground` |
| 两张截图差在哪 | `vision_pixel_diff` |
| 长截图上的字 | `vision_long_screenshot_ocr` |
| 把这段 HTML 渲成图 | `vision_html_screenshot` |
| 主色调 | `vision_dominant_colors` |

一句话：modlens ≈ 看图识字；vision-toolkit ≈ 定位 / 对比 / OCR / 渲染的工具箱。

## 4. dsh-web-ui-all — Web UI 家族聚合

- **npm 包名**：`@linxin666/dsh-web-ui-all`（已装 v0.1.16）
- **仓库**：https://github.com/zhu1090093659/dsh-web-ui
- **干什么**：一个包带上一组子插件 + 一份 patch。

| 子插件 | 作用 | 状态 |
|---|---|---|
| `task-board` | 多列看板，可 cron | 实用 |
| `git-graph` | 分支历史图 | 实用 |
| `ssh` | 远程命令、文件、隧道 | 很实用 |
| `liangshen` | 梁神模式 preset（先 2 个工具再切满配） | 实用 |
| `live-stats` | token / TPS / 费用估算（框架不内置此 UI） | 实用 |
| `remote-web-ui` | 远程页面控制 | 有用 |
| `web-ui-settings` | 设置页「Web UI 插件」卡片 | 必须 |
| `describe-image` | 图片描述 | 辅助 |
| skins / pet | 皮肤与宠物 | 已移除 |
| `aionui-panel` | 与 better-sidebar 冲突 | 已禁用 |

只想留一部分：卸掉聚合包，改装 `@linxin666/dsh-ssh` 等单包，并自己维护 patch。

- **本机状态**：已启用（id: `ui-web-ui-compat` 及家族 id）

入口：侧边栏 SSH / 任务看板；新建会话选「梁神模式」；设置页看 live-stats 与 Web UI 卡片。看板数据在浏览器 localStorage。不需要统计就在 patch 里注释 `live-stats`。

## 5. 「鲸吟」皮肤（曾用名 dsh-deep-whale）

- **真实包名**：`@linxin666/dsh-client-ui-skin-whale-song`（skin id `whale-song`）
- npm 上没有 `dsh-deep-whale` 这个包名。
- **本机状态**：已卸载（2026-08-14）

## 6. dsh-tui — 终端客户端

- **npm 包名**：`dsh-tui`（已装 v0.2.19）
- **仓库**：https://github.com/MashedPotato817/dsh-tui
- **干什么**：独立 TUI 客户端，不是 Web 面板。`dsh-tui` 全屏对话；`dsh-tui run "..."` 打完即退。
- **本机状态**：包已装，**未**写入 `cordis.patch.yml`（不该写入）。
- 设置页社区卡片里另有同名不同作者的项目，不要当成这一个。

## 7. dsh-web-search-pro — 增强型多引擎网页搜索

- **npm 包名**：`dsh-web-search-pro`（已装 v0.1.2），依赖 `@anweat/dsh-browser`（v0.1.3）
- **仓库**：https://github.com/anweat/dsh-web-search-pro
- **干什么**：替换默认 `web_search`，提供 9 个工具：多引擎搜索 + RRF 融合 + 20 平台搜索 + 可读化抓取 + Playwright 截图渲染 + 持久化缓存 + 脚本猫式按站提取 + 外部依赖检测安装。
- **本机状态**：已启用（id: `web-search-pro` + `browser`）
- **入口**：直接说「搜索 xxx」、「帮我抓取这个网页」；模型自动调 `web_search_pro` 等工具。

| 工具 | 作用 |
|------|------|
| `web_search_pro` | 多引擎搜索 + RRF 融合 + 双层缓存 + 历史 |
| `web_fetch_pro` | 可读化抓取（Jina → HTTP+规则 → Playwright 兜底） |
| `web_platform_search` | 20 平台：GitHub/B站/YouTube/V2EX/小红书/Twitter/Reddit/IG/FB/RSS + 知乎/微博/豆瓣/贴吧/抖音/快手 |
| `web_snapshot` | Playwright 全页截图 + HTML + 文本落盘 |
| `web_history` / `web_cache_clear` / `web_search_stats` | 持久历史 / 清缓存 / 统计 |
| `web_rule` | 持久化按站提取规则（脚本猫式） |
| `web_deps` | 检测/安装外部依赖（gh / bili-cli / yt-dlp / opencli / playwright 等） |

- **引擎**：`ddg`(免费) · `bing`(免费) · `exa`(需 Key) · `seam`(DeepSeek 原生) · `jina`(需 Key) · `github` · `bilibili` · `v2ex` · `youtube`
- **配置**：`$DSH_HOME/settings.yaml` → `web-search-pro:` 段（热重载）
- **外部依赖**：按需安装 `web_deps` 工具会帮忙检测；Playwright 渲染需 `npm i -g playwright && playwright install chromium`

## 8. dsh-library — 本地知识库（RAG）

- **npm 包名**：`dsh-library`（已装 v0.1.1）
- **仓库**：https://github.com/PerryLink/dsh-library
- **干什么**：本地文档知识库，把 md/txt 文档分块嵌入后做混合语义+关键词检索，带多样性重排序、引用验证、清除验证。
- **本机状态**：已启用（id: `dsh-library`）；storage 行由 web-app bundle 提供，无需重复注册
- **入口**：说「把 ./docs/xxx.md 添加到 library 中」、「搜索 library 中关于 xxx 的内容」

| 工具 | 作用 |
|------|------|
| `library_add` | 导入文档（按路径，自动分块+嵌入） |
| `library_remove` | 删除文档（带清除验证：检查残留签名） |
| `library_list` | 列出文档元数据 |
| `library_search` | 混合语义+关键词检索，MMR 重排序，Lost-in-the-Middle 避免 |
| `library_cite_check` | 验证回答中的 [n] 引用标记 |
| `library_diagnose` | 块大小直方图、近似重复块、自检索探针 |

- **分块**：`chunkSize: 900`, `chunkOverlap: 120`（可配置）
- **嵌入**：内置确定性哈希嵌入器（零下载），可选外部命令嵌入
- **搜索**：`hybridWeight: 0.6`（0=纯关键词, 1=纯语义）, `diversityLambda: 0.5`（MMR 多样性权重）

## 9. dsh-deepread — 精读助手

- **npm 包名**：`dsh-deepread`（已装 v0.5.4）
- **仓库**：https://github.com/xiehuan123/dsh-deepread
- **干什么**：精读长文/书籍，5 种模式（quick / deep / map / feynman / book），支持 WeChat 文章链接、txt/md/html/pdf 文件、粘贴文本。导出 Markdown / FreeMind / HTML。
- **本机状态**：已启用（id: `deepread`）
- **入口**：输入框旁边 📖 快捷按钮；或直接说「deep-read 这篇文章」

| 模式 | 适用场景 | 成本 |
|------|---------|------|
| `quick` | 快速浏览：一句话摘要、核心论点 | 单次调用，最快 |
| `deep`（默认） | 仔细阅读：论证结构、引文、关键概念 | 长文自动分段 |
| `map` | 研究/事实核查：10 种内容分类、置信度等级、Mermaid 思维导图 | 结构化流水线 |
| `feynman` | 真正学会：11 步循环 + 间隔复习 | 最长输出 |
| `book` | 整本书：逐部分处理 + 全书总结 | 逐部分 |

- **输入**：WeChat 文章 URL / `.txt` / `.md` / `.html` / `.pdf` / 粘贴文本
- **输出**：默认展示在会话；导出 `md` / `mm`(FreeMind/XMind) / `html` / `all`
- **UI**：结果卡片（四色置信度图例）+ 最近阅读历史（localStorage）
- **批量**：`batch` 参数传 2-10 篇，得对比矩阵 + 冲突/互补/综合报告

## 10. dsh-memory-vault — 跨会话记忆

- **npm 包名**：`dsh-memory-vault`（已装 v0.1.5）
- **仓库**：https://github.com/flymysql/dsh-memory
- **干什么**：跨会话持久记忆，每轮自动注入最相关条目。3 个工具 + 浏览器管理页面。
- **本机状态**：已启用（id: `dsh-memory`）
- **入口**：说「记住：xxx」「回忆一下关于 xxx 的内容」「忘掉 xxx」；Settings → 记忆库 (Memory) 页面管理

| 工具 | 作用 |
|------|------|
| `memory_remember` | 记住一条信息（可带标签） |
| `memory_recall` | 按标签或内容匹配回忆 |
| `memory_forget` | 按 ID 或标签删除记忆 |

- **特性**：每轮自动注入（`injectLimit: 8`）、标签管理、Settings 管理页面
- **配置**：`cordis.patch.yml` 里 `dsh-memory` 行的 `config.injectLimit` / `recallLimit`

## 「说明」还能写在哪

| 位置 | 内容 | 怎么改 |
|---|---|---|
| **本文件** | 个人中文说明与使用记录 | 直接编辑 |
| ~~`.dshhome/plugins-guide.md`~~ | 已合并到本文件，已删除 | 无需再维护 |
| GUI 社区插件卡片 | name / author / description / repo | 上游 `community.json` 编译进设置包，本机改不了 |
| `dsh plugin list` / npm | `package.json` description | 作者维护 |
| 各插件仓库 README | 官方说明 | 去 GitHub |

## 动手

在 dump-config 里勾：`better-sidebar`、`vision-toolkit`、`web-search-pro`、`dsh-library`、`deepread`、`dsh-memory`、`ui-web-ui-compat`。缺行则对照 Home 的 `cordis.patch.yml`。

## 自检

- [ ] 能指出哪些是 Web 插件、哪个是独立 TUI。
- [ ] 能说明 live-stats 不是 `packages/` 里的官方功能。
- [ ] 知道 web-search-pro 比默认搜索多了哪些引擎和平台。
- [ ] 能说明 library 的检索流水线（分块→嵌入→混合检索→MMR→注入）。
- [ ] 能说出 deepread 的 5 种模式分别适合什么场景。
- [ ] 知道 memory-vault 的条目如何跨会话自动注入。
