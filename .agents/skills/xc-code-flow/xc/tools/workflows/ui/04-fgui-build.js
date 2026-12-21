// 04-fgui-build.js
// 从 output/spec_ui.md 出发跑 FGUI 构建流水线，产出 M-client-ui / FGUI 工程 / 发布产物到 output/
// 参考 skills/fgui-design-detail
// fairygui_publish 为 MCP 工具，workflow 内无法调用，由主 Agent 在 workflow 返回后执行

export const meta = {
  name: 'fgui_build',
  description: '从 spec_ui.md 跑 FGUI 构建流水线，产出 M-client-ui / autogen_fgui / 发布产物到 output/',
  phases: [
    { title: 'Prepare' },
    { title: 'Scene' },
    { title: 'Artifacts' },
    { title: 'DSL' },
    { title: 'Build' },
    { title: 'PublishPrep' },
    { title: 'Report' }
  ]
}

const MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
const STRONG_MODEL = 'biangfeng-gateway/glm-5.2-high'
const PROJECT_ROOT =
  (typeof args !== 'undefined' && args.projectRoot) ||
  process.env.XFLOW_PROJECT_ROOT ||
  process.cwd()

const DEFAULTS = {
  outputDir: 'xc/tools/workflows/ui/output',
  specUiPath: 'xc/tools/workflows/ui/output/spec_ui.md',
  skillRoot: 'skills/fgui-design-detail',
  gameId: '42324',
  clientResId: '42324',
  gameName: '卡五星麻将',
  gameKey: 'kawuxing',
  screenFilter: [],
  model: MODEL,
  strongModel: STRONG_MODEL
}

// ── 展开路径 ──
const opts = { ...DEFAULTS, ...args }
const OUTPUT = opts.outputDir
const WORK = `${OUTPUT}/fgui-build`
const AUTOGEN = `${OUTPUT}/autogen_fgui`
const PUBLISHED = `${OUTPUT}/published`
const SCRIPTS = `${opts.skillRoot}/scripts`
const TEMPLATES = `${opts.skillRoot}/templates`
const EMPTYPROJ = `${TEMPLATES}/emptyproj`
const PUBLISH_TPL = `${opts.skillRoot}/references/publish/design-detail-pub-client-ui.md`
const SC_TPL = `${TEMPLATES}/screen_constraints.md`
const UI_BP = `${TEMPLATES}/UI_Spec.json`
const DSL_SCHEMA = `${TEMPLATES}/orch-build.schema.json`
const SCANNER = 'xc/tools/fgui/component-scanner.py'
const VALIDATE = `${SCRIPTS}/validate_contract.py`

// ── workspace.json 内容（所有路径相对项目根） ──
const WORKSPACE_JSON = {
  game_id: opts.gameId,
  client_res_id: opts.clientResId,
  game_name: opts.gameName,
  game_key: opts.gameKey.toLowerCase(),
  fgui_base_path: '',
  fgui_target_path: AUTOGEN,
  fgui_publish_output_path: PUBLISHED,
  fgui_empty_path: EMPTYPROJ,
  fgui_workpath_path: AUTOGEN,
  doc_base: 'doc/卡五星麻将/08-UI交互.md',
  doc_spec: opts.specUiPath,
  output_doc_ui_design: `${OUTPUT}/M-client-ui.md`,
  scanner_script: SCANNER,
  dsl_schema_rel: DSL_SCHEMA,
  ui_scene_blueprints: UI_BP,
  review_result_path: `${WORK}/review_result.json`,
  screen_filter: opts.screenFilter
}

// ═══════════════════════════════════════════════
phase('Prepare')

log(`输入 spec: ${opts.specUiPath}`)
log(`工作目录: ${WORK}`)
log(`FGUI 工程: ${AUTOGEN}`)
log(`发布目录: ${PUBLISHED}`)
log(`清理上次产物: ${WORK}, ${AUTOGEN}, ${PUBLISHED}, ${OUTPUT}/M-client-ui.md`)

// 探针：验证关键文件存在性
const probe = await agent(
  `逐个检查以下路径在项目根 ${PROJECT_ROOT} 下是否存在，每行一个 "路径 | 存在|不存在"：
- ${opts.specUiPath}
- ${EMPTYPROJ}
- ${PUBLISH_TPL}
- ${SC_TPL}
- ${UI_BP}
- ${DSL_SCHEMA}
- ${SCANNER}
- ${VALIDATE}

最后总结："可执行: 是" 或 "可执行: 否 缺失文件: ..."`,
  { label: '探针', model: opts.model }
)
log(probe)

// workspace-preparer：创建工作区 + workspace.json + 复制空工程
const prepareResult = await agent(
  `你是 FGUI 构建流水线的 workspace-preparer 子 Agent，由 04-fgui-build.js 调用。
参考 skills/fgui-design-detail/references/agents/workspace-preparer.md。

【任务】
0. 清理上次构建产物（如存在，不存在跳过不报错）：
   - 用 Remove-Item -Recurse -Force 删除目录：${WORK}、${AUTOGEN}、${PUBLISHED}
   - 用 Remove-Item -Force 删除文件：${OUTPUT}/M-client-ui.md
1. 创建目录 ${WORK}（含 agent_results 子目录）
2. 创建目录 ${AUTOGEN}
3. 创建目录 ${PUBLISHED}
4. 把以下 JSON 写入 ${WORK}/workspace.json（UTF-8 无 BOM）：

\`\`\`json
${JSON.stringify(WORKSPACE_JSON, null, 2)}
\`\`\`

5. 把空 FGUI 工程模板从 ${EMPTYPROJ} 完整复制到 ${AUTOGEN}
6. 复制后把 ${AUTOGEN}/emptyproj.fairy 重命名为 Game${opts.clientResId}.fairy
7. 验证以下文件存在：
   - ${WORK}/workspace.json
   - ${AUTOGEN}/Game${opts.clientResId}.fairy
   - ${AUTOGEN}/assets/（目录）
   - ${opts.specUiPath}

完成后只打印一行 JSON：
{"ok": true, "workspace_json_path": "${WORK}/workspace.json", "autogen_fgui": "${AUTOGEN}", "game_info": {"game_id": "${opts.gameId}", "game_name": "${opts.gameName}"}}`,
  { agentType: 'general', label: 'workspace-preparer', model: opts.model, timeoutMs: 10 * 60 * 1000 }
)
log(prepareResult)

// ═══════════════════════════════════════════════
phase('Scene')

// ui-scene-analyst：读 spec_ui.md 生成 screen_constraints.md
const sceneResult = await agent(
  `你是 ui-scene-analyst 子 Agent，由 04-fgui-build.js 调用。
参考 skills/fgui-design-detail/references/agents/ui-scene-analyst.md。

【身份】读取 spec_ui.md 场景清单，按 screen_filter 过滤，以 UI_Spec.json 为 geometry 参考，写入 screen_constraints.md。

【输入】
- 需求 spec: ${opts.specUiPath}
- UI 场景蓝图: ${UI_BP}
- 场景约束模板: ${SC_TPL}
- screen_filter: ${opts.screenFilter.length ? JSON.stringify(opts.screenFilter) : '(空, 从 spec_ui.md 自动推导)'}
- 工作目录: ${WORK}

【输出】
- ${WORK}/screen_constraints.md

【约束】
- 参考分辨率固定 1334x750，元素名使用 KW_ 前缀
- spec_ui.md 为唯一场景来源：只生成 spec_ui.md 中明确出现的场景
- UI_Spec 模板（${UI_BP}）为 geometry 参考库：spec_ui.md 中有同名校验时，用模板的已知坐标和尺寸；无则从 spec 描述推导
- spec_ui.md 未提及的模板场景跳过，不纳入场景清单
- screen_constraints.md 来源列只能标注 spec_ui.md 或 spec_ui.md+模板基线，禁止仅标注模板基线
- spec_ui.md 与模板均未出现的元素禁止臆造
- 元素类型仅限 Text、Button、RichText、InputText、List、Loader；行为/容器/装饰写入交互约束表
- 每个场景至少一个元素，screen 与元素名唯一，不得含 ???/TBD/待确认

【执行】
1. Read ${opts.specUiPath} 完整内容，提取场景清单
2. Read ${UI_BP} 了解各场景基线元素与 geometry（仅作参考）
3. Read ${SC_TPL} 了解输出格式骨架
4. 按 screen_filter 过滤场景（空则从 spec_ui.md 场景清单全量推导）
5. 按模板骨架填充：场景清单表 + 每场景的来源/参考分辨率/元素清单表/交互约束表
6. 自检产物存在、非空、无 ???/TBD/待确认占位

完成后只打印一行 JSON：
{"ok": true, "phase": "scene", "screen_constraints_path": "${WORK}/screen_constraints.md", "scene_count": <N>, "screens": [<screen_name>, ...]}`,
  { agentType: 'general', label: 'scene-analyst', model: opts.strongModel, timeoutMs: 20 * 60 * 1000 }
)
log(sceneResult)

// ═══════════════════════════════════════════════
phase('Artifacts')

// ui-artifact-builder：运行 gen_ui_spec.py + gen_m_client_ui.py
const artifactsResult = await agent(
  `你是 ui-artifact-builder 子 Agent，由 04-fgui-build.js 调用。
参考 skills/fgui-design-detail/references/agents/ui-artifact-builder.md。

【任务】依次运行两个 Python 脚本，生成 ui_spec_*.json 和 M-client-ui.md。

【前置】
- workspace.json: ${WORK}/workspace.json
- screen_constraints.md: ${WORK}/screen_constraints.md
- 脚本 import skill_config，需设 $Env:PYTHONPATH="${SCRIPTS}"

【步骤 1：gen_ui_spec.py】
运行命令（PowerShell）：
  $Env:PYTHONPATH="${SCRIPTS}"; py -3 "${SCRIPTS}/gen_ui_spec.py" "${WORK}/workspace.json"

- 脚本读 ${WORK}/screen_constraints.md，输出 ui_spec_*.json 到 ${WORK}/
- stdout 是 JSON（含 ok、scene_count、ui_spec_files），stderr 是日志
- 确认 stdout JSON 的 ok=true 且 scene_count > 0
- 如果失败（ok=false 或退出码非 0），停止并报告错误

【步骤 2：gen_m_client_ui.py】（仅当步骤 1 成功）
运行命令（PowerShell）：
  $Env:PYTHONPATH="${SCRIPTS}"; py -3 "${SCRIPTS}/gen_m_client_ui.py" "${WORK}/workspace.json" --project-root "${PROJECT_ROOT}"

- 脚本读 ${WORK}/ui_spec_*.json，输出 M-client-ui.md 到 ${OUTPUT}/M-client-ui.md
- 确认 stdout JSON 的 ok=true
- 如果失败，停止并报告错误

【注意】
- 先运行步骤 1 再运行步骤 2，不要并行
- 每步完成后解析 stdout JSON 确认 ok=true
- 失败时报告失败的 stage 和 reason

完成后打印一行 JSON：
{"ok": true, "phase": "artifacts", "ui_spec_count": <N>, "m_client_ui_path": "${OUTPUT}/M-client-ui.md", "scenes": [{"screen_name": "...", "element_count": <N>}]}`,
  { agentType: 'general', label: 'artifacts-builder', model: opts.model, timeoutMs: 10 * 60 * 1000 }
)
log(artifactsResult)

// ═══════════════════════════════════════════════
phase('DSL')

// fgui-component-publisher (mode=prepare)：运行 prepare_dsl_tasks.py
const dslPrepResult = await agent(
  `你是 fgui-component-publisher (mode=prepare) 子 Agent，由 04-fgui-build.js 调用。
参考 skills/fgui-design-detail/references/agents/fgui-component-publisher.md。

【任务】运行 prepare_dsl_tasks.py 生成 dsl_tasks.json。

【命令】
$Env:PYTHONPATH="${SCRIPTS}"; py -3 "${SCRIPTS}/prepare_dsl_tasks.py" "${WORK}/workspace.json" --project-root "${PROJECT_ROOT}"

- 脚本读 ${WORK}/ui_spec_*.json 和 ${AUTOGEN} 的组件清单
- 输出 ${WORK}/dsl_tasks.json
- stdout 是 JSON（含 ok、task_count、tasks）
- 确认 ok=true 且 task_count > 0

完成后打印一行 JSON：
{"ok": true, "phase": "dsl_prepare", "dsl_tasks_path": "${WORK}/dsl_tasks.json", "task_count": <N>, "screens": [<screen_name>, ...]}`,
  { agentType: 'general', label: 'dsl-prepare', model: opts.model, timeoutMs: 10 * 60 * 1000 }
)
log(dslPrepResult)

// 读取 dsl_tasks.json 获取 screen 清单
const screensData = await agent(
  `读取 ${WORK}/dsl_tasks.json，提取 tasks 数组中每个 task 的 screen_name 字段。
返回 JSON：{"screens": ["ScreenA", "ScreenB", ...]}
只返回 JSON，不要额外说明。`,
  {
    label: 'read-screens',
    model: opts.model,
    schema: {
      type: 'object',
      properties: {
        screens: { type: 'array', items: { type: 'string' } }
      },
      required: ['screens']
    }
  }
)

const screens = screensData.screens || []
log(`DSL 场景清单: ${JSON.stringify(screens)}`)

if (!screens.length) {
  log('无场景需构建 DSL，跳过 DSL/Build 阶段')
} else {
  // 并行 ui-dsl-builder：每个 screen 一个 Agent
  const dslResults = await parallel(
    screens.map(screen => async () => {
      return await agent(
        `你是 ui-dsl-builder 子 Agent，由 04-fgui-build.js 调用。
参考 skills/fgui-design-detail/references/agents/ui-dsl-builder.md。

【身份】读取 dsl_tasks.json 中 screen_name="${screen}" 的任务，生成 dsl_${screen}.json。

【输入】
- dsl_tasks.json: ${WORK}/dsl_tasks.json
- screen_name: ${screen}
- 工作目录: ${WORK}

【执行】
1. Read ${WORK}/dsl_tasks.json，在 tasks 数组中找到 screen_name="${screen}" 的 task
2. 按 task 的 system_message、user_message、available_refs、schema_kinds 生成 DSL JSON
3. DSL 必须含 name、size、children
4. 每个子节点含 kind、name、xy、size，名称在组件内唯一
5. component 节点的 ref 必须命中 available_refs 中的 resourceId
6. 严格按需求描述的坐标布局；需求只有文字描述时垂直居中排列，用 graph 占位背景
7. 不额外添加需求未描述的节点（背景/装饰等）
8. 写入 task.dsl_output_path 指定的路径（应为 ${WORK}/dsl_${screen}.json）

完成后打印一行 JSON：
{"ok": true, "phase": "dsl_build", "screen_name": "${screen}", "dsl_path": "${WORK}/dsl_${screen}.json", "element_count": <N>}`,
        { agentType: 'general', label: `dsl-${screen}`, model: opts.strongModel, timeoutMs: 15 * 60 * 1000 }
      )
    })
  )

  log(`DSL 构建完成: ${dslResults.length} 个场景`)

  // ═══════════════════════════════════════════════
  phase('Build')

  // fgui-component-publisher (mode=finalize stop_after=deploy)：build + review
  const buildResult = await agent(
    `你是 fgui-component-publisher (mode=finalize stop_after=deploy) 子 Agent，由 04-fgui-build.js 调用。
参考 skills/fgui-design-detail/references/agents/fgui-component-publisher.md。

【任务】依次运行 build_components.py 和 review_xml.py。

【步骤 1：build_components.py】
$Env:PYTHONPATH="${SCRIPTS}"; py -3 "${SCRIPTS}/build_components.py" "${WORK}/workspace.json" --project-root "${PROJECT_ROOT}"

- 脚本读 ${WORK}/dsl_*.json，生成组件 XML 到 ${AUTOGEN}/assets/AutoGen/components/
- 自动注册到 ${AUTOGEN}/assets/AutoGen/package.xml
- stdout 是 JSON（含 ok、total、success、fail、results）
- 确认 ok=true 且 fail=0
- 失败时停止，报告失败原因

【步骤 2：review_xml.py】（仅当步骤 1 成功）
$Env:PYTHONPATH="${SCRIPTS}"; py -3 "${SCRIPTS}/review_xml.py" "${WORK}/workspace.json" --project-root "${PROJECT_ROOT}"

- 脚本读 ${WORK}/ui_spec_*.json 和生成的 XML，校验 name/ref/size
- 结果写入 ${WORK}/review_result.json
- stdout 是 JSON（含 ok 或 failed_screens）
- 退出码 0 = 全通过，1 = 有缺失
- 如果有 failed_screens，报告但不修复（主 Agent 决定是否重试）

【注意】
- 先 build 再 review，不要并行
- 每步完成后解析 stdout JSON
- review 退出码 1 不算脚本崩溃，是校验未通过

完成后打印一行 JSON：
{"ok": true, "phase": "publish_finalize", "stop_after": "deploy", "build": {"ok": <bool>, "total": <N>, "success": <N>, "fail": <N>}, "review": {"ok": <bool>, "passed_screens": [...], "failed_screens": [...]}}`,
    { agentType: 'general', label: 'build-review', model: opts.model, timeoutMs: 15 * 60 * 1000 }
  )
  log(buildResult)
}

// ═══════════════════════════════════════════════
phase('PublishPrep')

// fgui-component-publisher (mode=read_structure)：读取包结构
const structResult = await agent(
  `你是 fgui-component-publisher (mode=read_structure) 子 Agent，由 04-fgui-build.js 调用。

【任务】运行 read_package_structure.py 读取 FGUI 工程包结构。

【命令】
$Env:PYTHONPATH="${SCRIPTS}"; py -3 "${SCRIPTS}/read_package_structure.py" "${PROJECT_ROOT}" --workspace "${WORK}/workspace.json"

- 脚本读 ${AUTOGEN}/assets/ 下各 package.xml
- 输出 ${WORK}/fgui_package_structure.json
- stdout 是 JSON（含 ok、packages、package_names、atlas_to_package）
- 确认 ok=true

完成后打印一行 JSON：
{"ok": true, "phase": "read_structure", "structure_path": "${WORK}/fgui_package_structure.json", "package_names": [...], "atlas_to_package": {...}}`,
  { agentType: 'general', label: 'read-structure', model: opts.model, timeoutMs: 10 * 60 * 1000 }
)
log(structResult)

// ═══════════════════════════════════════════════
phase('Report')

const summary = {
  workspaceJson: `${WORK}/workspace.json`,
  autogenFgui: AUTOGEN,
  publishedDir: PUBLISHED,
  mClientUi: `${OUTPUT}/M-client-ui.md`,
  screenConstraints: `${WORK}/screen_constraints.md`,
  dslTasks: `${WORK}/dsl_tasks.json`,
  fguiPackageStructure: `${WORK}/fgui_package_structure.json`,
  reviewResult: `${WORK}/review_result.json`,
  screens: screens,
  publishNote: 'FGUI 工程已就绪。主 Agent 需调用 fairygui_publish MCP 工具完成发布，再调 distribute_publish_output.py 按包名分发',
  publishArgs: {
    projectPath: `${PROJECT_ROOT}/${AUTOGEN}`,
    outputPath: `${PROJECT_ROOT}/${WORK}/fgui_publish_tmp`
  },
  distributeCommand: `$Env:PYTHONPATH="${SCRIPTS}"; py -3 "${SCRIPTS}/distribute_publish_output.py" "${WORK}/workspace.json" --project-root "${PROJECT_ROOT}"`
}

log(`FGUI 构建流水线完成`)
log(`FGUI 工程: ${summary.autogenFgui}`)
log(`M-client-ui: ${summary.mClientUi}`)
log(`待发布: 调用 fairygui_publish(projectPath="${summary.publishArgs.projectPath}", outputPath="${summary.publishArgs.outputPath}")`)

return summary
