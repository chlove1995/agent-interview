<script setup>
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { collectTerms, findTermMeaning } from '../../terms.js'
const props = defineProps({ questions: Array, savedTerms: Array, selected: String, backLabel: String })
defineEmits(['back', 'select-question'])
const query = ref(''), message = ref(''), speaking = ref(''), slow = ref(false)
const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('')
const pageSize = 48
const terms = computed(() => {
  const indexed = new Map(collectTerms(props.questions).map(term => [term.key, term]))
  for (const item of props.savedTerms || []) {
    if (typeof item?.word !== 'string' || !item.word.trim()) continue
    const key = item.word.toLowerCase()
    const index = props.questions.findIndex(question => question.id === item.questionId)
    const question = props.questions[index]
    const meaning = item.meaning || findTermMeaning(item.word, question?.reference_answer, question?.a, question?.q, question?.f)
    if (!indexed.has(key)) {
      indexed.set(key, {
        key, word: item.word, count: question ? 1 : 0, meaning,
        questions: question ? [{ id: question.id, number: index + 1, title: question.q }] : [],
      })
    }
    const term = indexed.get(key)
    term.saved = true
    if (meaning) term.meaning = meaning
  }
  return [...indexed.values()].sort((a, b) => a.word.localeCompare(b.word, 'en'))
})
const personalTerms = computed(() => terms.value.filter(term => term.saved))
const initials = computed(() => new Set(terms.value.map(term => term.key[0].toUpperCase())))
const letter = ref(props.selected?.[0]?.toUpperCase() || alphabet.find(initial => initials.value.has(initial)) || '')
const selectedKey = ref(props.selected?.toLowerCase() || '')
const selectedTerm = computed(() => terms.value.find(term => term.key === selectedKey.value))
const detail = ref(null)
const limit = ref(pageSize)
const results = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  return terms.value.filter(term => (!letter.value || term.key[0] === letter.value.toLowerCase()) && term.key.includes(keyword))
})
function selectLetter(initial) {
  letter.value = initial
  query.value = ''
  limit.value = pageSize
}
function search() {
  letter.value = ''
  limit.value = pageSize
}
async function selectTerm(term) {
  message.value = ''
  selectedKey.value = term.key
  await nextTick()
  detail.value?.focus()
}
const available = typeof window !== 'undefined' && 'speechSynthesis' in window
function stop() { if (available) window.speechSynthesis.cancel(); speaking.value = '' }
function speak(word) {
  if (!available) { message.value = '当前浏览器不支持朗读，请使用 Chrome、Edge 或 Safari。'; return }
  stop()
  const utterance = new SpeechSynthesisUtterance(word)
  utterance.lang = 'en-US'
  utterance.rate = slow.value ? 0.65 : 0.9
  const voice = window.speechSynthesis.getVoices().find(v => /^en[-_]/i.test(v.lang))
  if (voice) utterance.voice = voice
  utterance.onend = () => { speaking.value = '' }
  utterance.onerror = () => { speaking.value = ''; message.value = '朗读未完成，请检查设备语音设置后重试。' }
  speaking.value = word
  window.speechSynthesis.speak(utterance)
}
async function copy(word) {
  try { await navigator.clipboard.writeText(word); message.value = `已复制 ${word}` }
  catch { message.value = '复制失败，请长按英文手动复制。' }
}
const practicing = ref(false)
const spelling = ref('')
const feedback = ref('')
const spellingInput = ref(null)

async function startPractice() {
  stop()
  message.value = ''
  spelling.value = ''
  feedback.value = ''
  practicing.value = true
  await nextTick()
  spellingInput.value?.focus()
}
function checkSpelling() {
  if (!spelling.value.trim()) {
    feedback.value = '请先输入拼写。'
    return
  }
  feedback.value = spelling.value.trim().toLowerCase() === selectedTerm.value.key
    ? '拼写正确！'
    : '还差一点，再试试。'
}
async function closePractice() {
  stop()
  message.value = ''
  practicing.value = false
  await nextTick()
  detail.value?.focus()
}
onBeforeUnmount(stop)
</script>
<template>
  <section class="terms-page">
    <div class="terms-toolbar">
      <button type="button" class="soft-button terms-back" :aria-label="backLabel" @click="$emit('back')"><AppIcon name="left" :size="22" /></button>
      <h1>专业名称</h1>
      <span class="count-pill">共 {{ terms.length }} 个</span>
    </div>

    <label v-show="!practicing" class="sr-only" for="term-search">搜索英文名称</label>
    <input v-show="!practicing" id="term-search" v-model="query" type="search" placeholder="搜索英文名称" @input="search">

    <article v-if="selectedTerm && !practicing" ref="detail" class="term-card" tabindex="-1" :aria-label="selectedTerm.word">
      <div class="term-title">
        <h2 lang="en">{{ selectedTerm.word }}</h2>
        <span class="term-meaning">{{ selectedTerm.meaning || '暂无中文释义' }}</span>
      </div>
      <small>出现于 {{ selectedTerm.count }} 道题</small>
      <div v-if="selectedTerm.questions.length" :key="selectedTerm.key" class="term-related">
        <button type="button" class="term-question-link" @click="$emit('select-question', selectedTerm.questions[0].id)">
          <span>第 {{ selectedTerm.questions[0].number }} 题 · {{ selectedTerm.questions[0].title }}</span>
          <AppIcon name="right" :size="18" />
        </button>
        <details v-if="selectedTerm.questions.length > 1">
          <summary>展开其他 {{ selectedTerm.questions.length - 1 }} 道相关题</summary>
          <button v-for="question in selectedTerm.questions.slice(1)" :key="question.id" type="button" class="term-question-link" @click="$emit('select-question', question.id)">
            <span>第 {{ question.number }} 题 · {{ question.title }}</span>
            <AppIcon name="right" :size="18" />
          </button>
        </details>
      </div>
      <div class="term-actions">
        <button class="primary-button" :aria-label="(speaking === selectedTerm.word ? '停止朗读 ' : '朗读 ') + selectedTerm.word" @click="speaking === selectedTerm.word ? stop() : speak(selectedTerm.word)">{{ speaking === selectedTerm.word ? '停止朗读' : '朗读' }}</button>
        <button class="soft-button" :aria-label="'复制 ' + selectedTerm.word" @click="copy(selectedTerm.word)">复制</button>
        <button type="button" class="soft-button" @click="startPractice">拼写练习</button>
        <label class="term-speed"><input v-model="slow" type="checkbox">慢速朗读</label>
      </div>
      <p v-if="message" role="status">{{ message }}</p>
    </article>

    <article v-if="practicing && selectedTerm" class="term-card" aria-labelledby="spelling-heading">
      <div class="terms-toolbar">
        <h2 id="spelling-heading">拼写练习</h2>
        <button type="button" class="soft-button" @click="closePractice">结束练习</button>
      </div>
      <p>{{ selectedTerm.meaning ? '中文提示：' + selectedTerm.meaning : '听发音后，输入英文拼写。' }}</p>
      <form class="spelling-form" @submit.prevent="checkSpelling">
        <label for="term-spelling">英文拼写</label>
        <input id="term-spelling" ref="spellingInput" v-model="spelling" type="text" lang="en" autocomplete="off" autocapitalize="off" :spellcheck="false" @input="feedback = ''">
        <div class="term-actions">
          <button type="submit" class="primary-button">检查拼写</button>
          <button type="button" class="soft-button" @click="speak(selectedTerm.word)">听发音</button>
          <button type="button" class="soft-button" @click="feedback = '正确拼写：' + selectedTerm.word">查看答案</button>
        </div>
        <p v-if="feedback" role="status">{{ feedback }}</p>
        <p v-if="message" role="status">{{ message }}</p>
      </form>
    </article>

    <section v-if="!practicing && personalTerms.length" class="term-directory">
      <div class="terms-toolbar"><h2>我加入的名称</h2><span class="count-pill">{{ personalTerms.length }} 个</span></div>
      <ul class="term-list">
        <li v-for="term in personalTerms" :key="term.key">
          <button type="button" lang="en" :aria-pressed="selectedKey === term.key" @click="selectTerm(term)">{{ term.word }}</button>
        </li>
      </ul>
    </section>

    <section v-show="!practicing" class="term-directory">
      <div class="terms-toolbar"><h2>名称总览</h2><span class="count-pill" aria-live="polite">{{ results.length }} 个</span></div>
      <div class="term-index" role="group" aria-label="按首字母筛选">
        <button type="button" :aria-pressed="!letter" @click="selectLetter('')">全部</button>
        <button v-for="initial in alphabet" :key="initial" type="button" :aria-pressed="letter === initial" :disabled="!initials.has(initial)" @click="selectLetter(initial)">{{ initial }}</button>
      </div>
      <ul v-if="results.length" class="term-list">
        <li v-for="term in results.slice(0, limit)" :key="term.key">
          <button type="button" lang="en" :aria-pressed="selectedKey === term.key" @click="selectTerm(term)">{{ term.word }}</button>
        </li>
      </ul>
      <p v-else class="term-empty">没有匹配的名称</p>
      <button v-if="results.length > limit" class="soft-button" @click="limit += pageSize">查看更多（剩余 {{ results.length - limit }} 个）</button>
    </section>
  </section>
</template>
