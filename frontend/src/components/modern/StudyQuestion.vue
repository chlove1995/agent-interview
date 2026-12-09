<script setup>
import { showFailToast, showSuccessToast } from 'vant'
import 'vant/lib/toast/index.css'
import TermText from './TermText.vue'
import AnswerContent from './AnswerContent.vue'
import { confirmFeedbackRegeneration, confirmNoteDeletion } from '../../confirm.js'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../../api.js'
import { findTermMeaning } from '../../terms.js'
import { plainText } from '../../bank.js'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  question: { type: Object, required: true },
  number: Number,
  total: Number,
  mastered: Number,
  favorite: Boolean,
  done: Boolean,
  open: Boolean,
  user: { type: Object, default: null },
  draft: { type: Object, default: null },
  compact: { type: Boolean, default: false },
  panel: { type: String, default: null },
  saveTerm: Function,
})
const emit = defineEmits(['toggle', 'panel', 'mark', 'draft', 'expired', 'favorite', 'term', 'login', 'billing'])
const busy = ref(false)
const q = computed(() => props.question)
const hasNote = computed(() => !!props.user && props.draft?.hasSavedNote === true)
const text = computed(() => q.value.reference_answer || plainText(q.value.a))
const answerKind = computed(() => q.value.answer_review === 'ai_generated_user_confirmed' ? 'AI 生成参考（已确认入库）' : q.value.reference_answer ? '参考答案' : q.value.a ? '答题骨架' : '暂无答案')
const previewDialog = ref(null)
const previewOpen = ref(false)
const previewContent = ref(null)
const termDialog = ref(null)
const selectedPreviewWord = ref('')
const termDraft = ref('')
const termMeaning = ref('')
const meaningEdited = ref(false)
const termStatus = ref('')
const termError = ref('')

function rememberPreviewSelection() {
  if (!previewOpen.value) return
  const selection = window.getSelection()
  if (!selection?.rangeCount || selection.isCollapsed
      || !previewContent.value?.contains(selection.getRangeAt(0).commonAncestorContainer)) return
  selectedPreviewWord.value = selection.toString().trim().replace(/\s+/g, ' ').slice(0, 80)
}

function confirmPreviewTerm() {
  rememberPreviewSelection()
  termDraft.value = selectedPreviewWord.value
  meaningEdited.value = false
  prefillTermMeaning()
  termError.value = ''
  termDialog.value?.showModal()
}

function prefillTermMeaning() {
  if (!meaningEdited.value) termMeaning.value = findTermMeaning(termDraft.value, text.value, q.value.q, q.value.f)
}

function addPreviewTerm() {
  const word = termDraft.value.trim().replace(/\s+/g, ' ')
  if (!/^[a-z][a-z0-9 .+#&/_()-]{0,79}$/i.test(word) || !/[a-z]/i.test(word)) {
    termError.value = '请输入要加入的英文单词或短语。'
    return
  }
  try {
    props.saveTerm(word, termMeaning.value.trim())
    termDialog.value?.close()
    termStatus.value = '已加入专业名称'
    selectedPreviewWord.value = ''
  } catch { termError.value = '保存失败，请检查浏览器存储权限后重试。' }
}

function closeAnswerPreview() {
  previewOpen.value = false
  selectedPreviewWord.value = ''
  termStatus.value = ''
  document.removeEventListener('selectionchange', rememberPreviewSelection)
}

onBeforeUnmount(() => document.removeEventListener('selectionchange', rememberPreviewSelection))

function openAnswerPreview() {
  previewDialog.value?.showModal()
  previewOpen.value = true
  document.addEventListener('selectionchange', rememberPreviewSelection)
}
function openPreviewTerm(term) {
  previewDialog.value?.close()
  emit('term', term)
}

async function copyTitle() {
  const question = q.value
  try {
    await navigator.clipboard.writeText(question.q)
  } catch {
    if (q.value === question) showFailToast('复制失败，请手动复制')
    return
  }
  if (q.value === question) showSuccessToast('已复制标题')
}

const copyStatus = ref('')
async function copyAnswer() {
  try { await navigator.clipboard.writeText(text.value); copyStatus.value = '已复制答案' }
  catch { copyStatus.value = '复制失败，请手动选择文字复制' }
}

function update(patch) { emit('draft', { ...props.draft, ...patch, owner: props.user?.id, questionId: q.value.id }) }
async function loadNote() {
  if (props.draft?.loaded || busy.value) return
  busy.value = true
  update({ message: '正在读取…' })
  try {
    const data = await api(`/questions/${q.value.id}/note`)
    if (!feedbackCardMounted) return
    update({ value: data.content, hasSavedNote: !!data.content.trim(), loaded: true, dirty: false, message: data.updated_at ? '已读取你的备注' : '还没有备注，写下你的理解吧' })
  } catch (error) { update({ message: error.message }) }
  finally { busy.value = false }
}
async function saveNote(remove = false) {
  if (busy.value || !props.draft?.loaded) return
  if (remove && !await confirmNoteDeletion()) return
  const value = props.draft.value
  busy.value = true
  update({ message: remove ? '正在删除…' : '正在保存…' })
  try {
    await api(`/questions/${q.value.id}/note`, { method: remove ? 'DELETE' : 'PUT', ...(remove ? {} : { body: JSON.stringify({ content: value }) }) })
    const dirty = !remove && props.draft.value !== value
    update({ ...(remove ? { value: '' } : {}), hasSavedNote: !remove && !!value.trim(), dirty, message: dirty ? '已保存之前版本，当前修改尚未保存' : remove ? '已删除' : '已保存，仅你可见' })
  } catch (error) { update({ message: error.message + '；未保存的内容仍保留，请重试。' }) }
  finally { busy.value = false }
}
const feedback = ref(null)
const feedbackBusy = ref(false)
const feedbackError = ref('')
let feedbackAction = ''
const feedbackPreview = ref('')
const feedbackStreaming = ref(false)
const feedbackStage = ref('preparing')
const feedbackStageLabels = {
  preparing: '正在准备本题的理解和参考答案',
  waiting: '已发送给 AI，正在等待模型响应',
  writing: 'AI 正在输出点评',
  saving: '点评已生成，正在保存',
}
const feedbackText = computed(() => feedbackStreaming.value ? feedbackPreview.value : feedback.value?.content || '')
const scoreLine = /^评分[：:]\s*(100|[1-9]?[0-9])\s*\/\s*100$/
const feedbackScore = computed(() => {
  if (feedbackStreaming.value && !feedbackText.value.includes('\n')) return null
  const match = feedbackText.value.split(/\r?\n/, 1)[0].trim().match(scoreLine)
  return match ? Number(match[1]) : null
})
const feedbackLines = computed(() => {
  if (feedbackStreaming.value && !feedbackText.value.includes('\n')) return []
  const lines = feedbackText.value.split(/\r?\n/)
  if (feedbackScore.value !== null) lines.shift()
  return lines.map(line => line.trim()).filter(Boolean).flatMap(line => {
    const heading = line.replace(/^#{1,6}\s*/, '').replace(/^(?:[一二三]|[1-3])[、.．)）]\s*/, '')
    const section = heading.match(/^(?:\*\*)?(已覆盖(?:的)?(?:要点|重点)|遗漏或不准确(?:的)?重点|面试官(?:通常会考查|通常考查|常考|关注)(?:的)?知识点(?:[和与及]改进建议)?|面试考点(?:[和与及]改进建议)?|改进建议)(?:\*\*)?(?:\s*[：:]\s*(?:\*\*)?\s*(.*))?$/)
    if (section) {
      const [, title, body] = section
      const headingLine = { title, issue: title.startsWith('遗漏') }
      return body ? [headingLine, { text: body }] : [headingLine]
    }
    const match = line.match(/^([-•]\s*|\d+[.、]\s*)?(遗漏|不准确|建议|考点|重点)[：:]\s*(.*)$/)
    if (match) return [{ label: match[2], text: match[3], issue: /^(遗漏|不准确)$/.test(match[2]) }]
    return [{ text: line }]
  })
})
async function readFeedback(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = '', result
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += value
      const lines = buffer.split('\n')
      buffer = lines.pop()
      for (const line of lines) {
        if (!line) continue
        const event = JSON.parse(line)
        if (event.type === 'stage' && Object.hasOwn(feedbackStageLabels, event.value)) {
          feedbackStage.value = event.value
        }
        if (event.type === 'delta') {
          feedbackStage.value = 'writing'
          feedbackPreview.value += event.value
        }
        if (event.type === 'error') throw new Error(event.value)
        if (event.type === 'done') result = event.value
      }
    }
    if (!result) throw new Error('点评连接已中断，请重试。')
    return result
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
async function requestFeedback(generate = false) {
  if (!props.user || feedbackBusy.value) return
  feedbackBusy.value = true
  feedbackError.value = ''
  try {
    const path = `/questions/${q.value.id}/feedback`
    if (generate) {
      feedbackStage.value = 'preparing'
      feedbackStreaming.value = true
      feedbackPreview.value = ''
      const key = ['opcpay-feedback', props.user.id, q.value.id].join(':')
      try { feedbackAction = localStorage.getItem(key) || feedbackAction } catch {}
      feedbackAction ||= crypto.randomUUID()
      try { localStorage.setItem(key, feedbackAction) } catch {}
      feedback.value = await api(path + '?stream=true', {
        method: 'POST', headers: { 'X-AI-Action': feedbackAction },
      }, readFeedback)
      feedbackAction = ''
      try { localStorage.removeItem(key) } catch {}
    } else {
      feedback.value = await api(path)
    }
  } catch (error) {
    feedbackError.value = error.message
  } finally {
    feedbackBusy.value = false
    feedbackStreaming.value = false
    feedbackPreview.value = ''
  }
}
const confirmingFeedback = ref(false)
let feedbackCardMounted = true
onBeforeUnmount(() => { feedbackCardMounted = false })

async function generateFeedback() {
  if (!props.user || feedbackBusy.value || confirmingFeedback.value || props.draft?.dirty) return
  if (!feedback.value) {
    await requestFeedback()
    return
  }
  if (feedback.value.content) {
    confirmingFeedback.value = true
    try {
      if (!await confirmFeedbackRegeneration()) return
    } finally {
      confirmingFeedback.value = false
    }
  }
  if (feedbackCardMounted && props.panel === 'feedback' && !props.draft?.dirty) {
    await requestFeedback(true)
  }
}
watch(() => props.panel, value => {
  if (value === 'feedback') requestFeedback()
})

onMounted(() => {
  if (!props.user) return
  loadNote()
  requestFeedback()
})

// Mobile: opening the note tab loads the note immediately, no second tap.
watch(() => props.panel, value => {
  if (value === 'note' && props.user && !props.draft?.loaded) loadNote()
})
</script>

<template>
  <article class="study-question" :class="{ mastered: done }" aria-label="当前面试题">
    <div class="question-meta">
      <span class="question-number">第 {{ number }} / {{ total }} 题</span>
      <span class="question-mastered-count">已掌握 {{ mastered }} 题</span>
      <button class="icon-button favorite-button" :class="{ selected: favorite }" :aria-pressed="favorite" :aria-label="favorite ? '取消收藏' : '收藏题目'" @click="emit('favorite')"><AppIcon name="star" :size="25" /></button>
    </div>
    <div class="question-heading">
      <h2><TermText :text="q.q" @term="emit('term', $event)" />
        <button type="button" class="icon-button question-copy-title" aria-label="复制题目标题" title="复制题目标题" @click="copyTitle">
          <AppIcon name="copy" :size="16" />
        </button>
      </h2>
    </div>
    <div class="answer-switch" role="tablist" aria-label="答案、理解与点评">
      <button id="answer-tab" role="tab" :aria-selected="panel === 'answer'" aria-controls="answer-panel" :class="{ active: panel === 'answer' }" @click="emit('panel', panel === 'answer' ? null : 'answer')"><AppIcon name="bulb" :size="21" />答案</button>
      <button id="note-tab" role="tab" :aria-selected="panel === 'note'" aria-controls="note-panel" :class="{ active: panel === 'note' }" @click="emit('panel', panel === 'note' ? null : 'note')"><AppIcon name="note" :size="20" />理解<span v-if="hasNote" class="tab-completion"><AppIcon name="check" :size="12" /><span class="sr-only">已保存</span></span></button>
      <button id="feedback-tab" role="tab" :aria-selected="panel === 'feedback'" aria-controls="feedback-panel" :class="{ active: panel === 'feedback' }" @click="emit('panel', panel === 'feedback' ? null : 'feedback')"><AppIcon name="spark" :size="19" />点评<span v-if="user && feedback?.content" class="tab-completion"><AppIcon name="check" :size="12" /><span class="sr-only">已生成</span></span></button>
    </div>
    <section v-show="panel === 'answer'" id="answer-panel" class="answer-surface" role="tabpanel" aria-labelledby="answer-tab">
      <div class="answer-panel-heading">
        <h3><AppIcon name="file" :size="20" />{{ answerKind }}</h3>
        <button v-if="text || q.pre" type="button" class="icon-button" aria-label="全屏预览参考答案"
          title="全屏预览" @click="openAnswerPreview"><AppIcon name="maximize" :size="18" /></button>
      </div>
      <AnswerContent :q="q" :text="text" @term="emit('term', $event)" />
      <div class="answer-footer"><span role="status">{{ copyStatus }}</span><button class="icon-button" aria-label="复制答案" @click="copyAnswer"><AppIcon name="copy" :size="18" /></button></div>
    </section>
    <dialog ref="previewDialog" class="answer-preview" aria-label="参考答案全屏预览" @close="closeAnswerPreview">
      <header class="answer-preview-bar">
        <h2>{{ answerKind }}</h2>
        <span class="answer-preview-term-status" role="status">{{ termStatus }}</span>
        <button v-if="saveTerm" type="button" class="soft-button answer-preview-add" @pointerdown="rememberPreviewSelection"
          @click="confirmPreviewTerm"><AppIcon name="plus" :size="16" />加入专业名称</button>
        <button type="button" class="icon-button" aria-label="关闭全屏预览" autofocus
          @click="previewDialog?.close()"><AppIcon name="close" :size="22" /></button>
      </header>
      <div v-if="previewOpen" class="answer-preview-scroll">
        <div ref="previewContent" class="answer-preview-content">
          <h3>{{ q.q }}</h3>
          <AnswerContent :q="q" :text="text" @term="openPreviewTerm" />
        </div>
      </div>
    </dialog>
    <dialog ref="termDialog" class="answer-term-dialog" aria-label="确认加入专业名称">
      <form @submit.prevent="addPreviewTerm">
        <h2>加入专业名称</h2>
        <label>英文名称<input v-model="termDraft" type="text" lang="en" maxlength="80" required
          autocapitalize="off" spellcheck="false" autofocus placeholder="可先在答案中选中词语" @input="prefillTermMeaning"></label>
        <label>中文释义（可选）<input v-model="termMeaning" type="text" maxlength="120"
          placeholder="未找到释义时可手动填写" @input="meaningEdited = true"></label>
        <p v-if="termError" class="feedback-error" role="alert">{{ termError }}</p>
        <div>
          <button type="button" class="soft-button" @click="termDialog?.close()">取消</button>
          <button type="submit" class="primary-button">确认加入</button>
        </div>
      </form>
    </dialog>
    <section v-show="panel === 'note'" id="note-panel" class="answer-surface note-surface" role="tabpanel" aria-labelledby="note-tab">
      <template v-if="user">
        <label class="sr-only" :for="`modern-note-${q.id}`">本题私人备注</label>
        <textarea :id="`modern-note-${q.id}`" :value="draft?.value || ''" maxlength="10000" placeholder="记下你的理解、易错点和项目经验…" :disabled="!draft?.loaded" @input="update({ value: $event.target.value, dirty: true, message: '尚未保存' })"></textarea>
        <div class="note-actions">
          <small role="status">{{ draft?.message || (busy ? '正在读取…' : '仅本人可见') }}</small>
          <button v-if="draft?.loaded" type="button" class="delete-note" :disabled="busy" @click="saveNote(true)">
            <AppIcon name="trash" :size="17" />删除备注
          </button>
          <button v-if="draft?.loaded" type="button" class="primary-button save-note" :disabled="busy" @click="saveNote()">
            <AppIcon name="check" :size="17" />保存
          </button>
          <button v-else-if="!busy" type="button" class="soft-button save-note" @click="loadNote">重新读取</button>
        </div>
      </template>
      <div v-else class="note-login">
        <p>登录后可保存只有你能看到的复习笔记。</p>
        <button type="button" class="soft-button" @click="emit('login')">去登录<AppIcon name="right" :size="15" /></button>
      </div>
    </section>
    <section v-show="panel === 'feedback'" id="feedback-panel" class="answer-surface feedback-surface" role="tabpanel" aria-labelledby="feedback-tab">
      <div v-if="!user" class="note-login">
        <p>登录后可以生成和查看本题的私人点评。</p>
        <button type="button" class="soft-button" @click="emit('login')">去登录<AppIcon name="right" :size="15" /></button>
      </div>
      <template v-else>
        <div class="feedback-heading">
          <h3><AppIcon name="spark" :size="19" />AI 面试点评</h3>
          <span v-if="feedbackScore !== null" class="feedback-score" :class="{ 'feedback-score-low': feedbackScore < 60 }">
            <strong>{{ feedbackScore }}</strong><span>/ 100 · {{ feedbackScore >= 60 ? '及格' : '未及格' }}</span>
          </span>
        </div>
        <p class="feedback-help">将已保存的理解与参考答案发送给 AI，分析遗漏重点和常见面试考点。结果仅本人可见。</p>
        <p v-if="draft?.dirty || feedback?.stale" class="feedback-help">{{ draft?.dirty ? '请先保存修改后的理解。' : '理解已更新，当前显示的是上一次点评。' }}</p>
        <div class="feedback-progress" role="status">
          <span v-if="feedbackStreaming" class="feedback-stage">
            <span class="feedback-stage-spinner" aria-hidden="true"></span>
            {{ feedbackStageLabels[feedbackStage] }}
          </span>
        </div>
        <div v-if="feedbackLines.length" class="feedback-content" :class="{ 'feedback-live': feedbackStreaming }">
          <component v-for="(line, index) in feedbackLines" :key="index" :is="line.title ? 'h4' : 'p'"
            :class="{ 'feedback-section-title': line.title, 'feedback-issue': line.issue }">
            <template v-if="line.title">{{ line.title }}</template>
            <template v-else><strong v-if="line.label">{{ line.label }}：</strong>{{ line.text }}</template>
            <span v-if="feedbackStreaming && index === feedbackLines.length - 1" class="feedback-cursor" aria-hidden="true"></span>
          </component>
        </div>
        <p v-if="feedbackError" class="feedback-error" role="alert">{{ feedbackError }}</p>
        <button v-if="feedbackError.includes('次数不足')" type="button" class="soft-button" @click="emit('billing')">查看套餐与购买</button>
        <button v-if="!feedbackStreaming" type="button" class="primary-button" :disabled="feedbackBusy || confirmingFeedback || draft?.dirty" @click="generateFeedback">{{ feedbackBusy ? '读取中…' : !feedback ? '重新读取点评' : feedback.content ? '重新生成点评' : '生成点评' }}</button>
      </template>
    </section>
    <p v-if="!panel" class="answer-collapsed">先口述一遍，再展开答案对照</p>
  </article>
</template>
