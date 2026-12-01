<script setup>
import { confirmNoteDeletion } from '../../confirm.js'
import { computed, ref, watch } from 'vue'
import { api } from '../../api.js'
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
})
const emit = defineEmits(['toggle', 'panel', 'mark', 'draft', 'expired', 'favorite'])
const busy = ref(false)
const q = computed(() => props.question)
const hasNote = computed(() => !!(props.draft?.value || '').trim())
const referenceLinks = computed(() => (Array.isArray(q.value.answer_sources) ? q.value.answer_sources : []).filter(link => typeof link === 'string' && /^https:\/\//i.test(link)))
const text = computed(() => q.value.reference_answer || plainText(q.value.a))
const answerKind = computed(() => q.value.answer_review === 'ai_generated_user_confirmed' ? 'AI 生成参考（已确认入库）' : q.value.reference_answer ? '参考答案' : q.value.a ? '答题骨架' : '暂无答案')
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
    update({ value: data.content, loaded: true, dirty: false, message: data.updated_at ? '已读取你的备注' : '还没有备注，写下你的理解吧' })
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
    update({ ...(remove ? { value: '' } : {}), dirty, message: dirty ? '已保存之前版本，当前修改尚未保存' : remove ? '已删除' : '已保存，仅你可见' })
  } catch (error) { update({ message: error.message + '；未保存的内容仍保留，请重试。' }) }
  finally { busy.value = false }
}
// Mobile: opening the note tab loads the note immediately, no second tap.
watch(() => props.panel, value => {
  if (value === 'note' && props.user && !props.draft?.loaded) loadNote()
})
</script>

<template>
  <article class="study-question" :class="{ mastered: done }" aria-label="当前面试题">
    <div class="question-meta"><span class="question-number">第 {{ number }} 题</span><span>{{ number }} / {{ total }} · 已掌握 {{ mastered }}</span></div>
    <div class="question-heading"><h2>{{ q.q }}</h2><button class="icon-button favorite-button" :class="{ selected: favorite }" :aria-pressed="favorite" :aria-label="favorite ? '取消收藏' : '收藏题目'" @click="emit('favorite')"><AppIcon name="star" :size="25" /></button></div>
    <div class="answer-switch" role="tablist" aria-label="答案与备注">
      <button id="answer-tab" role="tab" :aria-selected="panel === 'answer'" aria-controls="answer-panel" :class="{ active: panel === 'answer' }" @click="emit('panel', panel === 'answer' ? null : 'answer')"><AppIcon name="bulb" :size="21" />答案</button>
      <button id="note-tab" role="tab" :aria-selected="panel === 'note'" aria-controls="note-panel" :class="{ active: panel === 'note' }" @click="emit('panel', panel === 'note' ? null : 'note')"><AppIcon name="edit" :size="20" />我的备注<i v-if="hasNote" class="note-dot"></i></button>
    </div>
    <section v-show="panel === 'answer'" id="answer-panel" class="answer-surface" role="tabpanel" aria-labelledby="answer-tab">
      <h3><AppIcon name="file" :size="20" />{{ answerKind }}</h3>
      <p class="answer-prose">{{ text || '暂无参考答案，先尝试按概念、机制、落地与边界组织回答。' }}</p>
      <pre v-if="q.pre">{{ q.pre }}</pre>
      <details v-if="q.f || referenceLinks.length || q.file" class="answer-details"><summary>追问与参考资料</summary><p v-if="q.f">{{ q.f }}</p><p v-if="q.file" class="source-file">{{ q.file }}</p><a v-for="(link, i) in referenceLinks" :key="link" :href="link" target="_blank" rel="noopener noreferrer">参考资料 {{ i + 1 }} ↗</a></details>
      <div class="answer-footer"><span role="status">{{ copyStatus }}</span><button class="icon-button" aria-label="复制答案" @click="copyAnswer"><AppIcon name="copy" :size="18" /></button></div>
    </section>
    <section v-show="panel === 'note'" id="note-panel" class="answer-surface note-surface" role="tabpanel" aria-labelledby="note-tab">
      <h3><AppIcon name="edit" :size="20" />我的理解 <small>仅本人可见</small></h3>
      <template v-if="user">
        <label class="sr-only" :for="`modern-note-${q.id}`">本题私人备注</label>
        <textarea :id="`modern-note-${q.id}`" :value="draft?.value || ''" maxlength="10000" placeholder="记下你的理解、易错点和项目经验…" :disabled="!draft?.loaded" @input="update({ value: $event.target.value, dirty: true, message: '尚未保存' })"></textarea>
        <div class="note-actions"><small role="status">{{ draft?.message || (busy ? '正在读取…' : '仅本人可见') }}</small><button v-if="!draft?.loaded && !busy" class="soft-button" @click="loadNote">重新读取</button><button class="icon-button" :disabled="busy || !draft?.loaded" aria-label="删除备注" @click="saveNote(true)"><AppIcon name="trash" :size="19" /></button><button class="primary-button save-note" :disabled="busy || !draft?.loaded" @click="saveNote()"><AppIcon name="check" :size="17" />保存</button></div>
      </template>
      <p v-else class="note-login">请前往「我的」登录后，记录仅自己可见的复习笔记。</p>
    </section>
    <p v-if="!panel" class="answer-collapsed">先口述一遍，再展开答案对照</p>
  </article>
</template>
