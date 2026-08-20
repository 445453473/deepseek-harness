# 详细设计报告模板

> 通用模板（tools）；所有 profile 共享此格式。

---

## 设计基本信息

| 字段 | 值 |
|------|-----|
| 模块名 | `{module}` |
| Profile | `{profile}` |
| 设计阶段 | design-detail |
| lane | `{lane}` |
| 输出目录 | `.xflow/xc/xtemp/{module}/` |
| 设计时间 | `{design_date}` |
| 执行方式 | `{execution_mode}` |

---

## 文档导航

### 服务端详细设计
| doc_id | 输出文件 | 说明 | 状态 |
|--------|----------|------|------|
| `{doc_id}` | `design_server.md` | `{summary}` | `{status}` |

### 客户端详细设计（若本 lane 生成）
| doc_id | 输出文件 | 说明 | 状态 |
|--------|----------|------|------|
| `{doc_id}` | `design_client.md` | `{summary}` | `{status}` |

---

## 生成结果总览

| 项目 | 内容 |
|------|------|
| 实际生成文档数 | `{generated_doc_count}` |
| 实际生成文档列表 | `{generated_docs}` |
| 因依赖自动补齐的文档 | `{auto_included_docs}` |
| blocked 项数量 | `{blocked_count}` |
| 执行方式说明 | `{execution_mode_detail}` |

---

## 设计依据

| 文档名 | 路径 | 作用 |
|--------|------|------|
| 公共契约 | `.xflow/xc/xtemp/{module}/hld.md` | 契约事实源（含冻结表） |
| 需求 | `.xflow/xc/xtemp/{module}/spec_*.md` | 需求事实源 |
| 协议 | `.xflow/xc/xtemp/{module}/protocol/*.proto` | 作者态 PB |

---

## blocked 项汇总

| doc_id | 输出文件 | blocked 原因 | 影响范围 |
|--------|----------|------|------|
| `{doc_id}` | `{output}` | `{blocked_reason}` | `{impact}` |

> 若无 blocked 项，填写"无"。

---

## 规范自检结果

| 检查项 | 结果 | 说明 |
|--------|------|------|
| 所有选中文档已生成 | `{pass_or_fail}` | `{remark}` |
| 无残留模板占位符 | `{pass_or_fail}` | `{remark}` |
| hld 冻结表已消费 | `{pass_or_fail}` | `{remark}` |
| check_design_md --lane | `{pass_or_fail}` | `{remark}` |

---

## 下一步建议

- 审查 `design_server.md` 后执行 `5-task --module {module} --lane server`
