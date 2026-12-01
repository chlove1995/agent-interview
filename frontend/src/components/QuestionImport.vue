<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'

const props = defineProps({ user: Object, categories: Array })
const emit = defineEmits(['imported'])
const status = ref(null), message = ref(''), busy = ref(false), image = ref(''), entries = ref([]), draftId = ref(''), confirmed = ref(false), result = ref(null)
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
  reader.onload = () => { image.value = reader.result; entries.value = []; draftId.value = ''; result.value = null; message.value = ''; confirmed.value = false }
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
    emit('imported')
  } catch (error) { message.value = error.message }
  finally { busy.value = false }
}
</script>

<template>
  <section class="question-import">
    <h2>图片问答入库</h2>
    <p class="import-intro">上传面试题图片，识别题目并生成参考回答。校对后确认，加入公共刷题库。</p>
    <p v-if="!user" class="notice">请先到“我的”登录题库管理账号。</p>
    <template v-else-if="status">
      <ol class="import-steps"><li>上传图片</li><li>编辑校对</li><li>确认入库</li></ol>
      <p v-if="!status.model_configured || !status.write_configured" class="import-warning">配置尚未完成：{{ !status.model_configured ? '请配置视觉模型。' : '' }}{{ !status.write_configured ? '请配置数据库写入密钥。' : '' }}</p>
      <label class="import-upload">选择图片<input type="file" accept="image/png,image/jpeg,image/webp" :disabled="busy" @change="selectImage"></label>
      <p class="import-help">支持 PNG、JPEG、WebP，最大 6 MB，每次最多 20 题。请裁剪掉姓名、联系方式和其他隐私。</p>
      <img v-if="image" :src="image" class="import-preview" alt="待识别的面试题图片">
      <p v-if="image" class="import-help">点击后，图片将发送到后端配置的模型服务（{{ status.model || '未配置模型' }}）进行识别与生成；可能产生 API 费用。</p>
      <button class="btn solid" :disabled="!image || busy || !status.model_configured" @click="recognize">{{ busy ? '处理中…' : '识别题目并生成答案' }}</button>
      <section v-if="entries.length" class="import-review">
        <h3>校对问答 · {{ entries.length }} 道</h3><p class="import-warning">AI 回答可能有误，未联网核验。请检查图片识别、事实和英文解释。确认入库后所有用户可见，私人备注仍独立隔离。</p>
        <fieldset v-for="(entry, index) in entries" :key="index" :disabled="busy || !!result" class="import-entry">
          <legend><label><input v-model="entry.selected" type="checkbox">第 {{ index + 1 }} 题</label></legend>
          <label>题目<textarea v-model="entry.question" rows="3" minlength="5" maxlength="2000"></textarea></label>
          <label>分类<select v-model="entry.category"><option v-for="c in categories" :key="c.k" :value="c.k">{{ c.n }}</option></select></label>
          <label>参考回答<textarea v-model="entry.answer" rows="9" minlength="40" maxlength="12000"></textarea></label>
        </fieldset>
        <label class="import-confirm"><input v-model="confirmed" type="checkbox" :disabled="!!result">我已校对选中的问答，并确认加入公共题库</label>
        <button class="btn solid" :disabled="busy || !confirmed || !!result || !status.write_configured" @click="save">确认写入数据库</button>
      </section>
    </template>
    <p role="status" class="import-status">{{ message }}</p>
  </section>
</template>

<style scoped>
h2{font-family:var(--serif);font-size:24px;margin:0 0 12px}.import-intro,.import-help{font-size:12px;color:var(--ink3);line-height:1.8}.import-steps{display:flex;gap:28px;padding-left:20px;font-size:12px;color:var(--blue);margin:24px 0}.import-upload{display:grid;gap:12px;padding:20px;border:1px dashed var(--blue-line);border-radius:12px;background:var(--panel);font-size:14px}.import-upload input{max-width:100%}.import-preview{display:block;max-width:100%;max-height:300px;object-fit:contain;margin:16px auto;border-radius:8px}.import-review{margin-top:28px}.import-warning{font-size:12px;color:var(--amber);background:var(--amber-soft);padding:12px;border-radius:8px;line-height:1.8}.import-entry{border:1px solid var(--rule);padding:14px;border-radius:10px;margin:20px 0;min-width:0;background:var(--panel)}.import-entry>label{display:grid;gap:6px;margin:12px 0;font-size:12px}.import-entry textarea,.import-entry select{width:100%;min-width:0;font:16px var(--sans);line-height:1.7;padding:10px;border:1px solid var(--rule);border-radius:6px;background:var(--paper);color:var(--ink)}.import-confirm{display:flex;align-items:center;gap:8px;font-size:12px;margin:16px 0}.import-status{font-size:13px;line-height:1.8;overflow-wrap:anywhere}.import-review .btn{width:100%}input[type=checkbox]{width:18px;height:18px;accent-color:var(--blue)}
</style>
