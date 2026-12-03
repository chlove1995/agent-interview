<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'

const props = defineProps({ user: Object, categories: Array })
const emit = defineEmits(['imported'])
const status = ref(null), message = ref(''), busy = ref(false), image = ref(''), entries = ref([]), draftId = ref(''), confirmed = ref(false), result = ref(null), fileName = ref('')
async function check() {
  if (!props.user) return
  try { status.value = await api('/import/status') }
  catch (error) { message.value = error.message }
}
onMounted(check)
function selectImage(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 6 * 1024 * 1024) {
    message.value = '请选择 6 MB 以内的 PNG、JPEG 或 WebP 图片'; return
  }
  const reader = new FileReader()
  reader.onload = () => { image.value = reader.result; fileName.value = file.name; entries.value = []; draftId.value = ''; result.value = null; message.value = ''; confirmed.value = false }
  reader.onerror = () => { message.value = '读取图片失败，请重试' }
  reader.readAsDataURL(file)
}
async function recognize() {
  busy.value = true; message.value = '正在识别并生成参考回答，可能需要一两分钟…'
  try {
    const data = await api('/import/preview', { method: 'POST', body: JSON.stringify({ image: image.value }) })
    entries.value = data.entries.map(entry => ({ ...entry, selected: true }))
    draftId.value = data.draft_id; message.value = data.notice; confirmed.value = false
  } catch (error) { message.value = error.message }
  finally { busy.value = false }
}
async function save() {
  const selected = entries.value.filter(entry => entry.selected).map(({ question, answer, category }) => ({ question, answer, category }))
  if (!selected.length) { message.value = '请至少选择一道题'; return }
  busy.value = true
  try {
    result.value = await api(`/import/${draftId.value}/commit`, { method: 'POST', body: JSON.stringify({ entries: selected }) })
    message.value = `入库完成：新增 ${result.value.inserted} 道，跳过重复 ${result.value.skipped} 道。`
    emit('imported', status.value.visibility)
  } catch (error) { message.value = error.message }
  finally { busy.value = false }
}
</script>

<template>
  <section class="question-import">
    <h2>图片问答入库</h2>
    <div v-if="!user"><p class="notice">登录后可上传图片并导入题目。</p><slot name="login-action" /></div>
    <template v-else-if="status">
      <p class="import-intro">{{ status.visibility === 'public' ? '公共题库 · 入库后所有用户可见' : '个人题库 · 入库后仅你可见' }}</p>
      <p v-if="!status.model_configured || !status.write_configured" class="import-warning">配置尚未完成：{{ !status.model_configured ? '请配置视觉模型。' : '' }}{{ !status.write_configured ? '请配置公共题库写入密钥。' : '' }}</p>
      <label class="import-upload" :class="{ 'has-image': image, 'is-busy': busy }">
        <input class="upload-input" type="file" aria-label="选择面试题图片" accept="image/png,image/jpeg,image/webp" :disabled="busy" @change="selectImage">
        <img v-if="image" :src="image" class="import-preview" alt="待识别的面试题图片">
        <span v-else class="upload-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><rect x="5" y="5" width="22" height="22" rx="5" stroke="currentColor" stroke-width="1.5"/><circle cx="12" cy="12" r="2" stroke="currentColor" stroke-width="1.5"/><path d="m7 24 7-7 4 4 4-5 5 7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
        <strong>{{ image ? '更换图片' : '添加面试题图片' }}</strong>
        <span class="upload-caption">{{ fileName || '点击选择相册或截图' }}</span>
        <span v-if="!image" class="upload-formats">PNG / JPG / WEBP · 6 MB</span>
      </label>
      <button class="btn solid import-generate" :disabled="!image || busy || !status.model_configured" @click="recognize">{{ busy ? '正在识别…' : '识别并生成答案' }} <span v-if="!busy" aria-hidden="true">→</span></button>
      <section v-if="entries.length" class="import-review">
        <h3>校对问答 · {{ entries.length }} 道</h3><p class="import-warning">AI 回答可能有误，未联网核验。请检查图片识别、事实和英文解释。</p>
        <fieldset v-for="(entry, index) in entries" :key="index" :disabled="busy || !!result" class="import-entry">
          <legend><label><input v-model="entry.selected" type="checkbox">第 {{ index + 1 }} 题</label></legend>
          <label>题目<textarea v-model="entry.question" rows="3" minlength="5" maxlength="2000"></textarea></label>
          <label>分类<select v-model="entry.category"><option v-for="c in categories" :key="c.k" :value="c.k">{{ c.n }}</option></select></label>
          <label>参考回答<textarea v-model="entry.answer" rows="9" minlength="40" maxlength="12000"></textarea></label>
        </fieldset>
        <label class="import-confirm"><input v-model="confirmed" type="checkbox" :disabled="!!result">我已校对选中的问答，并确认加入{{ status.visibility === 'public' ? '公共题库' : '个人题库' }}</label>
        <button class="btn solid" :disabled="busy || !confirmed || !!result || !status.write_configured" @click="save">确认写入数据库</button>
      </section>
    </template>
    <p v-if="message" role="status" class="import-status">{{ message }}</p>
  </section>
</template>

<style scoped>
h2{font-family:var(--serif);font-size:24px;margin:0 0 12px}.import-intro,.import-help{font-size:12px;color:var(--ink3);line-height:1.8}.import-steps{display:flex;gap:28px;padding-left:20px;font-size:12px;color:var(--blue);margin:24px 0}.import-upload{display:grid;gap:12px;padding:20px;border:1px dashed var(--blue-line);border-radius:12px;background:var(--panel);font-size:14px}.import-upload input{max-width:100%}.import-preview{display:block;max-width:100%;max-height:300px;object-fit:contain;margin:16px auto;border-radius:8px}.import-review{margin-top:28px}.import-warning{font-size:12px;color:var(--amber);background:var(--amber-soft);padding:12px;border-radius:8px;line-height:1.8}.import-entry{border:1px solid var(--rule);padding:14px;border-radius:10px;margin:20px 0;min-width:0;background:var(--panel)}.import-entry>label{display:grid;gap:6px;margin:12px 0;font-size:12px}.import-entry textarea,.import-entry select{width:100%;min-width:0;font:16px var(--sans);line-height:1.7;padding:10px;border:1px solid var(--rule);border-radius:6px;background:var(--paper);color:var(--ink)}.import-confirm{display:flex;align-items:center;gap:8px;font-size:12px;margin:16px 0}.import-status{font-size:13px;line-height:1.8;overflow-wrap:anywhere}.import-review .btn{width:100%}input[type=checkbox]{width:18px;height:18px;accent-color:var(--blue)}
</style>

<style scoped>
.question-import{padding-top:8px}.question-import h2{font-size:25px;letter-spacing:-.03em;margin:0 0 28px}
.import-upload{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;min-height:290px;padding:30px 22px;overflow:hidden;border:1px solid var(--rule);border-radius:20px;background:linear-gradient(145deg,var(--panel),var(--blue-soft));box-shadow:0 8px 32px rgba(28,38,66,.035);cursor:pointer;transition:border-color .2s,box-shadow .2s}
.import-upload:hover,.import-upload:focus-within{border-color:var(--blue);box-shadow:0 8px 30px rgba(29,78,216,.08)}
.upload-input{position:absolute;inset:0;opacity:0;width:100%;height:100%;cursor:pointer;z-index:1}
.upload-symbol{width:68px;height:68px;display:grid;place-items:center;border:1px solid var(--blue-line);border-radius:20px;background:var(--panel);color:var(--blue);margin-bottom:12px;box-shadow:0 4px 14px rgba(29,78,216,.04)}
.upload-symbol svg{width:34px;height:34px}.import-upload strong{font-size:16px;font-weight:600;letter-spacing:.02em}
.upload-caption{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;color:var(--ink3)}
.upload-formats{font-size:10px;letter-spacing:.08em;color:var(--ink4);margin-top:12px}
.import-upload.has-image{padding:14px;gap:8px}.import-upload .import-preview{margin:0 0 8px;border-radius:10px;max-height:260px;width:100%;object-fit:contain}
.import-upload.is-busy{opacity:.65;cursor:wait}
.import-generate{display:flex;align-items:center;justify-content:center;gap:16px;width:100%;min-height:52px;margin-top:20px;border-radius:12px;font-size:14px;font-weight:600;box-shadow:0 5px 14px rgba(29,78,216,.12)}
.import-generate:disabled{box-shadow:none}.import-generate>span{font-size:20px;font-weight:400}.import-status{margin-top:18px;color:var(--ink2);font-size:12px}
</style>
