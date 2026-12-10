<script setup>
import ProfilePage from './ProfilePage.vue'
import TermsPage from './TermsPage.vue'
import AnswerHistory from './AnswerHistory.vue'
import AiUsage from './AiUsage.vue'
import AiUsageHistory from './AiUsageHistory.vue'
import { computed, nextTick, ref, watch } from 'vue'
import AuthPanel from '../AuthPanel.vue'
import AccountProfile from './AccountProfile.vue'
import QuestionCard from './StudyQuestion.vue'
import QuestionImport from '../QuestionImport.vue'
import QuestionDirectory from '../QuestionDirectory.vue'
import { resetFilters } from '../../bank.js'
import { api } from '../../api.js'
import AppIcon from './AppIcon.vue'
import RobotMascot from './RobotMascot.vue'
import allIcon from './quick-icons/all.png'
import hotIcon from './quick-icons/hot.png'
import realIcon from './quick-icons/real.png'
import knowledgeIcon from './quick-icons/knowledge.png'
import favoritesIcon from './quick-icons/favorites.png'
import './modern.css'
import './account.css'

const props = defineProps({ questions: Array, allQuestions: Array, categories: Array, sources: Array, filters: Object, done: Object, drafts: Object, user: Object, epoch: Number, loading: Boolean, error: String, warning: String, theme: String })
const emit = defineEmits(['session', 'draft', 'mark', 'theme', 'download', 'retry', 'imported', 'prefetch'])
const tabs = [['study', 'Agent面试题', 'home'], ['guide', '备考', 'book'], ['sources', '入库', 'plus'], ['library', '题库', 'folder'], ['profile', '我的', 'user']]
const selectedTerm = ref('')
const termSource = ref('study')
function openTerm(word = '') {
  selectedTerm.value = word
  termSource.value = tab.value
  switchTab('terms')
}
const tab = ref('study'), index = ref(0), panel = ref('answer'), filtersOpen = ref(false)
const savedTerms = ref([])
const termsKey = computed(() => 'agent_bank_saved_terms_v1:' + (props.user?.id || 'guest'))
watch(termsKey, key => {
  try {
    const data = JSON.parse(localStorage.getItem(key) || '[]')
    savedTerms.value = Array.isArray(data) ? data.filter(item => typeof item?.word === 'string') : []
  } catch { savedTerms.value = [] }
}, { immediate: true })
function saveTerm(word, meaning) {
  const key = word.toLowerCase()
  const previous = savedTerms.value.find(item => item.word.toLowerCase() === key)
  if (previous && (!meaning || previous.meaning === meaning)) return
  const item = { word, meaning, questionId: current.value?.id || previous?.questionId }
  const next = previous ? savedTerms.value.map(entry => entry === previous ? item : entry) : [...savedTerms.value, item]
  localStorage.setItem(termsKey.value, JSON.stringify(next))
  savedTerms.value = next
}
const onlyFavorites = ref(false)
const favorites = ref({})
const studyQuestions = computed(() => props.questions.filter(q => !onlyFavorites.value || favorites.value[q.id]))
const current = computed(() => studyQuestions.value[index.value])
watch(() => studyQuestions.value.slice(index.value, index.value + 11)
  .filter(question => question.src !== 'private').map(question => question.id).join(','), ids => {
  if (ids) emit('prefetch', ids.split(','))
}, {immediate: true, flush: 'post'})
const fullBank = computed(() => props.allQuestions || props.questions)
const jumpNumber = ref(''), jumpMessage = ref(''), restoring = ref(false)
const memoryKey = computed(() => `agent_bank_reading_v1:${props.user?.id || 'guest'}`)
const savedId = ref('')
let pendingResume = ''
let navigationVersion = 0
let queuedPosition = null
let savingPosition = false
let lastSynced = ''
let hydratingNavigation = null

async function saveCloudPosition(body) {
  queuedPosition = { body, account: memoryKey.value }
  if (savingPosition) return
  savingPosition = true
  try {
    while (queuedPosition) {
      const update = queuedPosition
      queuedPosition = null
      if (update.account !== memoryKey.value) continue
      try {
        await api('/reading-position', { method: 'PUT', body: update.body, keepalive: true })
      } catch {
        if (update.account === memoryKey.value && lastSynced === update.body) lastSynced = ''
      }
    }
  } finally { savingPosition = false }
}
const filterState = () => {
  const { cat, src, tags, kw, sort } = props.filters
  return { cat, src, tags: [...tags], kw, sort }
}
const contextKey = computed(() => JSON.stringify([filterState(), onlyFavorites.value]))

async function selectQuestion(id) {
  navigationVersion++
  const account = memoryKey.value
  pendingResume = ''
  restoring.value = true
  onlyFavorites.value = false
  resetFilters(props.filters)
  await nextTick()
  if (account !== memoryKey.value) return
  const found = studyQuestions.value.findIndex(q => q.id === id)
  index.value = found >= 0 ? found : 0
  panel.value = 'answer'; filtersOpen.value = false; tab.value = 'study'
  await nextTick()
  if (account !== memoryKey.value) return
  restoring.value = false
  rememberCurrent()
  window.scrollTo({ top: 0 })
}

function readPosition(key) {
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return null
    if (raw.startsWith('q_')) return { id: raw }
    return JSON.parse(raw)
  } catch { return null }
}

function resumeWhenAvailable() {
  if (!pendingResume) return
  const found = studyQuestions.value.findIndex(question => question.id === pendingResume)
  if (found < 0) return
  index.value = found
  pendingResume = ''
}

function rememberCurrent() {
  const id = current.value?.id
  if (!id || tab.value !== 'study' || props.loading || restoring.value || pendingResume) return
  savedId.value = id
  const position = JSON.stringify({ id, filters: filterState(), favorites: onlyFavorites.value })
  try { localStorage.setItem(memoryKey.value, position) } catch { /* storage optional */ }
  if (props.user && hydratingNavigation !== navigationVersion && position !== lastSynced) {
    lastSynced = position
    void saveCloudPosition(position)
  }
}

watch([() => current.value?.id, contextKey, tab, () => props.loading], rememberCurrent, { flush: 'post' })
function jump() {
  const number = Number(jumpNumber.value)
  if (!Number.isInteger(number) || number < 1 || number > fullBank.value.length) {
    jumpMessage.value = `请输入 1–${fullBank.value.length} 的题号`; return
  }
  jumpMessage.value = ''; selectQuestion(fullBank.value[number - 1].id)
}
const category = computed(() => props.categories.find(c => c.k === props.filters.cat)?.n.replace(/^\d+\s*/, '') || '全部题目')
const mastered = computed(() => Object.values(props.done).filter(Boolean).length)
const position = computed(() => studyQuestions.value.length ? index.value + 1 : 0)
const percent = computed(() => studyQuestions.value.length ? (index.value + 1) / studyQuestions.value.length * 100 : 0)
// const pageTitle = 'Agent面试'
const pageTitle = computed(() => tab.value === 'terms' ? '\u4e13\u4e1a\u540d\u79f0' : tab.value === 'account' ? (props.user ? '账号管理' : '登录与注册') : tabs.find(t => t[0] === tab.value)?.[1])
const subtitle = computed(() => ({
  guide: '题目目录 · 点击定位',
  library: '知识分类 · 按主题练习',
  sources: '图片识别 · 校对问答 · 确认入库',
  account: props.user ? '管理你的账号与登录信息' : '登录后可保存私人备注',
  profile: '集中学习 · 进度追踪 · 高效备考',
})[tab.value] || '')
const libraryCategories = computed(() => props.categories.map(c => ({ ...c, count: fullBank.value.filter(q => q.c === c.k).length })))
const selectedShortcut = computed(() => onlyFavorites.value ? 'favorites' : props.filters.tags.includes('hot') ? 'hot' : props.filters.src === 'local' ? 'real' : 'all')
const quickLinks = [
  { key: 'all', title: '全部题目', icon: allIcon },
  { key: 'hot', title: '高频考点', icon: hotIcon },
  { key: 'real', title: '面试真题', icon: realIcon },
  { key: 'knowledge', title: '知识体系', icon: knowledgeIcon },
  { key: 'favorites', title: '我的收藏', icon: favoritesIcon },
]
watch(() => props.user?.id, () => {
  try { favorites.value = JSON.parse(localStorage.getItem(`agent_bank_favorites_v1:${props.user?.id || 'guest'}`) || '{}') }
  catch { favorites.value = {} }
}, { immediate: true })
function toggleFavorite() {
  if (!current.value) return
  const next = { ...favorites.value }
  next[current.value.id] ? delete next[current.value.id] : next[current.value.id] = true
  favorites.value = next
  try { localStorage.setItem(`agent_bank_favorites_v1:${props.user?.id || 'guest'}`, JSON.stringify(next)) } catch { /* optional local persistence */ }
}
function quickFilter(key) {
  if (key === 'knowledge') { switchTab('library'); return }
  resetSearch()
  if (key === 'hot') props.filters.tags = ['hot']
  if (key === 'real') props.filters.src = 'local'
  onlyFavorites.value = key === 'favorites'
  tab.value = 'study'
}
function chooseCategory(key) {
  resetSearch(); props.filters.cat = key; switchTab('study')
}
function chooseDirectory(id) { selectQuestion(id) }
const favoriteCount = computed(() => fullBank.value.filter(q => favorites.value[q.id]).length)
watch(contextKey, () => {
  if (restoring.value) return
  navigationVersion++
  pendingResume = ''
  index.value = 0
  panel.value = 'answer'
})
watch([fullBank, studyQuestions], ([bank, list], [previousBank, previousList]) => {
  if (pendingResume) {
    resumeWhenAvailable()
    return
  }
  if (bank !== previousBank && !restoring.value) {
    const previousId = previousList[index.value]?.id
    const position = list.findIndex(q => q.id === previousId)
    if (position >= 0) {
      index.value = position
      return
    }
  }
  index.value = Math.max(0, Math.min(index.value, list.length - 1))
})
async function restorePosition(key, saved) {
  restoring.value = true
  savedId.value = typeof saved?.id === 'string' ? saved.id : ''
  pendingResume = savedId.value
  index.value = 0
  panel.value = 'answer'
  resetFilters(props.filters)
  const filters = saved?.filters
  if (filters) {
    for (const field of ['cat', 'src', 'kw', 'sort']) {
      if (typeof filters[field] === 'string') props.filters[field] = filters[field]
    }
    if (Array.isArray(filters.tags)) props.filters.tags = filters.tags.filter(tag => typeof tag === 'string')
  }
  onlyFavorites.value = saved?.favorites === true && !!favorites.value[savedId.value]
  await nextTick()
  if (key !== memoryKey.value) return
  resumeWhenAvailable()
  restoring.value = false
}

watch(memoryKey, async key => {
  const original = readPosition(key)
  const navigation = ++navigationVersion
  hydratingNavigation = navigation
  lastSynced = ''
  await restorePosition(key, original)
  if (key !== memoryKey.value || navigation !== navigationVersion) return
  if (!props.user) {
    rememberCurrent()
    return
  }
  // Load locally first, then restore the account copy if navigation has not started.
  try {
    const { position } = await api('/reading-position', { signal: AbortSignal.timeout(5000) })
    if (key !== memoryKey.value || navigation !== navigationVersion) return
    if (position) await restorePosition(key, position)
    if (key !== memoryKey.value || navigation !== navigationVersion) return
    hydratingNavigation = null
    if (position && current.value?.id === position.id) {
      lastSynced = JSON.stringify({ id: position.id, filters: filterState(), favorites: onlyFavorites.value })
    }
    rememberCurrent()
  } catch { /* A later navigation can sync after connectivity returns. */ }
}, { immediate: true })
function turn(delta) {
  navigationVersion++
  pendingResume = ''
  index.value = Math.max(0, Math.min(index.value + delta, studyQuestions.value.length - 1))
  panel.value = 'answer'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function switchTab(value) { tab.value = value; window.scrollTo({ top: 0 }) }
const loginForm = ref(null)
const accountSource = ref('profile')
async function goToLogin() {
  if (tab.value !== 'account') accountSource.value = tab.value
  switchTab('account')
  await nextTick()
  loginForm.value?.focusLogin()
}
const filterTrigger = ref(null)
const hasFilters = computed(() => props.filters.cat !== 'all' || props.filters.src !== 'all' ||
  props.filters.sort !== 'default' || props.filters.tags.length > 0 || onlyFavorites.value)
async function closeFilters() {
  filtersOpen.value = false
  await nextTick()
  filterTrigger.value?.focus()
}
function resetSearch() {
  navigationVersion++
  pendingResume = ''
  onlyFavorites.value = false
  resetFilters(props.filters)
  index.value = 0
  panel.value = 'answer'
}
</script>

<template>
  <div class="modern-app" :class="{ 'is-studying': tab === 'study', 'is-account': tab === 'account', 'is-profile': tab === 'profile' }">
    <header v-if="tab !== 'terms' && tab !== 'history' && tab !== 'usage' && tab !== 'usage-history'" class="app-hero" :class="{ 'hero-small': tab !== 'study' }">
      <div class="hero-inner">
        <button v-if="tab === 'account'" type="button" class="account-hero-back" aria-label="返回" @click="switchTab(accountSource)"><AppIcon name="left" :size="24" /></button>
        <div class="hero-copy"><div class="hero-eyebrow"><AppIcon name="spark" :size="16" /> YOUR NEXT CHAPTER</div><h1>{{ pageTitle }}</h1><p>{{ tab === 'study' ? 'AI 智能体 · 面试刷题 · 系统学习' : subtitle }}</p></div>
        <RobotMascot v-if="['study', 'profile', 'account', 'guide', 'library'].includes(tab)" />
        <!-- <button class="hero-profile" aria-label="前往我的账号" @click="switchTab('profile')"><AppIcon name="user" :size="21" /><span>{{ user?.username || '登录' }}</span></button> -->
      </div>
    </header>

    <main class="modern-main">
      <div v-if="loading && tab !== 'account'" class="loading-card" role="status"><span class="loading-orbit"></span>正在载入你的面试题库…</div>
      <div v-else-if="error && tab !== 'account'" class="empty-card" role="alert"><h2>题库暂时没有连接上</h2><p>{{ error }}</p><button class="primary-button" @click="emit('retry')">重新加载</button></div>
      <template v-else-if="tab === 'study'">
        <div class="hero-search"><label class="search-field"><AppIcon name="search" :size="22" /><input v-model="filters.kw" type="search" aria-label="搜索题目、公司、关键词" placeholder="搜索题目、公司、关键词"></label><button ref="filterTrigger" class="filter-button" :class="{ selected: filtersOpen }" :aria-expanded="filtersOpen" aria-controls="modern-filters" @click="filtersOpen = !filtersOpen"><AppIcon name="filter" :size="21" /><span>筛选</span><i v-if="hasFilters" class="filter-dot"></i></button></div>
        <section v-if="filtersOpen" id="modern-filters" class="filter-sheet" aria-labelledby="filter-heading" @keydown.esc.stop="closeFilters">
          <div class="filter-heading">
            <h2 id="filter-heading">筛选题目</h2>
            <span class="filter-match-count" role="status">匹配 {{ studyQuestions.length }} 题</span>
            <button type="button" class="filter-close" aria-label="关闭筛选" @click="closeFilters"><AppIcon name="close" :size="20" /></button>
          </div>
          <div class="filter-grid">
            <label>知识分类<select v-model="filters.cat"><option value="all">全部题目</option><option v-for="c in categories" :key="c.k" :value="c.k">{{ c.n }}</option></select></label>
            <label v-if="user && fullBank.some(q => q.src === 'private')">题目来源<select v-model="filters.src">
              <option value="all">全部来源</option><option value="private">个人题库</option><option value="local">面试真题</option>
            </select></label>
            <label>顺序与进度<select v-model="filters.sort"><option value="default">默认顺序</option><option value="freq">出现频次</option><option value="todo">只看未掌握</option></select></label>
          </div>
          <fieldset class="filter-tags">
            <legend>快速条件</legend>
            <label v-for="[value, label] in [['hot','高频'],['new','新热点'],['deep','进阶'],['done','已掌握']]" :key="value">
              <input v-model="filters.tags" type="checkbox" :value="value">{{ label }}
            </label>
          </fieldset>
          <details class="filter-jump">
            <summary>按题号跳转</summary>
            <form class="modern-jump" @submit.prevent="jump">
              <label>全库题号<input v-model="jumpNumber" type="number" min="1" :max="fullBank.length" :placeholder="`1–${fullBank.length}`" required inputmode="numeric"></label>
              <button class="soft-button" type="submit">跳转</button>
              <small v-if="jumpMessage" role="status">{{ jumpMessage }}</small>
            </form>
          </details>
          <div class="filter-actions">
            <button type="button" class="soft-button" :disabled="!hasFilters && !filters.kw" @click="resetSearch">重置</button>
            <button type="button" class="primary-button" @click="closeFilters">查看结果</button>
          </div>
        </section>
        <nav class="quick-categories" aria-label="快捷分类"><button v-for="item in quickLinks" :key="item.key" :aria-pressed="selectedShortcut === item.key" @click="quickFilter(item.key)"><img class="quick-icon" :src="item.icon" alt="" width="144" height="144"><span>{{ item.title }}</span></button></nav>
        <div v-if="filters.kw || filters.cat !== 'all' || onlyFavorites || filters.tags.length || filters.src !== 'all'" class="study-context"><span>{{ onlyFavorites ? '我的收藏' : filters.src === 'private' ? '个人题库' : category }}<i></i>{{ studyQuestions.length }} 道题</span><button v-if="filters.kw || filters.cat !== 'all' || onlyFavorites || filters.tags.length || filters.src !== 'all'" @click="resetSearch">查看全部 <AppIcon name="right" :size="13" /></button><span v-else>每天进步一点点</span></div>
        <div class="reading-progress" role="progressbar" aria-label="当前题目进度" :aria-valuenow="position" :aria-valuemax="Math.max(1, studyQuestions.length)" aria-valuemin="0"><i :style="{ width: `${percent}%` }"></i></div>
        <Transition name="modern-page" mode="out-in">
          <QuestionCard v-if="current" :key="`${epoch}:${user?.id || 'guest'}:${current.id}`" :question="current" :save-term="saveTerm" :number="position" :total="studyQuestions.length" :mastered="mastered" :favorite="!!favorites[current.id]" :done="!!done[current.id]" :user="user" :draft="drafts[current.id]" compact :panel="panel" @panel="panel = $event" @term="openTerm" @login="goToLogin" @billing="switchTab('usage')" @favorite="toggleFavorite" @mark="emit('mark', current.id)" @draft="emit('draft', current.id, $event)" />
          <section v-else class="empty-card"><AppIcon :name="onlyFavorites ? 'star' : 'search'" :size="34" /><h2>{{ onlyFavorites ? '还没有收藏的题目' : '没有找到相关题目' }}</h2><p>{{ onlyFavorites ? '点亮题目右上角的星标，把重点留给下次复习。' : '试试其他关键词，或清除筛选后继续。' }}</p><button class="soft-button" @click="resetSearch">查看全部题目</button></section>
        </Transition>
      </template>
      <AiUsage v-else-if="tab === 'usage'" :key="user?.id || 'guest'" :user="user" @back="switchTab('profile')" @login="goToLogin" />
      <AiUsageHistory v-else-if="tab === 'usage-history'" :key="user?.id || 'guest'" :user="user"
        @back="switchTab('profile')" @login="goToLogin" />
      <AnswerHistory v-else-if="tab === 'history'" :key="user?.id || 'guest'" :questions="fullBank" :user="user" @back="switchTab('profile')" @login="goToLogin" @select-question="selectQuestion" />
      <TermsPage v-else-if="tab === 'terms'" :questions="fullBank" :saved-terms="savedTerms" :selected="selectedTerm" :back-label="termSource === 'profile' ? '返回我的' : '返回问答'" @back="switchTab(termSource)" @select-question="selectQuestion" />
      <QuestionDirectory v-else-if="tab === 'guide'" :questions="fullBank" :current-id="savedId" @select="chooseDirectory" />
      <QuestionImport v-else-if="tab === 'sources'" :key="user?.id || 'guest'" :user="user" :categories="categories" @imported="emit('imported', $event)">
        <template #login-action><button type="button" class="soft-button" @click="goToLogin">去登录<AppIcon name="right" :size="15" /></button></template>
      </QuestionImport>
      <section v-else-if="tab === 'library'" class="knowledge-library" aria-labelledby="library-title">
        <div class="knowledge-heading">
          <h2 id="library-title">知识分类</h2>
          <span class="count-pill">共 {{ fullBank.length }} 题</span>
        </div>
        <div class="knowledge-grid">
          <button v-for="c in libraryCategories" :key="c.k" type="button" @click="chooseCategory(c.k)">
            <span class="knowledge-name">{{ c.n.replace(/^\d+\s*/, '') }}</span>
            <span class="knowledge-meta">{{ c.count }} 道题 <AppIcon name="right" :size="16" /></span>
          </button>
        </div>
      </section>
      <section v-else-if="tab === 'account'" class="modern-profile account-page">
        <AccountProfile v-if="user" :key="user.id" :user="user" :total="fullBank.length" :mastered="mastered" :favorites="favoriteCount" @session="emit('session', $event)" />
        <AuthPanel v-else ref="loginForm" class="account-auth-card" :configured="true" @session="emit('session', $event)" />
      </section>
      <ProfilePage v-else :user="user" :total="fullBank.length" :mastered="mastered"
        :favorites="favoriteCount" :theme="theme" :warning="warning"
        @account="goToLogin" @favorites="quickFilter('favorites')" @navigate="switchTab"
        @terms="openTerm()" @theme="emit('theme', $event)" @download="emit('download')" />
    </main>
    <div class="app-dock">
      <nav v-if="tab === 'study'" class="study-controls" aria-label="切换题目"><button class="previous-control" :disabled="index === 0 || !studyQuestions.length" @click="turn(-1)"><AppIcon name="left" :size="18" />上一题</button><button class="mastered-control" :class="{ selected: current && done[current.id] }" :aria-pressed="!!(current && done[current.id])" :disabled="!current" @click="current && emit('mark', current.id)"><AppIcon name="check" :size="21" />{{ current && done[current.id] ? '已掌握' : '标记掌握' }}</button><button class="next-control" :disabled="index >= studyQuestions.length - 1" @click="turn(1)">下一题<AppIcon name="right" :size="20" /></button></nav>
      <nav class="bottom-tabs" aria-label="主导航"><button v-for="[value, label, icon] in tabs" :key="value" :class="{ active: tab === value, 'add-tab': value === 'sources' }" :aria-current="tab === value ? 'page' : undefined" @click="switchTab(value)"><span class="tab-icon"><AppIcon :name="icon" :size="25" /></span><span>{{ label }}</span></button></nav>
    </div>
  </div>
</template>
