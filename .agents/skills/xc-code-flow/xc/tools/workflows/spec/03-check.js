// 1-spec 第 3 步子 workflow：机械检查 -> 语义校验 -> 修复 -> 复检 闭环（最多 3 轮）
// 由 00b-spec-clarify-parallel-lanes.js 经 workflow() 原语直接调用
// 编排语义转录自 skills/1-spec-clarify/3-spec-check-skill/scripts/run_spec_check.py
// Prompt 模板转录自 skills/1-spec-clarify/3-spec-check-skill/agents/ 下两个 Agent 定义

export const meta = {
  name: 'spec_check',
  description: '1-spec 第 3 步：机械检查、语义校验、修复闭环（最多 3 轮），通过返回 ok',
}

const module = (args && args.module) || ''
const profile = (args && args.profile) || ''
let MODEL = (args && args.model) || ''

const skillRoot = 'skills/1-spec-clarify/3-spec-check-skill'
const mechScript = skillRoot + '/scripts/tool-sc-script-check-refs.py'
const reportTmpl = skillRoot + '/references/publish/spec_check_report.md'
const normScript = 'skills/1-spec/2-spec-extract-skill/scripts/tool-sc-normalize-spec-ids.py'

const specDir = 'xtemp/' + module + '/1-spec'
const mechPath = specDir + '/runtime/spec_check/mechanical.md'
const reportPath = specDir + '/spec_check_report.md'

if (!module || !profile) {
  return { step: 'check', ok: false, problems: ['缺少 module / profile 参数，无法执行 check'] }
}

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.spec
// 父流程（00b）已准备时经 args.model + args.identitySynced 传入，此处不再调用（同时规避嵌套深度限制）
if (!MODEL || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'spec', existingModel: MODEL, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!MODEL) MODEL = (prep && prep.model) || 'biangfeng-gateway/deepseek-v4.1-flash-official'
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}

const fill = (template, values) =>
  template.replace(/\{([a-z_][a-z0-9_]*)\}/g, (m, key) => (values[key] !== undefined ? values[key] : m))

const REVIEWER_TMPL = [
  '你是 spec-reviewer 子 Agent，由 spec-clarify 第 3 步调用。',
  '',
  '【输入】',
  '- 需求目录：{spec_dir}',
  '- 报告骨架：{report_template_path}',
  '- 机械报告：{mechanical_path}',
  '- 模块：{module_name}',
  '- 方言：{profile_name}',
  '',
  '【输出】',
  '- {report_path}',
  '',
  '【执行】',
  '1. Read manifest，按 `files[].path` 顺序完整阅读全部原文；再 Read `runtime/responsibility_knowledge.json` 及其中列出的知识文件、机械报告与 8 份 `spec_*.md`。知识只用于核验功能点聚合和端侧分责，不得据此新增原子需求。',
  '2. 五项 P0 全部检查：结构、编号、来源真实性、跨类重复、原文可确定需求的完整覆盖；任一问题按报告骨架的最高严重度（红色高列）标记。',
  '3. 补充检查原子性、遗漏、分类边界、配置口径和规则冲突；检查每个功能点是否说明完整业务能力、整体目标和范围边界，是否只是分类标题或单条原子需求复述。原则上每个功能点至少关联 2 条原子需求；仅关联 1 条时，须确认原文确为不可再拆且具备独立业务价值。无法确定的问题保持最高严重度，不得臆断。',
  '4. 逐个功能点核验“服务端职责、客户端职责、协作边界”：职责必须覆盖其全部原子需求，服务端说明业务输入、权威校验/计算、状态与结果、异常处理，客户端说明输入采集、请求、展示反馈、错误与恢复，协作说明发起方、业务信息、权威方、返回结果、时序及失败/超时/重连；仅检查实际存在的维度，缺失或空泛描述按 P0 标记。',
  '5. 核验职责边界：客户端不得承担最终合法性、资格、计分或流程裁决；服务端权威结果与客户端展示必须闭环；某端不参与须写明原因。职责中出现类名、函数名、源码路径、表名、协议名、协议号、具体字段结构或中间件选型时按 P0 标记，交由后续架构/详设决定。',
  '6. 建立原文业务概念到语义维度的覆盖核对：逐项检查原文表格、清单和独立小节中的规则对象，确认其成立条件、配置输入、流程/操作、资格、计分支付和 UI 表现已按实际存在的维度落入对应 `spec_*.md`。术语在任一文件出现不等于全部维度已覆盖。',
  '7. 番型专项核对：枚举原文中的基础番型、特殊番型、叠加番型、叠加番型名，以及具有牌型或牌张判定条件的加倍项；逐项确认成立条件与互斥相容进入 `spec_fan.md`，开关进入 `spec_config.md`，倍数及计分影响进入 `spec_settle.md`。缺少原文具备的任一维度均按 P0 遗漏报告。',
  '8. 对每个跨类重复候选裁决原子需求的唯一主归属，同时确认删除重复不会造成原文遗漏；不得把同一业务术语的不同语义维度误判为重复。',
  '9. 在报告 §3.4 列出覆盖核对结果，在 §3.5 列出端侧职责结果；存在遗漏时必须逐项写明源文对象、缺失维度和目标 `spec_*.md`，不得仅给出抽象结论。',
  '10. 严格按报告骨架落盘，不自创结构。',
  '11. 完成后只打印：[完成] spec_check_report.md 已完成（高 N / 中 N / 低 N）',
  '',
  '【禁止】',
  '- 不改 spec_*.md / change.yaml；不写 phase。',
].join('\n')

const FIXER_TMPL = [
  '你是 spec-fixer 子 Agent，由 spec-clarify 第 3 步调用。',
  '',
  '【输入】',
  '- 需求目录：{spec_dir}',
  '- 机械报告：{mechanical_path}',
  '- 校验报告：{report_path}',
  '',
  '【执行】',
  '1. Read source_manifest.json、其列出的原文、上述报告与需要改的 `spec_*.md`。',
  '2. 只修订报告中可依据现有需求确定的「需改」项。',
  '3. 跨类重复按唯一主归属保留一份；迁移或删除时保持原文覆盖，并同步维护功能点关联和来源。',
  '4. 修复遗漏时按语义维度落盘：成立条件与互斥相容归 `fan`，开关与默认值归 `config`，倍数与计分影响归 `settle`；同一业务术语的不同语义维度不按跨类重复删除。',
  '5. 修复功能点时补齐“整体需求说明”和“范围与边界”，合并仅作分类标签或复述单条原子需求的功能点，并同步全部原子需求关联；不得为了满足关联数量臆造或错误合并需求。',
  '6. 修复端侧职责时，对照功能点全部原子需求补齐服务端的业务输入、权威处理、状态结果与异常处理，客户端的输入请求、展示反馈与恢复，以及协作的发起方、业务信息、权威方、结果、时序和失败处理；仅补原文可确定内容，不写类、函数、路径或具体协议。',
  '7. 客户端不得承担最终业务裁决；某端不参与时写明原因，不得用 `-`、“无”或空泛短语代替。',
  '8. 无法依据现有需求确定的项保持失败，不假装已修、不写 TBD。',
  '9. 完成后只打印：[完成] spec-fix 已完成',
  '',
  '【禁止】',
  '- 不发明需求；不改模板、规则、change.yaml；不写 phase；不改未点名的文件。',
].join('\n')

const ENV_PREFIX = '【运行环境】当前工作目录为仓库根，以下所有相对路径均相对仓库根解析。\n\n'

const reviewPrompt = ENV_PREFIX + fill(REVIEWER_TMPL, {
  spec_dir: specDir,
  report_template_path: reportTmpl,
  mechanical_path: mechPath,
  module_name: module,
  profile_name: profile,
  report_path: reportPath,
})

const fixPrompt = ENV_PREFIX + fill(FIXER_TMPL, {
  spec_dir: specDir,
  mechanical_path: mechPath,
  report_path: reportPath,
})

let round = 0
let ok = false
let blockers = ['尚未校验']

while (round < 3 && !ok) {
  round++

  phase('第 ' + round + ' 轮校验')

  if (round > 1) {
    const norm = await agent(
      '在仓库根运行：py -3 ' + normScript + ' --module ' + module + '（Windows PowerShell，退出码 0 为通过，脚本输出原文贴回）。返回 {ok, problems}。',
      {
        agentType: 'general',
        model: MODEL,
        label: 'check-normalize-' + round,
        timeoutMs: 600000,
        schema: {
          type: 'object',
          properties: { ok: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
          required: ['ok'],
        },
      }
    )
    if (!norm || !norm.ok) {
      return {
        step: 'check',
        ok: false,
        rounds: round,
        blockers: ['第 ' + round + ' 轮编号规范化失败：' + JSON.stringify(norm)],
      }
    }
  }

  const mech = await agent(
    '在仓库根执行 1-spec 机械检查（Windows PowerShell）：\n' +
    "1) $spec = Resolve-Path '" + specDir + "'；$mechDir = '" + specDir + "/runtime/spec_check'，不存在则 New-Item -ItemType Directory -Force 创建；\n" +
    '2) 运行 py -3 ' + mechScript + ' --module-dir $spec --output ($mechDir + "/mechanical.md")；退出码非 0 表示机械检查失败；\n' +
    '3) 无论退出码如何，用 Read 确认 ' + mechPath + ' 已生成且非空；未生成也视为失败；\n' +
    '4) 脚本输出原文贴回。\n' +
    '【返回】{failed, problems}：failed=退出码非 0 或报告未生成；problems=问题清单（无则空数组）。',
    {
      agentType: 'general',
      model: MODEL,
      label: 'check-mechanical-' + round,
      timeoutMs: 600000,
      schema: {
        type: 'object',
        properties: { failed: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
        required: ['failed'],
      },
    }
  )

  const review = await agent(reviewPrompt, {
    agentType: 'general',
    model: MODEL,
    label: 'check-review-' + round,
    timeoutMs: 3600000,
  })
  const reviewDone = !!(review && String(review).indexOf('[完成]') !== -1)

  const verdict = await agent(
    '只读判定需求校验报告（不修改任何文件）：\n' +
    'Read ' + reportPath + '，按以下规则判定：\n' +
    '1) exists：文件存在且非空；\n' +
    '2) p0_total：定位“## 1. 总览结论”表格的“合计”行，取该行从左到右第 1 个数字（最高严重度合计）；若该表缺失，则统计“## 2. 标红问题清单”的数据行数；两者都不可得时返回 -1；\n' +
    '3) pending_items：正文中以 | 或 - 或 * 起始且包含“待确认”“待定”“待答复”任一词的行，去重后原样返回（无则空数组）。\n' +
    '【返回】{exists, p0_total, pending_items}。',
    {
      agentType: 'explore',
      model: MODEL,
      label: 'check-verdict-' + round,
      timeoutMs: 600000,
      schema: {
        type: 'object',
        properties: {
          exists: { type: 'boolean' },
          p0_total: { type: 'number' },
          pending_items: { type: 'array', items: { type: 'string' } },
        },
        required: ['exists', 'p0_total'],
      },
    }
  )

  const bl = []
  if (!mech || mech.failed) {
    bl.push('机械检查未通过' + (mech && mech.problems && mech.problems.length ? '：' + mech.problems.join('; ') : ''))
  }
  if (!reviewDone) bl.push('spec-reviewer 未完成')
  if (!verdict) {
    bl.push('报告判定 agent 未返回')
  } else if (!verdict.exists) {
    bl.push('缺少 spec_check_report.md')
  } else {
    if (verdict.p0_total === -1) bl.push('无法解析报告最高严重度合计')
    else if (verdict.p0_total > 0) bl.push('报告含未清 P0 合计 ' + verdict.p0_total)
    if (verdict.pending_items && verdict.pending_items.length) {
      bl.push('报告含待确认/待定/待答复 ' + verdict.pending_items.length + ' 项')
    }
  }

  if (!bl.length) {
    ok = true
    blockers = []
    break
  }
  blockers = bl
  if (round === 3) break

  phase('第 ' + round + ' 轮修复')

  const fix = await agent(fixPrompt, {
    agentType: 'general',
    model: MODEL,
    label: 'check-fix-' + round,
    timeoutMs: 3600000,
  })
  if (!fix || String(fix).indexOf('[完成]') === -1) {
    blockers = blockers.concat(['spec-fixer 未完成，停止闭环'])
    break
  }
}

return {
  step: 'check',
  ok: ok,
  rounds: round,
  blockers: blockers,
  problems: ok ? [] : blockers,
}
