// 公共准备子 workflow：各 workflow 以子 workflow 形式调用，替代各文件里重复的
//   1) 同步身份副本：用 workflows 下的固定副本覆盖 doc/xc_spce_info.json，避免别人改动影响本次流程
//   2) 读模型配置：读 TestConfig.json 的 Models（按 SDD 分类）
// 父流程（08 / 00b / 06）已准备过时，经 args.model + args.identitySynced 传入，子流程不再调用本脚本
// （同时也规避 workflow 仅支持一层嵌套的限制）

export const meta = {
  name: 'prepare_run',
  description: '公共准备：同步身份副本 + 读 TestConfig.json Models 配置（category=all 时返回各分类模型）',
}

const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'
const category = (args && args.category) || ''
const existingModel = (args && args.existingModel) || ''
const skipIdentitySync = !!(args && args.skipIdentitySync)
const skipModelRead = !!(args && args.skipModelRead)

const PINNED = 'xc/tools/workflows/xc_spce_info.json'
const CANONICAL = 'doc/xc_spce_info.json'
const DEFAULT_MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'

let identityOk = true
let identitySkipped = false

if (skipIdentitySync) {
  identitySkipped = true
} else {
  phase('同步身份副本')
  const r = await agent(
    '把固定身份副本覆盖写回权威路径（防止外部改动影响本次流程）：\n' +
    '1) 源 = ' + PINNED + '；目标 = ' + CANONICAL + '；\n' +
    '2) 若源不存在：不改动目标，返回 {ok:true, skipped:true, game_id:""}；\n' +
    '3) 若源存在：用 Copy-Item -LiteralPath <源> -Destination <目标> -Force 覆盖，再 Read 目标确认 game_info.game_id 与源一致；\n' +
    '返回 {ok, skipped, game_id}：ok=源存在且回写成功，或源不存在（此时 skipped=true）。',
    {
      agentType: 'general',
      model: DEFAULT_MODEL,
      label: '同步身份副本',
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          skipped: { type: 'boolean' },
          game_id: { type: 'string' },
        },
        required: ['ok'],
      },
    }
  )
  identityOk = !!(r && r.ok)
  identitySkipped = !!(r && r.skipped)
}

let model = existingModel
let models = null

if (!skipModelRead && category) {
  phase('读模型配置')
  const all = category === 'all'
  const r = await agent(
    '读取文件 ' + configPath + '（UTF-8 JSON），解析顶层 Models 对象：\n' +
    (all
      ? '把键 spec、arch、design、code、test-rule、verify、localdev 的字符串值放进 models；model 填 models.code 的值。\n'
      : '把键 "' + category + '" 的字符串值填进 model；models 填空对象即可。\n') +
    '值为完整模型 ID（形如 provider/modelId）；文件不存在、JSON 不合法或键缺失时该值为空字符串。只按 schema 返回 JSON，不要输出其它文字。',
    {
      agentType: 'general',
      model: DEFAULT_MODEL,
      label: '读模型配置',
      schema: {
        type: 'object',
        properties: {
          model: { type: 'string' },
          models: {
            type: 'object',
            properties: {
              spec: { type: 'string' },
              arch: { type: 'string' },
              design: { type: 'string' },
              code: { type: 'string' },
              verify: { type: 'string' },
              localdev: { type: 'string' },
            },
          },
        },
        required: ['model'],
      },
    }
  )
  models = (r && r.models) || null
  model = ((r && r.model) || existingModel || DEFAULT_MODEL)
  if (all) model = (model || DEFAULT_MODEL)
}

return {
  identity_ok: identityOk,
  identity_skipped: identitySkipped,
  category: category,
  model: model,
  models: models,
}
