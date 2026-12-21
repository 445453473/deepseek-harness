// 读取 TestConfig.json 取 InputDir，把其下 1-spec 覆盖到 xtemp/42272
// 路径可经 args 覆盖，缺省使用约定路径（满足可确定性重放）
// 前置步骤：拉取 xc-flow 和 client 库最新代码，冲突直接丢弃

export const meta = {
  name: 'sync_spec_to_xtemp',
  description: '拉取最新代码 → 读 TestConfig.json 取 InputDir → 覆盖 1-spec 到 xtemp/42272',
}

const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'
const targetRootArg = (args && args.targetRoot) || ''
const subDir = '1-spec'
const clientRepoDir = '.xflow\\xc\\xcodeDev\\game\\client'
const localDevRepoDir = '.xflow\\xc\\xcodeDev\\game\\local-dev'

// 公共准备（子 workflow）：读 TestConfig.json Models.spec
// 身份副本同步放在 git pull 之后单独做（pull 可能把 canonical 还原成远端版本）
const DEFAULT_MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
let modelId = (args && args.model) || ''
if (!modelId) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'spec', skipIdentitySync: true }
  )
  modelId = (prep && prep.model) || DEFAULT_MODEL
}

phase('拉取最新代码')

const gitPull = await agent(
  '用 Windows PowerShell 执行以下 git 拉取操作，三个仓库分别拉取，保留非冲突的本地改动，只丢弃冲突文件：\n' +
  '\n' +
  '对每个仓库执行相同流程（先 xc-flow 后 client 再 local-dev）：\n' +
  '  cd <仓库路径>\n' +
  '  $branch = git rev-parse --abbrev-ref HEAD\n' +
  '  git fetch origin\n' +
  '  # 只在本流程真正创建了 stash 时才允许 pop/drop，绝不触碰历史遗留 stash\n' +
  '  $n0 = @(git stash list).Count\n' +
  '  $dirty = @(git status --porcelain -uno).Count -gt 0   # 只看已跟踪文件的改动\n' +
  '  if ($dirty) { git stash push -m "flow-auto-sync" }\n' +
  '  $n1 = @(git stash list).Count\n' +
  '  $created = ($n1 -gt $n0)                                # 本流程是否新建了 stash\n' +
  '  git merge origin/$branch                                # 合并远程（stash 后通常 fast-forward）\n' +
  '  if ($created) {\n' +
  '    $out = git stash pop 2>&1                             # 恢复本地改动\n' +
  '    if ($LASTEXITCODE -ne 0) {                            # stash pop 有冲突\n' +
  '      $conflicts = git diff --name-only --diff-filter=U\n' +
  '      foreach ($f in $conflicts) {\n' +
  '        git checkout --ours $f                            # 冲突文件保留远程版本\n' +
  '        git add $f\n' +
  '      }\n' +
  '      git stash drop                                      # 只删本流程刚建的那条 stash\n' +
  '    }\n' +
  '  }\n' +
  '  # $created 为 false 时（无已跟踪改动，或只有未跟踪文件）：禁止执行 git stash pop 与 git stash drop\n' +
  '\n' +
  '仓库 1：xc-flow（当前工作目录）\n' +
  '仓库 2：client（' + clientRepoDir + '）\n' +
  '仓库 3：local-dev（' + localDevRepoDir + '）\n' +
  '\n' +
  '要求：\n' +
  '- 三个仓库都要执行，先 xc-flow 后 client 再 local-dev\n' +
  '- 严禁误用历史 stash：未创建 stash（$created=false）时不得执行 git stash pop / git stash drop；stash 数量前后的变化必须如实报告\n' +
  '- 非冲突的本地改动保留，只丢弃与远程冲突的文件\n' +
  '- 如果 fetch 失败（网络问题），报告警告但不停止\n' +
  '- 每个仓库返回分支名、最新 commit hash、最新 commit 的完整提交信息（subject 与 body，换行合并为空格）、' +
  '该 commit 的提交时间、本地是否有改动、是否新建了 stash、执行前后 stash 数量、是否有冲突被丢弃\n' +
  '- 另外返回当前北京时间（UTC+8，格式 YYYY-MM-DD HH:mm:ss）\n' +
  '- 把实际命令输出贴回，不要省略',
  {
    agentType: 'general',
    model: modelId,
    label: 'git-pull',
    schema: {
      type: 'object',
      properties: {
        xc_flow: {
          type: 'object',
          properties: {
            branch: { type: 'string' },
            commit: { type: 'string' },
            commit_message: { type: 'string' },
            commit_date: { type: 'string' },
            local_changes: { type: 'boolean' },
            stash_created: { type: 'boolean' },
            stash_count_before: { type: 'number' },
            stash_count_after: { type: 'number' },
            conflicts_discarded: { type: 'boolean' },
          },
        },
        client: {
          type: 'object',
          properties: {
            branch: { type: 'string' },
            commit: { type: 'string' },
            commit_message: { type: 'string' },
            commit_date: { type: 'string' },
            local_changes: { type: 'boolean' },
            stash_created: { type: 'boolean' },
            stash_count_before: { type: 'number' },
            stash_count_after: { type: 'number' },
            conflicts_discarded: { type: 'boolean' },
          },
        },
        local_dev: {
          type: 'object',
          properties: {
            branch: { type: 'string' },
            commit: { type: 'string' },
            commit_message: { type: 'string' },
            commit_date: { type: 'string' },
            local_changes: { type: 'boolean' },
            stash_created: { type: 'boolean' },
            stash_count_before: { type: 'number' },
            stash_count_after: { type: 'number' },
            conflicts_discarded: { type: 'boolean' },
          },
        },
        sync_time: { type: 'string' },
        problems: { type: 'array', items: { type: 'string' } },
      },
      required: ['xc_flow', 'client', 'local_dev', 'sync_time'],
    },
  }
)

if (gitPull && gitPull.problems && gitPull.problems.length > 0) {
  log('git 拉取警告：' + gitPull.problems.join('; '))
}

// 公共准备（子 workflow）：只同步身份副本；放在 git pull 之后，pull 可能把 canonical 还原成远端版本
if (!(args && args.identitySynced)) {
  const prepSync = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境-拉取后同步' },
    { skipModelRead: true }
  )
  if (!(prepSync && prepSync.identity_ok)) {
    log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
  }
}

phase('读取配置')

const cfg = await agent(
  '读取文件 ' + configPath + ' 的内容，提取其中 InputDir 字段的值，原样返回该路径字符串；再读 xtemp/change.yaml 的 game_info.game_id，原样返回为 Module。不要添加任何说明、引号或多余文字。',
  {
    agentType: 'general',
    model: modelId,
    label: '读取 TestConfig',
    schema: {
      type: 'object',
      properties: { InputDir: { type: 'string' }, Module: { type: 'string' } },
      required: ['InputDir', 'Module'],
    },
  }
)

if (!cfg || !cfg.InputDir) {
  throw new Error('读取 ' + configPath + ' 失败或缺少 InputDir 字段，无法继续覆盖')
}
if (!targetRootArg && !(cfg && cfg.Module)) {
  throw new Error('未传 targetRoot 且 change.yaml 缺 game_id，无法确定目标目录')
}

const inputDir = cfg.InputDir
const targetRoot = targetRootArg || ('.xflow\\xc\\xtemp\\' + cfg.Module)

phase('覆盖 1-spec')

const result = await agent(
  '用 Windows PowerShell 实际执行以下目录覆盖操作，必须真正运行命令并把真实输出贴回：\n' +
  '源根目录 InputDir = ' + inputDir + '\n' +
  '目标根目录 TargetRoot = ' + targetRoot + '\n' +
  '需要对子目录 ' + subDir + ' 执行覆盖：\n' +
  '1) 若 TargetRoot\\' + subDir + ' 已存在，用 Remove-Item -LiteralPath <目标子目录> -Recurse -Force 删除；\n' +
  '2) 用 Copy-Item -LiteralPath <源子目录> -Destination <目标子目录> -Recurse -Force 把源整体复制过去；\n' +
  '3) 覆盖完成后用 Get-ChildItem 列出 TargetRoot\\' + subDir + ' 的顶层条目，确认内容已更新。\n' +
  '若源子目录不存在，应明确报错并停止，不要静默跳过。\n' +
  '最后返回简洁摘要：覆盖了哪些子目录、顶层条目数量。',
  { agentType: 'general', model: modelId, label: '覆盖目录' }
)

phase('写入同步历史')

const historyFile = targetRoot + '\\spec-sync-history.md'

const cell = (v) => String(v === undefined || v === null || v === '' ? '-' : v)
  .replace(/\r?\n/g, ' ')
  .replace(/\|/g, '\\|')

const repos = [
  { key: 'xc-flow', info: gitPull && gitPull.xc_flow },
  { key: 'client', info: gitPull && gitPull.client },
  { key: 'local-dev', info: gitPull && gitPull.local_dev },
]

let historyMd = '# 1-spec 同步历史记录\n\n'
historyMd += '- 同步时间：' + cell(gitPull && gitPull.sync_time) + '\n\n'
historyMd += '| 仓库 | 分支 | Commit | 提交时间 | Commit Message | Stash |\n'
historyMd += '| --- | --- | --- | --- | --- | --- |\n'
for (const r of repos) {
  const i = r.info || {}
  const stash = i.stash_created
    ? '新建 ' + cell(i.stash_count_before) + '→' + cell(i.stash_count_after) + (i.conflicts_discarded ? '（有冲突丢弃）' : '')
    : '未新建（' + cell(i.stash_count_before) + '→' + cell(i.stash_count_after) + '）'
  historyMd += '| ' + r.key + ' | ' + cell(i.branch) + ' | ' + cell(i.commit) + ' | ' +
    cell(i.commit_date) + ' | ' + cell(i.commit_message) + ' | ' + cell(stash) + ' |\n'
}
if (gitPull && gitPull.problems && gitPull.problems.length > 0) {
  historyMd += '\n## 警告\n\n'
  for (const p of gitPull.problems) historyMd += '- ' + cell(p) + '\n'
}

await agent(
  '用 Write 工具把下面的内容整份覆盖写入文件（UTF-8，不要追加，不要改动、不要省略任何字符，不要加 markdown 围栏）：\n' +
  '文件路径：' + historyFile + '\n' +
  '文件内容如下（----8<---- 之间的部分，不含分隔行本身）：\n' +
  '----8<----\n' +
  historyMd +
  '----8<----\n' +
  '写完后用 Read 工具读回该文件并确认首行是 # 1-spec 同步历史记录，返回实际路径与行数。',
  { agentType: 'general', model: modelId, label: '写同步历史' }
)

return { cover: result, history_file: historyFile, history: historyMd }
