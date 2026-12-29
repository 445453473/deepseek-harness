---
name: git-commit-skill
description: 'Execute git commit with conventional commit message analysis, intelligent staging, and message generation. Use when user asks to commit changes, create a git commit, or mentions "/commit". Supports: (1) Auto-detecting type and scope from changes, (2) Generating conventional commit messages from diff, (3) Interactive commit with optional type/scope/description overrides, (4) Intelligent file staging for logical grouping'
license: MIT
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# Git Commit with Conventional Commits

## Overview

Create standardized, semantic git commits using the Conventional Commits specification. Analyze the actual diff to determine appropriate type, scope, and message.

## Commit Message Language

**All commit messages MUST be written in Chinese (中文).** Type keywords remain in English (conventional commits standard), but `<description>`, body, and footer are all in Chinese.

## Conventional Commit Format

```
<type>[optional scope]: <中文描述>

[可选正文，中文]

[可选页脚，中文]
```

## Commit Types

| Type       | 用途说明                       |
| ---------- | ------------------------------ |
| `feat`     | 新功能                         |
| `fix`      | Bug 修复                       |
| `docs`     | 仅文档变更                     |
| `style`    | 格式/风格调整（不影响逻辑）     |
| `refactor` | 代码重构（非功能/非修复）       |
| `perf`     | 性能优化                       |
| `test`     | 新增或更新测试                 |
| `build`    | 构建系统/依赖变更               |
| `ci`       | CI/配置变更                    |
| `chore`    | 维护/杂项                      |
| `revert`   | 回滚提交                       |

## Breaking Changes

```
# 感叹号标记破坏性变更
feat!: 移除已废弃的接口

# BREAKING CHANGE 页脚
feat(api): 支持配置继承

BREAKING CHANGE: `extends` 字段行为已变更，旧配置需迁移
```

## Workflow

### 1. Analyze Diff

```bash
# If files are staged, use staged diff
git diff --staged

# If nothing staged, use working tree diff
git diff

# Also check status
git status --porcelain
```

### 2. Stage Files (if needed)

If nothing is staged or you want to group changes differently:

```bash
# Stage specific files
git add path/to/file1 path/to/file2

# Stage by pattern
git add *.test.*
git add src/components/*

# Interactive staging
git add -p
```

**Never commit secrets** (.env, credentials.json, private keys).

### 3. Generate Commit Message

Analyze the diff to determine:

- **Type**: What kind of change? (English keyword, see table above)
- **Scope**: What area/module is affected? (English or 中文 module name)
- **Description (中文)**: 用中文一句话概括变更内容，动词开头，不超过 50 个汉字

**Examples:**
```
feat(skill): 新增 xc-game-tech-doc 技能，支持游戏技术文档自动生成
fix(feishu): 修复飞书上传时 token 过期导致的失败问题
docs(readme): 更新技能功能清单，补充回流需求标准化说明
refactor(doc-utils): 重构批次合并脚本，提升大文档处理性能
```

### 4. Execute Commit

```bash
# Single line
git commit -m "<type>[scope]: <中文描述>"

# Multi-line with body/footer
git commit -m "$(cat <<'EOF'
<type>[scope]: <中文描述>

<可选正文，中文说明变更原因或背景>

<可选页脚，如"关联 #123"或"BREAKING CHANGE: ...">
EOF
)"
```

## Best Practices

- 每次提交只包含一个逻辑变更
- 描述用动词开头：「新增」「修复」「重构」「更新」「移除」「优化」
- 描述不超过 50 个汉字
- 关联 issue 写在页脚：`关联 #123`、`修复 #456`

## Git Safety Protocol

- NEVER update git config
- NEVER run destructive commands (--force, hard reset) without explicit request
- NEVER skip hooks (--no-verify) unless user asks
- NEVER force push to main/master
- If commit fails due to hooks, fix and create NEW commit (don't amend)
