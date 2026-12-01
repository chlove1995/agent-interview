<script setup>
import { ref } from 'vue'
import { api } from '../api.js'

const props = defineProps({ user: { type: Object, default: null }, configured: Boolean, compact: Boolean })
const emit = defineEmits(['session'])
const username = ref(''), password = ref(''), busy = ref(false), message = ref('')

const usernameInput = ref(null)
defineExpose({ focusLogin: () => usernameInput.value?.focus() })

async function authenticate(action) {
  busy.value = true
  message.value = ''
  try {
    const data = await api(`/auth/${action}`, { method: 'POST', body: JSON.stringify({ username: username.value.trim(), password: password.value }) })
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
  <section :class="compact ? 'account-logout' : 'account'" aria-label="个人账号">
    <template v-if="user">
      <p v-if="!compact">已登录：{{ user.username }} · 备注仅当前账号可见</p>
      <button class="btn" :disabled="busy" @click="logout">{{ busy ? '退出中…' : '退出登录' }}</button>
    </template>
    <form v-else @submit.prevent="authenticate('login')">
      <label>用户名 <input ref="usernameInput" v-model="username" type="text" autocomplete="username" required minlength="3" maxlength="32" pattern="[a-zA-Z0-9_\u4e00-\u9fff]+"></label>
      <label>密码 <input v-model="password" type="password" minlength="8" maxlength="128" autocomplete="current-password" required></label>
      <button class="btn solid" type="submit" :disabled="busy">{{ busy ? '处理中…' : '登录' }}</button>
      <button class="btn" type="submit" :disabled="busy" @click.prevent="($event.target.form.reportValidity()) && authenticate('signup')">注册</button>
    </form>
    <p v-if="!user" class="account-hint">用户名为 3–32 位字母、数字、下划线或中文；密码至少 8 位。注册后自动登录，无需邮箱或验证码。</p>
    <p v-if="!compact || message" class="account-hint" role="status">{{ message || '登录后可保存私人备注；刷新页面保留登录，服务重启后需重新登录。旧邮箱账号请重新注册用户名。' }}</p>
  </section>
</template>
