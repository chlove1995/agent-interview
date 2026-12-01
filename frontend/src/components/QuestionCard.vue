<script setup>
import { confirmNoteDeletion } from '../confirm.js'
import { computed, ref, watch } from 'vue'
import { api } from '../api.js'
import { levels, plainText } from '../bank.js'

const props = defineProps({
  question: { type: Object, required: true },
  number: Number,
  done: Boolean,
  open: Boolean,
  user: { type: Object, default: null },
  draft: { type: Object, default: null },
  compact: { type: Boolean, default: false },
  panel: { type: String, default: null },
})
const emit = defineEmits(['toggle', 'panel', 'mark', 'draft', 'expired'])
const busy = ref(false), noteOpen = ref(false), infoOpen = ref(false), moreOpen = ref(false)
const q = computed(() => props.question)
const sourceLabel = computed(() => q.value.src === 'import' ? '图片入库' : q.value.src === 'local' ? `本地面经${q.value.count > 1 ? ` · ${q.value.count} 次` : ''}` : '网上题库')
const answerShown = computed(() => props.compact ? props.panel === 'answer' : props.open)
const noteVisible = computed(() => !props.compact || noteOpen.value)
const hasNote = computed(() => !!(props.draft?.value || '').trim())
const referenceLinks = computed(() => (Array.isArray(q.value.answer_sources) ? q.value.answer_sources : []).filter(link => typeof link === 'string' && /^https:\/\//i.test(link)))
const text = computed(() => q.value.reference_answer || plainText(q.value.a))
const answerKind = computed(() => q.value.answer_review === 'ai_generated_user_confirmed' ? 'AI 生成参考（已确认入库）' : q.value.reference_answer ? '参考答案' : q.value.a ? '答题骨架' : '暂无答案')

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
  if (value !== 'note') { infoOpen.value = false; moreOpen.value = false }
})
</script>

<template>
  <article class="q" :class="{ done, open: answerShown, compact }">
    <div class="q-num">{{ String(number).padStart(3, '0') }}</div>
    <div class="q-body">
      <!-- Reader layout (desktop): unchanged. -->
      <template v-if="!compact">
        <button class="q-text question-title" :aria-expanded="answerShown" @click="emit('toggle')">{{ q.q }}</button>
        <div class="q-meta">
          <span class="tag" :class="q.src === 'local' ? 't-local' : 't-web'">{{ sourceLabel }}</span>
          <span v-if="levels[q.lv]" class="tag" :class="levels[q.lv][1]">{{ levels[q.lv][0] }}</span>
          <span v-if="q.company || q.co" class="tag t-co">{{ q.company || q.co }}{{ q.date ? ` · ${q.date}` : '' }}</span>
        </div>
        <div class="q-actions">
          <button class="linkbtn" :aria-expanded="answerShown" @click="emit('toggle')">{{ answerShown ? '收起答案 ↑' : '展开答案 ↓' }}</button>
          <button class="mark" :class="{ on: done }" :aria-pressed="done" @click="emit('mark')">{{ done ? '✓ 已掌握' : '标记掌握' }}</button>
        </div>
        <div v-show="answerShown" class="answer">
          <span class="lbl">{{ q.answer_review === 'ai_generated_user_confirmed' ? 'AI 生成参考回答（需结合资料核验）' : q.reference_answer ? '公共参考答案（管理员维护）' : q.a ? '答题骨架（待核验）' : '提示' }}</span>
          <p class="answer-text">{{ text || '这题暂无参考答案。按「概念 → 机制 → 落地 → 边界」练习回答，再结合自己的真实项目细节。' }}</p>
          <pre v-if="q.pre">{{ q.pre }}</pre>
          <div v-if="q.f" class="follow"><b>下一句追问：</b>{{ q.f }}</div>
          <p v-if="q.file" class="srcnote">面经出处：<code>{{ q.file }}</code></p>
          <p v-if="referenceLinks.length"><a v-for="(link, i) in referenceLinks" :key="link" :href="link" target="_blank" rel="noopener noreferrer">参考资料 {{ i + 1 }} ↗　</a></p>
        </div>
        <section class="private-note">
          <b>我的私人备注</b><small>仅本人账号可见 · 最多 10,000 字 · 点击保存后同步</small>
          <template v-if="user">
            <button v-if="!draft?.loaded" class="btn" :disabled="busy" @click="loadNote">{{ busy ? '读取中…' : '查看 / 编辑我的备注' }}</button>
            <template v-else>
              <label class="sr-only" :for="`note-${q.id}`">本题私人备注</label>
              <textarea :id="`note-${q.id}`" :value="draft.value" maxlength="10000" @input="update({ value: $event.target.value, dirty: true, message: '尚未保存' })"></textarea>
              <button class="btn" :disabled="busy" @click="saveNote()">保存备注</button>
              <button class="btn" :disabled="busy" @click="saveNote(true)">删除备注</button>
            </template>
            <small role="status">{{ draft?.message }}</small>
          </template>
          <small v-else>请先登录，再记录自己的理解和项目经验。</small>
        </section>
      </template>

      <!-- Mobile layout: question + two icon tabs (answer / my note). Nothing else. -->
      <template v-else>
        <div class="mq-head">
          <button class="q-text question-title mq-text" :aria-expanded="answerShown" @click="emit('panel', answerShown ? null : 'answer')">{{ q.q }}</button>
          <button class="mq-info" :aria-expanded="infoOpen" aria-label="题目来源与补充信息" @click="infoOpen = !infoOpen">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg>
          </button>
        </div>
        <div v-show="infoOpen" class="mq-info-panel">
          <div><span>来源</span><b>{{ sourceLabel }}</b></div>
          <div v-if="levels[q.lv]"><span>标记</span><b>{{ levels[q.lv][0] }}</b></div>
          <div v-if="q.company || q.co"><span>出处</span><b>{{ q.company || q.co }}{{ q.date ? ` · ${q.date}` : '' }}</b></div>
          <div v-if="q.file"><span>面经</span><b><code>{{ q.file }}</code></b></div>
        </div>
        <div class="mq-switch" role="tablist" aria-label="答案与备注">
          <button class="mq-tab" :class="{ on: panel === 'answer' }" role="tab" :aria-selected="panel === 'answer'" @click="emit('panel', panel === 'answer' ? null : 'answer')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/></svg>
            <span>答案</span>
            <svg class="mq-chev" :class="{ rot: panel === 'answer' }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>
          </button>
          <button class="mq-tab" :class="{ on: panel === 'note' }" role="tab" :aria-selected="panel === 'note'" @click="emit('panel', panel === 'note' ? null : 'note')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>
            <span>我的备注</span>
            <i v-if="hasNote" class="mq-dot" aria-label="已有备注"></i>
            <svg class="mq-chev" :class="{ rot: panel === 'note' }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>
          </button>
        </div>

        <div v-show="panel === 'answer'" class="mq-panel mq-answer">
          <span class="mq-kind">{{ answerKind }}</span>
          <p class="answer-text">{{ text || '这题暂无参考答案。按「概念 → 机制 → 落地 → 边界」练习回答，再结合自己的真实项目细节。' }}</p>
          <pre v-if="q.pre">{{ q.pre }}</pre>
          <button v-if="q.f || q.file || referenceLinks.length" class="mq-more" :aria-expanded="moreOpen" @click="moreOpen = !moreOpen">
            <svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/></svg>
            追问与出处
          </button>
          <div v-show="moreOpen" class="mq-more-body">
            <p v-if="q.f"><b>下一句追问：</b>{{ q.f }}</p>
            <p v-if="q.file">面经出处：<code>{{ q.file }}</code></p>
            <p v-if="referenceLinks.length"><a v-for="(link, i) in referenceLinks" :key="link" :href="link" target="_blank" rel="noopener noreferrer">参考资料 {{ i + 1 }} ↗　</a></p>
          </div>
        </div>

        <div v-show="panel === 'note'" class="mq-panel mq-note">
          <template v-if="user">
            <label class="sr-only" :for="`note-${q.id}`">本题私人备注</label>
            <textarea :id="`note-${q.id}`" :value="draft?.value || ''" maxlength="10000" placeholder="写下你的理解和项目经验…" :disabled="!draft?.loaded" @input="update({ value: $event.target.value, dirty: true, message: '尚未保存' })"></textarea>
            <div class="mq-note-actions">
              <small role="status">{{ draft?.message || (draft?.loaded ? '仅本人可见' : '') }}</small>
              <button class="mq-icon-btn" aria-label="保存备注" title="保存备注" :disabled="busy || !draft?.loaded" @click="saveNote()">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>
              </button>
              <button class="mq-icon-btn del" aria-label="删除备注" title="删除备注" :disabled="busy || !draft?.loaded" @click="saveNote(true)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5"/></svg>
              </button>
            </div>
          </template>
          <p v-else class="mq-login">请先登录，再记录自己的理解和项目经验。</p>
        </div>
      </template>
    </div>
  </article>
</template>
