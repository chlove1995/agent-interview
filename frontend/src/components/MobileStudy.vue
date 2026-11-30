<script setup>
import { computed, ref, watch } from 'vue'
import AuthPanel from './AuthPanel.vue'
import QuestionCard from './QuestionCard.vue'
import guide from '../guide.html?raw'

const props = defineProps({ questions: Array, categories: Array, sources: Array, filters: Object, done: Object, drafts: Object, user: Object, epoch: Number, loading: Boolean, error: String, warning: String, theme: String })
const emit = defineEmits(['session', 'draft', 'mark', 'theme', 'download', 'retry'])
const tab = ref('study'), index = ref(0), answerOpen = ref(false), filtersOpen = ref(false)
const current = computed(() => props.questions[index.value])
const category = computed(() => props.categories.find(c => c.k === props.filters.cat)?.n.replace(/^\d+\s*/, '') || '全部题目')
const mastered = computed(() => Object.values(props.done).filter(Boolean).length)
watch(() => [props.filters.cat, props.filters.src, props.filters.kw, props.filters.sort, props.filters.tags.join(',')], () => { index.value = 0; answerOpen.value = false })
watch(() => props.questions.length, length => { index.value = Math.max(0, Math.min(index.value, length - 1)) })
function turn(delta) {
  index.value = Math.max(0, Math.min(index.value + delta, props.questions.length - 1))
  answerOpen.value = false
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function switchTab(value) { tab.value = value; window.scrollTo({ top: 0 }) }
const tabs = [['study', '刷题', '▤'], ['guide', '备考', '▧'], ['sources', '资料', '↗'], ['profile', '我的', '○']]
</script>

<template>
  <div class="mobile-app">
    <header class="study-header"><div><span class="study-brand">AGENT / STUDY</span><h1>{{ tabs.find(t => t[0] === tab)[1] }}</h1></div><span class="study-user">{{ user?.username || '未登录' }}</span></header>
    <main class="mobile-content">
      <p v-if="loading" role="status" class="notice">正在加载题库…</p>
      <p v-else-if="error" role="alert">{{ error }} <button class="btn" @click="emit('retry')">重试</button></p>
      <template v-else-if="tab === 'study'">
        <div class="study-toolbar"><span>{{ category }}</span><button class="btn" :aria-expanded="filtersOpen" aria-controls="study-filters" @click="filtersOpen = !filtersOpen">{{ filtersOpen ? '收起筛选' : '搜索 / 筛选' }}</button></div>
        <section v-if="filtersOpen" id="study-filters" class="study-filter-panel" aria-label="题目筛选">
          <label>搜索<input v-model="filters.kw" type="search" placeholder="题目、公司、关键词"></label>
          <label>分类<select v-model="filters.cat"><option value="all">全部题目</option><option v-for="c in categories" :key="c.k" :value="c.k">{{ c.n }}</option></select></label>
          <label>来源<select v-model="filters.src"><option value="all">全部来源</option><option value="web">网上题库</option><option value="local">本地面经</option></select></label>
          <label>排序<select v-model="filters.sort"><option value="default">默认顺序</option><option value="freq">出现频次</option><option value="todo">只看未掌握</option></select></label>
          <div class="study-tags"><label v-for="[value, label] in [['hot','高频'],['new','新热点'],['deep','进阶'],['done','已掌握']]" :key="value"><input v-model="filters.tags" type="checkbox" :value="value">{{ label }}</label></div>
          <button class="btn solid" @click="filtersOpen = false">开始刷题 · {{ questions.length }} 题</button>
        </section>
        <div class="study-progress" aria-live="polite"><span>{{ questions.length ? index + 1 : 0 }} / {{ questions.length }}</span><span>一次专注一道题</span></div>
        <div class="study-progress-track"><i :style="{ width: `${questions.length ? (index + 1) / questions.length * 100 : 0}%` }"></i></div>
        <Transition name="question-page" mode="out-in">
          <QuestionCard v-if="current" :key="`${epoch}:${current.id}`" :question="current" :number="index + 1" :open="answerOpen" :done="!!done[current.id]" :user="user" :draft="drafts[current.id]" @toggle="answerOpen = !answerOpen" @mark="emit('mark', current.id)" @draft="emit('draft', current.id, $event)" />
          <p v-else class="notice">没有匹配的题目，请调整筛选。</p>
        </Transition>
        <nav class="study-turner" aria-label="切换题目"><button class="btn" :disabled="index === 0 || !questions.length" @click="turn(-1)">← 上一题</button><span>{{ questions.length ? index + 1 : 0 }} / {{ questions.length }}</span><button class="btn solid" :disabled="index >= questions.length - 1" @click="turn(1)">下一题 →</button></nav>
      </template>
      <!-- Bundled static guide, never user HTML. -->
      <section v-else-if="tab === 'guide'" class="prose" v-html="guide"></section>
      <section v-else-if="tab === 'sources'" class="prose"><h2>资料出处</h2><p>面经与答题骨架供练习参考，请结合官方资料核验。</p><div class="reslist"><a v-for="[label, link] in sources" :key="link" :href="/^https?:\/\//i.test(link) ? link : undefined" target="_blank" rel="noopener noreferrer">{{ label }} ↗</a></div></section>
      <section v-else class="study-profile">
        <AuthPanel :user="user" :configured="true" @session="emit('session', $event)" />
        <section class="profile-panel"><h2>复习进度</h2><strong>{{ mastered }} <small>题已掌握</small></strong><p>掌握标记按账号保存在本机。</p></section>
        <section class="profile-panel"><h2>阅读设置</h2><button class="btn" :aria-pressed="theme === 'dark'" @click="emit('theme', theme === 'dark' ? 'light' : 'dark')">{{ theme === 'dark' ? '切换日间模式' : '切换夜间模式' }}</button></section>
        <section class="profile-panel"><h2>题库与导出</h2><p>{{ warning || '云端题库已连接' }}</p><button class="btn" @click="emit('download')">导出 Markdown</button><p>导出不包含私人备注。</p></section>
      </section>
    </main>
    <nav class="study-tabs" aria-label="移动端主导航"><button v-for="[value, label, icon] in tabs" :key="value" :class="{ active: tab === value }" :aria-current="tab === value ? 'page' : undefined" @click="switchTab(value)"><span aria-hidden="true">{{ icon }}</span>{{ label }}</button></nav>
  </div>
</template>
