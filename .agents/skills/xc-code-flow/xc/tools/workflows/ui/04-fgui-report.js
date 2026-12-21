// 04-fgui-report.js
// 验收 04-fgui-build.js 各阶段产物，发现问题，生成 P0/P1/P2 修复报告
// 上游：04-fgui-build.js 产出的 fgui-build/ + autogen_fgui/ + M-client-ui.md
// 口径：以 spec_ui.md 和 08-UI交互.md 为准，逐阶段验收构建产物

export const meta = {
  name: 'fgui_build_report',
  description: '验收 FGUI 构建各阶段产物，生成 P0/P1/P2 修复报告',
  phases: [
    { title: 'Gather' },
    { title: 'Verify' },
    { title: 'CrossCheck' },
    { title: 'Report' }
  ]
}

const MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
const PROJECT_ROOT =
  (typeof args !== 'undefined' && args.projectRoot) ||
  process.env.XFLOW_PROJECT_ROOT ||
  process.cwd()

const DEFAULTS = {
  // 构建工作目录
  buildWorkDir: 'xc/tools/workflows/ui/output/fgui-build',
  // FGUI 临时工程
  autogenFgui: 'xc/tools/workflows/ui/output/autogen_fgui',
  // M-client-ui.md
  mClientUi: 'xc/tools/workflows/ui/output/M-client-ui.md',
  // spec_ui.md（只读参考）
  specUiPath: 'xc/tools/workflows/ui/output/spec_ui.md',
  // 正文文档（权威源）
  docPath: 'doc/卡五星麻将/08-UI交互.md',
  // 仓库外 FGUI 工程（对照参考）；为空则跳过对照
  fguiProjectPath:
    (typeof args !== 'undefined' && args.fguiProjectPath) ||
    process.env.XFLOW_FGUI_PROJECT ||
    '',
  // 输出
  outputPath: 'xc/tools/workflows/ui/output/fgui-build-report.md'
}

const opts = { ...DEFAULTS, ...args }
const FGUI_PROJECT = opts.fguiProjectPath
const fguiCrossCheckSection = FGUI_PROJECT
  ? `4. 与仓库外 FGUI 工程对照
   - Read ${FGUI_PROJECT}/08-UI交互-差异清单.md
   - 检查差异清单中是否有未关闭的差异项与本次构建产物相关
   - 未关闭差异 = P1`
  : `4. 未配置仓库外 FGUI 工程（fguiProjectPath），跳过该项。`
const fguiCrossCheckStep = FGUI_PROJECT
  ? `9. Read ${FGUI_PROJECT}/08-UI交互-差异清单.md（如存在）`
  : `9. 未配置仓库外 FGUI 工程（fguiProjectPath），跳过对照。`
const WORK = opts.buildWorkDir
const AUTOGEN = opts.autogenFgui
const COMPONENTS_DIR = `${AUTOGEN}/assets/AutoGen/components`
const OUTPUT = opts.outputPath

phase('Gather')

log(`构建工作目录: ${WORK}`)
log(`FGUI 工程: ${AUTOGEN}`)
log(`组件目录: ${COMPONENTS_DIR}`)
log(`输出位置: ${OUTPUT}`)

// 探针：验证构建产物存在性
const probe = await agent(
  `逐个检查以下路径在项目根 ${PROJECT_ROOT} 下是否存在，每行一个 "路径 | 存在|不存在"：
- ${WORK}/workspace.json
- ${WORK}/screen_constraints.md
- ${WORK}/dsl_tasks.json
- ${WORK}/review_result.json
- ${AUTOGEN}/Game42324.fairy
- ${AUTOGEN}/assets/AutoGen/package.xml
- ${AUTOGEN}/assets/AutoGen/components/DingQueUI.xml
- ${AUTOGEN}/assets/AutoGen/components/ExchangeCardsUI.xml
- ${AUTOGEN}/assets/AutoGen/components/MaiMaUI.xml
- ${AUTOGEN}/assets/AutoGen/components/MainTableUI.xml
- ${AUTOGEN}/assets/AutoGen/components/TingPaiUI.xml
- ${AUTOGEN}/assets/AutoGen/components/XuanKouPaiUI.xml
- ${AUTOGEN}/assets/AutoGen/components/XuanPiaoUI.xml
- ${opts.mClientUi}
- ${opts.specUiPath}
- ${opts.docPath}

最后用一行总结："可执行: 是" 或 "可执行: 否 缺失文件: ..."`,
  { label: '探针', model: MODEL }
)
log(probe)

phase('Verify')

// 逐阶段验收 agent：读取所有构建产物，按六个阶段逐项检查
const verifyResult = await agent(
  `你是 FGUI 构建验收 Agent，由 04-fgui-report.js 调用。

【身份】逐阶段验收 04-fgui-build.js 的构建产物，发现问题并按 P0/P1/P2 分级。

【输入路径】
- workspace.json: ${WORK}/workspace.json
- screen_constraints.md: ${WORK}/screen_constraints.md
- dsl_tasks.json: ${WORK}/dsl_tasks.json
- review_result.json: ${WORK}/review_result.json
- 组件目录: ${COMPONENTS_DIR}
- package.xml: ${AUTOGEN}/assets/AutoGen/package.xml
- M-client-ui.md: ${opts.mClientUi}
- spec_ui.md: ${opts.specUiPath}
- 正文文档: ${opts.docPath}
- ui_spec_*.json: ${WORK}/ui_spec_*.json
- dsl_*.json: ${WORK}/dsl_*.json

【验收维度与判定标准】

1. Prepare 完整性
   - workspace.json 存在、可解析 JSON、含 game_id/fgui_target_path/doc_spec/output_doc_ui_design 等关键字段
   - Game42324.fairy 存在
   - assets/AutoGen/ 目录存在
   - 缺失关键字段或文件 = P0

2. Scene 质量性
   - screen_constraints.md 存在、非空、无 ???/TBD/待确认 占位符
   - 场景数 >= 1
   - 每场景至少一个元素
   - 元素类型仅限 Text/Button/RichText/InputText
   - 元素名 KW_ 前缀
   - 参考分辨率 1334x750
   - 有占位符或场景数为 0 = P0；元素类型不合法或命名不规范 = P1
   - 来源仅标注「UI_Spec.json 模板基线」且 spec_ui.md 无对应场景 = P0（多生成无关场景）

3. Artifacts 一致性
   - ui_spec_*.json 数量与场景数一致
   - 每个 ui_spec 可解析 JSON
   - M-client-ui.md 存在、非空、有章节标题
   - 数量不一致或文件缺失 = P0；M-client-ui 格式问题 = P1

4. DSL 结构性
   - dsl_tasks.json 存在、可解析、task_count > 0
   - 每个场景有对应 dsl_*.json
   - 每个 DSL 含 name/size/children 三字段
   - children 每个节点含 kind/name/xy/size 四字段
   - component 节点的 ref 必须命中 available_refs 或为已知组件（BtnTemplate）
   - 子节点 name 在组件内唯一
   - 缺少 DSL 或缺少关键字段 = P0；ref 未命中或 name 重复 = P1

5. Build 正确性
   - 组件 XML 文件数与 DSL 数一致
   - review_result.json: ok=true, fail=0
   - 每个 XML 的组件名与 DSL name 一致
   - XML 子节点 name 属性与 ui_spec 元素名一致
   - package.xml 注册了所有生成的组件
   - review 失败或组件缺失 = P0；name 不匹配或 package.xml 未注册 = P1

6. PublishPrep 就绪性
   - 包结构 JSON 存在、可解析
   - 包名非空
   - 包结构缺失 = P1（不影响构建已完成，但影响发布）

【执行】
1. Read ${WORK}/workspace.json，检查字段完整性
2. Read ${WORK}/screen_constraints.md，检查场景约束质量
3. 列出 ${WORK}/ui_spec_*.json 文件，检查数量与场景一致性
4. Read ${opts.mClientUi} 前 50 行，检查文档结构
5. Read ${WORK}/dsl_tasks.json，检查 task_count 和 tasks 数组
6. 逐个 Read ${WORK}/dsl_*.json，检查 DSL 结构（name/size/children/kind/ref/唯一性）
7. Read ${WORK}/review_result.json，检查 ok/success/fail/failed_screens
8. 列出 ${COMPONENTS_DIR} 下的 XML 文件，检查数量与 DSL 一致
9. 逐个 Read 每个 XML 前 20 行，检查 name 属性与 DSL name 一致
10. Read ${AUTOGEN}/assets/AutoGen/package.xml，检查所有组件是否注册
11. 汇总所有发现的问题，按 P0/P1/P2 分级

【问题分级标准】
- P0 必修：文件缺失、构建失败、review 失败、关键字段缺失、场景数为 0
- P1 建议修：属性不匹配、命名不规范、格式问题、缺少注册、包结构缺失
- P2 可选：次要改进、优化建议、文档格式美化

【输出格式】
将验收报告写入 ${OUTPUT}，格式如下：

# FGUI 构建验收报告

> 构建工作目录: ${WORK}
> FGUI 工程: ${AUTOGEN}
> 验收时间: (当前北京时间)
> 口径: 以 spec_ui.md 和 08-UI交互.md 为准

## 验收总览

| 阶段 | 检查项数 | 通过 | P0 | P1 | P2 |
|---|---|---|---|---|---|
| Prepare | N | N | N | N | N |
| Scene | N | N | N | N | N |
| Artifacts | N | N | N | N | N |
| DSL | N | N | N | N | N |
| Build | N | N | N | N | N |
| PublishPrep | N | N | N | N | N |

## P0 必修
（逐条列出：编号 FB-NNN、阶段、问题描述、涉及文件、修复方向）

## P1 建议修
（逐条列出，同上格式）

## P2 可选
（逐条列出序号与一句话方向）

## 各阶段详细验收

### Prepare
（列出检查项与结果）

### Scene
（列出检查项与结果）

### Artifacts
（列出检查项与结果）

### DSL
（列出每个场景的 DSL 检查结果）

### Build
（列出每个组件的 XML 检查结果与 review 结果）

### PublishPrep
（列出包结构检查结果）

## 修复优先级建议
（按 P0 → P1 顺序列出执行步骤）

完成后只打印一行：[完成] fgui-build-report 已完成`,
  { agentType: 'general', label: 'build-verifier', model: MODEL, timeoutMs: 30 * 60 * 1000 }
)
log(verifyResult)

phase('CrossCheck')

// 交叉对照 agent：将构建产物与正文文档对照，发现遗漏或不一致
const crossCheckResult = await agent(
  `你是 FGUI 构建交叉对照 Agent，由 04-fgui-report.js 调用。

【任务】将 04-fgui-build.js 的构建产物与正文文档对照，发现遗漏或不一致，补充到验收报告中。

【输入】
- 正文文档（权威源）: ${opts.docPath}
- spec_ui.md: ${opts.specUiPath}
- 组件目录: ${COMPONENTS_DIR}
- M-client-ui.md: ${opts.mClientUi}
- 验收报告（已有）: ${OUTPUT}

【检查维度】

0. 模板基线场景拦截（硬检查）
   - Read ${WORK}/screen_constraints.md，提取场景清单表中每个场景的「来源」列
   - 来源仅标注「UI_Spec.json 模板基线」（不含 spec_ui.md）的场景 = P0（多生成无关场景）
   - 同时 Read ${opts.specUiPath}，确认该场景名是否在 spec_ui.md 中出现；若 spec_ui.md 无对应场景则确认 P0
   - 若来源标注「spec_ui.md+模板基线」或「spec_ui.md」则通过

1. 场景覆盖性
   - Read ${opts.docPath} 正文，提取所有 UI 章节涉及的界面/弹窗名称
   - 列出 ${COMPONENTS_DIR} 下已生成的组件 XML 文件名
   - 对比：正文要求但未生成的界面 = P0；正文未要求但多生成的 = P2

2. 元素覆盖性
   - Read ${opts.specUiPath}，提取每个场景的元素清单（KW_ 前缀的元素名）
   - 逐个 Read ${COMPONENTS_DIR} 下的 XML，提取 name 属性
   - 对比：spec 要求但 XML 中缺失的元素 = P1；XML 中有但 spec 未定义的 = P2

3. 属性一致性
   - 对照 spec_ui.md 中的元素属性（text 文案、fontSize 字号、color 颜色、xy 坐标、size 尺寸）
   - 与 XML 中的对应属性值比对
   - 文案不一致 = P0（如 TingPai 标题应为「请选择胡口」）
   - 坐标/尺寸偏差 = P1；字号/颜色偏差 = P1

${fguiCrossCheckSection}

【执行】
1. Read ${WORK}/screen_constraints.md，提取场景清单与来源列，执行维度 0 模板基线拦截
2. Read ${opts.docPath}，提取所有 UI 界面名称（如定缺界面、换牌界面、买马界面等）
3. 列出 ${COMPONENTS_DIR} 下的组件文件
4. 对比场景覆盖（维度 1）
5. Read ${opts.specUiPath}，提取每个场景元素清单
6. 逐个 Read 组件 XML，提取 name 属性列表
7. 对比元素覆盖（维度 2）
8. 抽查关键属性（文案、坐标、尺寸）（维度 3）
${fguiCrossCheckStep}
10. 将新发现的问题追加到 ${OUTPUT} 的对应 P0/P1/P2 节
11. 在报告末尾追加「## 交叉对照结果」章节，列出覆盖性和一致性检查结果

完成后只打印一行：[完成] 交叉对照已完成`,
  { agentType: 'general', label: 'cross-checker', model: MODEL, timeoutMs: 25 * 60 * 1000 }
)
log(crossCheckResult)

phase('Report')

// 统计 agent：读取最终报告，统计 P0/P1/P2 数量
const stats = await agent(
  `读取 ${OUTPUT}，统计以下字段并返回 JSON：
- p0Count: P0 必修条目数
- p1Count: P1 建议修条目数
- p2Count: P2 可选条目数
- stagesChecked: 验收的阶段数
- screensChecked: 检查的场景数
- componentsChecked: 检查的组件数
- crossCheckIssues: 交叉对照发现的新问题数
- outputPath: "${OUTPUT}"
- bytes: 文件字节数

只返回 JSON，不要额外说明。`,
  {
    label: '统计',
    model: MODEL,
    schema: {
      type: 'object',
      properties: {
        p0Count: { type: 'number' },
        p1Count: { type: 'number' },
        p2Count: { type: 'number' },
        stagesChecked: { type: 'number' },
        screensChecked: { type: 'number' },
        componentsChecked: { type: 'number' },
        crossCheckIssues: { type: 'number' },
        outputPath: { type: 'string' },
        bytes: { type: 'number' }
      },
      required: ['p0Count', 'p1Count', 'outputPath']
    }
  }
)

log(`FGUI 构建验收报告生成完成：${JSON.stringify(stats)}`)

return stats
