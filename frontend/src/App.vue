<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import AuthPanel from './components/AuthPanel.vue'
import QuestionCard from './components/QuestionCard.vue'
import QuestionImport from './components/QuestionImport.vue'
import MobileStudy from './components/modern/StudyApp.vue'
import './mobile-study.css'
import { api } from './api.js'
import { exportMarkdown, filterQuestions, migrateDone } from './bank.js'
import guide from './guide.html?raw'

const publicQuestions = ref([]), privateQuestions = ref([]), categories = ref([]), sources = ref([])
const details = reactive(new Map())
const pendingDetails = new Set()
const questions = computed(() => [
  ...publicQuestions.value.map(item => ({...item, ...details.get(item.id), answerPending: !details.has(item.id)})),
  ...privateQuestions.value,
])

async function prefetchQuestions(ids) {
  const missing = ids.filter(id => !details.has(id) && !pendingDetails.has(id))
  if (!missing.length || (ids.length > 5 && missing.length < 4 &&
      (details.has(ids[0]) || pendingDetails.has(ids[0])))) return
  missing.forEach(id => pendingDetails.add(id))
  const params = new URLSearchParams({ids: missing.join(',')})
  let finished = false
  const local = api('/questions/details?' + params + '&local_only=true').then(data => {
    if (!finished) for (const item of data.questions) if (!details.has(item.id)) details.set(item.id, item)
  }).catch(() => {})
  try {
    const data = await api('/questions/details?' + params)
    for (const item of data.questions) details.set(item.id, item)
  } catch {
    await local
  } finally {
    finished = true
    for (const id of missing) {
      pendingDetails.delete(id)
      if (!details.has(id)) details.set(id, {})
    }
  }
}
const user = ref(null), configured = ref(false), loading = ref(true), error = ref(''), warning = ref(''), source = ref('local')
const view = ref('bank'), page = ref(1), openIds = ref(new Set()), done = ref({}), drafts = ref({})
const mobileFiltersOpen = ref(false)
const mobileQuery = window.matchMedia('(min-width: 0px)')
const isMobile = ref(mobileQuery.matches)
function syncViewport(event) { isMobile.value = event.matches }
onMounted(() => mobileQuery.addEventListener('change', syncViewport))
onUnmounted(() => mobileQuery.removeEventListener('change', syncViewport))
const accountEpoch = ref(0)
const filters = reactive({ cat: 'all', src: 'all', tags: [], kw: '', sort: 'default' })
const theme = ref(readPreference('agent_bank_theme', 'light'))
const density = ref(readPreference('agent_bank_density', 'comfortable'))
const pageSize = 20

function readPreference(key, fallback) { try { return localStorage.getItem(key) || fallback } catch { return fallback } }
function persist(key, value) { try { localStorage.setItem(key, value) } catch { /* Reading works without local storage. */ } }
const progressKey = () => `agent_bank_progress_v3:${user.value?.id || 'guest'}`
function loadProgress() {
  try {
    const stored = localStorage.getItem(progressKey())
    done.value = stored ? JSON.parse(stored) : !user.value ? migrateDone(questions.value, JSON.parse(localStorage.getItem('agent_bank_done_v2') || localStorage.getItem('agent_bank_done') || '{}')) : {}
  } catch { done.value = {} }
}
function setSession(next) {
  if (next && next.id === user.value?.id) {
    user.value = next
    return
  }
  accountEpoch.value++
  privateQuestions.value = []
  if (filters.src === 'private') filters.src = 'all'
  user.value = next
  drafts.value = {}
  loadProgress()
  if (next) refreshPrivateQuestions()
}
function updateDraft(id, draft) { if (user.value && user.value.id === draft.owner) drafts.value[draft.questionId || id] = draft }
const hasUnsaved = computed(() => Object.values(drafts.value).some(draft => draft.dirty))
const answerSearch = ref()
watch(() => filters.kw.trim(), (keyword, _, onCleanup) => {
  if (!keyword || answerSearch.value) return
  const controller = new AbortController()
  const timer = setTimeout(() => {
    api('/questions', {signal: controller.signal}).then(data => {
      answerSearch.value = new Map(data.questions.map(item => [item.id, item]))
    }).catch(() => {})
  }, 350)
  onCleanup(() => { clearTimeout(timer); controller.abort() })
})
const filtered = computed(() => {
  if (!filters.kw.trim() || !answerSearch.value) return filterQuestions(questions.value, filters, done.value)
  const matches = new Set(filterQuestions(questions.value.map(item => {
    const snapshot = answerSearch.value.get(item.id)
    return snapshot && item.answerPending ? {...item, a: snapshot.a, f: snapshot.f,
      reference_answer: snapshot.reference_answer} : item
  }), filters, done.value).map(item => item.id))
  const matched = questions.value.filter(item => matches.has(item.id))
  return filters.sort === 'freq' ? matched.sort((a, b) => (b.count || 0) - (a.count || 0)) : matched
})
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)))
const visible = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const knownCount = computed(() => questions.value.filter(q => done.value[q.id]).length)
const percent = computed(() => questions.value.length ? Math.round(knownCount.value / questions.value.length * 100) : 0)
const currentCategory = computed(() => categories.value.find(c => c.k === filters.cat))
const pageNumbers = computed(() => [...new Set([1, pages.value, page.value - 2, page.value - 1, page.value, page.value + 1, page.value + 2])].filter(n => n >= 1 && n <= pages.value).sort((a, b) => a - b))
const categoryCounts = computed(() => Object.fromEntries(categories.value.map(c => [c.k, questions.value.filter(q => q.c === c.k).length])))
const counters = computed(() => [
  [questions.value.length, '题目总数'], [questions.value.filter(q => q.src === 'local').length, '本地面经真题'],
  [questions.value.filter(q => q.lv === 'hot').length, '高频必问'], [knownCount.value, '已掌握'],
])
watch(filters, () => { page.value = 1 }, { deep: true })
watch(pages, n => { if (page.value > n) page.value = n })
watch(theme, value => { document.documentElement.dataset.theme = value; persist('agent_bank_theme', value) }, { immediate: true })
watch(density, value => { document.documentElement.dataset.density = value; persist('agent_bank_density', value) }, { immediate: true })

function toggleOpen(id) { const ids = new Set(openIds.value); ids.has(id) ? ids.delete(id) : ids.add(id); openIds.value = ids }
function toggleDone(id) {
  const next = { ...done.value }
  if (next[id]) delete next[id]; else next[id] = true
  done.value = next
  persist(progressKey(), JSON.stringify(next))
}
function goPage(value) { page.value = value; window.scrollTo({ top: 0, behavior: 'smooth' }) }
async function download() {
  let bank
  try { bank = await api('/questions') }
  catch { warning.value = '暂时无法下载完整题库，请稍后重试。'; return }
  const blob = new Blob([exportMarkdown([...bank.questions, ...privateQuestions.value], categories.value)], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url; anchor.download = 'Agent应用开发面试题库.md'; anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
let bankRequest = 0

function applyBank(data) {
  publicQuestions.value = data.questions
  categories.value = data.categories
  sources.value = data.sources
  source.value = data.source
  warning.value = data.warning || ''
  loading.value = false
}

async function load() {
  const request = ++bankRequest
  const sessionEpoch = accountEpoch.value
  loading.value = !publicQuestions.value.length
  error.value = ''

  const health = api('/health').then(data => { configured.value = data.supabase_configured })
  const session = api('/session').then(data => {
    if (accountEpoch.value !== sessionEpoch) return
    if (data.user) setSession(data.user)
  })
  const local = api('/questions/local?index_only=true').then(data => {
    if (request === bankRequest && !publicQuestions.value.length) {
      applyBank(data)
      loadProgress()
    }
  })
  const cloud = api('/questions?index_only=true').then(data => {
    if (request !== bankRequest) return
    const firstBank = !publicQuestions.value.length
    if (firstBank || ['supabase', 'cache'].includes(data.source)) applyBank(data)
    else warning.value = data.warning || ''
    if (firstBank) loadProgress()
  })
  const [, result] = await Promise.allSettled([local, cloud, health, session])
  if (request !== bankRequest) return
  if (!publicQuestions.value.length) {
    error.value = '题库加载失败，请确认 Python 后端正在运行，然后重试。'
  } else if (result.status === 'rejected') {
    warning.value = '云端题库暂时无法同步，正在使用已有题库。'
  }
  loading.value = false
}
let privateRequest = 0

async function refreshPrivateQuestions() {
  if (!user.value) return
  const epoch = accountEpoch.value
  const request = ++privateRequest
  try {
    const data = await api('/import/private-questions')
    if (epoch === accountEpoch.value && request === privateRequest) privateQuestions.value = data.questions
  } catch {
    if (epoch === accountEpoch.value && request === privateRequest) warning.value = '个人题库暂时无法加载，请稍后重试。'
  }
}

async function refreshImported(visibility) {
  if (visibility === 'private') await refreshPrivateQuestions()
  else await refreshQuestions()
}

async function refreshQuestions() {
  const request = ++bankRequest
  try {
    const data = await api('/questions?index_only=true')
    if (request !== bankRequest) return
    if (['supabase', 'cache'].includes(data.source) || !publicQuestions.value.length) applyBank(data)
    else warning.value = data.warning || '云端题库暂时无法同步。'
  } catch {
    if (request === bankRequest) warning.value = '入库已完成，但题库刷新失败，请稍后重新打开页面。'
  }
}
function beforeUnload(event) { if (hasUnsaved.value) { event.preventDefault(); event.returnValue = '' } }
function expired() { setSession(null) }
onMounted(() => { load(); window.addEventListener('beforeunload', beforeUnload); window.addEventListener('session-expired', expired) })
onUnmounted(() => { window.removeEventListener('beforeunload', beforeUnload); window.removeEventListener('session-expired', expired) })
</script>

<template>
  <MobileStudy v-if="isMobile" :questions="filtered" :all-questions="questions" :categories="categories" :sources="sources" :filters="filters" :done="done" :drafts="drafts" :user="user" :epoch="accountEpoch" :loading="loading" :error="error" :warning="warning" :theme="theme" @session="setSession" @draft="updateDraft" @mark="toggleDone" @theme="theme = $event" @download="download" @retry="load" @prefetch="prefetchQuestions" @imported="refreshImported" />
  <template v-else>
  <header class="masthead">
    <div class="mast-in">
      <div><div class="brand">INTERVIEW BANK · 2026</div><h1>Agent 应用开发 · 面试题库</h1><p class="dek">公开面经、大厂真题与答题骨架。结合参考资料和自己的私人备注，建立有依据的面试回答。</p></div>
      <div class="mast-right">
        <div class="counters"><div v-for="[count, label] in counters" :key="label" class="counter"><b>{{ count }}</b><span>{{ label }}</span></div></div>
        <div class="controls">
          <span class="ctl-label">疏密</span><div class="ctl-group"><button v-for="[value, label] in [['compact', '紧凑'], ['comfortable', '舒适'], ['airy', '宽松']]" :key="value" class="ctl" :class="{ on: density === value }" :aria-pressed="density === value" @click="density = value">{{ label }}</button></div>
          <div class="ctl-group"><button v-for="[value, label] in [['light', '日间'], ['dark', '夜间']]" :key="value" class="ctl" :class="{ on: theme === value }" :aria-pressed="theme === value" @click="theme = value">{{ label }}</button></div>
        </div>
      </div>
    </div>
  </header>
  <div class="shell">
    <aside class="sidebar" :class="{ 'mobile-filters-open': mobileFiltersOpen }">
      <p class="side-title">视图</p><nav class="views" aria-label="视图"><button v-for="[key, label] in [['bank', '题库'], ['guide', '备考笔记'], ['sources', '问答入库']]" :key="key" class="view" :class="{ on: view === key }" @click="view = key">{{ label }}</button></nav>
      <button class="btn mobile-filter-toggle" :aria-expanded="mobileFiltersOpen" aria-controls="category-filters" @click="mobileFiltersOpen = !mobileFiltersOpen"><span>{{ currentCategory?.n.replace(/^\d+\s*/, '') || '全部题目' }}<small v-if="filters.tags.length || filters.src !== 'all'"> · 已筛选</small></span><span>{{ mobileFiltersOpen ? '收起 ↑' : '分类与筛选 ↓' }}</span></button>
      <div id="category-filters" class="category-filters">
      <p class="side-title">主题分类</p><div class="catlist">
        <button class="cat" :class="{ on: filters.cat === 'all' }" @click="filters.cat = 'all'; view = 'bank'"><i>◈</i>全部题目<em>{{ questions.length }}</em></button>
        <button v-for="(category, i) in categories" :key="category.k" class="cat" :class="{ on: filters.cat === category.k }" @click="filters.cat = category.k; view = 'bank'"><i>{{ String(i + 1).padStart(2, '0') }}</i>{{ category.n.replace(/^\d+\s*/, '') }}<em>{{ categoryCounts[category.k] }}</em></button>
      </div>
      <p class="side-title">筛选</p><div class="filters">
        <label v-for="[value, label] in [['all', '来源不限'], ['web', '仅网上题库'], ['local', '仅本地面经']]" :key="value" class="chk"><input v-model="filters.src" type="radio" name="source" :value="value">{{ label }}</label>
        <label v-for="[value, label] in [['hot', '只看高频'], ['new', '只看新热点'], ['deep', '只看进阶'], ['done', '只看已掌握']]" :key="value" class="chk"><input v-model="filters.tags" type="checkbox" :value="value">{{ label }}</label>
      </div>
      <div class="prog"><div class="prog-txt"><span>刷题进度 · 本机账号缓存</span><span>{{ percent }}%</span></div><div class="bar"><i :style="{ width: `${percent}%` }"></i></div></div>
      </div>
    </aside>
    <main class="reader">
      <p v-if="loading" class="notice" role="status">正在加载题库…</p>
      <div v-else-if="error" class="notice" role="alert">{{ error }} <button class="btn" @click="load">重试</button></div>
      <template v-else>
        <p class="cloud-notice" role="status">{{ warning || `云端题库已连接 · ${questions.length} 题` }}</p>
        <AuthPanel :user="user" :configured="configured" @session="setSession" />
        <template v-if="view === 'bank'">
          <div class="searchwrap"><span class="searchicon" aria-hidden="true">⌕</span><label class="sr-only" for="q">搜索题目、公司和关键词</label><input id="q" v-model="filters.kw" type="search" placeholder="搜题目、公司、关键词：MCP / 死循环 / 字节…"><button class="btn" @click="openIds = new Set(visible.map(q => q.id))">展开本页</button><button class="btn" @click="openIds = new Set()">收起</button><button class="btn solid" @click="download">导出 Markdown</button></div>
          <div class="sec-head"><h2>{{ currentCategory?.n || '全部题目' }}</h2><p>{{ currentCategory?.d || '按主题浏览，每页 20 题。参考答案由管理员核验维护；原有答题骨架供练习参考。' }}</p></div>
          <div class="resultline"><span class="count">共 {{ filtered.length }} 题 · 第 {{ page }} / {{ pages }} 页 · 本页 {{ visible.length }} 题</span><label>排序 <select v-model="filters.sort" class="sortsel"><option value="default">默认顺序</option><option value="freq">出现频次</option><option value="local">本地真题</option><option value="todo">未掌握优先</option></select></label></div>
          <div class="qlist">
            <QuestionCard v-for="(question, i) in visible" :key="`${accountEpoch}:${question.id}`" :question="question" :number="(page - 1) * pageSize + i + 1" :done="!!done[question.id]" :open="openIds.has(question.id)" :user="user" :draft="drafts[question.id]" @toggle="toggleOpen(question.id)" @mark="toggleDone(question.id)" @draft="updateDraft(question.id, $event)" />
            <p v-if="!visible.length" class="notice">没有匹配的题目。换个关键词，或调整筛选条件。</p>
          </div>
          <nav class="pager" aria-label="题目分页"><button class="pg" :disabled="page === 1" @click="goPage(page - 1)">← 上一页</button><template v-for="(n, i) in pageNumbers" :key="n"><span v-if="i && n - pageNumbers[i - 1] > 1">…</span><button class="pg" :class="{ on: page === n }" :aria-current="page === n ? 'page' : undefined" @click="goPage(n)">{{ n }}</button></template><button class="pg" :disabled="page === pages" @click="goPage(page + 1)">下一页 →</button><span class="pginfo">每页 {{ pageSize }} 题</span></nav>
        </template>
        <!-- guide is a bundled static document, never database or user HTML. -->
        <section v-else-if="view === 'guide'" class="prose" v-html="guide"></section>
        <QuestionImport v-else :key="user?.id || 'guest'" :user="user" :categories="categories" @imported="refreshImported" />
      </template>
    </main>
  </div>
  </template>
</template>
