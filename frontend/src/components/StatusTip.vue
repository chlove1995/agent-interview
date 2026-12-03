<script setup>
import { CircleAlert, TriangleAlert, CircleCheck } from '@lucide/vue'

defineProps({ tone: { type: String, default: 'error' } })
const icons = { error: CircleAlert, warning: TriangleAlert, success: CircleCheck }
</script>

<template>
  <div class="status-tip" :class="'status-tip--' + tone" :role="tone === 'error' ? 'alert' : 'status'">
    <component :is="icons[tone]" :size="18" aria-hidden="true" />
    <span><slot /></span>
  </div>
</template>

<style scoped>
.status-tip { display: flex; align-items: flex-start; gap: 8px; padding: 10px 12px; margin-block: 10px; border: 1px solid; border-radius: 12px; font-size: 13px; line-height: 1.5; }
.status-tip svg { flex-shrink: 0; }
.status-tip--error { color: #9f203b; background: #fff0f3; border-color: #f6c8d1; }
.status-tip--warning { color: #825008; background: #fff5dc; border-color: #efd79d; }
.status-tip--success { color: #176541; background: #e9f8ef; border-color: #bde7cf; }
:global(html[data-theme='dark']) .status-tip--error { color: #ffc0cd; background: #4a2432; border-color: #784354; }
:global(html[data-theme='dark']) .status-tip--warning { color: #ffe0a1; background: #42341d; border-color: #735a2c; }
:global(html[data-theme='dark']) .status-tip--success { color: #b6ebcf; background: #1d3c31; border-color: #3a6554; }
</style>
