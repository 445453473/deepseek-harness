export const meta = {
  name: 'rerun_client_runtime',
  description: '单独重跑 client-runtime-verifier，超时 60 分钟',
}

// 从 change.yaml 读取模块信息（与 04-verify 闸门保持一致）
const changeYaml = `
game_info:
  game_id: "42272"
  project_profile: "scmj"
  client_res_id: "42272"
  logic_game: "xzmj"
  logic_series: "scmj"
`

const moduleDir = 'xtemp/42272'
const clientCodeRoot = 'xcodeDev/game/client'
const scene = 'loading-quick'
const skillBase = 'skills/6-test-verify/test-verify-skill'
const fixsDir = skillBase + '/references/fixs'
const startTs = '2026-09-16T16:24:36+08:00'

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.verify
const DEFAULT_MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
let modelId = (args && args.model) || ''
if (!modelId || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'verify', existingModel: modelId, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!modelId) modelId = (prep && prep.model) || DEFAULT_MODEL
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}

const result = await agent(
  '你是 client-runtime-verifier 子 Agent，由 05-rerun-client-runtime workflow 调用。\n' +
  '【身份】type=client_runtime  lane=both  轮次 1/2\n' +
  '【前置条件】client compile + preview 已完成（client-result.json 已落盘）；server 运行时已完成（server-runtime-result.json 已落盘）\n' +
  '【必读文件】\n' +
  '- skill 基目录：' + skillBase + '\n' +
  '- agent 模板：references/agents/client-runtime-verifier.md（含标准 Prompt 模板 + 收尾硬卡）\n' +
  '- 策略：references/policies/cocoscli-verify-flow.md（Step 5-6）+ references/policies/repair-policy.md\n' +
  '- publish 模板：references/publish/verify-result.md\n' +
  '【注入上下文】\n' +
  '- module_dir：' + moduleDir + '\n' +
  '- client_code_root：' + clientCodeRoot + '\n' +
  '- scene：' + scene + '\n' +
  '- max_rounds：2\n' +
  '- repair_log_path：' + moduleDir + '/runtime/gates/client/verify/client-runtime-fix-report.md\n' +
  '【执行】Read 模板+策略+publish，替换占位符，按模板执行（run_browserlogs→修复≤2轮每轮重跑 run_preview_and_auto 完整打一局→牌局结束验收三项），遵守收尾硬卡。\n' +
  '【关键】禁止直接调 cocoscli browserlogs（用 run_browserlogs.py 包装）。牌局结束验收三项全中才 pass。client-verifier sticky_failure=true 时仍执行收集，但 lane_result 锁 FAIL。每轮修复后更新 repair_log_path 修复文档（追加：轮次/browserlogs error/修改文件/重跑结果），首轮不存在则创建。\n' +
  '【修复工具箱】browserlogs 报 import 引号丢失（from "...common_game/...; 缺闭引号）时，运行修复脚本：\n' +
  '  py -3 xc/tools/test-verify/fix_missing_quote.py --root <client_code_root>/assets/' + '42272' + ' --apply\n' +
  '  修复后重跑 run_preview_and_auto 验证。其他类型报错自行分析修复。\n' +
  '【历史修复参考】\n' +
  '- fixs_dir：' + fixsDir + '\n' +
  '- 发现 browserlogs error 后，先扫描 fixs_dir 下各时间戳文件夹的 meta.json，匹配 problems 中含相同 error message 摘要的条目\n' +
  '- 读对应 client-runtime-fix-report.md 提取历史修复方案，优先尝试历史成功修复方案，再自行分析\n' +
  '- 无历史时正常自行分析，不影响流程\n' +
  '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"status":"pass","result_path":"...","problems":[]}。ok = (status=="pass")。\n' +
  '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
  {
    agentType: 'general',
    model: modelId,
    label: 'client-runtime-verifier',
    timeoutMs: 3600000,
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        status: { type: 'string' },
        result_path: { type: 'string' },
        problems: { type: 'array', items: { type: 'string' } },
      },
      required: ['ok', 'status'],
    },
  }
)

log('client-runtime-verifier 完成：' + JSON.stringify(result))
