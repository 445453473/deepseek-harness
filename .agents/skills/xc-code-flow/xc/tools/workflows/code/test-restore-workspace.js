export const meta = {
  name: 'test_restore_workspace',
  description: '单步测试：前置还原源码工作区，动态读 TestConfig.json CodeDeliver + 固定路径，tracked 用 git 还原 / untracked 直接清空',
}

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.code
let modelId = (args && args.model) || ''
if (!modelId || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'code', existingModel: modelId, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!modelId) modelId = (prep && prep.model) || 'biangfeng-gateway/deepseek-v4.1-flash-official'
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}
const modelName = (args && args.modelName) || String(modelId).split('/').pop()
const ONE_HOUR_MS = 60 * 60 * 1000

phase(modelName + ' 还原源码工作区（单步测试）')
const restored = await agent(
  '前置还原（测试）：丢弃一批源码路径的本地修改，回到干净起点，保证下一轮 4-code 从干净起点开始。\n' +
  '路径来源有两部分，合并去重后逐个处理：\n' +
  'A) 固定路径（始终处理）：\n' +
  '   A1) xcodeDev/game/local-dev/logic-host\n' +
  '   A2) <server_code_root>/src/<frame_dir>（读 xc/profiles/<profile>/profile.yaml 的 server.code_root 与 server.layout.frame_dir 展开）\n' +
  'B) 动态路径：读取 xc/tools/workflows/TestConfig.json，用 Get-Content -Raw -LiteralPath 该路径 | ConvertFrom-Json 解析，遍历 CodeDeliver.server.dirs、CodeDeliver.server.files、CodeDeliver.client.dirs、CodeDeliver.client.files 四个数组，取每个元素的 src 字段值（相对项目根的路径）。任一数组缺失视为空数组。TestConfig.json 读取失败则记入 problems 并 ok=false 返回。\n' +
  '对合并去重后的每个路径执行：\n' +
  '1) 用 Test-Path -LiteralPath <路径> 确认存在；不存在则记 skipped 跳过。\n' +
  '2) 判断文件或目录：Test-Path -LiteralPath <路径> -PathType Leaf 为真则文件，否则目录。\n' +
  '3) 用 git -C <目录或文件父目录> rev-parse --show-toplevel 判断 git 归属。\n' +
  '4) 在 git 仓库内（rev-parse 有输出）：\n' +
  '   目录：先用 git -C <目录> ls-files -- . 判断是否有 tracked 文件。\n' +
  '     - tracked 非空（被 git 跟踪，如 game_<series>/logic-host/<frame_dir>）：先 git -C <目录> checkout HEAD -- . 还原 tracked 修改与暂存，再 git -C <目录> clean -fd -- . 删除 untracked 文件与目录（.gitignore 忽略项不删）；复查 git -C <目录> status --porcelain -- . 必须为空。\n' +
  '     - tracked 为空（整个目录 untracked，如 assets/<client_res_id>）：不依赖 git，直接清空目录内容——Get-ChildItem -LiteralPath <目录> -Force | Remove-Item -Recurse -Force 删除目录下所有条目（保留目录本身）；复查 Get-ChildItem -LiteralPath <目录> -Force 无输出。\n' +
  '   文件：先用 git -C <父目录> ls-files -- <文件名> 判断 tracked。\n' +
  '     - tracked 非空：git -C <父目录> checkout HEAD -- <文件名> 还原；复查 git -C <父目录> status --porcelain -- <文件名> 为空。\n' +
  '     - tracked 为空（untracked 文件）：Remove-Item -LiteralPath <文件路径> -Force 直接删除；复查 Test-Path 不存在。\n' +
  '5) 不在 git 仓库内（rev-parse 无输出或报错）：\n' +
  '   目录：直接清空目录内容（同上 Get-ChildItem | Remove-Item -Recurse -Force）；复查为空。\n' +
  '   文件：不处理，记 problems 提示非 git 文件无法还原。\n' +
  '6) 任一路径复查非空或失败，写入 problems 列出路径与残留。\n' +
  '7) 全部路径达到干净（复查通过）时 ok=true。\n' +
  '返回 {ok, summary, problems, paths}：ok=是否全部干净；summary=一句话概述（含处理路径数与还原数）；problems=残留清单（无则空数组）；paths=每个路径处理结果数组，元素含 {path, kind(file/dir), mode(git/clean/skipped/failed), detail}。',
  {
    agentType: 'general',
    model: modelId,
    timeoutMs: ONE_HOUR_MS,
    label: modelName + ' 还原源码工作区（测试）',
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        summary: { type: 'string' },
        problems: { type: 'array', items: { type: 'string' } },
        paths: {
          type: 'array',
          items: {
            type: 'object',
            properties: {
              path: { type: 'string' },
              kind: { type: 'string' },
              mode: { type: 'string' },
              detail: { type: 'string' },
            },
            required: ['path', 'kind', 'mode'],
          },
        },
      },
      required: ['ok', 'summary'],
    },
  }
)
log(modelName + ' 还原结果 ok=' + (restored && restored.ok))
log(JSON.stringify(restored, null, 2))

return {
  modelName: modelName,
  ok: !!(restored && restored.ok),
  restored: restored,
}
