import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

test('question directory shows global numbers and titles', async () => {
  const server = await createServer({ server: { middlewareMode: true } })
  try {
    const { default: Directory } = await server.ssrLoadModule('/src/components/QuestionDirectory.vue')
    const html = await renderToString(createSSRApp(Directory, {
      questions: [{ id: 'a', q: 'First title' }, { id: 'b', q: 'Second title' }], currentId: 'b',
    }))
    assert.ok(html.includes('第 1 题'))
    assert.ok(html.includes('第 2 题'))
    assert.ok(html.includes('Second title'))
    assert.ok(html.includes('上次阅读'))
  } finally { await server.close() }
})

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
    for (const label of ['Agent面试题', '备考', '入库', '我的', '上一题', '下一题']) assert.ok(html.includes(label))
    assert.ok(/disabled[^>]*>上一题/.test(html))
    // Mobile redesign: one progress track, a fixed action bar, and a two-tab question card.
    assert.equal((html.match(/m-progress-track/g) || []).length, 1)
    assert.ok(html.includes('class="m-actions"'))
    assert.ok(html.includes('class="mq-switch"'))
    assert.ok(!html.includes('class="study-turner"'))
    // The card shows only the question, answer tab and note tab — no tag row, no hint, no big CTA.
    assert.ok(!html.includes('class="q-meta"'))
    assert.ok(!html.includes('m-hint'))
    assert.ok(!html.includes('查看答题思路'))
  } finally { await server.close() }
})

test('mobile header leaves explicit breathing room above the question card', async () => {
  // Guard the spacing contract: a 0px gap makes the fixed header clip the question.
  const { readFileSync } = await import('node:fs')
  const css = readFileSync(new URL('../src/mobile-study.css', import.meta.url), 'utf8')
  const height = Number(css.match(/--m-top-h:\s*(\d+)px/)?.[1])
  const gap = Number(css.match(/--m-top-gap:\s*(\d+)px/)?.[1])
  const head = Number(css.match(/\.m-head\{[^}]*height:(\d+)px/)?.[1])
  const progress = Number(css.match(/\.m-progress\{[^}]*height:(\d+)px/)?.[1])
  assert.equal(height, head + progress + 1, '--m-top-h must equal head + progress + 1px border')
  assert.ok(gap >= 16, `--m-top-gap must stay visible, got ${gap}`)
  assert.match(css, /padding:calc\(var\(--m-top-h\) \+ var\(--m-top-gap\) \+ env\(safe-area-inset-top\)\)/)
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
