<script setup>
import StatusTip from '../StatusTip.vue'
import { onMounted, ref } from 'vue'
import { api } from '../../api.js'
import AppIcon from './AppIcon.vue'
import { formatDate } from './billingDate.js'

const props = defineProps({ user: Object })
defineEmits(['back', 'login'])
const data = ref(null)
const page = ref(1)
const busy = ref(false)
const error = ref('')
const labels = { feedback: 'AI 面试点评', image_import: '图片识别入库', started: '处理中或中断', completed: '模型已返回', failed: '失败' }

async function load(next = 1) {
  if (!props.user || busy.value) return
  busy.value = true
  error.value = ''
  try {
    data.value = await api('/billing/usage?page=' + next)
    page.value = next
    window.scrollTo({ top: 0 })
  } catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}

onMounted(() => load())
</script>

<template>
  <section class="terms-page" :aria-busy="busy">
    <div class="terms-toolbar">
      <button type="button" class="soft-button terms-back" aria-label="返回我的" @click="$emit('back')"><AppIcon name="left" :size="22" /></button>
      <h1>AI 调用记录</h1>
      <button v-if="user" type="button" class="soft-button billing-refresh" aria-label="刷新调用记录"
        :disabled="busy" @click="load()"><AppIcon name="refresh" :size="21" /></button>
    </div>
    <section v-if="!user" class="empty-card">
      <p>登录后可查看调用记录。</p>
      <button type="button" class="soft-button" @click="$emit('login')">去登录</button>
    </section>
    <StatusTip v-if="error">{{ error }}</StatusTip>
    <p v-if="busy && !data" role="status">正在加载调用记录…</p>
    <section v-if="data" class="term-directory">
      <div class="terms-toolbar"><h2>用量统计</h2><span class="count-pill">累计 {{ data.totals.calls }} 次</span></div>
      <p>已知 Token 用量：输入 {{ data.totals.input_tokens }} · 输出 {{ data.totals.output_tokens }}</p>
      <p v-if="!data.usage.length">暂无调用记录。</p>
      <div v-for="item in data.usage" :key="item.id" class="billing-row">
        <span><strong>{{ labels[item.kind] || item.kind }}</strong><small>{{ formatDate(item.created_at) }} · {{ labels[item.status] || item.status }}</small></span>
        <small>输入 {{ item.input_tokens ?? '—' }} / 输出 {{ item.output_tokens ?? '—' }}</small>
      </div>
      <nav v-if="page > 1 || data.has_more" class="billing-pagination" aria-label="调用记录分页">
        <button type="button" class="soft-button" :disabled="busy || page === 1" @click="load(page - 1)">上一页</button>
        <span>第 {{ page }} 页</span>
        <button type="button" class="soft-button" :disabled="busy || !data.has_more" @click="load(page + 1)">下一页</button>
      </nav>
    </section>
  </section>
</template>
