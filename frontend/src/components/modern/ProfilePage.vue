<script setup>
import { ref } from 'vue'
import AppIcon from './AppIcon.vue'
import ProfileIcon from './ProfileIcon.vue'
import robotAvatar from './robot-favicon.png'
import './profile.css'

defineProps({ user: Object, total: Number, mastered: Number, favorites: Number, theme: String, warning: String })
const emit = defineEmits(['account', 'favorites', 'navigate', 'terms', 'theme', 'download'])
const copyStatus = ref('')
const entries = [
  { icon: 'share', tone: 'violet', label: 'AI 用量与购买', detail: '查看点评额度与购买记录', page: 'usage' },
  { icon: 'history', tone: 'blue', label: 'AI 调用记录', detail: '查看调用次数与 Token 用量', page: 'usage-history' },
  { icon: 'clock', tone: 'amber', label: '答题历史', detail: '按日期查看做过的题目', page: 'history' },
  { icon: 'book', tone: 'blue', label: '专业名称 · 英文朗读', detail: '查看术语、朗读与复制', page: 'terms' },
]

async function copyId(id) {
  try {
    await navigator.clipboard.writeText(id)
    copyStatus.value = '账号 ID 已复制'
  } catch {
    copyStatus.value = '复制失败，请长按账号 ID 复制'
  }
}
</script>

<template>
  <section class="modern-profile profile-page" aria-label="我的">
    <div class="profile-account-card">
      <button type="button" class="profile-account-link" @click="emit('account')">
        <img :src="user?.avatar_url || robotAvatar" alt="" class="profile-portrait">
        <span class="profile-account-name">
          <strong>{{ user?.username || '登录 / 注册' }}</strong>
          <small v-if="!user">登录后查看个人学习记录</small>
        </span>
        <AppIcon name="right" :size="20" />
      </button>
      <div v-if="user" class="profile-account-id">
        <span :title="user.id">ID · {{ user.id }}</span>
        <button type="button" aria-label="复制账号 ID" @click="copyId(user.id)"><AppIcon name="copy" :size="17" /></button>
        <small v-if="copyStatus" role="status">{{ copyStatus }}</small>
      </div>
    </div>

    <div class="profile-stats profile-overview">
      <div><AppIcon name="layers" :size="24" /><strong>{{ total }}</strong><span>题目总数</span></div>
      <div><AppIcon name="circleCheck" :size="24" /><strong>{{ mastered }}</strong><span>已掌握</span></div>
      <button type="button" @click="emit('favorites')"><AppIcon name="star" :size="24" class="profile-star" /><strong>{{ favorites }}</strong><span>我的收藏</span></button>
    </div>

    <div class="profile-links">
      <button v-for="entry in entries" :key="entry.page" type="button" class="profile-row"
        @click="entry.page === 'terms' ? emit('terms') : emit('navigate', entry.page)">
        <ProfileIcon :name="entry.icon" :tone="entry.tone" />
        <span><strong>{{ entry.label }}</strong><small>{{ entry.detail }}</small></span>
        <AppIcon name="right" :size="20" />
      </button>
    </div>

    <section class="profile-settings">
      <h2>学习设置</h2>
      <button type="button" class="profile-row" role="switch" :aria-checked="theme === 'dark'"
        @click="emit('theme', theme === 'dark' ? 'light' : 'dark')">
        <ProfileIcon name="moon" />
        <span><strong>深色模式</strong><small>夜间学习时切换外观</small></span>
        <span class="profile-switch" aria-hidden="true"></span>
      </button>
      <button type="button" class="profile-row" @click="emit('download')">
        <ProfileIcon name="file" />
        <span><strong>导出题库</strong><small>下载 Markdown 文件</small></span>
        <AppIcon name="right" :size="20" />
      </button>
      <p>阅读位置、收藏和掌握状态保存在当前浏览器。</p>
    </section>
    <p v-if="warning" class="connection-note">{{ warning }}</p>
  </section>
</template>
