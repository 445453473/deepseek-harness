// 1-spec 第 1 步子 workflow：完整原文 manifest 生成与校验（不切片、不摘要、不派提取 Agent）
// 由 00b-spec-clarify-parallel-lanes.js 经 workflow() 原语直接调用
// 编排语义转录自 skills/1-spec/1-spec-source-split-skill/scripts/run_source_split.py

export const meta = {
  name: 'spec_source_split',
  description: '1-spec 第 1 步：枚举全部 Markdown 原文生成 source_manifest.json 并校验',
}

const module = (args && args.module) || ''
const docDir = (args && args.docDir) || ''

if (!module || !docDir) {
  return { step: 'source-split', ok: false, problems: ['缺少 module / docDir 参数，无法执行 source-split'] }
}

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.spec
// 父流程（00b）已准备时经 args.model + args.identitySynced 传入，此处不再调用（同时规避嵌套深度限制）
let modelId = (args && args.model) || ''
if (!modelId || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'spec', existingModel: modelId, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!modelId) modelId = (prep && prep.model) || 'biangfeng-gateway/deepseek-v4.1-flash-official'
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}

phase('执行 source-split 脚本')

const r = await agent(
  'module=' + module + '，需求源目录绝对路径=' + docDir + '\n' +
  '在仓库根执行以下步骤（Windows PowerShell，命令单行书写，不用 &&）：\n' +
  "1) $req = '" + docDir + "'；用 Test-Path -LiteralPath $req 确认存在，不存在直接返回 ok=false 并写明原因；\n" +
  "2) $mod 赋值为 xtemp/" + module + "/1-spec 的绝对路径：先 Test-Path，不存在则 New-Item -ItemType Directory -Force 创建，再 Resolve-Path；\n" +
  '3) 运行 py -3 skills/1-spec/1-spec-source-split-skill/scripts/prepare_split_input.py --requirement-dir $req --module-dir $mod（source.yaml 当前无 exclude，不传 --exclude 参数）；\n' +
  '4) 运行 py -3 skills/1-spec/1-spec-source-split-skill/scripts/tool-sc-validate-source.py --module-dir $mod --requirement-dir $req --manifest-output source_manifest.json；\n' +
  '5) 两段脚本退出码都必须为 0，脚本输出原文贴回；\n' +
  '6) 用 Read 确认 xtemp/' + module + '/1-spec/source_manifest.json 存在、非空、可解析为 JSON 且 files 数组非空。\n' +
  '【返回】{ok, files, problems}：ok=两段脚本均通过且 manifest 校验成功；files=manifest 收录的文件数；problems=问题清单（无则空数组）。',
  {
    agentType: 'general',
    model: modelId,
    label: 'source-split',
    timeoutMs: 900000,
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        files: { type: 'number' },
        problems: { type: 'array', items: { type: 'string' } },
      },
      required: ['ok'],
    },
  }
)

return {
  step: 'source-split',
  ok: !!(r && r.ok),
  files: (r && r.files) || 0,
  problems: (r && r.problems) || (r ? [] : ['source-split agent 未返回']),
}
