/**
 * Verify a single SKILL.md file for format, structure, and semantic quality.
 *
 * Hard checks (errors) enforce the DSH skill contract:
 *   - Frontmatter format: YAML object with `---` delimiters
 *   - Required fields: `name` (kebab-case), `description` (non-empty)
 *   - Optional fields: `disable-model-invocation`, `user-invocable` (boolean),
 *     `whenToUse` (string)
 *   - No legacy camelCase fields (`disableModelInvocation`, `modelInvocable`, `userInvocable`)
 *   - Body must be non-empty
 *
 * Soft checks (warnings) flag semantic quality issues:
 *   - Description phrasing ("use when" pattern)
 *   - Body structure (headings, scope statement)
 *   - Anti-patterns (CoT leakage, length)
 *
 * @module scripts/verify-skill-file
 */

import { existsSync, readFileSync } from 'node:fs'
import { basename, dirname, resolve } from 'node:path'
import { load } from 'js-yaml'

// ─── Types ─────────────────────────────────────────────────────────────────

export interface SkillFileDiagnostic {
  /** Severity: error (blocks loading) or warning (quality issue). */
  readonly severity: 'error' | 'warning'
  /** Machine-readable rule identifier. */
  readonly rule: string
  /** Human-readable explanation. */
  readonly message: string
  /** Optional 1-based line number in the source file. */
  readonly line?: number
}

// ─── Constants ──────────────────────────────────────────────────────────────

const SKILL_NAME_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/
const LEGACY_FIELDS: Record<string, string> = {
  disableModelInvocation: 'disable-model-invocation',
  modelInvocable: 'disable-model-invocation',
  userInvocable: 'user-invocable',
}
const COT_LEAKAGE_PATTERNS = [
  /\ba later PR in this stack\b/i,
  /\bthis PR adds?\b/i,
  /\bthe previous commit\b/i,
  /\bused to\b/i,
  /\bno longer\b/i,
  /\bthe old\s+\w+\b/i,
  /\brejected in review\b/i,
  /\b(today|now)\s+.*\b(was|used to|previously)\b/i,
  /\b(decision\s+\d+|audit\s+\w+)\b/i,
]

// ─── Public API ─────────────────────────────────────────────────────────────

/**
 * Verify a single SKILL.md file against DSH skill quality standards.
 * @param filePath - absolute or relative path to a SKILL.md file.
 * @returns a sorted list of diagnostics; an empty array means the file is clean.
 */
export function verifySkillFile(filePath: string): SkillFileDiagnostic[] {
  const diagnostics: SkillFileDiagnostic[] = []
  const resolved = resolve(filePath)

  // 1. File existence
  if (!existsSync(resolved)) {
    diagnostics.push({
      severity: 'error',
      rule: 'file-not-found',
      message: `File not found: ${resolved}`,
    })
    return diagnostics
  }

  // 2. File extension
  if (!resolved.endsWith('.md') && !resolved.endsWith('.markdown')) {
    diagnostics.push({
      severity: 'warning',
      rule: 'file-extension',
      message: 'Skill file should have a .md extension',
    })
  }

  const raw = readFileSync(resolved, 'utf8')

  // 3. Empty file
  if (raw.trim().length === 0) {
    diagnostics.push({
      severity: 'error',
      rule: 'empty-file',
      message: 'Skill file is empty',
    })
    return diagnostics
  }

  // ── Frontmatter checks ──────────────────────────────────────────────────

  const lines = raw.split('\n')
  const firstLine = lines[0]?.replace(/\r$/, '') ?? ''

  if (firstLine !== '---') {
    diagnostics.push({
      severity: 'error',
      rule: 'frontmatter-missing',
      message: 'SKILL.md must start with YAML frontmatter (---)',
      line: 1,
    })
    return diagnostics
  }

  const closingLine = findClosingFrontmatterLine(lines)
  if (closingLine === undefined) {
    diagnostics.push({
      severity: 'error',
      rule: 'frontmatter-unclosed',
      message: 'YAML frontmatter --- delimiter is not closed',
      line: 1,
    })
    return diagnostics
  }

  const yamlBlock = lines.slice(1, closingLine).join('\n')
  let parsed: unknown
  try {
    parsed = load(yamlBlock)
  } catch (error) {
    diagnostics.push({
      severity: 'error',
      rule: 'frontmatter-yaml',
      message: `Invalid YAML frontmatter: ${error instanceof Error ? error.message : String(error)}`,
      line: 1,
    })
    return diagnostics
  }

  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    diagnostics.push({
      severity: 'error',
      rule: 'frontmatter-not-object',
      message: 'YAML frontmatter must be a mapping (object), not a list or scalar',
      line: 1,
    })
    return diagnostics
  }

  const data = parsed as Record<string, unknown>

  // ── Field checks ────────────────────────────────────────────────────────

  // Legacy field names
  for (const [legacy, canonical] of Object.entries(LEGACY_FIELDS)) {
    if (Object.hasOwn(data, legacy)) {
      diagnostics.push(
        diagnostic(
          'error',
          'legacy-field',
          `Frontmatter field "${legacy}" is unsupported; use "${canonical}" instead`,
          findFieldLine(yamlBlock, legacy),
        ),
      )
    }
  }

  // name
  checkField(data, 'name', 'string', diagnostics, 'frontmatter-name')
  const name = data.name
  if (typeof name === 'string' && name.length > 0) {
    if (!SKILL_NAME_RE.test(name)) {
      diagnostics.push(
        diagnostic(
          'error',
          'name-kebab-case',
          `Skill name "${name}" must be kebab-case (^[a-z0-9]+(?:-[a-z0-9]+)*$)`,
          findFieldLine(yamlBlock, 'name'),
        ),
      )
    }

    // Check that name matches the file name (if applicable)
    const fileName = basename(resolved).replace(/\.(md|markdown)$/i, '')
    const parentDir = basename(dirname(resolved))
    // If file is SKILL.md in a directory, directory name should match the skill name
    if (fileName.toLowerCase() === 'skill' && parentDir.toLowerCase() !== 'skills') {
      if (parentDir !== name) {
        diagnostics.push({
          severity: 'warning',
          rule: 'name-directory-mismatch',
          message: `Skill name "${name}" does not match parent directory name "${parentDir}"`,
        })
      }
    }
  }

  // description
  checkField(data, 'description', 'string', diagnostics, 'frontmatter-description')
  const description = data.description
  if (typeof description === 'string' && description.length > 0) {
    if (description.length < 15) {
      diagnostics.push(
        diagnostic(
          'warning',
          'description-too-short',
          `Description is very short (${description.length} chars); skill descriptions should explain when to use the skill`,
          findFieldLine(yamlBlock, 'description'),
        ),
      )
    }
    if (description.length > 1200) {
      diagnostics.push(
        diagnostic(
          'warning',
          'description-too-long',
          `Description is very long (${description.length} chars); consider keeping it under ~500 chars for catalog readability`,
          findFieldLine(yamlBlock, 'description'),
        ),
      )
    }
    // Check description mentions "use when" or similar
    const hasUseWhen =
      /\buse when\b/i.test(description) ||
      /\buse (this|the|that|these|those)\b.*\b(when|before|after|for|to|in)\b/i.test(description) ||
      /^[A-Z][a-z]+ (when|before|after|during|for|to)\b/i.test(description)
    if (!hasUseWhen) {
      diagnostics.push(
        diagnostic(
          'warning',
          'description-use-when',
          'Description should describe "when to use" this skill (e.g. "Use when reviewing a pull request...")',
          findFieldLine(yamlBlock, 'description'),
        ),
      )
    }
  }

  // disable-model-invocation
  if (Object.hasOwn(data, 'disable-model-invocation')) {
    checkField(data, 'disable-model-invocation', 'boolean', diagnostics, 'frontmatter-boolean')
  }

  // user-invocable
  if (Object.hasOwn(data, 'user-invocable')) {
    checkField(data, 'user-invocable', 'boolean', diagnostics, 'frontmatter-boolean')
  }

  // whenToUse
  if (Object.hasOwn(data, 'whenToUse')) {
    checkField(data, 'whenToUse', 'string', diagnostics, 'frontmatter-whentouse')
  }

  // ── Body checks ─────────────────────────────────────────────────────────

  const bodyStart = closingLine + 1
  const body = bodyStart < lines.length
    ? lines.slice(bodyStart).join('\n').trim()
    : ''

  if (body.length === 0) {
    diagnostics.push({
      severity: 'error',
      rule: 'body-empty',
      message: 'Skill body (content after frontmatter) is empty',
      line: closingLine + 1,
    })
    return diagnostics
  }

  // Body should have at least one heading
  if (!/^#{1,6}\s/m.test(body)) {
    diagnostics.push({
      severity: 'warning',
      rule: 'body-no-headings',
      message: 'Skill body should have at least one Markdown heading for structure',
    })
  }

  // Body should have a scope or purpose statement early
  const bodyLines = body.split('\n')
  const firstBodyLines = bodyLines.slice(0, Math.min(15, bodyLines.length)).join('\n')
  const hasScopeStatement =
    /\b(this skill is|this workflow|this guide|this is guidance)\b/i.test(firstBodyLines) ||
    /\b(scope|purpose|objective|what this|what this is not)\b/i.test(firstBodyLines) ||
    /^#\s.*:?\s/m.test(firstBodyLines)
  if (!hasScopeStatement) {
    diagnostics.push({
      severity: 'warning',
      rule: 'body-no-scope',
      message: 'Skill body should include a scope or purpose statement early (e.g. "This skill is guidance, not a script")',
    })
  }

  // Body should reference sources of truth when appropriate
  const hasSourceLink =
    /(sources of truth|read the|see also|references?|further reading)\b/i.test(body) ||
    /https?:\/\//.test(body) ||
    /\.md(#|$)/.test(body) ||
    /\[.*\]\(.*\)/.test(body)
  if (!hasSourceLink) {
    diagnostics.push({
      severity: 'warning',
      rule: 'body-no-external-refs',
      message: 'Skill body should reference external sources of truth rather than repeating facts (links to docs, source files, etc.)',
    })
  }

  // Chain-of-thought leakage check
  for (const [index, line] of bodyLines.entries()) {
    for (const pattern of COT_LEAKAGE_PATTERNS) {
      if (pattern.test(line)) {
        diagnostics.push({
          severity: 'warning',
          rule: 'cot-leakage',
          message: `Possible chain-of-thought leakage: "${line.trim()}" (matches: ${pattern.source})`,
          line: bodyStart + index + 1,
        })
        break // one warning per line
      }
    }
  }

  // Check for excessive length without structure
  if (bodyLines.length > 200) {
    diagnostics.push({
      severity: 'warning',
      rule: 'body-too-long',
      message: `Skill body has ${bodyLines.length} lines; consider breaking into sub-skills or linking to external docs for detailed content`,
    })
  }

  // Check for inline code blocks that might contain implementation details
  const codeBlockCount = (body.match(/```/g) ?? []).length / 2
  if (codeBlockCount > 5) {
    diagnostics.push({
      severity: 'warning',
      rule: 'body-too-many-codeblocks',
      message: `Skill body has ${Math.floor(codeBlockCount)} code blocks; skills should guide, not contain large code listings`,
    })
  }

  return diagnostics.sort(bySeverityThenLine)
}

// ─── Helpers ───────────────────────────────────────────────────────────────

/** Find the line index of the closing `---` frontmatter delimiter. */
function findClosingFrontmatterLine(lines: string[]): number | undefined {
  // Start from line 1 (after the opening ---)
  for (let i = 1; i < lines.length; i++) {
    const line = lines[i]
    if (line === undefined) continue
    if (line.replace(/\r$/, '') === '---') return i
  }
  return undefined
}

/** Find the 1-based line number of a YAML key within a frontmatter block. */
function findFieldLine(yamlBlock: string, field: string): number | undefined {
  // Add 2 for the opening --- line and YAML's 0-based indexing
  const lines = yamlBlock.split('\n')
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    if (line === undefined) continue
    if (line.trim().startsWith(`${field}:`)) return i + 2
  }
  return undefined
}

function checkField(
  data: Record<string, unknown>,
  field: string,
  type: 'string' | 'boolean',
  diagnostics: SkillFileDiagnostic[],
  rule: string,
): void {
  if (!Object.hasOwn(data, field)) {
    diagnostics.push({
      severity: 'error',
      rule,
      message: `Frontmatter is missing required field "${field}"`,
    })
    return
  }
  const value = data[field]
  if (typeof value !== type) {
    diagnostics.push(
      diagnostic(
        'error',
        rule,
        `Frontmatter field "${field}" must be a ${type}, got ${typeof value}`,
      ),
    )
  }
  if (type === 'string' && typeof value === 'string' && value.length === 0) {
    diagnostics.push({
      severity: 'error',
      rule,
      message: `Frontmatter field "${field}" must not be empty`,
    })
  }
}

function diagnostic(
  severity: SkillFileDiagnostic['severity'],
  rule: string,
  message: string,
  line?: number,
): SkillFileDiagnostic {
  return line === undefined
    ? { severity, rule, message }
    : { severity, rule, message, line }
}

function bySeverityThenLine(a: SkillFileDiagnostic, b: SkillFileDiagnostic): number {
  if (a.severity !== b.severity) return a.severity === 'error' ? -1 : 1
  return (a.line ?? 0) - (b.line ?? 0)
}

// ─── CLI entry point ───────────────────────────────────────────────────────

if (process.argv[1] && import.meta.filename === resolve(process.argv[1])) {
  const args = process.argv.slice(2)

  if (args.length === 0) {
    process.stderr.write(
      'Usage: tsx scripts/verify-skill-file.ts <path-to-skills.md> [<path>...]\n\n' +
      'Verify one or more SKILL.md files for format, structure, and semantic quality.\n' +
      'Returns exit code 1 when any error is found.\n',
    )
    process.exit(1)
  }

  let totalErrors = 0
  let totalWarnings = 0

  for (const arg of args) {
    const diagnostics = verifySkillFile(arg)

    if (diagnostics.length === 0) {
      process.stdout.write(`✓ ${arg} — clean\n`)
      continue
    }

    const errors = diagnostics.filter(d => d.severity === 'error').length
    const warnings = diagnostics.filter(d => d.severity === 'warning').length
    totalErrors += errors
    totalWarnings += warnings

    process.stdout.write(`\n${errors > 0 ? '✗' : '⚠'} ${arg} — ${errors} error(s), ${warnings} warning(s)\n`)
    for (const d of diagnostics) {
      const tag = d.severity === 'error' ? 'error' : 'warn'
      const lineInfo = d.line !== undefined ? `:${d.line}` : ''
      process.stdout.write(`  [${tag}] ${d.rule}${lineInfo} — ${d.message}\n`)
    }
  }

  if (totalErrors > 0) {
    process.stderr.write(`\nverify-skill-file: ${totalErrors} error(s), ${totalWarnings} warning(s) found.\n`)
    process.exit(1)
  }

  if (totalWarnings > 0) {
    process.stdout.write(`\nverify-skill-file: ${totalWarnings} warning(s) — no hard errors.\n`)
  }
}
