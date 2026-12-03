<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import QRCode from 'qrcode'
import { api } from '../../api.js'
import StatusTip from '../StatusTip.vue'

const props = defineProps({ order: Object })
const emit = defineEmits(['close', 'paid'])

const qrDataUrl = ref('')
const state = ref(props.order?.state || 'NOTPAY')
const error = ref('')
let timer = null

async function renderQr() {
  if (!props.order?.code_url) return
  try {
    qrDataUrl.value = await QRCode.toDataURL(props.order.code_url, {
      width: 220, margin: 2, color: { dark: '#1a1a1a', light: '#ffffff' },
    })
  } catch {
    error.value = '二维码生成失败，请关闭后重试'
  }
}

async function poll() {
  if (!props.order?.id || state.value !== 'NOTPAY') return
  try {
    const result = await api('/pay/wechat/orders/' + props.order.id)
    state.value = result.state
    if (result.state === 'PAID') {
      clearInterval(timer)
      timer = null
      emit('paid')
    }
  } catch (failure) {
    if (failure.status === 404) {
      error.value = '订单记录不存在，请关闭后重新购买'
      clearInterval(timer)
      timer = null
    }
  }
}

async function syncNow() {
  error.value = ''
  try {
    const result = await api('/pay/wechat/orders/' + props.order.id + '/sync', { method: 'POST' })
    state.value = result.state
    if (result.state === 'PAID') {
      clearInterval(timer)
      timer = null
      emit('paid')
    }
  } catch (failure) {
    error.value = failure.message
  }
}

function stop() {
  if (timer) clearInterval(timer)
  timer = null
}

watch(() => props.order?.id, () => {
  stop()
  state.value = props.order?.state || 'NOTPAY'
  renderQr()
  if (state.value === 'NOTPAY') timer = setInterval(poll, 3000)
}, { immediate: true })

onBeforeUnmount(stop)
</script>

<template>
  <div class="wx-checkout" role="dialog" aria-label="微信支付">
    <button type="button" class="wx-close soft-button" aria-label="关闭" @click="emit('close')">×</button>
    <h2>微信扫码支付</h2>
    <template v-if="state === 'PAID'">
      <p class="wx-done">支付成功，点评次数已到账。</p>
      <button type="button" class="primary-button" @click="emit('paid')">完成</button>
    </template>
    <template v-else>
      <img v-if="qrDataUrl" class="wx-qr" :src="qrDataUrl" alt="微信支付二维码" />
      <div v-else class="wx-qr-placeholder">二维码加载中…</div>
      <p class="wx-hint">请用微信扫描二维码完成支付</p>
      <p class="wx-amount">¥ {{ (order.amount_fen / 100).toFixed(2) }} · {{ order.credits }} 次点评</p>
      <StatusTip v-if="error">{{ error }}</StatusTip>
      <div class="wx-actions">
        <button type="button" class="soft-button" @click="syncNow">我已支付，查询订单</button>
      </div>
      <p class="wx-note">支付完成后页面会自动刷新额度，也可手动查询。</p>
    </template>
  </div>
</template>

<style scoped>
.wx-checkout{position:relative;display:flex;flex-direction:column;align-items:center;gap:10px;padding:26px 20px 20px;border:1px solid var(--rule);border-radius:18px;background:var(--panel);text-align:center}
.wx-checkout h2{font-size:16px;margin:0 0 4px}
.wx-close{position:absolute;top:8px;right:8px;width:36px;min-height:36px;padding:0;font-size:18px}
.wx-qr{width:220px;height:220px;border-radius:10px;border:1px solid var(--rule-soft)}
.wx-qr-placeholder{width:220px;height:220px;display:grid;place-items:center;border:1px dashed var(--rule);border-radius:10px;color:var(--ink3);font-size:12px}
.wx-hint{font-size:13px;color:var(--ink2);margin:0}
.wx-amount{font-size:12px;color:var(--ink3);margin:0}
.wx-actions{display:flex;gap:8px;margin-top:4px}
.wx-note{font-size:11px;color:var(--ink3);margin:0}
.wx-done{font-size:14px;color:var(--teal);margin:12px 0}
</style>
