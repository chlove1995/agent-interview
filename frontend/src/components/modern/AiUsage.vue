<script setup>
import { onMounted, reactive, ref } from 'vue'
import { Toast } from 'vant'
import 'vant/lib/style/base.css'
import 'vant/lib/toast/index.css'
import 'vant/lib/popup/index.css'
import 'vant/lib/loading/index.css'
import { formatDate } from './billingDate.js'
import { api } from '../../api.js'
import StatusTip from '../StatusTip.vue'
import AppIcon from './AppIcon.vue'
import WechatCheckout from './WechatCheckout.vue'

import RobotMascot from './RobotMascot.vue'
import layersIcon from './purchase-icons/layers.svg'
import gemIcon from './purchase-icons/gem.svg'
import rocketIcon from './purchase-icons/rocket.svg'
import boltIcon from './purchase-icons/bolt.svg'
import './purchase.css'

const planDesigns = {
  100: { icon: gemIcon, tone: 'violet', note: '适合日常练习' },
  500: { icon: layersIcon, tone: 'blue', note: '适合系统备考' },
  1000: { icon: rocketIcon, tone: 'gold', note: '适合高强度冲刺' },
}
const designFor = plan => planDesigns[plan.quota_amount] || { icon: layersIcon, tone: 'blue' }

const props = defineProps({ user: Object })
defineEmits(['back', 'login'])
const overview = ref(null)
const error = ref('')
const warning = ref('')
const busy = ref(false)
const checking = ref(false)
const checkout = ref(null)
const wxOrder = ref(null)
const wxEnabled = ref(false)
const wxBalance = ref(0)
const statuses = ref({})
const checked = new Map()
const actions = new Map()
const wxActions = new Map()
const pendingPlans = reactive(new Map())
let latestPurchase = 0

function startPurchase(plan, channel) {
  pendingPlans.set(plan.sku_id, channel)
  error.value = ''
  warning.value = ''
  checkout.value = null
  wxOrder.value = null
  return ++latestPurchase
}

async function loadWechat() {
  try {
    const result = await api('/pay/wechat/credits')
    wxEnabled.value = !!result.enabled
    wxBalance.value = result.balance || 0
  } catch { wxEnabled.value = false }
}

async function load(quiet = false) {
  if (!props.user || busy.value) return
  busy.value = true
  if (!quiet) { error.value = ''; warning.value = '' }
  try {
    overview.value = await api('/billing?include_usage=false')
    await loadWechat()
  }
  catch (failure) { if (!quiet) error.value = failure.message }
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
  if (pendingPlans.has(plan.sku_id)) return
  const request = startPurchase(plan, 'alipay')
  const key = 'opcpay-purchase:' + props.user.id + ':' + plan.sku_id
  let action = actions.get(key)
  try {
    try { action = localStorage.getItem(key) || action } catch {}
    if (!action) action = crypto.randomUUID()
    actions.set(key, action)
    try { localStorage.setItem(key, action) } catch {}
    const result = await api('/billing/purchase', {
      method: 'POST', body: JSON.stringify({ action, sku_id: plan.sku_id }),
    })
    if (request === latestPurchase) checkout.value = result
    void load(true)
  } catch (failure) {
    if (failure.status === 410) clearAction(key, action)
    if (request === latestPurchase) {
      if (failure.status === 410) warning.value = failure.message
      else error.value = failure.message
    }
  } finally { pendingPlans.delete(plan.sku_id) }
}

function wxActionKey(plan) { return 'wechat-purchase:' + props.user.id + ':' + plan.sku_id }

async function buyWechat(plan) {
  if (pendingPlans.has(plan.sku_id)) return
  const request = startPurchase(plan, 'wechat')
  const key = wxActionKey(plan)
  try {
    let action = wxActions.get(key) || (() => { try { return localStorage.getItem(key) } catch { return null } })()
    if (!action) {
      action = crypto.randomUUID()
      wxActions.set(key, action)
      try { localStorage.setItem(key, action) } catch {}
    }
    const result = await api('/pay/wechat/orders', {
      method: 'POST', body: JSON.stringify({ sku_id: plan.sku_id }),
    })
    if (request === latestPurchase) wxOrder.value = result
  } catch (failure) {
    if (request === latestPurchase) error.value = failure.message
  } finally { pendingPlans.delete(plan.sku_id) }
}

async function wxPaid() {
  wxOrder.value = null
  await load()
}

async function check(order) {
  if (Date.now() - (checked.get(order.id) || 0) < 15000) {
    error.value = ''
    warning.value = '请间隔至少 15 秒再查询同一笔订单'
    return
  }
  checked.set(order.id, Date.now())
  busy.value = true
  checking.value = true
  error.value = ''
  warning.value = ''
  try {
    const status = await api('/billing/purchase/' + order.id)
    statuses.value[order.id] = status
    if (['PAID', 'REFUNDED'].includes(status.status) || status.entry_expired) {
      clearAction('opcpay-purchase:' + props.user.id + ':' + order.target, order.action)
    }
  } catch (failure) { error.value = failure.message }
  finally { busy.value = false; checking.value = false }
  if (statuses.value[order.id]?.status === 'PAID') await load()
}
const orderLabels = { PAID: '已支付', PENDING: '待支付', REFUNDED: '已退款', UNKNOWN: '待平台确认' }
onMounted(() => load())
</script>

<template>
  <section class="terms-page purchase-page">
    <header class="purchase-hero">
      <button type="button" class="purchase-hero-button" aria-label="返回我的" @click="$emit('back')"><AppIcon name="left" :size="24" /></button>
      <div class="purchase-hero-copy">
        <h1>AI 用量与购买</h1>
        <p>购买 AI 额度，获取面试点评与建议</p>
      </div>
      <RobotMascot />
    </header>
    <Toast :show="checking" type="loading" position="middle" :duration="0" :teleport="'body'" message="正在查询订单状态…" />
    <div v-if="!user" class="empty-card">
      <p>登录后可查看额度与使用记录。</p>
      <button type="button" class="soft-button" @click="$emit('login')">去登录</button>
    </div>
    <template v-else>
      <StatusTip v-if="error">{{ error }}</StatusTip>
      <StatusTip v-else-if="warning" tone="warning">{{ warning }}</StatusTip>
      <section v-if="overview" class="purchase-details">
        <div class="purchase-balance">
          <span class="purchase-symbol purchase-symbol--blue"><img :src="layersIcon" alt=""></span>
          <span><h2>点评次数</h2><small>{{ overview.exempt ? '无需充值，点评不扣次数' : '剩余可用次数' }}</small></span>
          <strong v-if="overview.exempt">免扣费</strong>
          <strong v-else-if="overview.remaining != null || wxEnabled">{{ (overview.remaining || 0) + wxBalance }} <small>次</small></strong>
          <strong v-else aria-label="暂无额度数据">—</strong>
        </div>
        <StatusTip v-if="overview.payment_error || !overview.enabled" :tone="overview.payment_error ? 'error' : 'warning'">{{ overview.payment_error || '当前服务未开启一人付。' }}</StatusTip>
        <div v-if="overview.plans?.length" class="purchase-section-heading">
          <h2 class="purchase-heading"><img :src="boltIcon" alt="">选择购买套餐</h2>
          <span v-if="overview.plans.some(plan => plan.quota_amount === 100)" class="purchase-heading-note"><AppIcon name="flame" :size="16" />按练习量选择</span>
        </div>
        <div class="purchase-plans">
          <article v-for="plan in overview.plans" :key="plan.sku_id" class="purchase-plan"
            :class="{ 'purchase-plan--featured': plan.quota_amount === 100 }">
            <span v-if="plan.quota_amount === 100" class="purchase-ribbon"><AppIcon name="star" :size="15" />入门推荐</span>
            <span class="purchase-symbol" :class="'purchase-symbol--' + designFor(plan).tone">
              <img :src="designFor(plan).icon" alt="">
            </span>
            <div class="purchase-plan-copy">
              <h3>{{ plan.display_name }}</h3>
              <p>{{ plan.quota_amount }} 次 AI 点评</p>
              <small v-if="designFor(plan).note"><AppIcon name="check" :size="15" />{{ designFor(plan).note }}</small>
            </div>
            <div class="purchase-plan-price">
              <strong>{{ plan.currency === 'CNY' ? '¥' : plan.currency + ' ' }}{{ plan.price }}</strong>
              <div class="billing-buy-actions">
                <button v-if="wxEnabled" type="button" class="soft-button wx-buy" :disabled="pendingPlans.has(plan.sku_id)" @click="buyWechat(plan)">{{ pendingPlans.get(plan.sku_id) === 'wechat' ? '处理中…' : '微信支付' }}</button>
                <button type="button" class="primary-button purchase-buy" :disabled="pendingPlans.has(plan.sku_id)" @click="buy(plan)">{{ pendingPlans.get(plan.sku_id) === 'alipay' ? '处理中…' : wxEnabled ? '支付宝购买' : '立即购买' }}</button>
              </div>
            </div>
          </article>
        </div>
        <WechatCheckout v-if="wxOrder" :order="wxOrder" @close="wxOrder = null" @paid="wxPaid" />
        <div v-if="checkout" class="purchase-checkout-actions">
          <a class="primary-button" :href="checkout.purchase_url" target="_blank" rel="noopener noreferrer">打开支付宝 App</a>
          <a v-if="checkout.browser_url" class="soft-button" :href="checkout.browser_url" target="_blank" rel="noopener noreferrer">在浏览器打开支付宝购买页</a>
        </div>
        <ul v-if="overview.plans?.length" class="purchase-benefits" aria-label="AI 点评内容">
          <li v-for="[icon, title] in [['layers','点评次数'], ['circleCheck','面试评分'], ['note','要点分析'], ['bulb','改进建议']]" :key="icon">
            <span><AppIcon :name="icon" :size="20" /></span>{{ title }}
          </li>
        </ul>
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
    </template>
  </section>
</template>
