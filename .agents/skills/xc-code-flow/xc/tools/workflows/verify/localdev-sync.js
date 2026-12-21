// 协议适配子 workflow（server lane Phase 1.7）
// 三步：matcher 只读分析 → applier 按清单最小改 + npm run build → verifier 自检 + 适配报告
// 依据 skills/6-test-verify/test-verify-skill/references/policies/localdev-sync-flow.md
//
// 注意：本脚本不调用 common/prepare-run.js（workflow 仅支持一层嵌套）；
//      身份副本同步与模型解析由调用方（04-verify / 08 流水线）负责，这里只接收 args.model。
//
// args: module / gameid / moduleDir / model / skillBase
// 返回: { ok, status, hard_block, needs_sync, build_ok, changed_files, report_path, result_path,
//         gap_unresolved, snapshot_mismatch, out_of_scope, problems }

export const meta = {
  name: 'localdev_sync',
  description: '协议适配子 workflow：当轮服务端协议 ↔ local-dev 三端语义比对、最小改、tsc 校验、自检并落盘适配报告',
}

const module = (args && args.module) || 'unknown'
const gameid = (args && args.gameid) || module
const moduleDir = (args && args.moduleDir) || ('xtemp/' + module)
const modelId = (args && args.model) || 'biangfeng-gateway/deepseek-v4.1-flash-official'
const skillBase = (args && args.skillBase) || 'skills/6-test-verify/test-verify-skill'

const syncDir = moduleDir + '/runtime/gates/localdev/sync'
const reportPath = syncDir + '/sync-adapt-report.md'
const resultPath = syncDir + '/sync-result.json'
const serverCodeRoot = (args && args.serverCodeRoot) || '<server_code_root>'
const logicSeries = (args && args.logicSeries) || '<series>'
const serverSeries = serverCodeRoot + '/src/game_' + logicSeries

phase('协议适配-分析与应用')

const matcherApply = await agent(
  '你是协议适配 Agent（承担 localdev-sync-matcher + localdev-sync-applier 两步，无人工确认，直接执行）。\n' +
  '【必读文件】\n' +
  '- agent 模板：' + skillBase + '/references/agents/localdev-sync-matcher.md 与 ' + skillBase + '/references/agents/localdev-sync-applier.md（含标准 Prompt 模板 + 收尾硬卡）\n' +
  '- 策略：' + skillBase + '/references/policies/localdev-sync-flow.md\n' +
  '【执行】\n' +
  '1. matcher（只读）：读当轮服务端 ' + serverSeries + ' 下 common_game/protocol/*.proto 与 <game_dir>/protocol/*.proto、common_game_context.cpp、series_<series>.cpp，对照 local-dev 三端（mock-server / logic-host / protocol-bot）现状，输出 mock_gaps / logic_host_gaps / bot_gaps（每条含 file / issue / fix）。\n' +
  '2. needs_sync=false（三端已一致）→ 不做任何修改直接返回。\n' +
  '3. applier：按清单最小改（只改清单指向的引用；不改 docker-compose services；不碰框架层目录、不碰服务端系列目录、不碰 Cocos），改完在 local-dev/mock-server 执行 npm install（缺 node_modules 时）与 npm run build，tsc 退出码 0 才算 build_ok=true；再逐条 grep 复查清单每处 fix 已落地。\n' +
  '【禁止】写适配报告 / 写 result JSON / 写 phase / 跑编译脚本。\n' +
  '【返回】只返回纯 JSON：{"ok":true,"needs_sync":true,"build_ok":true,"changed_files":[],"mock_gaps":[],"logic_host_gaps":[],"bot_gaps":[],"problems":[],"output":"..."}。ok = 分析完成且（无需适配 或 适配完成且 build_ok）。\n' +
  '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前加[完成]等任何文字、禁止 markdown 代码块。',
  {
    agentType: 'general',
    model: modelId,
    label: '协议适配-分析与应用',
    timeoutMs: 3600000,
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        needs_sync: { type: 'boolean' },
        build_ok: { type: 'boolean' },
        changed_files: { type: 'array', items: { type: 'string' } },
        mock_gaps: { type: 'array', items: { type: 'object', properties: { file: { type: 'string' }, issue: { type: 'string' }, fix: { type: 'string' } }, required: ['file', 'issue', 'fix'] } },
        logic_host_gaps: { type: 'array', items: { type: 'object', properties: { file: { type: 'string' }, issue: { type: 'string' }, fix: { type: 'string' } }, required: ['file', 'issue', 'fix'] } },
        bot_gaps: { type: 'array', items: { type: 'object', properties: { file: { type: 'string' }, issue: { type: 'string' }, fix: { type: 'string' } }, required: ['file', 'issue', 'fix'] } },
        problems: { type: 'array', items: { type: 'string' } },
        output: { type: 'string' },
      },
      required: ['ok', 'needs_sync'],
    },
  }
)

const applyOk = !!(matcherApply && matcherApply.ok)
const buildOk = !!(matcherApply && (matcherApply.needs_sync === false || matcherApply.build_ok))

if (!applyOk) {
  const problems = [(matcherApply && (matcherApply.problems || []).join('; ')) || '协议差异分析/应用失败']
  return {
    ok: false, status: 'fail', hard_block: true,
    needs_sync: null, build_ok: false, changed_files: [],
    report_path: '', result_path: '',
    gap_unresolved: [], snapshot_mismatch: [], out_of_scope: [],
    problems: problems,
  }
}

phase('协议适配-自检与报告')

const syncCheck = await agent(
  '你是协议适配自检 Agent（localdev-sync-verifier，替代人工 checkpoint）。\n' +
  '【必读文件】\n' +
  '- agent 模板：' + skillBase + '/references/agents/localdev-sync-verifier.md（含标准 Prompt 模板 + 收尾硬卡）\n' +
  '- 策略：' + skillBase + '/references/policies/localdev-sync-flow.md\n' +
  '【注入上下文】\n' +
  '- needs_sync：' + String(!!(matcherApply && matcherApply.needs_sync)) + '\n' +
  '- build_ok（应用阶段结果）：' + String(buildOk) + '\n' +
  '- 改动文件清单：' + JSON.stringify((matcherApply && matcherApply.changed_files) || []) + '\n' +
  '- gap 清单：' + JSON.stringify({ mock: (matcherApply && matcherApply.mock_gaps) || [], logic_host: (matcherApply && matcherApply.logic_host_gaps) || [], bot: (matcherApply && matcherApply.bot_gaps) || [] }) + '\n' +
  '- 服务端协议目录：' + serverSeries + '/common_game/protocol 与 <game_dir>/protocol\n' +
  '- mock 快照目录：xcodeDev/game/local-dev/mock-server/proto\n' +
  '- 适配报告路径：' + reportPath + '\n' +
  '- 结果 JSON 路径：' + resultPath + '\n' +
  '【执行】按模板：逐条复核清单落地 → 快照一致性（mock proto 与服务端 proto 的消息名/MSGID 集合）→ 编译证据复核 → 越界检查（只许改 local-dev 三端）→ 写适配报告 md 与结果 JSON（目录不存在先创建）。\n' +
  'needs_sync=false 时仍必须写适配报告（说明三端已一致）与结果 JSON。\n' +
  '【禁止】改三端源码 / 写 phase / 跑编译脚本。\n' +
  '【返回】只返回纯 JSON：{"ok":true,"status":"pass","report_path":"...","result_path":"...","gap_unresolved":[],"snapshot_mismatch":[],"out_of_scope":[],"problems":[]}。\n' +
  '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前加[完成]等任何文字、禁止 markdown 代码块。',
  {
    agentType: 'general',
    model: modelId,
    label: '协议适配-自检与报告',
    timeoutMs: 1800000,
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        status: { type: 'string' },
        report_path: { type: 'string' },
        result_path: { type: 'string' },
        gap_unresolved: { type: 'array', items: { type: 'string' } },
        snapshot_mismatch: { type: 'array', items: { type: 'string' } },
        out_of_scope: { type: 'array', items: { type: 'string' } },
        problems: { type: 'array', items: { type: 'string' } },
      },
      required: ['ok', 'status'],
    },
  }
)

const gapUnresolved = (syncCheck && syncCheck.gap_unresolved) || []
const snapshotMismatch = (syncCheck && syncCheck.snapshot_mismatch) || []
const outOfScope = (syncCheck && syncCheck.out_of_scope) || []
const hardBlocked = !buildOk || gapUnresolved.length > 0 || outOfScope.length > 0

return {
  ok: !!(syncCheck && syncCheck.ok) && !hardBlocked,
  status: (!syncCheck || !syncCheck.ok) ? 'fail' : (hardBlocked ? 'fail' : 'pass'),
  hard_block: hardBlocked,
  needs_sync: !!(matcherApply && matcherApply.needs_sync),
  build_ok: buildOk,
  changed_files: (matcherApply && matcherApply.changed_files) || [],
  report_path: (syncCheck && syncCheck.report_path) || reportPath,
  result_path: (syncCheck && syncCheck.result_path) || resultPath,
  gap_unresolved: gapUnresolved,
  snapshot_mismatch: snapshotMismatch,
  out_of_scope: outOfScope,
  problems: (syncCheck && syncCheck.problems) || (buildOk ? [] : ['协议适配应用阶段 build_ok=false']),
}
