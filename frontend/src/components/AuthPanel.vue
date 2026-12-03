<script setup>
import { ref } from 'vue'
import { api } from '../api.js'
import { readAvatar } from '../avatar.js'
import StatusTip from './StatusTip.vue'
import AppIcon from './modern/AppIcon.vue'

const props = defineProps({ user: { type: Object, default: null }, configured: Boolean, compact: Boolean })
const emit = defineEmits(['session'])
const username = ref(''), password = ref(''), busy = ref(false), message = ref('')

const usernameInput = ref(null)
const registering = ref(false)
const resetting = ref(false)
const recoveryCode = ref('')
const messageTone = ref('error')
const avatar = ref('')
const avatarInput = ref(null)
const readingAvatar = ref(false)

async function selectAvatar(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  message.value = ''
  readingAvatar.value = true
  try {
    avatar.value = await readAvatar(file)
  } catch (error) {
    messageTone.value = 'warning'
    message.value = error.message
    event.target.value = ''
  } finally {
    readingAvatar.value = false
  }
}

function switchMode() {
  registering.value = !registering.value
  message.value = ''
  avatar.value = ''
  usernameInput.value?.focus()
}
defineExpose({ focusLogin: () => usernameInput.value?.focus() })

async function authenticate(action) {
  busy.value = true
  message.value = ''
  try {
    const credentials = { username: username.value.trim(), password: password.value }
    if (action === 'reset-password') credentials.recovery_code = recoveryCode.value.trim()
    if (action === 'signup' && avatar.value) credentials.avatar = avatar.value.split(',')[1]
    const data = await api(`/auth/${action}`, { method: 'POST', body: JSON.stringify(credentials) })
    if (data.user) emit('session', data.user)
    if (action === 'reset-password') { resetting.value = false; recoveryCode.value = '' }
    messageTone.value = 'success'
    message.value = data.message || '登录成功'
    password.value = ''
  } catch (error) {
    messageTone.value = error.status === 429 ? 'warning' : 'error'
    message.value = error.message
  }
  finally { busy.value = false }
}
async function logout() {
  busy.value = true
  try {
    await api('/auth/logout', { method: 'POST' })
    emit('session', null)
    messageTone.value = 'success'
    message.value = '已退出登录'
  } catch (error) {
    messageTone.value = 'error'
    message.value = '退出失败，请重试：' + error.message
  }
  finally { busy.value = false }
}
</script>

<template>
  <section :class="compact ? 'account-logout' : 'account'" aria-label="个人账号">
    <template v-if="user">
      <p v-if="!compact">已登录：{{ user.username }} · 备注仅当前账号可见</p>
      <button class="btn" :disabled="busy" @click="logout">{{ busy ? '退出中…' : '退出登录' }}</button>
    </template>
    <form v-else @submit.prevent="authenticate(resetting ? 'reset-password' : registering ? 'signup' : 'login')">
      <h2 class="account-form-title">{{ resetting ? '重置密码' : registering ? '创建账号' : '登录账号' }}</h2>
      <div v-if="registering" class="signup-avatar">
        <input ref="avatarInput" type="file" accept="image/jpeg,image/png,image/webp" hidden
          :disabled="busy || readingAvatar" @change="selectAvatar">
        <button type="button" class="signup-avatar-picker" :disabled="busy || readingAvatar"
          @click="avatarInput?.click()">
          <span class="signup-avatar-preview">
            <img v-if="avatar" :src="avatar" alt="头像预览">
            <AppIcon v-else name="user" :size="25" />
            <span class="signup-avatar-badge"><AppIcon :name="avatar ? 'edit' : 'plus'" :size="13" /></span>
          </span>
          <span class="signup-avatar-copy">
            <strong>{{ readingAvatar ? '读取图片中…' : avatar ? '更换头像' : '上传头像（可选）' }}</strong>
            <small>JPG、PNG 或 WebP · 最大 2 MB</small>
          </span>
        </button>
        <button v-if="avatar" type="button" class="signup-avatar-remove" :disabled="busy || readingAvatar"
          aria-label="移除头像" @click="avatar = ''; message = ''"><AppIcon name="close" :size="18" /></button>
      </div>
      <label>用户名 <input ref="usernameInput" v-model="username" type="text" autocomplete="username" required minlength="3" maxlength="32" pattern="[a-zA-Z0-9_\u4e00-\u9fff]+"></label>
      <label v-if="resetting">一次性恢复码 <input v-model="recoveryCode" autocomplete="off" spellcheck="false"
        required maxlength="32" pattern="[0-9a-fA-F]{32}"></label>
      <label>{{ resetting ? '新密码' : '密码' }} <input v-model="password" type="password" minlength="8" maxlength="128" :autocomplete="registering || resetting ? 'new-password' : 'current-password'" required></label>
      <button class="btn solid" type="submit" :disabled="busy || readingAvatar">{{ busy ? '处理中…' : resetting ? '重置密码' : registering ? '创建账号' : '登录' }}</button>
      <button v-if="resetting" class="btn" type="button" :disabled="busy"
        @click="resetting = false; recoveryCode = ''; password = ''; message = ''">返回登录</button>
      <button v-else class="btn" type="button" :disabled="busy || readingAvatar" @click="switchMode">{{ registering ? '已有账号，去登录' : '去注册' }}</button>
      <button v-if="!registering && !resetting" class="account-reset-link" type="button" :disabled="busy"
        @click="resetting = true; password = ''; message = ''">忘记密码？</button>
    </form>
    <p v-if="resetting" class="account-hint">请使用此前在账号管理中保存的恢复码。恢复码使用一次后失效。</p>
    <p v-else-if="!user" class="account-hint">用户名为 3–32 位字母、数字、下划线或中文；密码至少 8 位。注册后自动登录，无需邮箱或验证码。</p>
    <StatusTip v-if="message" :tone="messageTone">{{ message }}</StatusTip>
    <p v-else-if="!compact" class="account-hint account-default-hint">登录后可保存私人备注；刷新页面保留登录，服务重启后需重新登录。旧邮箱账号请重新注册用户名。</p>
  </section>
</template>

<style scoped>
.account-reset-link { grid-column: 1 / -1; justify-self: start; min-height: 44px; padding: 4px 0; border: 0; background: transparent; color: var(--blue, #523cf2); font: inherit; cursor: pointer; }
.signup-avatar input[hidden] { display: none; }
.signup-avatar {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: 3px;
  padding: 4px;
  border: 1px solid var(--rule, #e1e3f2);
  border-radius: 16px;
  background: var(--sink, #f3f2ff);
}
.signup-avatar-picker {
  display: flex;
  flex: 1;
  align-items: center;
  min-width: 0;
  gap: 14px;
  padding: 8px 10px;
  text-align: left;
}
.signup-avatar-picker, .signup-avatar-remove {
  border: 0;
  border-radius: 12px;
  background: transparent;
  color: var(--ink, #20223e);
  cursor: pointer;
  font: inherit;
}
.signup-avatar-picker:hover:not(:disabled), .signup-avatar-remove:hover:not(:disabled) {
  background: var(--panel, #fff);
}
.signup-avatar-preview {
  position: relative;
  display: grid;
  flex: 0 0 50px;
  width: 50px;
  height: 50px;
  place-items: center;
  border-radius: 14px;
  background: var(--gradient, linear-gradient(135deg, #4e75ff, #703af0));
  color: white;
}
.signup-avatar-preview img { width: 100%; height: 100%; object-fit: cover; border-radius: inherit; }
.signup-avatar-badge {
  position: absolute;
  inset: auto -3px -3px auto;
  display: grid;
  place-items: center;
  width: 21px;
  height: 21px;
  border: 2px solid var(--sink, #f3f2ff);
  border-radius: 50%;
  background: var(--panel, white);
  color: var(--blue, #523cf2);
}
.signup-avatar-copy { display: grid; gap: 4px; }
.signup-avatar-copy strong { font-size: 14px; }
.signup-avatar-copy small { font-size: 11px; color: var(--ink2, #555b77); }
.signup-avatar-remove { display: grid; place-items: center; flex: 0 0 44px; min-height: 44px; }
</style>
