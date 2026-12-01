import { plainText } from './bank.js'

// Preserve punctuation and Chinese text; never interpret question content as HTML.
export function splitEnglish(text = '') {
  return String(text).split(/([A-Za-z][A-Za-z0-9]*(?:[.+#_-][A-Za-z0-9]+)*(?:\+\+|#)?)/g)
    .map((text, i) => ({ text, english: i % 2 === 1 }))
}

export function isTerm(word) {
  return word.length > 1
}

export function collectTerms(questions = []) {
  const terms = new Map()
  questions.forEach((q, index) => {
    const fields = [q.q, q.reference_answer || plainText(q.a), q.f, q.pre]
    const seen = new Set()
    for (const field of fields) {
      const parts = splitEnglish(field || '')
      for (let i = 1; i < parts.length; i += 2) {
        const word = parts[i].text
        if (!isTerm(word)) continue
        const key = word.toLowerCase()
        if (!terms.has(key)) terms.set(key, { key, word, count: 0, meaning: '', questions: [] })
        const term = terms.get(key)
        const annotation = parts[i + 1]?.text.match(/^\s*[（(]\s*([^()（）\n]{1,30})\s*[）)]/u)?.[1].trim()
        if (!term.meaning && annotation && /\p{Script=Han}/u.test(annotation)) term.meaning = annotation
        if (!seen.has(key)) {
          term.count++
          term.questions.push({ id: q.id, number: index + 1, title: q.q })
          seen.add(key)
        }
      }
    }
  })
  return [...terms.values()].sort((a, b) => a.word.localeCompare(b.word, 'en'))
}
