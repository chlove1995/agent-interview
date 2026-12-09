import MarkdownIt from 'markdown-it'

const parser = new MarkdownIt({ html: false, breaks: true }).disable('image')

export function renderAnswerMarkdown(markdown) {
  return parser.render(markdown)
}
