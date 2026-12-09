export const levels = { hot: ['高频必问', 't-hot'], new: ['2026 新热点', 't-new'], deep: ['进阶 / 压轴', 't-deep'] }

export function resetFilters(filters) {
  Object.assign(filters, { cat: 'all', src: 'all', tags: [], kw: '', sort: 'default' })
}

export function plainText(value = '') {
  return String(value).replace(/<br\s*\/?\s*>/gi, '\n').replace(/<[^>]*>/g, '')
}

export function isMarkdownAnswer(answer, format) {
  if (typeof answer !== 'string' || !answer.trim() || format === 'text') return false
  if (format === 'markdown') return true
  return /^(?: {0,3}#{1,6}[ \t]+\S| {0,3}(?:```|~~~))/m.test(answer)
}

export function filterQuestions(questions, filters, done) {
  const { cat = 'all', src = 'all', tags = [], kw = '', sort = 'default' } = filters
  const keyword = kw.trim().toLowerCase()
  const result = questions.filter(q =>
    (cat === 'all' || q.c === cat) &&
    (src === 'all' || q.src === src) &&
    tags.every(tag => tag === 'done' ? !!done[q.id] : q.lv === tag) &&
    (sort !== 'local' || q.src === 'local') &&
    (sort !== 'todo' || !done[q.id]) &&
    (!keyword || [q.q, q.co, q.company, q.a, q.f, q.reference_answer].join(' ').toLowerCase().includes(keyword)),
  )
  return sort === 'freq' ? result.sort((a, b) => (b.count || 0) - (a.count || 0)) : result
}

export function migrateDone(questions, legacy) {
  return Object.fromEntries(questions.filter(q => legacy[q.q] || legacy[q.original_question]).map(q => [q.id, true]))
}

export function exportMarkdown(questions, categories) {
  const title = '# Agent 应用开发 · 面试题库\n\n'
  return title + questions.map(q => {
    const category = categories.find(c => c.k === q.c)?.n || q.c
    const answer = q.reference_answer || plainText(q.a) || '暂无参考答案'
    const links = (q.answer_sources || []).filter(link => /^https:\/\//i.test(link))
    return `## ${q.q}\n\n分类：${category}\n\n${answer}\n\n${q.f ? `追问：${q.f}\n\n` : ''}${q.pre ? `\`\`\`\n${q.pre}\n\`\`\`\n\n` : ''}${links.join('\n')}\n\n`
  }).join('')
}
