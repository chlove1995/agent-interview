import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

test('modern shell uses real questions, five destinations and accessible controls', async () => {
  const server = await createServer({ server: { middlewareMode: true } })
  try {
    const { default: StudyApp } = await server.ssrLoadModule('/src/components/modern/StudyApp.vue')
    const html = await renderToString(createSSRApp(StudyApp, {
      questions: [{ id: 'first', q: 'REAL_QUESTION', reference_answer: 'Real answer' }, { id: 'second', q: 'SECOND_QUESTION' }],
      allQuestions: [{ id: 'first', q: 'REAL_QUESTION', c: 'base' }, { id: 'second', q: 'SECOND_QUESTION', c: 'tool' }],
      categories: [{ k: 'base', n: '01 基础' }, { k: 'tool', n: '02 工具' }],
      filters: { cat: 'all', src: 'all', kw: '', sort: 'default', tags: [] },
      sources: [], done: {}, drafts: {}, user: null, epoch: 0, loading: true, theme: 'light',
    }))
    assert.ok(html.includes('robot-mascot'))
    for (const label of ['Agent面试题', '备考', '入库', '题库', '我的']) assert.ok(html.includes(label))
    assert.ok(html.includes('正在载入'))
    assert.ok(!html.includes('906'))
  } finally { await server.close() }
})

test('modern question escapes text and preserves note and favorite boundaries', async () => {
  const server = await createServer({ server: { middlewareMode: true } })
  try {
    const { default: Question } = await server.ssrLoadModule('/src/components/modern/StudyQuestion.vue')
    const html = await renderToString(createSSRApp(Question, {
      question: { id: 'q_real', q: '<script>question</script>', reference_answer: '<img onerror=bad()>', answer_sources: ['javascript:bad', 'https://docs.test'] },
      number: 2, total: 10, mastered: 3, panel: 'answer', favorite: true,
      user: null, draft: { value: 'PRIVATE_UNAUTHORIZED_CONTENT' },
    }))
    assert.ok(html.includes('第 2 / 10 题'))
    assert.ok(html.includes('已掌握 3 题'))
    assert.ok(html.includes('&lt;') && html.includes('&gt;'))
    assert.ok(!/<script\b/i.test(html))
    assert.ok(!html.includes('<img onerror'))
    assert.ok(!html.includes('javascript:bad'))
    assert.ok(!html.includes('PRIVATE_UNAUTHORIZED_CONTENT'))
    assert.ok(html.includes('取消收藏'))
    assert.ok(html.includes('role="tabpanel"'))
  } finally { await server.close() }
})
