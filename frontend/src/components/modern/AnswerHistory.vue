<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../../api.js'
import AppIcon from './AppIcon.vue'

const props = defineProps({ user: Object, questions: Array })
defineEmits(['back', 'login', 'select-question'])
const entries = ref([])
const loading = ref(false)
const error = ref('')
const dateLabel = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'full' })
const questionIndex = computed(() => new Map(props.questions.map((question, index) =>
  [question.id, { title: question.q, number: index + 1 }])))
const days = computed(() => {
  const groups = new Map()
  for (const entry of entries.value) {
    const date = new Date(entry.answered_at)
    const key = date.toDateString()
    if (!groups.has(key)) groups.set(key, { key, label: dateLabel.format(date), questions: new Map() })
    groups.get(key).questions.set(entry.question_id, questionIndex.value.get(entry.question_id))
  }
  return [...groups.values()]
})

async function load() {
  if (!props.user) return
  loading.value = true
  error.value = ''
  try {
    const data = await api('/history')
    entries.value = data.entries
  } catch (failure) {
    error.value = failure.message
  } finally {
    loading.value = false
  }
}
onMounted(load)
</script>

<template>
  <section class="terms-page history-page" aria-labelledby="answer-history-title">
    <div class="terms-toolbar">
      <button type="button" class="soft-button terms-back" aria-label="返回我的" @click="$emit('back')">
        <AppIcon name="left" :size="22" />
      </button>
      <h1 id="answer-history-title">答题历史</h1>
    </div>
    <div v-if="!user" class="empty-card">
      <p>登录后可以查看自己的答题历史。</p>
      <button type="button" class="soft-button" @click="$emit('login')">去登录</button>
    </div>
    <p v-else-if="loading" class="term-empty" role="status">正在读取答题历史…</p>
    <div v-else-if="error" class="empty-card">
      <p role="alert">{{ error }}</p>
      <button type="button" class="soft-button" @click="load">重新读取</button>
    </div>
    <div v-else-if="!days.length" class="empty-card">
      <p>保存一道题的「理解」后，就能在这里看到记录。</p>
    </div>
    <section v-for="day in days" :key="day.key" class="term-directory">
      <div class="terms-toolbar">
        <h2>{{ day.label }}</h2>
        <span class="count-pill">{{ day.questions.size }} 题</span>
      </div>
      <ul class="history-questions">
        <li v-for="[id, question] in day.questions" :key="id">
          <button v-if="question" type="button" class="term-question-link" @click="$emit('select-question', id)">
            <span><small>第 {{ question.number }} 题</small>{{ question.title }}</span>
            <AppIcon name="right" :size="16" />
          </button>
          <p v-else class="term-empty">题目暂不可用</p>
        </li>
      </ul>
    </section>
  </section>
</template>
