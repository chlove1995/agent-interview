<script setup>
import { computed, ref } from 'vue'
import { api } from '../api.js'
import { levels, plainText } from '../bank.js'

const props = defineProps({ question: { type: Object, required: true }, number: Number, done: Boolean, open: Boolean, user: { type: Object, default: null }, draft: { type: Object, default: null } })
const emit = defineEmits(['toggle', 'mark', 'draft', 'expired'])
const busy = ref(false)
const q = computed(() => props.question)
const referenceLinks = computed(() => (Array.isArray(q.value.answer_sources) ? q.value.answer_sources : []).filter(link => typeof link === 'string' && /^https:\/\//i.test(link)))
const text = computed(() => q.value.reference_answer || plainText(q.value.a))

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
  if (remove && !window.confirm('确定删除本题备注和当前草稿？')) return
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
</script>

<template>
  <article class="q" :class="{ done, open }">
    <div class="q-num">{{ String(number).padStart(3, '0') }}</div>
    <div>
      <button class="q-text question-title" :aria-expanded="open" @click="emit('toggle')">{{ q.q }}</button>
      <div class="q-meta">
        <span class="tag" :class="q.src === 'local' ? 't-local' : 't-web'">{{ q.src === 'local' ? `本地面经${q.count > 1 ? ` · ${q.count} 次` : ''}` : '网上题库' }}</span>
        <span v-if="levels[q.lv]" class="tag" :class="levels[q.lv][1]">{{ levels[q.lv][0] }}</span>
        <span v-if="q.company || q.co" class="tag t-co">{{ q.company || q.co }}{{ q.date ? ` · ${q.date}` : '' }}</span>
      </div>
      <div class="q-actions">
        <button class="linkbtn" :aria-expanded="open" @click="emit('toggle')">{{ open ? '收起答案 ↑' : '展开答案 ↓' }}</button>
        <button class="mark" :class="{ on: done }" :aria-pressed="done" @click="emit('mark')">{{ done ? '✓ 已掌握' : '标记掌握' }}</button>
      </div>
      <div v-show="open" class="answer">
        <span class="lbl">{{ q.reference_answer ? '公共参考答案（管理员维护）' : q.a ? '答题骨架（待核验）' : '提示' }}</span>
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
    </div>
  </article>
</template>
