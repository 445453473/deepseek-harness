// 6-test-verify 编排：闸门→执行计划→阶段记录→同步交付代码→协议前置→协议适配→双端编译→server启动→client预览→运行时检查(并行)→server自测→修复记录汇总→归档→报告→渲染→阶段收口→profiler
// 子 Agent 读 references/agents/*.md 模板执行，workflow 不贴策略正文
// 编排事实源：references/yaml/verify.yaml（节点/依赖/lane）+ profile.yaml 的 verify 分组（路径/能力）
// 顺序漂移（YAML 与下方执行顺序不一致）会直接判失败，避免三处各写一套。

export const meta = {
  name: 'verify_parallel_lanes',
  description: '6-test-verify 编排：按 verify.yaml 执行计划验证，产出报告后由阶段聚合闸门写 phase=verified/verify_failed',
}

const laneArg = (args && args.lane) || 'auto'
const scene = (args && args.scene) || 'loading-quick'
const cards = args && args.cards
const noPhase = !!(args && args.noPhase)
const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'
const dirOverride = (args && args.dir) || ''

const STAGE = '6-test-verify'
const STAGE_NO = '6'
const PLAN_TOOL = 'xc/tools/test-verify/build_verify_plan.py'
const TIMER_TOOL = 'xc/tools/common/tool-common-pipeline-timer.py'
const STAGE_RUN_TOOL = 'xc/tools/common/tool-common-stage-run.py'
const RUN_MANIFEST_TOOL = 'xc/tools/common/tool-common-run-manifest.py'
const PHASE_GATE_TOOL = 'xc/tools/common/tool-common-phase-gate.py'
const CHANGE_PHASE_TOOL = 'xc/tools/common/tool-common-change-phase.py'

// 与 verify.yaml 节点 id 一一对应；任一侧改了就判错，防止再次出现"YAML 声明、代码没跑"
const EXPECTED_NODES = [
  'sync-delivery', 'protocol-references', 'localdev-sync',
  'server-compile', 'client-compile',
  'server-startup', 'client-preview',
  'server-runtime', 'client-runtime', 'server-selftest',
  'atom-runtime-audit',
  'repair-record', 'archive-fix', 'report', 'render-report',
]

const skillBase = 'skills/6-test-verify/test-verify-skill/'
const fixsDir = skillBase + 'references/fixs/'

const checks = []
// 节点耗时：workflow 侧只记时间点，收口时一次性 import 给 pipeline-timer
const timings = []
const tick = () => Date.now() / 1000
const markNode = (id, start) => { timings.push({ step: id, start: start, end: tick() }) }

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.verify
// 父流程（08）已准备时经 args.model + args.identitySynced 传入，此处不再调用（同时规避嵌套深度限制）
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

// ==================== 闸门 ====================
phase('闸门')

const gate = await agent(
  '你是 04-verify workflow 的闸门 Agent。\n' +
  '【执行】\n' +
  '1. 读 xtemp/change.yaml，取 game_info.game_id（=module）、project_profile、phase、client_res_id、logic_game、logic_series，一并返回\n' +
  '2. 用 PowerShell 记录 start_ts（北京时间 ISO8601）：\n' +
  '   $tz=[System.TimeZoneInfo]::FindSystemTimeZoneById("China Standard Time"); [System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date),$tz).ToString("yyyy-MM-ddTHH:mm:sszzz")\n' +
  '3. phase 软检查：phase != implemented 时只警告不阻断（不写 phase，phase 只由阶段聚合闸门写）\n' +
  '4. 规则测试前置：确认 xtemp/<module>/5-test-rule/1-env 已过、5-test-rule/2-so 有非空 debug Logic .so，且 5-test-rule/runtime/state.json、5-test-rule/5-run/report.md 都存在且非空。缺任一项则 ok=false，停止双端验收，先完成 5-test-rule。\n' +
  '5. 清旧 verify 产物：若 xtemp/<module>/runtime/gates/ 存在则 Remove-Item -Recurse -Force；删旧 report_meta.json + test_verify_report.md/.html\n' +
  '6. 记录启动前容器基线（P1-5）：运行 docker ps -a --format "{{.Names}} {{.Status}}"，把名字含 <logic_game>（change.yaml 的 game_info.logic_game）的容器状态原样记入输出字段 containers_before；含 Exited/Created 的历史残留必须如实记录，用于区分「历史残留」与「本次启动失败」\n' +
  '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"module":"42272","profile":"...","client_res_id":"42272","logic_game":"xzmj","logic_series":"scmj","start_ts":"...","phase_before":"...","containers_before":"...","ok":true,"output":"..."}。\n' +
  '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 output 字段里。违反此规则会导致解析失败。',
  {
    agentType: 'general',
    model: modelId,
    label: '闸门',
    schema: {
      type: 'object',
      properties: {
        module: { type: 'string' },
        profile: { type: 'string' },
        client_res_id: { type: 'string' },
        logic_game: { type: 'string' },
        logic_series: { type: 'string' },
        start_ts: { type: 'string' },
        phase_before: { type: 'string' },
        containers_before: { type: 'string' },
        ok: { type: 'boolean' },
        output: { type: 'string' },
      },
      required: ['module', 'start_ts', 'ok'],
    },
  }
)

const gateOk = !!(gate && gate.ok)
const module = (gate && gate.module) || 'unknown'
const startTs = (gate && gate.start_ts) || ''
const moduleDir = 'xtemp/' + module
checks.push({
  phase: '闸门',
  ok: gateOk,
  problems: gateOk ? [] : ['闸门失败' + (gate && gate.output ? '：' + gate.output : '')],
})

// ==================== 执行计划（verify.yaml + profile 路径） ====================
phase('执行计划')

let plan = null
if (gateOk) {
  const planRes = await agent(
    '你是 04-verify workflow 的执行计划 Agent，只做一件事：生成并回读 6-test-verify 执行计划。\n' +
    '【命令】在仓库根执行：\n' +
    '  py -3 ' + PLAN_TOOL + ' --module ' + module + ' --lane ' + laneArg + ' --write --json' + (dirOverride ? ' --dir "' + dirOverride + '"' : '') + '\n' +
    '结果同时写入 ' + moduleDir + '/6-test-verify/runtime/verify_plan.json\n' +
    (dirOverride ? '本次带诊断覆盖 --dir（同时禁用 full gate）\n' : '') +
    '【要求】把 stdout 的 JSON **原文**填入 plan_json 字段（单行转义即可），不要改写字段、不要补充未出现的字段、不要换行缩进。若退出码非 0，ok=false 并在 error 里贴 stderr 摘要。\n' +
    '【返回】只返回纯 JSON：{"ok":true,"error":"","plan_json":"<stdout 原文>"}。\n' +
    '【最重要】整个回复必须是合法 JSON 对象，第一个字符是{，最后一个字符是}，禁止前置文字与 markdown 围栏。',
    {
      agentType: 'general',
      model: modelId,
      label: '执行计划',
      timeoutMs: 300000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          error: { type: 'string' },
          plan_json: { type: 'string' },
        },
        required: ['ok'],
      },
    }
  )
  if (planRes && planRes.ok && planRes.plan_json) {
    try {
      plan = JSON.parse(planRes.plan_json)
    } catch (e) {
      plan = null
    }
  }
  if (!planRes || !planRes.ok || !plan) {
    checks.push({
      phase: '执行计划',
      ok: false,
      problems: ['执行计划生成失败：' + ((planRes && planRes.error) || '无 plan 返回或 JSON 解析失败')],
    })
  } else {
    const planIds = (plan.nodes || []).map(n => n.id)
    const missing = EXPECTED_NODES.filter(id => planIds.indexOf(id) < 0)
    const extra = planIds.filter(id => EXPECTED_NODES.indexOf(id) < 0)
    const drift = []
    if (missing.length) drift.push('YAML 新增但 workflow 未执行：' + missing.join(','))
    if (extra.length) drift.push('workflow 执行但 YAML 未声明：' + extra.join(','))
    // 依赖顺序：YAML 声明的每个前置节点必须在 workflow 当前顺序里更早出现
    for (const node of (plan.nodes || [])) {
      const at = EXPECTED_NODES.indexOf(node.id)
      if (at < 0) continue
      for (const dep of (node.depends_on || [])) {
        if (dep === 'all-executed') continue
        const depAt = EXPECTED_NODES.indexOf(dep)
        if (depAt >= 0 && depAt >= at) {
          drift.push('节点 ' + node.id + ' 依赖 ' + dep + '，但 workflow 执行顺序相反')
        }
      }
    }
    checks.push({
      phase: '执行计划',
      ok: drift.length === 0,
      problems: drift.length ? drift : [],
    })
  }
} else {
  checks.push({ phase: '执行计划', ok: false, problems: ['闸门未通过，跳过计划'] })
}

const planOk = !!(plan && (plan.nodes || []).length)
const lane = (plan && plan.lane) || laneArg
const wantServer = (plan && (plan.effective_lanes || []).indexOf('server') >= 0)
const wantClient = (plan && (plan.effective_lanes || []).indexOf('client') >= 0)
const paths = (plan && plan.paths) || {}
const caps = (plan && plan.capabilities) || {}
const serverCodeRoot = paths.server_code_root || '<server_code_root>'
const serverSeriesRoot = paths.server_series_root || '<server_series_root>'
const frameDir = paths.server_frame_root || '<server_frame_root>'
const localDevRoot = paths.local_dev_root || '<local_dev_root>'
const clientCodeRoot = dirOverride || paths.client_project_root || '<client_project_root>'
const deliveriesPath = paths.delivery_config || configPath
const logicSeries = (plan && plan.series) || '<series>'
const logicGame = (plan && plan.game) || '<game>'
const clientResId = (plan && plan.client_res_id) || (gate && gate.client_res_id) || ''
// 诊断类运行（单端 / 指定卡片 / 显式关 phase / 路径覆盖）不写 phase
const fullGate = !!(plan && plan.lane === 'both') && !cards && !noPhase && !dirOverride

// ==================== 阶段运行记录开始 ====================
phase('阶段记录开始')

let started = { ok: false, output: '计划未通过，跳过阶段记录' }
if (planOk) {
  started = await agent(
    '你是 04-verify workflow 的阶段记录 Agent，只执行命令，不分析代码。\n' +
    '【命令（按顺序，任一非 0 就在 output 里标出，但继续往下）】\n' +
    '1. py -3 ' + RUN_MANIFEST_TOOL + ' create --module-dir ' + moduleDir + ' --stage ' + STAGE + '\n' +
    '2. py -3 ' + STAGE_RUN_TOOL + ' start --stage ' + STAGE + ' --lane ' + lane + ' --module-dir ' + moduleDir + '\n' +
    '3. py -3 ' + TIMER_TOOL + ' start --module ' + module + ' --stage ' + STAGE_NO + '\n' +
    '【能力提示】profile 能力：' + JSON.stringify(caps) + '；不可执行节点：' + JSON.stringify((plan && plan.not_applicable) || []) + '\n' +
    '【返回】只返回纯 JSON：{"ok":true,"output":"每步退出码摘要"}。ok = 三步均 0。\n' +
    '【最重要】整个回复必须是合法 JSON 对象，第一个字符是{，最后一个字符是}，禁止前置文字与 markdown 围栏。',
    {
      agentType: 'general',
      model: modelId,
      label: '阶段记录开始',
      timeoutMs: 180000,
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
}
checks.push({
  phase: '阶段记录开始',
  ok: !!(started && started.ok),
  problems: (started && started.ok) ? [] : [(started && started.output) || '阶段记录未开始'],
})

// ==================== 同步交付代码 ====================
phase('同步交付代码')

let synced
const tSync = tick()
if (planOk) {
  synced = await agent(
    '你是 04-verify workflow 的同步交付代码 Agent。\n' +
    '读取文件 ' + deliveriesPath + ' 的 JSON，取 InputDir 与 CodeDeliver 字段。\n' +
    'CodeDeliver 结构：{ "server": { "dirs": [{src,dest}], "files": [{src,dest}] }, "client": { "dirs": [{src,dest}], "files": [{src,dest}] } }。\n' +
    '本次 lane=' + lane + '，只处理需要的端（lane=server 处理 CodeDeliver.server；lane=client 处理 CodeDeliver.client；lane=both 两端都处理）。\n' +
    '方向是反向回填（与 02 提交产物方向相反）：源 = InputDir/<dest>（交付快照），目标 = <src>（xcodeDev 工程路径）。\n' +
    '对每端 dirs 逐项处理：\n' +
    '1) 若 <src> 已存在，Remove-Item -LiteralPath <src> -Recurse -Force 删除；\n' +
    '2) Copy-Item -LiteralPath <InputDir>/<dest> -Destination <src> -Recurse -Force 整体复制；\n' +
    '3) Get-ChildItem <src> 列顶层条目确认。\n' +
    '对每端 files 逐项处理：\n' +
    '1) 父目录不存在则 New-Item -ItemType Directory -Force 创建；\n' +
    '2) Copy-Item -LiteralPath <InputDir>/<dest> -Destination <src> -Force 复制；\n' +
    '3) Test-Path <src> 确认。\n' +
    '若某端无 dirs/files，说明并跳过不报错。若源不存在，明确报错并停止，不要静默跳过。\n' +
    '【结果文件】写 ' + moduleDir + '/runtime/gates/delivery/sync-result.json，字段：{"type":"delivery_sync","status":"pass|fail","lanes":[...],"copied":0,"problems":[]}。目录不存在先建。\n' +
    '返回 {ok, output}：output 含每条复制结果摘要。',
    {
      agentType: 'general',
      model: modelId,
      label: '同步交付代码',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
} else {
  synced = { ok: false, output: '计划未通过，跳过同步' }
}
markNode('sync-delivery', tSync)
checks.push({
  phase: '同步交付代码',
  ok: !!(synced && synced.ok),
  problems: (synced && synced.ok) ? [] : [(synced && synced.output) || '同步交付代码失败或未执行'],
})
const syncedOk = !!(synced && synced.ok)

// ==================== 协议引用一致性（P0 确定性兜底闸门） ====================
// 03 已强制该检查；这里兜底 04 单独跑（直接回填既有快照）的场景
phase('协议引用一致性')

const tProtoRefs = tick()
const protoRefsResultPath = moduleDir + '/runtime/gates/proto/proto-reference-result.json'
const protoRefsGate = (wantServer && syncedOk)
  ? await agent(
      '只做一件事：在仓库根执行协议引用一致性检查，把真实退出码与输出摘要返回（禁止修改任何文件、禁止跳过命令）。\n' +
      '【命令】\n' +
      '  py -3 xc/tools/common/tool-common-check-proto-refs.py ^\n' +
      '    --series-dir ' + serverSeriesRoot + ' ^\n' +
      '    --extra-proto-dir ' + frameDir + '/protocol ^\n' +
      '    --scan-subdir common_game --scan-subdir ' + logicGame + '_server ^\n' +
      '    --module-dir ' + moduleDir + '\n' +
      '（路径来自 profile.verify，不要在命令里改写成其他目录）\n' +
      '【判定】0=通过；1=存在引用已删除/改名协议消息的代码（交付物不自洽，应在 4-code 修完）；2=参数/路径错误。\n' +
      '【结果文件】无论通过与否，写入 ' + protoRefsResultPath + '，字段：{"type":"proto_reference","status":"pass|fail","exit_code":0,"hits_count":0,"files_count":0,"detail":"..."}。目录不存在先建。\n' +
      '【返回】只返回纯 JSON：{"ok":true,"exit_code":0,"hits_count":0,"files_count":0,"detail":"..."}。ok = (exit_code==0)。\n' +
      '【最重要】整个回复必须是合法 JSON 对象，第一个字符 {，最后一个字符 }，禁止前置文字与 markdown 围栏。',
      {
        agentType: 'general',
        model: modelId,
        label: '协议引用一致性',
        timeoutMs: 1800000,
        schema: {
          type: 'object',
          properties: {
            ok: { type: 'boolean' },
            exit_code: { type: 'number' },
            hits_count: { type: 'number' },
            files_count: { type: 'number' },
            detail: { type: 'string' },
          },
          required: ['ok', 'exit_code'],
        },
      }
    )
  : { ok: true, exit_code: 0, hits_count: 0, files_count: 0, detail: 'lane 不含 server 或前序未通过，跳过' }

markNode('protocol-references', tProtoRefs)

const protoRefsOk = !(wantServer && syncedOk) || !!(protoRefsGate && protoRefsGate.exit_code === 0)
checks.push({
  phase: '协议引用一致性(P0)',
  ok: protoRefsOk,
  problems: protoRefsOk
    ? []
    : ['协议引用一致性检查未通过（exit=' + ((protoRefsGate && protoRefsGate.exit_code) !== undefined ? protoRefsGate.exit_code : 'null') +
       '，命中 ' + ((protoRefsGate && protoRefsGate.hits_count) || 0) + ' 处 / ' + ((protoRefsGate && protoRefsGate.files_count) || 0) + ' 文件）：' +
       ((protoRefsGate && protoRefsGate.detail) || '交付物协议引用不自洽，请重跑 4-code 迁移共享层')],
})

// ==================== 协议适配（子 workflow：localdev-sync.js） ====================
// matcher 只读分析 → applier 按清单最小改 + npm run build → verifier 自检 + 适配报告
// 父流程（08 流水线）已执行时经 args.syncResult 传入，本脚本不再调用（规避 workflow 仅一层嵌套）
const wantSyncMock = (args && args.syncMock !== undefined) ? !!args.syncMock : true
const wantLocaldevSync = wantServer && caps.localdev !== false
let syncAdapt = { ok: true, skipped: true, needs_sync: null, changed_files: [] }
const tSyncAdapt = tick()

if (args && args.syncResult) {
  syncAdapt = args.syncResult
} else if (wantLocaldevSync && syncedOk && wantSyncMock) {
  syncAdapt = await workflow(
    { scriptPath: 'xc/tools/workflows/verify/localdev-sync.js', label: '协议适配' },
    { module: module, gameid: module, moduleDir: moduleDir, model: modelId, skillBase: skillBase, serverCodeRoot: serverCodeRoot, logicSeries: logicSeries }
  )
  if (!syncAdapt) {
    syncAdapt = { ok: false, status: 'fail', hard_block: true, needs_sync: null, changed_files: [], problems: ['协议适配子 workflow 未返回结果'] }
  }
} else if (!wantServer) {
  syncAdapt = { ok: true, skipped: true, needs_sync: null, changed_files: [], problems: ['lane 不含 server，跳过协议适配'] }
} else if (!wantLocaldevSync) {
  syncAdapt = { ok: true, skipped: true, needs_sync: null, changed_files: [], problems: ['profile 未启用 localdev 能力，跳过协议适配'] }
} else if (!wantSyncMock) {
  syncAdapt = { ok: true, skipped: true, needs_sync: null, changed_files: [], problems: ['--sync-mock 关闭，跳过协议适配'] }
} else {
  syncAdapt = { ok: false, skipped: true, hard_block: true, needs_sync: null, changed_files: [], problems: ['同步交付代码未通过，跳过协议适配'] }
}
markNode('localdev-sync', tSyncAdapt)

checks.push({
  phase: '协议适配',
  ok: !!(syncAdapt && syncAdapt.ok),
  problems: (syncAdapt && syncAdapt.ok)
    ? ((syncAdapt.snapshot_mismatch) || [])
    : ((syncAdapt && syncAdapt.problems) || ['协议适配失败或未执行']),
})
const syncOk = !!(syncAdapt && syncAdapt.ok) || !!(syncAdapt && syncAdapt.skipped && !syncAdapt.hard_block)


// ==================== 双端编译检查（并行） ====================
phase('双端编译检查')

const compileThunks = []
const reuseCompile = (args && args.reuseCompile !== undefined) ? !!args.reuseCompile : true
const tCompileServer = tick()
const tCompileClient = tick()

if (wantServer && syncedOk && syncOk && protoRefsOk && caps.localdev !== false) {
  compileThunks.push(() => agent(
    '你是 server-compile-checker 子 Agent，由 04-verify workflow 调用，负责 server 编译阶段（不含服务启动）。\n' +
    '【身份】type=server_compile  lane=' + lane + '  轮次 1/20\n' +
    '【必读文件】\n' +
    '- skill 基目录：' + skillBase + '\n' +
    '- agent 模板：references/agents/server-verifier.md（含标准 Prompt 模板 + 收尾硬卡）\n' +
    '- 策略：references/policies/server-verify-flow.md + references/policies/repair-policy.md\n' +
    '- publish 模板：references/publish/verify-result.md\n' +
    '【注入上下文】\n' +
    '- module_dir：' + moduleDir + '\n' +
    '- start_ts：' + startTs + '\n' +
    '- local_dev_root：' + localDevRoot + '\n' +
    '- server_code_root：' + serverCodeRoot + '\n' +
    '- lane：' + lane + '\n' +
    '- max_rounds：20\n' +
    '- repair_log_path：' + moduleDir + '/runtime/gates/server/verify/server-compile-fix-report.md\n' +
    '- reuse_if_fresh：' + (reuseCompile ? 'true' : 'false') + '\n' +
    '【执行范围】只执行编译阶段，不启动服务：\n' +
    '  ensure_localdev_stack→ensure_cmake_games_dir→sync_logic_host_protocol→compile_server→编译修复≤max_rounds轮\n' +
    '  禁止跑 check_server_git，禁止 git status / checkout / pull，禁止因工作区有改动而阻断或丢弃本地修改。代码以前置阶段已生成的工作区为准，直接编译。\n' +
    '  调用 compile_server.py 时：reuse_if_fresh=true 就追加 --reuse-if-fresh\n' +
    '  生成源码根模式（server_code_root 与基线不同，如 gen/<game>/server）：跳过 ensure_cmake_games_dir，compile_server 追加 --server-code-root ' + serverCodeRoot + '\n' +
    '  复用命中（compile-log-*.json 里 reuse.used=true）→ 不重建镜像；compile step 的 detail 标 reused 并附镜像名，不计修复轮次；仍写完整 result JSON 与日志\n' +
    '  每轮修复后更新 server-compile-fix-report.md（追加：轮次/报错/修改文件/编译结果）\n' +
    '  编译通过后写 server-compile-result.json（steps 只含 stack/cmake/proto_sync/compile，不含 git、不含 service_start/health_check）\n' +
    '【禁止】不执行 restart_services / 健康检查 / 端口可达性检查（由后续 server启动 agent 负责）\n' +
    '【历史修复参考】\n' +
    '- fixs_dir：' + fixsDir + '\n' +
    '- 发现编译报错后，先扫描 fixs_dir 下各时间戳文件夹的 meta.json，匹配 problems 中含相同报错关键词（TS 编号、C++ error message 摘要）的条目\n' +
    '- 读对应 server-compile-fix-report.md 提取历史修复方案，优先尝试历史成功修复方案，再自行分析\n' +
    '- 无历史时正常自行分析，不影响流程\n' +
    '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"status":"pass","hard_block":false,"hard_block_reason":"","stack":"xzmj","result_path":"...","problems":[]}。ok = (status=="pass" 即编译通过)；stack 从 stack-registration.json 读取。\n' +
    '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
    {
      agentType: 'general',
      model: modelId,
      label: 'server-compile-checker',
      timeoutMs: 1800000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          status: { type: 'string' },
          hard_block: { type: 'boolean' },
          hard_block_reason: { type: 'string' },
          stack: { type: 'string' },
          result_path: { type: 'string' },
          problems: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok', 'status'],
      },
    }
  ))
} else {
  compileThunks.push(() => Promise.resolve({ ok: false, status: 'skip', hard_block: false, hard_block_reason: '', stack: null, result_path: '', problems: [caps.localdev === false ? 'profile 未启用 localdev 能力，跳过 server 编译' : '前序未通过，跳过 server 编译'] }))
}

if (wantClient && syncedOk) {
  compileThunks.push(() => agent(
    '你是 client-compile-checker 子 Agent，由 04-verify workflow 调用，负责 client 编译阶段（不含预览）。\n' +
    '【身份】type=client  lane=' + lane + '  轮次 compile_round=1/3\n' +
    '【必读文件】\n' +
    '- skill 基目录：' + skillBase + '\n' +
    '- agent 模板：references/agents/client-verifier.md（含标准 Prompt 模板 + 收尾硬卡）\n' +
    '- 策略：references/policies/cocoscli-verify-flow.md（Step 0 + Step 1-4）+ references/policies/repair-policy.md\n' +
    '- publish 模板：references/publish/verify-result.md\n' +
    '【注入上下文】\n' +
    '- module_dir：' + moduleDir + '\n' +
    '- client_code_root：' + clientCodeRoot + '\n' +
    '- scene：' + scene + '\n' +
    '- compile_max：3\n' +
    '- repair_log_path：' + moduleDir + '/runtime/gates/client/verify/client-compile-fix-report.md\n' +
    '【执行范围】只执行编译阶段，不跑预览：\n' +
    '  Step 0 编译配置检查：\n' +
    '    读取 ' + clientCodeRoot + '/.cocoscli/compile.config.json，检查 includePath 字段。\n' +
    '    includePath 应只含一个元素 "assets/' + clientResId + '"（当前模块的 client_res_id=' + clientResId + '）。\n' +
    '    若 includePath 含其他路径（如 assets/10000），改为 ["assets/' + clientResId + '"] 并保存。\n' +
    '    若文件不存在或 includePath 已正确，跳过。\n' +
    '  前置校验 fix_missing_quote：\n' +
    '    py -3 xc/tools/test-verify/fix_missing_quote.py --root ' + clientCodeRoot + '/assets/' + clientResId + ' --apply\n' +
    '    修复 import 语句丢失的闭合引号（from "...common_game/...; → from "...common_game/...";），防止 Module not found\n' +
    '    无匹配则跳过\n' +
    '  install_cocoscli→doctor→open→wait_mcp_ready→compile 修复≤3轮\n' +
    '  每轮修复后更新 client-compile-fix-report.md（追加：轮次/报错/修改文件/编译结果）\n' +
    '  编译通过后写 client-result.json（steps 只含 doctor/open/wait/compile，不含 preview+auto）\n' +
    '【禁止】不执行 run_preview_and_auto（由后续 client预览 agent 负责）\n' +
    '【关键】compile 达 3 轮上限仍有 error → sticky_failure=true。禁止直接跑 cocoscli verify（套娃冲突）。\n' +
    '【历史修复参考】\n' +
    '- fixs_dir：' + fixsDir + '\n' +
    '- 发现编译报错后，先扫描 fixs_dir 下各时间戳文件夹的 meta.json，匹配 problems 中含相同报错关键词（TS 编号、error message 摘要）的条目\n' +
    '- 读对应 client-compile-fix-report.md 提取历史修复方案，优先尝试历史成功修复方案，再自行分析\n' +
    '- 无历史时正常自行分析，不影响流程\n' +
    '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"status":"pass","sticky_failure":false,"hard_block":false,"result_path":"...","problems":[]}。ok = (status=="pass" 即编译通过)。\n' +
    '    【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
    {
      agentType: 'general',
      model: modelId,
      label: 'client-compile-checker',
      timeoutMs: 1800000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          status: { type: 'string' },
          sticky_failure: { type: 'boolean' },
          hard_block: { type: 'boolean' },
          result_path: { type: 'string' },
          problems: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok', 'status'],
      },
    }
  ))
} else {
  compileThunks.push(() => Promise.resolve({ ok: false, status: 'skip', sticky_failure: false, hard_block: false, result_path: '', problems: ['前序未通过，跳过 client 编译'] }))
}

const [serverCompileResult, clientCompileResult] = await parallel(compileThunks)
markNode('server-compile', tCompileServer)
markNode('client-compile', tCompileClient)

let server = serverCompileResult
let serverHardBlock = !!(server && server.hard_block)
let stack = (server && server.stack) || null

if (wantServer) {
  checks.push({
    phase: 'server编译',
    ok: !!(server && server.ok),
    problems: (server && server.ok) ? [] : (server && server.problems) || ['server 编译失败或未执行'],
  })
}

let client = clientCompileResult
let clientStop = !!(client && client.hard_block)

if (wantClient) {
  checks.push({
    phase: 'client编译',
    ok: !!(client && client.ok),
    problems: (client && client.ok) ? [] : (client && client.problems) || ['client 编译失败或未执行'],
  })
}

// ==================== server 启动 ====================
phase('server启动')

let serverStartup = null
const tServerStartup = tick()
if (wantServer && server && server.ok && !serverHardBlock) {
  serverStartup = await agent(
    '你是 server-startup Agent，负责启动已编译通过的服务并做健康检查。\n' +
    '【前置】server-compile-checker 已完成，编译通过，server-compile-result.json 已落盘。\n' +
    '【执行】\n' +
    '1. 从 stack-registration.json 读取 stack 名和 mock_port\n' +
    '2. Windows 设 $env:HOME = "/c/Users/<username>"\n' +
    '3. py -3 ' + localDevRoot + '/scripts/restart_services.py --stack <stack>\n' +
    '4. 等待容器 healthy（最多 60s，每 5s 轮询）：docker ps --filter "name=<stack>" --format "{{.Names}} {{.Status}}"\n' +
    '5. 确认 mock-server 端口可达：curl http://127.0.0.1:<mock_port>/lobby/api/ping\n' +
    '6. 更新 server-compile-result.json：追加 service_start + health_check 两个 step，更新 status\n' +
    '7. 写 ' + moduleDir + '/runtime/gates/server/verify/server-startup-result.json：{"type":"server_startup","status":"pass|fail","steps":["service_start","health_check"],"problems":[]}\n' +
    '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"status":"pass","problems":[]}。ok = 容器 healthy + 端口可达。\n' +
    '    【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
    {
      agentType: 'general',
      model: modelId,
      label: 'server-startup',
      timeoutMs: 600000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          status: { type: 'string' },
          problems: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok', 'status'],
      },
    }
  )
  if (serverStartup && !serverStartup.ok) {
    server.ok = false
    server.status = 'fail'
    server.problems = (server.problems || []).concat(serverStartup.problems || [])
  }
} else if (wantServer) {
  serverStartup = { ok: false, status: 'skip', problems: ['编译未通过，跳过 server 启动'] }
}
markNode('server-startup', tServerStartup)
if (wantServer) {
  checks.push({
    phase: 'server启动',
    ok: !!(serverStartup && serverStartup.ok),
    problems: (serverStartup && serverStartup.ok) ? [] : (serverStartup && serverStartup.problems) || ['server 启动失败或未执行'],
  })
}

// ==================== client 预览 ====================
phase('client预览')

let clientPreview = null
const tClientPreview = tick()
if (wantClient && client && client.ok && !serverHardBlock && (!wantServer || (serverStartup && serverStartup.ok)) && caps.cocos_preview !== false) {
  clientPreview = await agent(
    '你是 client-preview Agent，负责跑 cocoscli 预览和自动对局。\n' +
    '【前置】client-compile-checker 已完成，编译通过，client-result.json 已落盘。\n' +
    '【执行】\n' +
    '  py -3 xc/tools/test-verify/run_preview_and_auto.py --scene ' + scene + ' --dir ' + clientCodeRoot + ' --module-dir ' + moduleDir + '\n' +
    '  退出码 0（正常结束）→ ok=true, hard_block=false\n' +
    '  退出码 2（超时）→ ok=false, hard_block=true 停止整个流程\n' +
    '  退出码 3（卡死，auto_play 自退 result=stuck）→ ok=false, hard_block=false，继续后续运行时诊断\n' +
    '  其他非 0 → ok=false, hard_block=false\n' +
    '  更新 client-result.json：追加 preview+auto step\n' +
    '  写 ' + moduleDir + '/runtime/gates/client/verify/client-preview-result.json：{"type":"client_preview","status":"pass|fail","exit_code":0,"hard_block":false,"problems":[]}\n' +
    '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"status":"pass","hard_block":false,"exit_code":0,"problems":[]}。exit_code 填 run_preview_and_auto.py 的实际退出码。\n' +
    '    【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
    {
      agentType: 'general',
      model: modelId,
      label: 'client-preview',
      timeoutMs: 600000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          status: { type: 'string' },
          hard_block: { type: 'boolean' },
          exit_code: { type: 'number' },
          problems: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok', 'status'],
      },
    }
  )
  if (clientPreview && clientPreview.hard_block) {
    clientStop = true
  }
} else if (wantClient) {
  clientPreview = { ok: false, status: 'skip', hard_block: false, problems: [caps.cocos_preview === false ? 'profile 未启用 cocos_preview 能力，跳过 client 预览' : '编译未通过或 server hard_block，跳过 client 预览'] }
}
markNode('client-preview', tClientPreview)
if (wantClient) {
  checks.push({
    phase: 'client预览',
    ok: !!(clientPreview && clientPreview.ok),
    problems: (clientPreview && clientPreview.ok) ? [] : (clientPreview && clientPreview.problems) || ['client 预览失败或未执行'],
  })
}

// ==================== 运行时检查（server 与 client 并行） ====================
phase('运行时检查')

const runtimeThunks = []
const tServerRuntime = tick()
const tClientRuntime = tick()

if (wantServer && syncedOk && !serverHardBlock && server && server.ok) {
  runtimeThunks.push(() => agent(
    '你是 server-runtime-verifier 子 Agent，由 04-verify workflow 调用。\n' +
    '【身份】type=server_runtime  lane=' + lane + '  轮次 1/2\n' +
    '【前置条件】server 编译+启动 已结束（server-compile-result.json 已落盘）\n' +
    '【必读文件】\n' +
    '- skill 基目录：' + skillBase + '\n' +
    '- agent 模板：references/agents/server-runtime-verifier.md（含标准 Prompt 模板 + 收尾硬卡）\n' +
    '- 策略：references/policies/server-verify-flow.md（Step 2c.0 + 2c.1）+ references/policies/repair-policy.md\n' +
    '- publish 模板：references/publish/verify-result.md\n' +
    '【注入上下文】\n' +
    '- module_dir：' + moduleDir + '\n' +
    '- start_ts：' + startTs + '\n' +
    '- stack：' + (stack || '(从 stack-registration.json 读取)') + '\n' +
    '- max_rounds：2\n' +
    '- repair_log_path：' + moduleDir + '/runtime/gates/server/verify/server-runtime-fix-report.md\n' +
    '【执行】Read 模板+策略+publish，替换占位符，按模板执行（collect_docker_logs.py --since <start_ts>→error_type 分流→code_error 修复≤2轮/config_error Hard Block/infra_error FAIL），遵守收尾硬卡。\n' +
    '【关键】docker 日志覆盖从 start_ts 到现在的全程。修复后必须重跑 collect_docker_logs.py。config_error 直接 hard_block=true，不猜测配置。每轮修复后更新 repair_log_path 修复文档（追加：轮次/docker error_type/修改文件/restart结果），首轮不存在则创建。\n' +
    '【历史修复参考】\n' +
    '- fixs_dir：' + fixsDir + '\n' +
    '- 发现 docker error 后，先扫描 fixs_dir 下各时间戳文件夹的 meta.json，匹配 problems 中含相同 error_type/error message 摘要的条目\n' +
    '- 读对应 server-runtime-fix-report.md 提取历史修复方案，优先尝试历史成功修复方案，再自行分析\n' +
    '- 无历史时正常自行分析，不影响流程\n' +
    '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"status":"pass","hard_block":false,"result_path":"...","problems":[]}。ok = (status=="pass")。\n' +
    '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
    {
      agentType: 'general',
      model: modelId,
      label: 'server-runtime-verifier',
      timeoutMs: 900000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          status: { type: 'string' },
          hard_block: { type: 'boolean' },
          result_path: { type: 'string' },
          problems: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok', 'status'],
      },
    }
  ))
} else {
  runtimeThunks.push(() => Promise.resolve({ ok: false, status: 'skip', hard_block: false, result_path: '', problems: ['前序未通过，跳过 serverRuntime'] }))
}

// 上游阻断（P1-4）：server 编译/启动未过时 client 无从连 mock/logic，跳过 clientRuntime 并标注 upstream_blocker
const serverUpstreamOk = !wantServer || !!(server && server.ok)

if (wantClient && syncedOk && !serverHardBlock && !clientStop && client && serverUpstreamOk) {
  runtimeThunks.push(() => agent(
    '你是 client-runtime-verifier 子 Agent，由 04-verify workflow 调用。\n' +
    '【身份】type=client_runtime  lane=' + lane + '  轮次 1/2\n' +
    '【前置条件】client compile + preview 已完成（client-result.json 已落盘）；server 编译+启动 已完成（server-compile-result.json 已落盘）。运行时检查阶段 server 与 client 并行执行，不互相等待。\n' +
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
    '  py -3 xc/tools/test-verify/fix_missing_quote.py --root ' + clientCodeRoot + '/assets/' + clientResId + ' --apply\n' +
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
      timeoutMs: 1800000,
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
  ))
} else {
  const upstreamBlocked = wantClient && !serverUpstreamOk
  runtimeThunks.push(() => Promise.resolve({
    ok: false,
    status: 'skip',
    upstream_blocker: upstreamBlocked ? 'server_compile' : '',
    result_path: '',
    problems: [upstreamBlocked
      ? '上游 server 编译/启动未通过，跳过 clientRuntime（upstream_blocker=server_compile）'
      : '前序未通过或 client 超时停止，跳过 clientRuntime'],
  }))
}

const [serverRuntime, clientRuntime] = await parallel(runtimeThunks)
markNode('server-runtime', tServerRuntime)
markNode('client-runtime', tClientRuntime)

if (wantServer) {
  checks.push({
    phase: 'serverRuntime',
    ok: !!(serverRuntime && serverRuntime.ok),
    problems: (serverRuntime && serverRuntime.ok) ? [] : (serverRuntime && serverRuntime.problems) || ['serverRuntime 失败或未执行'],
  })
}

if (wantClient) {
  checks.push({
    phase: 'clientRuntime',
    ok: !!(clientRuntime && clientRuntime.ok),
    problems: (clientRuntime && clientRuntime.ok) ? [] : (clientRuntime && clientRuntime.problems) || ['clientRuntime 失败或未执行'],
  })
}

// ==================== server 自测（bot 冒烟 + 阶段断言） ====================
// 依据 references/policies/server-selftest-flow.md：编译通过 + 容器 healthy 只说明装齐了，本阶段回答能不能真跑
phase('server自测')

const wantSelftest = (args && args.selftest !== undefined) ? !!args.selftest : true
const tSelftest = tick()
const selftestTimeoutSec = Math.max(30, parseInt((args && args.selftestTimeout) !== undefined ? args.selftestTimeout : 180, 10) || 180)
let selftestResult = { ok: true, skipped: true, status: 'skip', problems: [] }

if (wantServer && wantSelftest && caps.server_selftest !== false && syncOk && !serverHardBlock && server && server.ok) {
  selftestResult = await agent(
    '你是 server-selftest-verifier 子 Agent，由 04-verify workflow 调用，负责 server 侧自测（protocol-bot 冒烟 + 阶段断言）。\n' +
    '【必读文件】\n' +
    '- skill 基目录：' + skillBase + '\n' +
    '- agent 模板：references/agents/server-selftest-verifier.md（含标准 Prompt 模板 + 收尾硬卡）\n' +
    '- 策略：references/policies/server-selftest-flow.md + references/policies/repair-policy.md\n' +
    '- publish 模板：references/publish/verify-result.md\n' +
    '【注入上下文】\n' +
    '- module_dir：' + moduleDir + '\n' +
    '- gameid：' + module + '\n' +
    '- stack：' + ((server && server.stack) || '') + '\n' +
    '- local_dev：' + localDevRoot + '\n' +
    '- series_dir：' + serverSeriesRoot + '\n' +
    '- selftest_timeout：' + selftestTimeoutSec + '\n' +
    '- 结果路径：' + moduleDir + '/runtime/gates/server/verify/server-selftest-result.json\n' +
    '- 时序结构参考（仅阶段划分，关键词一律以当轮代码为准）：references/progress/ 下与本玩法对应的文件（若有）\n' +
    '【执行】按模板：protocol-bot 冒烟（超时先停容器）→ 从当轮源码现推阶段关键词 → 对局日志逐阶段断言 → 写覆盖表与结果 JSON。\n' +
    '【关键】关键词禁止抄文档/历史清单；hit=true 必须带 evidence；冒烟超时必须先 docker compose stop protocol-bot。失败计入 full gate。禁止改代码/配置/容器。\n' +
    '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"status":"pass","bot_ok":true,"coverage":0.8,"phases":[],"problems":[],"result_path":"..."}。ok = (status=="pass")。\n' +
    '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。',
    {
      agentType: 'general',
      model: modelId,
      label: 'server-selftest-verifier',
      timeoutMs: Math.max(selftestTimeoutSec * 1000 + 10 * 60 * 1000, 30 * 60 * 1000),
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          status: { type: 'string' },
          bot_ok: { type: 'boolean' },
          coverage: { type: 'number' },
          phases: {
            type: 'array',
            items: {
              type: 'object',
              properties: {
                phase: { type: 'string' },
                keywords: { type: 'array', items: { type: 'string' } },
                hit: { type: 'boolean' },
                evidence: { type: 'string' },
              },
              required: ['phase', 'hit'],
            },
          },
          problems: { type: 'array', items: { type: 'string' } },
          result_path: { type: 'string' },
        },
        required: ['ok', 'status'],
      },
    }
  )
} else if (!wantServer) {
  selftestResult = { ok: true, skipped: true, status: 'skip', problems: ['lane 不含 server，跳过自测'] }
} else if (!wantSelftest) {
  selftestResult = { ok: true, skipped: true, status: 'skip', problems: ['--selftest 关闭，跳过自测'] }
} else {
  selftestResult = { ok: false, skipped: true, status: 'skip', problems: ['前序（协议适配/server 编译启动）未通过，跳过自测'] }
}

markNode('server-selftest', tSelftest)

checks.push({
  phase: 'server自测',
  ok: !!(selftestResult && selftestResult.ok),
  problems: (selftestResult && selftestResult.ok) ? [] : ((selftestResult && selftestResult.problems) || ['自测失败或未执行']),
})

// ==================== 原子需求运行时校对（只读，可选） ====================
// 依据 references/policies/atom-runtime-audit-policy.md：确定性脚本判定 + 仅对 failed 做分类
phase('原子需求校对')

const atomOutDir = moduleDir + '/runtime/gates/atom-runtime'
const atomResultPath = atomOutDir + '/atom-runtime-result.json'
const atomEvidencePath = atomOutDir + '/atom-evidence.jsonl'
const atomCoveragePath = atomOutDir + '/scenario-coverage.json'
const atomReportPath = moduleDir + '/atom-runtime-repair-report.md'
const atomClassifyPath = atomOutDir + '/atom-runtime-classification.md'
const atomCardsPath = moduleDir + '/3-design/runtime/atom_runtime_cards.yaml'
const wantAtomAudit = (args && args.atomAudit !== undefined) ? !!args.atomAudit : true
const wantAtomClassify = (args && args.atomClassify !== undefined) ? !!args.atomClassify : true

const tAtomAudit = tick()
let atomAudit = {
  ok: true, status: 'skip', cards_present: false, failed: 0,
  passed: 0, not_covered: 0, not_observable: 0, inconclusive: 0,
  classification_path: '', problems: [],
}

if (wantAtomAudit) {
  atomAudit = await agent(
    '你是 04-verify workflow 的原子需求校对 Agent，负责只读审计 + 失败分类（不改任何代码）。\n' +
    '【第 1 步：审计】在仓库根执行：\n' +
    '  py -3 xc/tools/test-verify/tool-verify-atom-runtime-audit.py --module-dir ' + moduleDir + ' --since "' + startTs + '"\n' +
    '退出码：0=完成（含 skip）；1=仅 --gate 时会出现；2=场景卡配置错误。\n' +
    '【第 2 步：读结果】Read ' + atomResultPath + '，取出 status / stats / cards_present / config_errors / reason。\n' +
    '【第 3 步：分类（仅当 stats.failed 或 stats.inconclusive 大于 0 且 card 存在）】\n' +
    (wantAtomClassify
      ? '  按模板派分类：Read ' + skillBase + 'references/agents/atom-runtime-auditor.md 与 ' + skillBase + 'references/policies/atom-runtime-audit-policy.md，按模板执行，写 ' + atomClassifyPath + '\n'
      : '  本次 --atom-classify 关闭，跳过分类，classification_path 留空\n') +
    '【禁止】不改业务代码 / 不改 spec、bindings、dd、proto / 不写 phase / 不重跑打牌 / 不把 not_covered 当 failed。\n' +
    '【返回】只返回纯 JSON：{"ok":true,"status":"pass|fail|skip|error","cards_present":true,"failed":0,"passed":0,"not_covered":0,"not_observable":0,"inconclusive":0,"classification_path":"","problems":[]}。\n' +
    'ok 只在脚本退出码 0 时为 true；审计失败不得影响编译/运行时结论，所以 ok=false 时只在 problems 说明。\n' +
    '【最重要】整个回复必须是合法 JSON 对象，第一个字符是{，最后一个字符是}，禁止前置文字与 markdown 围栏。',
    {
      agentType: 'general',
      model: modelId,
      label: '原子需求校对',
      timeoutMs: 1500000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          status: { type: 'string' },
          cards_present: { type: 'boolean' },
          failed: { type: 'number' },
          passed: { type: 'number' },
          not_covered: { type: 'number' },
          not_observable: { type: 'number' },
          inconclusive: { type: 'number' },
          classification_path: { type: 'string' },
          problems: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok', 'status'],
      },
    }
  ).catch((error) => ({
    ok: false,
    status: 'error',
    cards_present: false,
    failed: 0,
    passed: 0,
    not_covered: 0,
    not_observable: 0,
    inconclusive: 0,
    classification_path: '',
    problems: ['原子校对 Agent 失败（可选节点，不阻断主流程）：' + String(error)],
  }))
}
markNode('atom-runtime-audit', tAtomAudit)

// 原子校对是只读可选层（verify.yaml optional=true）：不参与 full gate，只记录结论
checks.push({
  phase: '原子需求校对',
  ok: true,
  problems: (atomAudit && atomAudit.ok)
    ? []
    : ['原子校对未完成（不影响 full gate）：' + ((atomAudit && (atomAudit.problems || []).join('；')) || '未返回')],
  atom_audit: (atomAudit && atomAudit.ok) ? (atomAudit.status || 'skip') : 'error',
})

// ==================== 修复记录汇总 ====================
phase('修复记录汇总')

const repairRecordPath = moduleDir + '/verify-repair-record.md'
const tRepairRecord = tick()
const repairRecord = await agent(
  '你是修复记录汇总 Agent，负责把 server / client 各阶段的编译报错与修复记录合并成一份 markdown 文档。\n' +
  '【读取以下文件（存在则读，不存在标"未产出"）】\n' +
  '- server 编译修复日志：' + moduleDir + '/runtime/gates/server/verify/server-compile-fix-report.md\n' +
  '- server 编译结果：' + moduleDir + '/runtime/gates/server/verify/server-compile-result.json\n' +
  '- server 运行时修复日志：' + moduleDir + '/runtime/gates/server/verify/server-runtime-fix-report.md\n' +
  '- server 运行时结果：' + moduleDir + '/runtime/gates/server/verify/server-runtime-result.json\n' +
  '- client 编译修复日志：' + moduleDir + '/runtime/gates/client/verify/client-compile-fix-report.md\n' +
  '- client 编译结果：' + moduleDir + '/runtime/gates/client/verify/client-result.json\n' +
  '- client 运行时修复日志：' + moduleDir + '/runtime/gates/client/verify/client-runtime-fix-report.md\n' +
  '- client 运行时结果：' + moduleDir + '/runtime/gates/client/verify/client-runtime-result.json\n' +
  '- 协议适配报告：' + moduleDir + '/runtime/gates/localdev/sync/sync-adapt-report.md\n' +
  '- 协议适配结果：' + moduleDir + '/runtime/gates/localdev/sync/sync-result.json\n' +
  '- server 自测结果：' + moduleDir + '/runtime/gates/server/verify/server-selftest-result.json\n' +
  '- 原子校对结果：' + atomResultPath + '\n' +
  '- 原子校对报告：' + atomReportPath + '\n' +
  '- 原子失败分类：' + atomClassifyPath + '（可能未产出）\n' +
  '【生成 markdown 写到】' + repairRecordPath + '\n' +
  '【格式要求】\n' +
  '# verify 修复记录\n' +
  '- 生成时间：用 PowerShell (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")（北京时间 UTC+8）\n' +
  '- 模块：' + module + '\n\n' +
  '## Server 编译阶段\n' +
  '- 状态（pass/fail/skip）\n' +
  '- 编译轮次与每轮报错摘要\n' +
  '- 修改的文件清单（文件路径 + 修改原因）\n' +
  '- 最终结果\n\n' +
  '## Server 运行时阶段\n' +
  '- 状态\n' +
  '- docker 日志中的 error/error_type\n' +
  '- 修复轮次与修改文件\n' +
  '- 最终结果\n\n' +
  '## Client 编译阶段\n' +
  '- 状态\n' +
  '- compile 轮次与每轮报错摘要\n' +
  '- 修改的文件清单（文件路径 + 修改原因）\n' +
  '- 最终结果\n\n' +
  '## Client 运行时阶段\n' +
  '- 状态\n' +
  '- browserlogs 中的 error\n' +
  '- 修复轮次与修改文件\n' +
  '- 最终结果\n\n' +
  '## 汇总统计\n' +
  '- 总修复轮次\n' +
  '- 总修改文件数\n' +
  '- 仍遗留的问题\n\n' +
  '## 原子需求运行时校对\n' +
  '- 状态（pass/fail/skip/error；不影响 full gate）\n' +
  '- 已验 / 失败 / 未覆盖 / 不可观测 / 证据冲突 计数\n' +
  '- 失败 AT 的根因分类与升级去向（有分类文件时）\n' +
  '【关键】只从结果 JSON 和 fix-report.md 提取事实，不编造。文件不存在时标"未产出"。用中文。\n' +
  '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"path":"...","problems":[]}。\n' +
  '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
  {
    agentType: 'general',
    model: modelId,
    label: '修复记录汇总',
    timeoutMs: 300000,
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        path: { type: 'string' },
        problems: { type: 'array', items: { type: 'string' } },
      },
      required: ['ok'],
    },
  }
)
markNode('repair-record', tRepairRecord)
checks.push({
  phase: '修复记录汇总',
  ok: !!(repairRecord && repairRecord.ok),
  problems: (repairRecord && repairRecord.ok) ? [] : (repairRecord && repairRecord.problems) || ['修复记录汇总失败或未执行'],
})

// ==================== 归档 fix-report ====================
phase('归档fix-report')

const tArchive = tick()
const archiveAgent = await agent(
  '你是归档 Agent，负责把本次执行的 4 份 fix-report 复制到历史归档目录，供后续执行参考。\n' +
  '【执行】\n' +
  '1. 用 PowerShell 取北京时间时间戳作为文件夹名：\n' +
  '   $tz=[System.TimeZoneInfo]::FindSystemTimeZoneById("China Standard Time")\n' +
  '   $ts=[System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date),$tz).ToString("yyyy-MM-ddTHH-mm-ss")\n' +
  '2. 创建归档目录：New-Item -ItemType Directory -Force -Path "' + fixsDir + '$ts"\n' +
  '3. 复制以下文件（存在则 Copy-Item -Force 复制，不存在跳过不报错）：\n' +
  '   - 源 ' + moduleDir + '/runtime/gates/server/verify/server-compile-fix-report.md → 目标 ' + fixsDir + '$ts/server-compile-fix-report.md\n' +
  '   - 源 ' + moduleDir + '/runtime/gates/server/verify/server-runtime-fix-report.md → 目标 ' + fixsDir + '$ts/server-runtime-fix-report.md\n' +
  '   - 源 ' + moduleDir + '/runtime/gates/client/verify/client-compile-fix-report.md → 目标 ' + fixsDir + '$ts/client-compile-fix-report.md\n' +
  '   - 源 ' + moduleDir + '/runtime/gates/client/verify/client-runtime-fix-report.md → 目标 ' + fixsDir + '$ts/client-runtime-fix-report.md\n' +
  '4. 写 meta.json 到 ' + fixsDir + '$ts/meta.json，内容：\n' +
  '   {\n' +
  '     "module": "' + module + '",\n' +
  '     "lane": "' + lane + '",\n' +
  '     "timestamp": "$ts",\n' +
  '     "checks": ' + JSON.stringify(checks) + '\n' +
  '   }\n' +
  '   用 PowerShell 把上述 JSON 写到 meta.json（Set-Content -Encoding UTF8）。\n' +
  '5. 用 Get-ChildItem 列出归档目录内容确认。\n' +
  '【关键】归档失败不阻断主流程。复制或写 meta.json 失败时返回 ok=true 但 problems 记录失败原因。时间戳文件夹已存在时追加序号（如 $ts-2）。\n' +
  '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"archive_dir":"...","file_count":3,"problems":[]}。\n' +
  '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
  {
    agentType: 'general',
    model: modelId,
    label: '归档fix-report',
    timeoutMs: 120000,
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        archive_dir: { type: 'string' },
        file_count: { type: 'number' },
        problems: { type: 'array', items: { type: 'string' } },
      },
      required: ['ok'],
    },
  }
)
markNode('archive-fix', tArchive)
checks.push({
  phase: '归档fix-report',
  ok: !!(archiveAgent && archiveAgent.ok),
  problems: (archiveAgent && archiveAgent.ok) ? [] : (archiveAgent && archiveAgent.problems) || ['归档失败或未执行'],
})

// ==================== 报告汇总 ====================
phase('报告汇总')

const tReport = tick()
const report = await agent(
  '你是 report-aggregator 子 Agent，由 04-verify workflow 调用。\n' +
  '【身份】type=report\n' +
  '【必读文件】\n' +
  '- skill 基目录：' + skillBase + '\n' +
  '- agent 模板：references/agents/report-aggregator.md（含标准 Prompt 模板 + 收尾硬卡）\n' +
  '- publish 模板：references/publish/report-meta.md\n' +
  '- 策略：references/policies/report-policy.md\n' +
  '【注入上下文】\n' +
  '- module_dir：' + moduleDir + '\n' +
  '- lane：' + lane + '\n' +
  '- 标准结果文件（缺失的标 skip，不编造）：\n' +
  '  - ' + moduleDir + '/runtime/gates/server/verify/server-compile-result.json\n' +
  '  - ' + moduleDir + '/runtime/gates/client/verify/client-result.json\n' +
  '  - ' + moduleDir + '/runtime/gates/client/verify/client-runtime-result.json\n' +
  '  - ' + moduleDir + '/runtime/gates/server/verify/server-runtime-result.json\n' +
  '  - ' + moduleDir + '/runtime/gates/localdev/sync/sync-result.json\n' +
  '  - ' + moduleDir + '/runtime/gates/server/verify/server-selftest-result.json\n' +
  '【执行】Read 模板+publish+策略，读所有存在的结果 JSON，按 report-meta.md 模板组装 report_meta.json。保留 sticky_failure（后续 PASS 不得覆盖前序 FAIL）。hard_block 时未执行步骤标 skip。\n' +
  '【关键】只写 report_meta.json，不生成 md/html（由 workflow 调脚本渲染），不改 phase，不增删字段。\n' +
  '【返回】只返回纯 JSON，不要在 JSON 前后加任何文字。格式：{"ok":true,"result_path":"...","problems":[]}。\n' +
  '【最重要】你的整个回复必须是一个合法 JSON 对象，第一个字符必须是{，最后一个字符必须是}。禁止在 JSON 前面加[完成]等任何文字、禁止加 markdown 代码块。执行过程描述放在 problems 字段里。违反此规则会导致解析失败。',
  {
    agentType: 'general',
    model: modelId,
    label: 'report-aggregator',
    timeoutMs: 600000,
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        result_path: { type: 'string' },
        problems: { type: 'array', items: { type: 'string' } },
      },
      required: ['ok'],
    },
  }
)
markNode('report', tReport)
checks.push({
  phase: '报告汇总',
  ok: !!(report && report.ok),
  problems: (report && report.ok) ? [] : (report && report.problems) || ['报告汇总失败或未执行'],
})

// ==================== 渲染报告 ====================
phase('渲染报告')

let rendered
const tRender = tick()
if (report && report.ok) {
  rendered = await agent(
    '运行两个脚本渲染报告（先 md 后 html）：\n' +
    'py -3 xc/tools/test-verify/generate_report_md.py --module-dir ' + moduleDir + '\n' +
    'py -3 xc/tools/test-verify/generate_report_html.py --module-dir ' + moduleDir + '\n' +
    '两个脚本读 ' + moduleDir + '/report_meta.json + artifacts JSON 渲染。html 脚本会自动浏览器打开。\n' +
    '返回 {ok, output}：output 含两个脚本退出码与输出文件路径。',
    {
      agentType: 'general',
      model: modelId,
      label: '渲染报告',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
} else {
  rendered = { ok: false, output: '报告未生成，跳过渲染' }
}
markNode('render-report', tRender)
checks.push({
  phase: '渲染报告',
  ok: !!(rendered && rendered.ok),
  problems: (rendered && rendered.ok) ? [] : [(rendered && rendered.output) || '渲染报告失败或未执行'],
})

// ==================== 阶段收口（记录/报告/gate） ====================
phase('阶段收口')

const verifyPass = checks.every(c => c.ok)
const timingsPath = moduleDir + '/6-test-verify/runtime/node_timings.json'
const timingsJson = JSON.stringify(timings)
let phaseWritten = 'unchanged'
let wrote = { ok: true }

if (fullGate) {
  const passBranch = verifyPass && !!(report && report.ok) && !!(rendered && rendered.ok)
  wrote = await agent(
    '你是 04-verify workflow 的阶段收口 Agent，只执行命令并在 output 汇总退出码，不改业务代码、不改 phase 以外的文件。\n' +
    '【固定前置步骤（无论 PASS/FAIL 都要跑）】\n' +
    '1. 新建目录并写节点耗时：\n' +
    '   New-Item -ItemType Directory -Force -Path "' + moduleDir + '/6-test-verify/runtime" | Out-Null\n' +
    '   Set-Content -Path "' + timingsPath + '" -Encoding UTF8 -Value \'' + timingsJson + '\'\n' +
    '2. py -3 ' + TIMER_TOOL + ' import --module ' + module + ' --stage ' + STAGE_NO + ' --steps-json ' + timingsPath + '\n' +
    '3. py -3 ' + STAGE_RUN_TOOL + ' mark --stage ' + STAGE + ' --lane ' + lane + ' --module-dir ' + moduleDir + '\n' +
    '   （非 0 不中断，但要原样记录 stdout；不要伪造 analysis_passed）\n' +
    '4. py -3 xc/tools/common/tool-common-utf8-bom.py --root ' + moduleDir + '\n' +
    '5. py -3 xc/tools/common/tool-common-check-md-encoding.py --root ' + moduleDir + '\n' +
    '6. py -3 xc/tools/common/tool-common-rework-report.py --module ' + module + ' --stage ' + STAGE_NO + '\n' +
    '【phase 归属（只有这一步能写 phase）】\n' +
    (passBranch
      ? '7. py -3 ' + PHASE_GATE_TOOL + ' --module ' + module + ' --stage ' + STAGE + ' --lane ' + lane + ' --set-phase --clear-stale\n' +
        '   退出码 0 才会写 verified；非 0 说明产物不自洽，如实报 FAIL，不要自己再调 change-phase\n'
      : '7. 先跑只读 gate 留诊断证据：py -3 ' + PHASE_GATE_TOOL + ' --module ' + module + ' --stage ' + STAGE + ' --lane ' + lane + '\n' +
        '   再写失败状态：py -3 ' + CHANGE_PHASE_TOOL + ' --set verify_failed\n') +
    '8. py -3 ' + RUN_MANIFEST_TOOL + ' summary --module-dir ' + moduleDir + ' --stage ' + STAGE + '\n' +
    '9. py -3 ' + TIMER_TOOL + ' end --module ' + module + ' --stage ' + STAGE_NO + '\n' +
    '【返回】只返回纯 JSON：{"ok":true,"phase":"verified|verify_failed|unchanged","output":"每步退出码摘要"}。\n' +
    'ok = 第 7 步退出码为 0；phase 按第 7 步实际结果填。\n' +
    '【最重要】整个回复必须是合法 JSON 对象，第一个字符是{，最后一个字符是}，禁止前置文字与 markdown 围栏。',
    {
      agentType: 'general',
      model: modelId,
      label: '阶段收口',
      timeoutMs: 1200000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          phase: { type: 'string' },
          output: { type: 'string' },
        },
        required: ['ok'],
      },
    }
  )
  phaseWritten = (wrote && wrote.phase) || 'unchanged'
} else {
  // 诊断类运行：仍然记录耗时与阶段状态，但绝不碰 phase
  wrote = await agent(
    '你是 04-verify workflow 的阶段收口 Agent（诊断运行，不写 phase）。\n' +
    '【执行】\n' +
    '1. 新建目录并写节点耗时：\n' +
    '   New-Item -ItemType Directory -Force -Path "' + moduleDir + '/6-test-verify/runtime" | Out-Null\n' +
    '   Set-Content -Path "' + timingsPath + '" -Encoding UTF8 -Value \'' + timingsJson + '\'\n' +
    '2. py -3 ' + TIMER_TOOL + ' import --module ' + module + ' --stage ' + STAGE_NO + ' --steps-json ' + timingsPath + '\n' +
    '3. py -3 ' + STAGE_RUN_TOOL + ' mark --stage ' + STAGE + ' --lane ' + lane + ' --module-dir ' + moduleDir + '\n' +
    '4. py -3 xc/tools/common/tool-common-utf8-bom.py --root ' + moduleDir + '\n' +
    '5. py -3 xc/tools/common/tool-common-check-md-encoding.py --root ' + moduleDir + '\n' +
    '6. py -3 xc/tools/common/tool-common-rework-report.py --module ' + module + ' --stage ' + STAGE_NO + '\n' +
    '7. py -3 ' + TIMER_TOOL + ' end --module ' + module + ' --stage ' + STAGE_NO + '\n' +
    '【禁止】不调 phase-gate --set-phase，不调 change-phase（诊断运行不改 phase）\n' +
    '【返回】只返回纯 JSON：{"ok":true,"phase":"unchanged","output":"每步退出码摘要"}。\n' +
    '【最重要】整个回复必须是合法 JSON 对象，第一个字符是{，最后一个字符是}，禁止前置文字与 markdown 围栏。',
    {
      agentType: 'general',
      model: modelId,
      label: '阶段收口（诊断）',
      timeoutMs: 1200000,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          phase: { type: 'string' },
          output: { type: 'string' },
        },
        required: ['ok'],
      },
    }
  )
}
checks.push({
  phase: '阶段收口',
  ok: !!(wrote && wrote.ok),
  problems: (wrote && wrote.ok) ? [] : [(wrote && wrote.output) || '阶段收口失败'],
})

// ==================== profiler finalize ====================
phase('profiler finalize')

const profiler = await agent(
  'py -3 xc/tools/profiler-usage/trace_mark.py --step command.complete，finalize profiler trace。返回 {ok}。',
  {
    agentType: 'general',
    model: modelId,
    label: 'profiler finalize',
    schema: { type: 'object', properties: { ok: { type: 'boolean' } }, required: ['ok'] },
  }
)
checks.push({
  phase: 'profiler finalize',
  ok: !!(profiler && profiler.ok),
  problems: (profiler && profiler.ok) ? [] : ['profiler finalize 失败'],
})

return {
  module: module,
  lane: lane,
  fullGate: fullGate,
  start_ts: startTs,
  checks: checks,
  synced: synced,
  protocol_sync: syncAdapt,
  server: server,
  client: client,
  clientRuntime: clientRuntime,
  serverRuntime: serverRuntime,
  selftest: selftestResult,
  report: report,
  repair_record: repairRecord,
  atom_audit: atomAudit,
  archive: archiveAgent,
  phase_written: phaseWritten,
  report_path: moduleDir + '/test_verify_report.md',
}
