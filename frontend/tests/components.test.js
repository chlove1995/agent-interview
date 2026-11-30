import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

test('real Vue question component escapes content and rejects unsafe reference links', async () => {
  const server = await createServer({ server: { middlewareMode: true } })
  try {
    const { default: QuestionCard } = await server.ssrLoadModule('/src/components/QuestionCard.vue')
    const html = await renderToString(createSSRApp(QuestionCard, {
      question: { id: 'q_test', q: '<script>bad()</script>', reference_answer: '<img src=x onerror=bad()>', answer_sources: ['javascript:bad()', 'https://docs.test'] },
      number: 1, open: true, user: { id: 'a' }, draft: { loaded: true, value: '<script>private</script>' },
    }))
    assert.ok(html.includes('&lt;script&gt;bad()&lt;/script&gt;'))
    assert.ok(!html.includes('href="javascript:'))
    assert.ok(html.includes('href="https://docs.test"'))
    assert.ok(html.includes('&lt;script&gt;private&lt;/script&gt;'))
    assert.ok(!html.includes('<img src=x'))
  } finally { await server.close() }
})

test('anonymous question does not render supplied private draft', async () => {
  const server = await createServer({ server: { middlewareMode: true } })
  try {
    const { default: QuestionCard } = await server.ssrLoadModule('/src/components/QuestionCard.vue')
    const html = await renderToString(createSSRApp(QuestionCard, { question: { id: 'q_test', q: 'Question' }, number: 1, draft: { loaded: true, value: 'PRIVATE_DRAFT' } }))
    assert.ok(!html.includes('PRIVATE_DRAFT'))
    assert.ok(html.includes('请先登录'))
  } finally { await server.close() }
})
