import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

test('mobile study renders exactly one question and four navigation destinations', async () => {
  const server = await createServer({ server: { middlewareMode: true } })
  try {
    const { default: MobileStudy } = await server.ssrLoadModule('/src/components/MobileStudy.vue')
    const html = await renderToString(createSSRApp(MobileStudy, {
      questions: [{ id: 'first', q: 'FIRST_QUESTION' }, { id: 'second', q: 'SECOND_QUESTION' }],
      categories: [], sources: [], filters: { cat: 'all', src: 'all', kw: '', sort: 'default', tags: [] },
      done: {}, drafts: {}, user: null, epoch: 0, theme: 'light',
    }))
    assert.ok(html.includes('FIRST_QUESTION'))
    assert.ok(!html.includes('SECOND_QUESTION'))
    assert.equal((html.match(/<article/g) || []).length, 1)
    assert.ok(!html.includes('退出登录'))
    for (const label of ['刷题', '备考', '资料', '我的', '上一题', '下一题']) assert.ok(html.includes(label))
    assert.ok(/disabled[^>]*>← 上一题/.test(html))
  } finally { await server.close() }
})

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
