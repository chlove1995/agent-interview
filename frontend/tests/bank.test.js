import test from 'node:test'
import assert from 'node:assert/strict'
import { filterQuestions, exportMarkdown, migrateDone, plainText, resetFilters } from '../src/bank.js'

const questions = [
  { id: 'a', c: 'base', q: '什么是 Agent？', src: 'web', lv: 'hot', a: '<b>概念</b>', count: 1 },
  { id: 'b', c: 'tool', q: 'MCP 工具', src: 'local', count: 4, reference_answer: '调用协议' },
]
test('reset removes all search constraints and restores the entire bank', () => {
  const filters = { kw: 'missing', cat: 'tool', src: 'local', tags: ['done', 'hot'], sort: 'todo' }
  resetFilters(filters)
  assert.deepEqual(filters, { kw: '', cat: 'all', src: 'all', tags: [], sort: 'default' })
  assert.equal(filterQuestions(questions, filters, { a: true, b: true }).length, questions.length)
})
test('combines keyword, source, category, tags and personal progress', () => {
  assert.equal(filterQuestions(questions, { kw: '调用' }, {}).length, 1)
  assert.equal(filterQuestions(questions, { cat: 'base', tags: ['hot'] }, {}).length, 1)
  assert.deepEqual(filterQuestions(questions, { tags: ['done'] }, { b: true }).map(q => q.id), ['b'])
  assert.equal(filterQuestions(questions, { sort: 'todo' }, { b: true })[0].id, 'a')
  assert.equal(filterQuestions(questions, { sort: 'freq' }, {})[0].id, 'b')
})
test('migrates old question text progress to stable ids', () => {
  assert.deepEqual(migrateDone(questions, { '什么是 Agent？': 1 }), { a: true })
})
test('export contains references but no arbitrary private properties', () => {
  const md = exportMarkdown([{ ...questions[1], privateNote: 'DO NOT EXPORT', answer_sources: ['https://docs.test'] }], [])
  assert.ok(md.includes('调用协议'))
  assert.ok(md.includes('https://docs.test'))
  assert.ok(!md.includes('DO NOT EXPORT'))
  assert.equal(plainText('<b>概念</b>'), '概念')
})
