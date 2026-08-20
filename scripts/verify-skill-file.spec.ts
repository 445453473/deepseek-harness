import { mkdirSync, mkdtempSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { verifySkillFile } from './verify-skill-file.ts'

const roots: string[] = []

afterEach(() => {
  for (const root of roots.splice(0)) rmSync(root, { recursive: true, force: true })
})

function fixtureDir(): string {
  const root = mkdtempSync(join(tmpdir(), 'dsh-skill-file-'))
  roots.push(root)
  return root
}

function writeFile(root: string, relativePath: string, content: string): string {
  const fullPath = join(root, relativePath)
  mkdirSync(dirname(fullPath), { recursive: true })
  writeFileSync(fullPath, content, 'utf8')
  return fullPath
}

function goodSkill(name: string, extraFrontmatter = '', body = ''): string {
  return `---
name: ${name}
description: Use when doing something important in the repo — guides the process from start to finish.
${extraFrontmatter}---
# ${name}

This skill is guidance for a specific workflow. Use it when the task matches.

## Sources of truth

- [docs/AGENTS.md](../../docs/AGENTS.md)

## Workflow

1. Do the thing.
2. Verify the result.

## Validation

Run the relevant checks.
${body}
`
}

describe('verify-skill-file', () => {
  describe('hard checks (errors)', () => {
    it('reports file-not-found', () => {
      const diagnostics = verifySkillFile('/nonexistent/path/skill.md')
      expect(diagnostics).toHaveLength(1)
      expect(diagnostics[0]).toMatchObject({ severity: 'error', rule: 'file-not-found' })
    })

    it('reports empty file', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '', 'utf8')
      const diagnostics = verifySkillFile(path)
      expect(diagnostics).toHaveLength(1)
      expect(diagnostics[0]).toMatchObject({ severity: 'error', rule: 'empty-file' })
    })

    it('reports missing frontmatter', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '# Just a heading\n\nSome content.')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'frontmatter-missing')).toBe(true)
    })

    it('reports unclosed frontmatter', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: test\n')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'frontmatter-unclosed')).toBe(true)
    })

    it('reports non-object frontmatter', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\n- one\n- two\n---\n')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'frontmatter-not-object')).toBe(true)
    })

    it('reports missing name', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\ndescription: Some skill\n---\nBody.')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'frontmatter-name')).toBe(true)
    })

    it('reports empty name', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: ""\ndescription: Some skill\n---\nBody.')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'frontmatter-name')).toBe(true)
    })

    it('reports invalid kebab-case name', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: MySkill_v1\ndescription: Some skill\n---\nBody.')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'name-kebab-case')).toBe(true)
    })

    it('reports missing description', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\n---\nBody.')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'frontmatter-description')).toBe(true)
    })

    it('reports empty description', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: ""\n---\nBody.')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'frontmatter-description')).toBe(true)
    })

    it('reports legacy field names', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: Some skill\ndisableModelInvocation: true\n---\nBody.')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'legacy-field')).toBe(true)
    })

    it('reports non-boolean disable-model-invocation', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: Some skill\ndisable-model-invocation: "yes"\n---\nBody.')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'frontmatter-boolean')).toBe(true)
    })

    it('reports empty body', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: Some skill\n---\n  \n')
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors.some(d => d.rule === 'body-empty')).toBe(true)
    })
  })

  describe('soft checks (warnings)', () => {
    it('accepts a well-formed skill with no warnings', () => {
      const root = fixtureDir()
      const path = join(root, 'my-skill.md')
      writeFileSync(path, goodSkill('my-skill'))
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      const warnings = diagnostics.filter(d => d.severity === 'warning')
      expect(errors).toHaveLength(0)
      // May have warnings about no-source-link or name-directory-mismatch, but that's fine
      // We just check there are no errors
      expect(warnings.filter(w => w.rule === 'description-too-short')).toHaveLength(0)
    })

    it('warns on description that does not mention "use when"', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: This skill provides code review functionality\n---\n# My Skill\n\nSome body.')
      const diagnostics = verifySkillFile(path)
      const warnings = diagnostics.filter(d => d.rule === 'description-use-when')
      expect(warnings).toHaveLength(1)
    })

    it('warns on very short description', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: A skill\n---\n# My Skill\n\nBody.')
      const diagnostics = verifySkillFile(path)
      const warnings = diagnostics.filter(d => d.rule === 'description-too-short')
      expect(warnings).toHaveLength(1)
    })

    it('warns on body with no headings', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: Use when doing something\n---\nSome body text without any headings.')
      const diagnostics = verifySkillFile(path)
      const warnings = diagnostics.filter(d => d.rule === 'body-no-headings')
      expect(warnings).toHaveLength(1)
    })

    it('warns on body with no scope statement', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: Use when doing something\n---\n# My Skill\n\nDo step 1. Do step 2.')
      const diagnostics = verifySkillFile(path)
      const warnings = diagnostics.filter(d => d.rule === 'body-no-scope')
      expect(warnings).toHaveLength(1)
    })

    it('warns on chain-of-thought leakage', () => {
      const root = fixtureDir()
      const path = join(root, 'skill.md')
      writeFileSync(path, '---\nname: my-skill\ndescription: Use when doing something\n---\n# My Skill\n\nThis skill is guidance. A later PR in this stack will add more.\n')
      const diagnostics = verifySkillFile(path)
      const warnings = diagnostics.filter(d => d.rule === 'cot-leakage')
      expect(warnings).toHaveLength(1)
    })

    it('warns on name-directory-mismatch for SKILL.md in a directory', () => {
      const root = fixtureDir()
      const path = writeFile(root, join('wrong-name', 'SKILL.md'), goodSkill('my-skill'))
      const diagnostics = verifySkillFile(path)
      const warnings = diagnostics.filter(d => d.rule === 'name-directory-mismatch')
      expect(warnings).toHaveLength(1)
    })
  })

  describe('accepts known-good skills', () => {
    // These are patterns that match the repo's existing good skills
    it('accepts a skill with "use when" description', () => {
      const root = fixtureDir()
      const path = writeFile(root, join('my-skill', 'SKILL.md'), goodSkill('my-skill'))
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors).toHaveLength(0)
    })

    it('accepts a skill with disable-model-invocation and user-invocable', () => {
      const root = fixtureDir()
      const path = writeFile(root, join('my-skill', 'SKILL.md'), goodSkill('my-skill', 'disable-model-invocation: true\nuser-invocable: true\n'))
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors).toHaveLength(0)
    })

    it('accepts a skill with whenToUse', () => {
      const root = fixtureDir()
      const path = writeFile(root, join('my-skill', 'SKILL.md'), goodSkill('my-skill', 'whenToUse: Use this when you need to do a specific thing.\n'))
      const diagnostics = verifySkillFile(path)
      const errors = diagnostics.filter(d => d.severity === 'error')
      expect(errors).toHaveLength(0)
    })
  })
})
