import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'

const src = fs.readFileSync(new URL('./sdd_pool.js', import.meta.url), 'utf8')
const start = src.indexOf('// ---- pool file-conflict guard ----')
const end = src.indexOf('// ---- end pool file-conflict guard ----')
assert.ok(start >= 0 && end > start, 'guard block missing in sdd_pool.js')
const block = src.slice(start, end)
const { findFileConflicts, assertDisjointFiles } = new Function(
  block + '; return { findFileConflicts, assertDisjointFiles }'
)()

test('无 files 字段时不产生冲突', () => {
  assert.deepEqual(findFileConflicts([{ key: 'a' }, { key: 'b' }]), [])
})

test('同一文件被两个 item 声明即冲突', () => {
  const items = [
    { key: 'a', files: ['x.md', 'y.md'] },
    { key: 'b', files: ['y.md'] },
  ]
  const conflicts = findFileConflicts(items)
  assert.equal(conflicts.length, 1)
  assert.equal(conflicts[0].file, 'y.md')
  assert.deepEqual(conflicts[0].keys.sort(), ['a', 'b'])
})

test('同一 key 重复声明同一文件不算冲突', () => {
  const items = [{ key: 'a', files: ['x.md'] }, { key: 'a', files: ['x.md'] }]
  assert.deepEqual(findFileConflicts(items), [])
})

test('assertDisjointFiles 冲突时抛错并带上文件', () => {
  assert.throws(
    () => assertDisjointFiles([{ key: 'a', files: ['x'] }, { key: 'b', files: ['x'] }]),
    /x <- a \/ b/
  )
  assert.doesNotThrow(() => assertDisjointFiles([{ key: 'a', files: ['x'] }]))
})
