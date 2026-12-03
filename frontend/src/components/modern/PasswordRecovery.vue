<script setup>
import StatusTip from '../StatusTip.vue'
import { ref } from 'vue'
import { api } from '../../api.js'

const open = ref(false)
const currentPassword = ref('')
const code = ref('')
const message = ref('')
const busy = ref(false)

async function generate() {
  busy.value = true
  message.value = ''
  try {
    const result = await api('/auth/recovery-code', {
      method: 'POST', body: JSON.stringify({ password: currentPassword.value }),
    })
    code.value = result.code
    currentPassword.value = ''
  } catch (error) { message.value = error.message }
  finally { busy.value = false }
}

function close() {
  open.value = false
  currentPassword.value = ''
  code.value = ''
  message.value = ''
}
</script>

<template>
  <section class="settings-card recovery-card">
    <h2>密码恢复</h2>
    <p>保存一次性恢复码，忘记密码时可用它设置新密码。</p>
    <button v-if="!open" type="button" class="soft-button" @click="open = true">设置恢复码</button>
    <form v-else-if="!code" @submit.prevent="generate">
      <label>当前密码 <input v-model="currentPassword" type="password" autocomplete="current-password" required minlength="8" maxlength="128"></label>
      <p>生成新恢复码会使旧恢复码失效。</p>
      <button type="submit" class="primary-button" :disabled="busy">{{ busy ? '生成中…' : '生成恢复码' }}</button>
      <button type="button" class="soft-button" :disabled="busy" @click="close">取消</button>
    </form>
    <div v-else>
      <p>请现在复制并妥善保存。关闭后此恢复码将不再显示。</p>
      <code class="recovery-code" aria-label="一次性恢复码">{{ code }}</code>
      <button type="button" class="soft-button" @click="close">已保存</button>
    </div>
    <StatusTip v-if="message">{{ message }}</StatusTip>
  </section>
</template>

<style scoped>
.recovery-card { margin: 0; }
.recovery-card h2, .recovery-card p { margin: 0 0 9px; }
.recovery-card label { display: grid; gap: 5px; margin: 0 0 9px; }
.recovery-card input {
  min-height: 44px;
  padding: 8px 10px;
  border: 1px solid var(--rule);
  border-radius: 10px;
  background: var(--sink);
  color: var(--ink);
}
.recovery-card .soft-button, .recovery-card .primary-button { min-height: 44px; width: auto; padding-inline: 13px; }
.recovery-code { display: block; overflow-wrap: anywhere; padding: 10px; margin-bottom: 9px; background: var(--sink); border-radius: 8px; }
</style>
