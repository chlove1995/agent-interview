<script setup>
import { ref } from 'vue'
import { api } from '../api.js'

const props = defineProps({ user: { type: Object, default: null }, configured: Boolean })
const emit = defineEmits(['session'])
const email = ref(''), password = ref(''), busy = ref(false), message = ref('')

async function authenticate(action) {
  busy.value = true
  message.value = ''
  try {
    const data = await api(`/auth/${action}`, { method: 'POST', body: JSON.stringify({ email: email.value.trim(), password: password.value }) })
    if (data.user) emit('session', data.user)
    message.value = data.message || '登录成功'
    password.value = ''
  } catch (error) { message.value = error.message }
  finally { busy.value = false }
}
async function logout() {
  busy.value = true
  try {
    await api('/auth/logout', { method: 'POST' })
    emit('session', null)
    message.value = '已退出登录'
  } catch (error) { message.value = '退出失败，请重试：' + error.message }
  finally { busy.value = false }
}
</script>

<template>
  <section class="account" aria-label="个人账号">
    <template v-if="user">
      <p>已登录：{{ user.email }} · 备注仅当前账号可见</p>
      <button class="btn" :disabled="busy" @click="logout">退出登录</button>
    </template>
    <form v-else @submit.prevent="authenticate('login')">
      <label>邮箱 <input v-model="email" type="email" autocomplete="username" required maxlength="254"></label>
      <label>密码 <input v-model="password" type="password" minlength="8" maxlength="128" autocomplete="current-password" required></label>
      <button class="btn solid" type="submit" :disabled="busy || !configured">{{ busy ? '处理中…' : '登录' }}</button>
      <button class="btn" type="submit" :disabled="busy || !configured" @click.prevent="($event.target.form.reportValidity()) && authenticate('signup')">注册</button>
    </form>
    <p v-if="!user && configured" class="account-hint">首次使用：填写邮箱和自己设置的密码（至少 8 位）→ 点击注册 → 打开邮件中的确认链接 → 回来登录。当前不使用数字验证码。</p>
    <p class="account-hint" role="status">{{ message || (configured ? '登录后可保存私人备注；刷新页面会保留登录，服务重启后需重新登录。' : '云端未配置，当前可浏览和复习本地题库。') }}</p>
  </section>
</template>
