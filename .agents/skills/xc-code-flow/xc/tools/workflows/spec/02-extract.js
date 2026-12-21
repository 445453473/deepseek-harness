// 1-spec 第 2 步子 workflow：8 类两轮并行提取（首轮 spec-extractor + 第二轮 spec-detail-completer）
// 由 00b-spec-clarify-parallel-lanes.js 经 workflow() 原语直接调用
// 编排语义转录自 skills/1-spec-clarify/spec-clarify-skill/scripts/run_spec_clarify.py
// Prompt 模板转录自 skills/1-spec/2-spec-extract-skill/agents/ 下两个 Agent 定义

export const meta = {
  name: 'spec_extract',
  description: '1-spec 第 2 步：两轮 8 类并行提取结构化需求，编号规范化并闸门校验',
}

const module = (args && args.module) || ''
const profile = (args && args.profile) || ''
const docDir = (args && args.docDir) || ''
let MODEL = (args && args.model) || ''

const skillRoot = 'skills/1-spec/2-spec-extract-skill'
const extractYaml = skillRoot + '/references/yaml/extract.yaml'
const normScript = skillRoot + '/scripts/tool-sc-normalize-spec-ids.py'
const outDir = 'xtemp/' + module + '/1-spec'
const fpDir = outDir + '/runtime/extract_first_pass'
const kManifestPath = outDir + '/runtime/responsibility_knowledge.json'

if (!module || !profile || !docDir) {
  return { step: 'extract', ok: false, problems: ['缺少 module / profile / docDir 参数，无法执行 extract'] }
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

const doneMark = (r) => !!r && String(r).indexOf('[完成] spec-') !== -1

const EXTRACTOR_TMPL = [
  '你是 spec-extractor 子 Agent。',
  '',
  '【身份】type={type} ({n}/{total})',
  '',
  '【输入】',
  '- input_files：',
  '  - {input_files}',
  '- extract：{extract_template_path}',
  '- publish：{publish_template_path}',
  '- rules：{rules_path}',
  '',
  '【输出】',
  '- {output_path}',
  '',
  '【执行】',
  '1. 先 Read `source_manifest.json`，严格按 `files[].path` 顺序逐个 Read 并完整阅读全部 Markdown；不得以搜索、摘要或抽样代替。',
  '2. 完整 Read input_files 中明确列出的功能点与端侧分责知识，再 Read extract、publish、rules；知识只用于稳定功能点聚合和端侧分责，原文决定需求事实。按唯一主归属和类别边界提取；唯一主归属约束原子需求，不约束业务术语，同一术语的不同语义维度须分别归入对应类别。',
  '3. 依据原文提取原子需求，结合功能点知识形成完整业务能力级功能点；按 publish 完整填写两层表。功能点必须填写“整体需求说明”“范围与边界”“服务端职责”“客户端职责”“协作边界”，不得使用分类标题或某条原子需求的改写充当功能点。',
  '4. 首轮基于原文和本功能点原子需求给出端侧职责草案：服务端写业务输入、权威处理、状态与结果、异常处理；客户端写输入采集、请求、展示反馈、异常与恢复；协作写发起方、业务信息、裁决方、返回结果、时序及失败/重连。只写实际存在的维度，不得用空泛短语凑数，不得提前设计类、函数、路径或具体协议。',
  '5. 功能点临时 ID 按表序使用 {feature_id_auto_1}、{feature_id_auto_2}；原子需求编号逐字使用 {id_auto}。原子需求的功能点 ID 必须复用所属功能点的临时 ID。',
  '6. 每条原子需求必须填写“功能点 ID”“来源文件”“来源定位”“原文摘录”，来源文件逐字使用 manifest 的 `files[].path`。',
  '7. 用数据行替换 `<!-- FEATURE-POINTS -->`、`<!-- ATOMIC-ITEMS -->`；UI 同时替换布局占位。类别为空时保留空表、移除数据占位，并在原子需求表前写 `> 本类无需求。`。',
  '8. 完成后只打印：[完成] spec-{type} 已完成 ({n}/{total})。',
  '',
  '【禁止】',
  '- 不漏读、不改变 manifest 顺序；不改其他 spec 文件；不写跨类编号引用；不自行生成最终序号。',
  '- 知识库不能作为原子需求来源；禁止按知识库补出原文没有的玩法、条件、异常或数据。',
].join('\n')

const COMPLETER_TMPL = [
  '你是 spec-detail-completer 子 Agent。',
  '',
  '【身份】type={type} ({n}/{total})',
  '',
  '【输入】',
  '- input_files：',
  '  - {input_files}',
  '- 全部首轮产物：{all_spec_paths}',
  '- 功能点与端侧分责知识（来自本模块 input_files）：',
  '  - {knowledge_files}',
  '- 知识记录：{knowledge_manifest_path}',
  '- extract：{extract_template_path}',
  '- publish：{publish_template_path}',
  '- rules：{rules_path}',
  '',
  '【输出】',
  '- {output_path}',
  '',
  '【执行】',
  '1. 先 Read `source_manifest.json`，严格按 `files[].path` 顺序逐个 Read 并完整阅读全部 Markdown；不得以搜索、摘要或抽样代替。',
  '2. Read 全部首轮 `spec_*.md`、明确列出的全部知识文件、知识记录、extract、publish、rules；禁止自行搜索或扩展知识路径。其他类别产物只用于识别已覆盖维度和分类边界，只写本类别输出。',
  '3. 以原文中的表格行、清单项、独立小节、条件分支、例外、互斥、默认值和边界场景为核对单位，逐项建立“原文约束 → 已有原子需求”映射；术语在任一文件出现不等于各语义维度均已覆盖。',
  '4. 复核功能点是否表达完整业务能力：名称不是分类标题，“整体需求说明”包含整体目标与结果，“范围与边界”明确包含、排除及相邻类别分工；修正仅作分组标签或复述单条原子需求的功能点。',
  '5. 先用功能点知识复核聚合边界，再逐个功能点细化端侧职责：服务端覆盖业务输入、权威校验/计算、状态推进/持久化、结果输出、异常处理；客户端覆盖输入采集、请求发起、状态展示、交互反馈、错误提示、断线恢复；协作边界覆盖发起方、业务信息、权威方、结果接收方、先后顺序、失败/超时/重连。只写该功能点实际存在的维度，某端不参与时写明原因。',
  '6. 对照该功能点的全部原子需求检查职责闭环：每项需由服务端或客户端承接，跨端项必须在协作边界说明交互方向和权威归属。删除“处理逻辑”“同步数据”“负责展示”等无法指导拆分的空泛表述；禁止补写原文无法支持的业务要求，也禁止写类名、函数名、路径、协议名、协议号或具体字段结构。',
  '7. 保留已有且有原文依据的原子需求及其顺序；补入遗漏的功能点和原子需求，并将无法独立验证的过粗条目收窄后追加细分条目。不得仅改写措辞、重复已有约束或凭常识扩写。',
  '8. 唯一主归属约束原子需求，不约束业务术语。同一术语的不同语义维度按 rules 分别归类；本类别应有的维度不得因其他 `spec_*.md` 已出现该术语而省略。',
  '9. 每条新增或拆分后的原子需求必须填写“功能点 ID”“来源文件”“来源定位”“原文摘录”；来源文件逐字使用 manifest 的 `files[].path`，摘录必须是足以核验的连续原文。',
  '10. 已有功能点与原子需求 ID 及行顺序保持原值；新增功能点和原子需求分别追加在对应表末尾，新增功能点依次使用 {feature_id_auto_1}、{feature_id_auto_2} 并继续递增，新增原子需求统一使用 {id_auto}。完成后重写完整的 {output_path}。',
  '11. 完成后只打印：[完成] spec-{type} 深度补全已完成 ({n}/{total})。',
  '',
  '【禁止】',
  '- 不漏读、不改变 manifest 顺序；不改其他 spec 文件；不写跨类编号引用；不删除有原文依据且分类正确的已有需求；不自行生成最终序号。',
  '- 知识库只用于功能点聚合和端侧分责，不能作为原子需求来源；与原文冲突时以原文为准，禁止按知识库补出原文没有的玩法、条件、异常或数据。',
].join('\n')

const ENV_PREFIX = '【运行环境】当前工作目录为仓库根，以下所有相对路径均相对仓库根解析。\n\n'

const extractOpts = (label) => ({
  agentType: 'general',
  model: MODEL,
  label: label,
  timeoutMs: 3600000,
})

setConcurrency(8)

phase('读配置')

const cfg = await agent(
  '读取并展开 2-spec-extract 配置（只读，不写任何文件）：\n' +
  '1) Read ' + extractYaml + '，取 modules[] 数组；\n' +
  '2) 展开替换规则：<module> 替换为 ' + module + '，<profile> 替换为 ' + profile + '，<doc_dir> 替换为 ' + docDir + '；\n' +
  '3) 每项 input_files 逐条展开：非通配路径原样返回；含 * 通配的用 Glob 工具（path 参数为展开后的目录、pattern 为文件名模式）展开为具体文件路径列表按字母序返回，无匹配时把该模式记入 problems；\n' +
  '4) extract / publish / rules 三个字段的值前面拼接 ' + skillRoot + '/ 返回仓库根相对路径；\n' +
  '5) type / prefix / output 原样返回；modules 顺序与 yaml 保持一致。\n' +
  '【返回】{modules, problems}：modules 每项含 type、prefix、input_files、extract、publish、rules、output。',
  {
    agentType: 'explore',
    model: MODEL,
    label: 'read-extract-yaml',
    timeoutMs: 600000,
    schema: {
      type: 'object',
      properties: {
        modules: {
          type: 'array',
          items: {
            type: 'object',
            properties: {
              type: { type: 'string' },
              prefix: { type: 'string' },
              input_files: { type: 'array', items: { type: 'string' } },
              extract: { type: 'string' },
              publish: { type: 'string' },
              rules: { type: 'string' },
              output: { type: 'string' },
            },
            required: ['type', 'prefix', 'input_files', 'output'],
          },
        },
        problems: { type: 'array', items: { type: 'string' } },
      },
      required: ['modules'],
    },
  }
)

if (!cfg || !cfg.modules || !cfg.modules.length) {
  return { step: 'extract', ok: false, problems: ['读取 extract.yaml 展开配置失败（agent 未返回或 modules 为空）'] }
}

const modules = cfg.modules
const specFiles = modules.map(m => m.output)
const problems = (cfg.problems || []).slice()

phase('首轮并行提取')

const firstPrompts = modules.map((m, i) => ENV_PREFIX + fill(EXTRACTOR_TMPL, {
  type: m.type,
  n: String(i + 1),
  total: String(modules.length),
  input_files: m.input_files.join('\n  - '),
  extract_template_path: m.extract,
  publish_template_path: m.publish,
  rules_path: m.rules,
  output_path: outDir + '/' + m.output,
  id_auto: '`' + m.prefix + '-AUTO`',
  feature_id_auto_1: '`FP-' + m.prefix + '-AUTO-1`',
  feature_id_auto_2: '`FP-' + m.prefix + '-AUTO-2`',
}))

const first = await parallel(
  modules.map((m, i) => () => agent(firstPrompts[i], extractOpts('extract-' + m.type)))
)

const firstFailed = modules
  .map((m, i) => (doneMark(first[i]) ? null : '首轮 extract-' + m.type + ' 未完成'))
  .filter(Boolean)
if (firstFailed.length) {
  return { step: 'extract', ok: false, problems: problems.concat(firstFailed) }
}

phase('首轮编号规范化')

const norm1 = await agent(
  '在仓库根运行：py -3 ' + normScript + ' --module ' + module + '（Windows PowerShell，退出码 0 为通过，脚本输出原文贴回）。返回 {ok, problems}。',
  {
    agentType: 'general',
    model: MODEL,
    label: 'normalize-1',
    timeoutMs: 600000,
    schema: {
      type: 'object',
      properties: { ok: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
      required: ['ok'],
    },
  }
)
if (!norm1 || !norm1.ok) {
  return { step: 'extract', ok: false, problems: problems.concat(['首轮编号规范化失败：' + JSON.stringify(norm1)]) }
}

phase('首轮闸门与快照')

const snap = await agent(
  '对 module=' + module + ' 执行 2-spec-extract 首轮收口（基准目录 ' + outDir + '）：\n' +
  '1) 产物闸门：以下文件全部存在、非空；内容不含 {{ 与 TBD（“> 本类无需求。”标记的空类合法）：' + specFiles.join('、') + '；\n' +
  '2) 快照：确保 ' + fpDir + ' 目录存在（New-Item -ItemType Directory -Force），把上述八份文件用 Copy-Item -Force 复制进去（同名覆盖）；\n' +
  '3) 知识记录生成：\n' +
  '   a. Read ' + extractYaml + '，收集全部 modules[].input_files 中路径含 /knowledge/frameworks/shared/ 的条目，<profile> 替换为 ' + profile + ' 后按出现顺序去重；\n' +
  '   b. 对每个文件用 PowerShell Get-FileHash -Algorithm SHA256 计算哈希（取小写十六进制字符串）；任一文件不存在则 ok=false 并把缺失路径写入 problems；\n' +
  '   c. Read 其中文件名以 spec-index.md 结尾的文件，用正则 提取“版本：”后反引号内的版本号（提取不到记 "unknown"）；\n' +
  '   d. 用 Write 工具把 JSON 写入 ' + kManifestPath + '（UTF-8 无 BOM，结构 {"profile": "<profile>", "version": "<version>", "files": [{"path": "<仓库根相对路径>", "sha256": "<哈希>"}]}，缩进 2 空格）；\n' +
  '4) 快照后用 Get-ChildItem ' + fpDir + ' 确认八份文件齐。\n' +
  '【返回】{ok, problems, version, knowledge_count}。',
  {
    agentType: 'general',
    model: MODEL,
    label: 'gate-snapshot',
    timeoutMs: 900000,
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        problems: { type: 'array', items: { type: 'string' } },
        version: { type: 'string' },
        knowledge_count: { type: 'number' },
      },
      required: ['ok'],
    },
  }
)
if (!snap || !snap.ok) {
  return { step: 'extract', ok: false, problems: problems.concat((snap && snap.problems) || ['首轮闸门/快照 agent 未返回']) }
}

phase('第二轮并行补全')

const knowledgeOf = (m) => m.input_files.filter(f => f.indexOf('/knowledge/frameworks/shared/') !== -1)

const secondPrompts = modules.map((m, i) => ENV_PREFIX + fill(COMPLETER_TMPL, {
  type: m.type,
  n: String(i + 1),
  total: String(modules.length),
  input_files: m.input_files.join('\n  - '),
  all_spec_paths: modules.map(x => fpDir + '/' + x.output).join('、'),
  knowledge_files: knowledgeOf(m).join('\n  - '),
  knowledge_manifest_path: kManifestPath,
  extract_template_path: m.extract,
  publish_template_path: m.publish,
  rules_path: m.rules,
  output_path: outDir + '/' + m.output,
  id_auto: '`' + m.prefix + '-AUTO`',
  feature_id_auto_1: '`FP-' + m.prefix + '-AUTO-1`',
  feature_id_auto_2: '`FP-' + m.prefix + '-AUTO-2`',
}))

const second = await parallel(
  modules.map((m, i) => () => agent(secondPrompts[i], extractOpts('complete-' + m.type)))
)

const secondFailed = modules
  .map((m, i) => (doneMark(second[i]) ? null : '第二轮 complete-' + m.type + ' 未完成'))
  .filter(Boolean)
if (secondFailed.length) {
  return { step: 'extract', ok: false, problems: problems.concat(secondFailed) }
}

phase('第二轮编号规范化与终闸门')

const norm2 = await agent(
  '对 module=' + module + ' 执行编号规范化与终闸门：\n' +
  '1) 在仓库根运行 py -3 ' + normScript + ' --module ' + module + '（退出码 0 为通过，输出原文贴回）；\n' +
  '2) 终闸门（基准目录 ' + outDir + '）：以下文件全部存在、非空、内容不含 {{ 与 TBD（“> 本类无需求。”标记不算占位）：' + specFiles.join('、') + '；\n' +
  '3) ' + kManifestPath + ' 存在、非空、可解析 JSON 且 files 数组非空；' + fpDir + ' 下八份快照存在。\n' +
  '【返回】{ok, problems}。',
  {
    agentType: 'general',
    model: MODEL,
    label: 'normalize-2-gate',
    timeoutMs: 900000,
    schema: {
      type: 'object',
      properties: { ok: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
      required: ['ok'],
    },
  }
)

const finalOk = !!(norm2 && norm2.ok)
return {
  step: 'extract',
  ok: finalOk,
  problems: finalOk ? problems : problems.concat((norm2 && norm2.problems) || ['第二轮编号规范化/终闸门 agent 未返回']),
  knowledge_version: snap.version,
  knowledge_count: snap.knowledge_count,
}
