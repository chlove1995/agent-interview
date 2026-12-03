<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../../api.js'
import AppIcon from './AppIcon.vue'

const props = defineProps({ user: Object })
defineEmits(['back', 'login'])
const overview = ref(null)
const error = ref('')
const busy = ref(false)
const checkout = ref(null)
const statuses = ref({})
const checked = new Map()
const actions = new Map()

async function load() {
  if (!props.user || busy.value) return
  busy.value = true
  error.value = ''
  try { overview.value = await api('/billing') }
  catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}

function clearAction(key, action) {
  const matches = current => current?.replaceAll('-', '') === action?.replaceAll('-', '')
  if (matches(actions.get(key))) actions.delete(key)
  try {
    if (matches(localStorage.getItem(key))) localStorage.removeItem(key)
  } catch {}
}

async function buy(plan) {
  busy.value = true
  error.value = ''
  checkout.value = null
  const key = 'opcpay-purchase:' + props.user.id + ':' + plan.sku_id
  let action = actions.get(key)
  try {
    try { action = localStorage.getItem(key) || action } catch {}
    if (!action) action = crypto.randomUUID()
    actions.set(key, action)
    try { localStorage.setItem(key, action) } catch {}
    checkout.value = await api('/billing/purchase', {
      method: 'POST', body: JSON.stringify({ action, sku_id: plan.sku_id }),
    })
  } catch (failure) {
    if (failure.status === 410) clearAction(key, action)
    error.value = failure.message
  } finally { busy.value = false }
  if (checkout.value) await load()
}

async function check(order) {
  if (Date.now() - (checked.get(order.id) || 0) < 15000) {
    error.value = '请间隔至少 15 秒再查询同一笔订单'
    return
  }
  checked.set(order.id, Date.now())
  busy.value = true
  error.value = ''
  try {
    const status = await api('/billing/purchase/' + order.id)
    statuses.value[order.id] = status
    if (['PAID', 'REFUNDED'].includes(status.status) || status.entry_expired) {
      clearAction('opcpay-purchase:' + props.user.id + ':' + order.target, order.action)
    }
  } catch (failure) { error.value = failure.message }
  finally { busy.value = false }
  if (statuses.value[order.id]?.status === 'PAID') await load()
}
const labels = { feedback: 'AI 面试点评', image_import: '图片识别入库', started: '处理中或中断', completed: '模型已返回', failed: '失败' }
const orderLabels = { PAID: '已支付', PENDING: '待支付', REFUNDED: '已退款', UNKNOWN: '待平台确认' }
const formatDate = value => {
  const timestamp = /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?$/.test(value) ? value.replace(' ', 'T') + 'Z' : value
  return new Date(timestamp).toLocaleString('zh-CN')
}
onMounted(load)
</script>

<template>
  <section class="terms-page">
    <div class="terms-toolbar">
      <button type="button" class="soft-button terms-back" aria-label="返回我的" @click="$emit('back')"><AppIcon name="left" :size="22" /></button>
      <h1>AI 用量与购买</h1>
    </div>
    <div v-if="!user" class="empty-card">
      <p>登录后可查看额度与使用记录。</p>
      <button type="button" class="soft-button" @click="$emit('login')">去登录</button>
    </div>
    <template v-else>
      <p v-if="error" class="feedback-error" role="alert">{{ error }}</p>
      <button type="button" class="soft-button" :disabled="busy" @click="load">{{ busy ? '正在查询…' : '刷新额度与记录' }}</button>
      <section v-if="overview" class="term-directory">
        <div class="terms-toolbar">
          <h2>点评次数</h2>
          <span v-if="overview.remaining != null" class="count-pill">剩余 {{ overview.remaining }} 次</span>
        </div>
        <p v-if="overview.payment_error || !overview.enabled">{{ overview.payment_error || '当前服务未开启一人付。' }}</p>
        <div v-for="plan in overview.plans" :key="plan.sku_id" class="billing-row">
          <span><strong>{{ plan.display_name }}</strong><small>{{ plan.quota_amount }} 次 · {{ plan.currency === 'CNY' ? '¥' : plan.currency + ' ' }}{{ plan.price }}</small></span>
          <button type="button" class="soft-button" :disabled="busy" @click="buy(plan)">获取购买入口</button>
        </div>
        <a v-if="checkout" class="primary-button" :href="checkout.purchase_url" target="_blank" rel="noopener noreferrer">打开支付宝 App</a>
        <a v-if="checkout?.browser_url" class="soft-button" :href="checkout.browser_url" target="_blank" rel="noopener noreferrer">在浏览器打开支付宝购买页</a>
      </section>
      <section v-if="overview?.purchases.length" class="term-directory">
        <div class="terms-toolbar"><h2>购买记录</h2></div>
        <div v-for="order in overview.purchases" :key="order.id" class="billing-row">
          <span>{{ overview.plans?.find(plan => plan.sku_id === order.target)?.display_name || '点评次数包' }}
            <small>{{ formatDate(order.created_at) }} · {{ orderLabels[(statuses[order.id] || order.verification)?.status] || '待查询' }}<template v-if="(statuses[order.id] || order.verification)?.entry_expired"> · 入口已过期</template></small>
            <small v-if="(statuses[order.id] || order.verification)?.checked_at">核验时间 {{ formatDate((statuses[order.id] || order.verification).checked_at) }}</small>
          </span>
          <button v-if="overview.transaction_query" type="button" class="soft-button" :disabled="busy" @click="check(order)">查询状态</button>
        </div>
      </section>
      <section v-if="overview" class="term-directory">
        <div class="terms-toolbar"><h2>AI 调用记录</h2><span class="count-pill">累计 {{ overview.totals.calls }} 次</span></div>
        <p>已知 Token 用量：输入 {{ overview.totals.input_tokens }} · 输出 {{ overview.totals.output_tokens }}</p>
        <p v-if="!overview.usage.length">暂无 AI 调用记录。</p>
        <div v-for="item in overview.usage" :key="item.id" class="billing-row">
          <span><strong>{{ labels[item.kind] }}</strong><small>{{ formatDate(item.created_at) }} · {{ labels[item.status] }}</small></span>
          <small>输入 {{ item.input_tokens ?? '—' }} / 输出 {{ item.output_tokens ?? '—' }}</small>
        </div>
      </section>
    </template>
  </section>
</template>
