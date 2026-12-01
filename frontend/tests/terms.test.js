import test from 'node:test'
import assert from 'node:assert/strict'
import { collectTerms, splitEnglish } from '../src/terms.js'

test('English tokens preserve original text, punctuation and technical names', () => {
  const text = 'Agent（智能体）、GPT-4、C++ 和 context window。'
  const parts = splitEnglish(text)
  assert.equal(parts.map(p => p.text).join(''), text)
  assert.deepEqual(parts.filter(p => p.english).map(p => p.text), ['Agent', 'GPT-4', 'C++', 'context', 'window'])
})
test('term index deduplicates case, counts questions and excludes private fields', () => {
  const terms = collectTerms([
    { id: 'first', q: 'Agent', reference_answer: 'agent API API Checkpoint（检查点）', private_note: 'SECRET' },
    { id: 'second', q: 'API A B C++ R2', f: 'MCP', pre: 'Python' },
  ])
  assert.equal(terms.find(t => t.key === 'api').count, 2)
  assert.deepEqual(terms.find(t => t.key === 'api').questions.map(q => [q.id, q.number]), [['first', 1], ['second', 2]])
  assert.equal(terms.find(t => t.key === 'checkpoint').meaning, '检查点')
  assert.equal(terms.find(t => t.key === 'agent').count, 1)
  assert.ok(terms.some(t => t.word === 'Python'))
  assert.ok(!terms.some(t => ['SECRET', 'A', 'B'].includes(t.word)))
  assert.ok(terms.some(t => t.word === 'C++'))
  assert.ok(terms.some(t => t.word === 'R2'))
})
