import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import python from 'highlight.js/lib/languages/python'
import javascript from 'highlight.js/lib/languages/javascript'
import typescript from 'highlight.js/lib/languages/typescript'
import json from 'highlight.js/lib/languages/json'
import bash from 'highlight.js/lib/languages/bash'
import sql from 'highlight.js/lib/languages/sql'

for (const [name, grammar] of Object.entries({ python, javascript, typescript, json, bash, sql })) {
  hljs.registerLanguage(name, grammar)
}

const parser = new MarkdownIt({ html: false, breaks: true })

const renderImage = parser.renderer.rules.image
parser.renderer.rules.image = (tokens, index, options, env, renderer) => {
  const token = tokens[index]
  const src = token.attrGet('src') || ''
  if (!/^https:\/\/[a-z0-9-]+\.supabase\.co\/storage\/v1\/object\/public\/[A-Za-z0-9_-]+\/interview\/[a-f0-9]{64}\.(?:png|jpe?g|gif|webp|bmp)$/.test(src)) {
    return parser.utils.escapeHtml(renderer.renderInlineAsText(token.children || [], options, env))
  }
  token.attrSet('loading', 'lazy')
  token.attrSet('referrerpolicy', 'no-referrer')
  return renderImage(tokens, index, options, env, renderer)
}

function renderCode(tokens, index) {
  const { content, info } = tokens[index]
  const escape = parser.utils.escapeHtml
  const language = info.trim().split(/\s+/, 1)[0].toLowerCase()
  const label = escape(language || 'text')
  const highlighted = content.length <= 20_000 && hljs.getLanguage(language)
    ? hljs.highlight(content, { language, ignoreIllegals: true }).value
    : escape(content)
  return `<div class="answer-code"><div class="answer-code-language">${label}</div><pre translate="no"><code>${highlighted}</code></pre></div>\n`
}

parser.renderer.rules.fence = renderCode
parser.renderer.rules.code_block = renderCode

export function renderAnswerMarkdown(markdown) {
  return parser.render(markdown)
}
