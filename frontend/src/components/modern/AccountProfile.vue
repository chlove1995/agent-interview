<script setup>
import StatusTip from '../StatusTip.vue'
import { ref } from 'vue'
import { api } from '../../api.js'
import { readAvatar } from '../../avatar.js'
import AuthPanel from '../AuthPanel.vue'
import PasswordRecovery from './PasswordRecovery.vue'
import AppIcon from './AppIcon.vue'
import ProfileIcon from './ProfileIcon.vue'
import robotAvatar from './robot-favicon.png'

defineProps({ user: { type: Object, required: true }, total: Number, mastered: Number, favorites: Number })
const emit = defineEmits(['session'])
const preview = ref('')
const fileInput = ref(null)
const busy = ref(false)
const message = ref('')
const failed = ref(false)

async function selectAvatar(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  busy.value = true
  message.value = ''
  try { preview.value = await readAvatar(file) }
  catch (error) {
    failed.value = true
    message.value = error.message
  } finally { busy.value = false }
}

async function save() {
  busy.value = true
  message.value = ''
  try {
    const data = await api('/auth/avatar', {
      method: 'PUT', body: JSON.stringify({ avatar: preview.value.split(',')[1] }),
    })
    emit('session', data.user)
    preview.value = ''
    failed.value = false
    message.value = '头像已更新'
  } catch (error) {
    failed.value = true
    message.value = error.message
  } finally { busy.value = false }
}
</script>

<template>
  <section class="profile-intro account-card" aria-label="个人资料">
    <span class="avatar-orb account-portrait"><img :src="preview || user.avatar_url || robotAvatar" :alt="preview ? '新头像预览' : '个人头像'"></span>
    <div class="account-card-copy">
      <h2>{{ user.username }}</h2>
      <p>{{ preview ? '新头像预览' : 'ID · ' + user.id }}</p>
    </div>
    <div class="profile-stats account-overview">
      <div><strong><AppIcon name="layers" :size="19" />{{ total }}</strong><span>题目总数</span></div>
      <div><strong><AppIcon name="circleCheck" :size="19" />{{ mastered }}</strong><span>已掌握</span></div>
      <div><strong><AppIcon name="star" :size="19" class="account-favorite" />{{ favorites }}</strong><span>我的收藏</span></div>
    </div>
    <input ref="fileInput" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="selectAvatar">
    <div class="account-card-actions">
      <template v-if="preview">
        <button type="button" class="soft-button" :disabled="busy" @click="preview = ''; message = ''">取消</button>
        <button type="button" class="primary-button" :disabled="busy" @click="save">{{ busy ? '保存中…' : '保存头像' }}</button>
      </template>
      <button v-else type="button" class="primary-button" :disabled="busy" @click="fileInput?.click()"><AppIcon name="edit" :size="18" />{{ busy ? '读取中…' : '更换头像' }}</button>
    </div>
    <StatusTip v-if="message" class="account-card-message" :tone="failed ? 'error' : 'success'">{{ message }}</StatusTip>
  </section>
  <div class="settings-card account-session">
    <ProfileIcon name="user" /><strong>登录状态</strong>
    <span class="account-verified"><AppIcon name="check" :size="17" />已登录</span>
  </div>
  <PasswordRecovery />
  <div class="settings-card account-exit" :inert="busy">
    <AuthPanel compact :user="user" @session="emit('session', $event)" />
  </div>
</template>
