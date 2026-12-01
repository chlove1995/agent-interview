<script setup>
import { computed, ref, watch } from 'vue'
import AuthPanel from './AuthPanel.vue'
import QuestionCard from './QuestionCard.vue'
import QuestionImport from './QuestionImport.vue'
import guide from '../guide.html?raw'
import { resetFilters } from '../bank.js'

const props = defineProps({ questions: Array, categories: Array, sources: Array, filters: Object, done: Object, drafts: Object, user: Object, epoch: Number, loading: Boolean, error: String, warning: String, theme: String })
const emit = defineEmits(['session', 'draft', 'mark', 'theme', 'download', 'retry', 'imported'])
const tabs = [['study', '刷题', '▤'], ['guide', '备考', '▧'], ['sources', '入库', '＋'], ['profile', '我的', '○']]
const tab = ref('study'), index = ref(0), panel = ref(null), filtersOpen = ref(false)
const current = computed(() => props.questions[index.value])
const category = computed(() => props.categories.find(c => c.k === props.filters.cat)?.n.replace(/^\d+\s*/, '') || '全部题目')
const mastered = computed(() => Object.values(props.done).filter(Boolean).length)
const position = computed(() => props.questions.length ? index.value + 1 : 0)
const percent = computed(() => props.questions.length ? (index.value + 1) / props.questions.length * 100 : 0)
const pageTitle = computed(() => tabs.find(t => t[0] === tab.value)[1])
const subtitle = computed(() => ({
  guide: '按主题和追问方向复习',
  sources: '图片识别 · 校对问答 · 确认入库',
  profile: '账号、进度与阅读设置',
})[tab.value] || '')
watch(() => [props.filters.cat, props.filters.src, props.filters.kw, props.filters.sort, props.filters.tags.join(',')], () => { index.value = 0; panel.value = null })
watch(() => props.questions.length, length => { index.value = Math.max(0, Math.min(index.value, length - 1)) })
function turn(delta) {
  index.value = Math.max(0, Math.min(index.value + delta, props.questions.length - 1))
  panel.value = null
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function switchTab(value) { tab.value = value; window.scrollTo({ top: 0 }) }
function resetSearch() {
  resetFilters(props.filters)
  index.value = 0
  panel.value = null
}
</script>

<template>
  <div class="mobile-app">
    <!-- Fixed identity + progress. One line of context, never two. -->
    <div class="m-top">
      <header class="m-head">
        <div class="m-head-main">
          <span class="m-dot" aria-hidden="true"></span>
          <span class="m-head-title">{{ pageTitle }}</span>
          <span v-if="tab === 'study'" class="m-head-cat">{{ category }}</span>
        </div>
        <button v-if="tab === 'study'" class="m-head-btn" :aria-expanded="filtersOpen" aria-controls="study-filters" @click="filtersOpen = !filtersOpen"><span class="m-head-btn-icon" aria-hidden="true">⌕</span>{{ filtersOpen ? '收起' : '筛选' }}</button>
        <span v-else class="m-head-user">{{ user?.username || '未登录' }}</span>
      </header>
      <div class="m-progress" aria-live="polite">
        <div class="m-progress-line">
          <template v-if="tab === 'study'"><strong>第 {{ position }} 题</strong><span class="m-sub">{{ position }} / {{ questions.length }} · 已掌握 {{ mastered }}</span></template>
          <template v-else><strong>{{ pageTitle }}</strong><span class="m-sub">{{ subtitle }}</span></template>
        </div>
        <div v-if="tab === 'study'" class="m-progress-track" aria-hidden="true"><i :style="{ width: `${percent}%` }"></i></div>
      </div>
    </div>

    <main class="mobile-content">
      <p v-if="loading" role="status" class="notice">正在加载题库…</p>
      <p v-else-if="error" role="alert" class="notice">{{ error }} <button class="btn" @click="emit('retry')">重试</button></p>
      <template v-else-if="tab === 'study'">
        <section v-if="filtersOpen" id="study-filters" class="m-filter" aria-label="题目筛选">
          <label>搜索<input v-model="filters.kw" type="search" placeholder="题目、公司、关键词"></label>
          <label>分类<select v-model="filters.cat"><option value="all">全部题目</option><option v-for="c in categories" :key="c.k" :value="c.k">{{ c.n }}</option></select></label>
          <label>来源<select v-model="filters.src"><option value="all">全部来源</option><option value="web">网上题库</option><option value="local">本地面经</option></select></label>
          <label>排序<select v-model="filters.sort"><option value="default">默认顺序</option><option value="freq">出现频次</option><option value="todo">只看未掌握</option></select></label>
          <div class="study-tags"><label v-for="[value, label] in [['hot','高频'],['new','新热点'],['deep','进阶'],['done','已掌握']]" :key="value"><input v-model="filters.tags" type="checkbox" :value="value">{{ label }}</label></div>
          <button class="btn" @click="resetSearch">重置 · 查看全部题目</button>
          <button class="btn solid" @click="filtersOpen = false">开始刷题 · {{ questions.length }} 题</button>
        </section>
        <Transition name="question-page" mode="out-in">
          <div v-if="current" :key="`${epoch}:${current.id}`" class="m-stage">
            <QuestionCard :question="current" :number="index + 1" :done="!!done[current.id]" :user="user" :draft="drafts[current.id]" compact :panel="panel" @panel="panel = $event" @mark="emit('mark', current.id)" @draft="emit('draft', current.id, $event)" />
          </div>
          <p v-else class="notice">没有匹配的题目，请调整筛选。</p>
        </Transition>
      </template>
      <!-- Bundled static guide, never user HTML. -->
      <section v-else-if="tab === 'guide'" class="prose" v-html="guide"></section>
      <QuestionImport v-else-if="tab === 'sources'" :key="user?.id || 'guest'" :user="user" :categories="categories" @imported="emit('imported')" />
      <section v-else class="study-profile">
        <AuthPanel :user="user" :configured="true" @session="emit('session', $event)" />
        <section class="profile-panel"><h2>复习进度</h2><strong>{{ mastered }} <small>题已掌握</small></strong><p>掌握标记按账号保存在本机。</p></section>
        <section class="profile-panel"><h2>阅读设置</h2><button class="btn" :aria-pressed="theme === 'dark'" @click="emit('theme', theme === 'dark' ? 'light' : 'dark')">{{ theme === 'dark' ? '切换日间模式' : '切换夜间模式' }}</button></section>
        <section class="profile-panel"><h2>题库与导出</h2><p>{{ warning || '云端题库已连接' }}</p><button class="btn" @click="emit('download')">导出 Markdown</button><p>导出不包含私人备注。</p></section>
      </section>
    </main>

    <!-- Primary actions stay reachable; progress is not repeated down here. -->
    <nav v-if="tab === 'study'" class="m-actions" aria-label="切换题目">
      <button class="m-act ghost" :disabled="index === 0 || !questions.length" @click="turn(-1)">上一题</button>
      <button class="m-act mark" :class="{ on: current && !!done[current.id] }" :aria-pressed="!!(current && done[current.id])" :disabled="!current" @click="current && emit('mark', current.id)">{{ current && done[current.id] ? '✓ 已掌握' : '标记掌握' }}</button>
      <button class="m-act primary" :disabled="index >= questions.length - 1" @click="turn(1)">下一题</button>
    </nav>
    <nav class="m-tabs" aria-label="移动端主导航"><button v-for="[value, label, icon] in tabs" :key="value" :class="{ active: tab === value }" :aria-current="tab === value ? 'page' : undefined" @click="switchTab(value)"><span aria-hidden="true">{{ icon }}</span>{{ label }}</button></nav>
  </div>
</template>
