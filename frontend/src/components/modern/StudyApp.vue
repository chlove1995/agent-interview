<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import AuthPanel from '../AuthPanel.vue'
import QuestionCard from './StudyQuestion.vue'
import QuestionImport from '../QuestionImport.vue'
import QuestionDirectory from '../QuestionDirectory.vue'
import { resetFilters } from '../../bank.js'
import AppIcon from './AppIcon.vue'
import RobotMascot from './RobotMascot.vue'
import './modern.css'

const props = defineProps({ questions: Array, allQuestions: Array, categories: Array, sources: Array, filters: Object, done: Object, drafts: Object, user: Object, epoch: Number, loading: Boolean, error: String, warning: String, theme: String })
const emit = defineEmits(['session', 'draft', 'mark', 'theme', 'download', 'retry', 'imported'])
const tabs = [['study', 'Agent面试题', 'home'], ['guide', '备考', 'book'], ['sources', '入库', 'plus'], ['library', '题库', 'folder'], ['profile', '我的', 'user']]
const tab = ref('study'), index = ref(0), panel = ref('answer'), filtersOpen = ref(false)
const onlyFavorites = ref(false)
const favorites = ref({})
const studyQuestions = computed(() => props.questions.filter(q => !onlyFavorites.value || favorites.value[q.id]))
const current = computed(() => studyQuestions.value[index.value])
const fullBank = computed(() => props.allQuestions || props.questions)
const jumpNumber = ref(''), jumpMessage = ref(''), restoring = ref(false)
const memoryKey = computed(() => `agent_bank_reading_v1:${props.user?.id || 'guest'}`)
const savedId = ref('')
async function selectQuestion(id) {
  restoring.value = true
  onlyFavorites.value = false
  resetFilters(props.filters)
  await nextTick()
  const found = studyQuestions.value.findIndex(q => q.id === id)
  index.value = found >= 0 ? found : 0
  panel.value = 'answer'; filtersOpen.value = false; tab.value = 'study'
  await nextTick()
  restoring.value = false
  rememberCurrent()
  window.scrollTo({ top: 0 })
}
watch([() => props.loading, () => props.user?.id], async () => {
  if (props.loading) return
  restoring.value = true
  try { savedId.value = localStorage.getItem(memoryKey.value) || '' } catch { savedId.value = '' }
  if (savedId.value && fullBank.value.some(q => q.id === savedId.value)) await selectQuestion(savedId.value)
  else { index.value = 0; await nextTick(); restoring.value = false; rememberCurrent() }
}, { immediate: true })
function rememberCurrent() {
  const id = current.value?.id
  if (!id || props.loading || restoring.value) return
  savedId.value = id
  try { localStorage.setItem(memoryKey.value, id) } catch { /* storage optional */ }
}
watch(() => current.value?.id, rememberCurrent, { flush: 'post' })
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
const pageTitle = computed(() => tabs.find(t => t[0] === tab.value)[1])
const subtitle = computed(() => ({
  guide: '题目目录 · 点击定位',
  sources: '图片识别 · 校对问答 · 确认入库',
  profile: '账号、进度与阅读设置',
})[tab.value] || '')
const libraryCategories = computed(() => props.categories.map(c => ({ ...c, count: fullBank.value.filter(q => q.c === c.k).length })))
const selectedShortcut = computed(() => onlyFavorites.value ? 'favorites' : props.filters.tags.includes('hot') ? 'hot' : props.filters.src === 'local' ? 'real' : 'all')
const quickLinks = [
  { key: 'all', title: '全部题目', icon: 'grid', tone: 'violet' },
  { key: 'hot', title: '高频考点', icon: 'flame', tone: 'coral' },
  { key: 'real', title: '面试真题', icon: 'file', tone: 'blue' },
  { key: 'knowledge', title: '知识体系', icon: 'layers', tone: 'purple' },
  { key: 'favorites', title: '我的收藏', icon: 'star', tone: 'gold' },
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
watch(() => [props.filters.cat, props.filters.src, props.filters.kw, props.filters.sort, props.filters.tags.join(',')], () => { index.value = 0; panel.value = 'answer' })
watch(() => studyQuestions.value.length, length => { index.value = Math.max(0, Math.min(index.value, length - 1)) })
function turn(delta) {
  index.value = Math.max(0, Math.min(index.value + delta, studyQuestions.value.length - 1))
  panel.value = 'answer'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function switchTab(value) { tab.value = value; window.scrollTo({ top: 0 }) }
function resetSearch() {
  onlyFavorites.value = false
  resetFilters(props.filters)
  index.value = 0
  panel.value = 'answer'
}
</script>

<template>
  <div class="modern-app" :class="{ 'is-studying': tab === 'study' }">
    <header class="app-hero" :class="{ 'hero-small': tab !== 'study' }">
      <div class="hero-inner">
        <div class="hero-copy"><div class="hero-eyebrow"><AppIcon name="spark" :size="16" /> YOUR NEXT CHAPTER</div><h1>{{ pageTitle }}</h1><p>{{ tab === 'study' ? 'AI 智能体 · 面试刷题 · 系统学习' : subtitle }}</p></div>
        <RobotMascot v-if="tab === 'study'" />
        <!-- <button class="hero-profile" aria-label="前往我的账号" @click="switchTab('profile')"><AppIcon name="user" :size="21" /><span>{{ user?.username || '登录' }}</span></button> -->
      </div>
    </header>

    <main class="modern-main">
      <div v-if="loading" class="loading-card" role="status"><span class="loading-orbit"></span>正在载入你的面试题库…</div>
      <div v-else-if="error" class="empty-card" role="alert"><h2>题库暂时没有连接上</h2><p>{{ error }}</p><button class="primary-button" @click="emit('retry')">重新加载</button></div>
      <template v-else-if="tab === 'study'">
        <div class="hero-search"><label class="search-field"><AppIcon name="search" :size="22" /><input v-model="filters.kw" type="search" aria-label="搜索题目、公司、关键词" placeholder="搜索题目、公司、关键词"></label><button class="filter-button" :class="{ selected: filtersOpen }" :aria-expanded="filtersOpen" aria-controls="modern-filters" @click="filtersOpen = !filtersOpen"><AppIcon name="filter" :size="21" /><span>筛选</span><i v-if="filters.cat !== 'all' || filters.tags.length || filters.sort !== 'default' || onlyFavorites" class="filter-dot"></i></button></div>
        <section v-if="filtersOpen" id="modern-filters" class="filter-sheet" aria-label="题目筛选">
          <div class="section-heading"><h2>找到想练的题</h2><button class="icon-button" aria-label="关闭筛选" @click="filtersOpen = false"><AppIcon name="close" /></button></div>
          <form class="modern-jump" @submit.prevent="jump"><label>从第几题开始<input v-model="jumpNumber" type="number" min="1" :max="fullBank.length" placeholder="输入全库题号" inputmode="numeric"></label><button class="soft-button" type="submit">跳转</button><small v-if="jumpMessage" role="status">{{ jumpMessage }}</small></form>
          <div class="filter-grid"><label>知识分类<select v-model="filters.cat"><option value="all">全部题目</option><option v-for="c in categories" :key="c.k" :value="c.k">{{ c.n }}</option></select></label><label>题目顺序<select v-model="filters.sort"><option value="default">默认顺序</option><option value="freq">出现频次</option><option value="todo">只看未掌握</option></select></label></div>
          <div class="filter-tags"><label v-for="[value, label] in [['hot','高频'],['new','新热点'],['deep','进阶'],['done','已掌握']]" :key="value"><input v-model="filters.tags" type="checkbox" :value="value">{{ label }}</label></div>
          <div class="filter-actions"><button class="soft-button" @click="resetSearch">重置 · 查看全部题目</button><button class="primary-button" @click="filtersOpen = false">开始学习 · {{ studyQuestions.length }} 题</button></div>
        </section>
        <nav class="quick-categories" aria-label="快捷分类"><button v-for="item in quickLinks" :key="item.key" :aria-pressed="selectedShortcut === item.key" @click="quickFilter(item.key)"><span class="quick-icon" :class="item.tone"><AppIcon :name="item.icon" :size="27" /></span><span>{{ item.title }}</span></button></nav>
        <div v-if="filters.kw || filters.cat !== 'all' || onlyFavorites || filters.tags.length || filters.src !== 'all'" class="study-context"><span>{{ onlyFavorites ? '我的收藏' : category }}<i></i>{{ studyQuestions.length }} 道题</span><button v-if="filters.kw || filters.cat !== 'all' || onlyFavorites || filters.tags.length || filters.src !== 'all'" @click="resetSearch">查看全部 <AppIcon name="right" :size="13" /></button><span v-else>每天进步一点点</span></div>
        <div class="reading-progress" role="progressbar" aria-label="当前题目进度" :aria-valuenow="position" :aria-valuemax="Math.max(1, studyQuestions.length)" aria-valuemin="0"><i :style="{ width: `${percent}%` }"></i></div>
        <Transition name="modern-page" mode="out-in">
          <QuestionCard v-if="current" :key="`${epoch}:${current.id}`" :question="current" :number="position" :total="studyQuestions.length" :mastered="mastered" :favorite="!!favorites[current.id]" :done="!!done[current.id]" :user="user" :draft="drafts[current.id]" compact :panel="panel" @panel="panel = $event" @favorite="toggleFavorite" @mark="emit('mark', current.id)" @draft="emit('draft', current.id, $event)" />
          <section v-else class="empty-card"><AppIcon :name="onlyFavorites ? 'star' : 'search'" :size="34" /><h2>{{ onlyFavorites ? '还没有收藏的题目' : '没有找到相关题目' }}</h2><p>{{ onlyFavorites ? '点亮题目右上角的星标，把重点留给下次复习。' : '试试其他关键词，或清除筛选后继续。' }}</p><button class="soft-button" @click="resetSearch">查看全部题目</button></section>
        </Transition>
      </template>
      <QuestionDirectory v-else-if="tab === 'guide'" :questions="fullBank" :current-id="savedId" @select="chooseDirectory" />
      <QuestionImport v-else-if="tab === 'sources'" :key="user?.id || 'guest'" :user="user" :categories="categories" @imported="emit('imported')" />
      <section v-else-if="tab === 'library'" class="knowledge-library"><div class="section-heading"><div><span class="section-kicker">YOUR KNOWLEDGE MAP</span><h2>搭建你的知识体系</h2></div><span class="count-pill">{{ fullBank.length }} 题</span></div><div class="knowledge-grid"><button v-for="(c, i) in libraryCategories" :key="c.k" @click="chooseCategory(c.k)"><span class="knowledge-index">{{ String(i + 1).padStart(2, '0') }}</span><h3>{{ c.n.replace(/^\d+\s*/, '') }}</h3><p>{{ c.count }} 道题 <AppIcon name="right" :size="16" /></p></button></div></section>
      <section v-else class="modern-profile"><section class="profile-intro"><span class="avatar-orb"><AppIcon name="user" :size="30" /></span><div><h2>{{ user?.username || '开始你的学习之旅' }}</h2><p>把每一次练习，变成下一次的底气。</p></div></section><div class="profile-stats"><div><strong>{{ fullBank.length }}</strong><span>题库总量</span></div><div><strong>{{ mastered }}</strong><span>已掌握</span></div><button @click="quickFilter('favorites')"><strong>{{ favoriteCount }}</strong><span>我的收藏</span></button></div><AuthPanel :user="user" :configured="true" @session="emit('session', $event)" /><section class="settings-card"><h2>学习设置</h2><button @click="emit('theme', theme === 'dark' ? 'light' : 'dark')"><AppIcon name="moon" :size="21" /><span>{{ theme === 'dark' ? '切换日间模式' : '切换夜间模式' }}</span><AppIcon name="right" :size="16" /></button><button @click="emit('download')"><AppIcon name="file" :size="21" /><span>导出题库 Markdown</span><AppIcon name="right" :size="16" /></button><p>阅读位置、收藏和掌握状态保存在当前浏览器。私人备注仅本人可见。</p></section><p v-if="warning" class="connection-note">{{ warning }}</p></section>
    </main>
    <div class="app-dock">
      <nav v-if="tab === 'study'" class="study-controls" aria-label="切换题目"><button class="previous-control" :disabled="index === 0 || !studyQuestions.length" @click="turn(-1)"><AppIcon name="left" :size="18" />上一题</button><button class="mastered-control" :class="{ selected: current && done[current.id] }" :aria-pressed="!!(current && done[current.id])" :disabled="!current" @click="current && emit('mark', current.id)"><AppIcon name="check" :size="21" />{{ current && done[current.id] ? '已掌握' : '标记掌握' }}</button><button class="next-control" :disabled="index >= studyQuestions.length - 1" @click="turn(1)">下一题<AppIcon name="right" :size="20" /></button></nav>
      <nav class="bottom-tabs" aria-label="主导航"><button v-for="[value, label, icon] in tabs" :key="value" :class="{ active: tab === value, 'add-tab': value === 'sources' }" :aria-current="tab === value ? 'page' : undefined" @click="switchTab(value)"><span class="tab-icon"><AppIcon :name="icon" :size="25" /></span><span>{{ label }}</span></button></nav>
    </div>
  </div>
</template>
