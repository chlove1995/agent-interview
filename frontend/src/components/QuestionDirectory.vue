<script setup>
import { computed, ref } from 'vue'
const props = defineProps({ questions: { type: Array, default: () => [] }, currentId: String })
const emit = defineEmits(['select'])
const query = ref(''), page = ref(1)
const matches = computed(() => props.questions.map((q, i) => ({ ...q, number: i + 1 })).filter(q => !query.value || String(q.number) === query.value.trim() || q.q.toLowerCase().includes(query.value.trim().toLowerCase())))
const visible = computed(() => matches.value.slice(0, page.value * 50))
</script>
<template>
  <section class="question-directory">
    <label class="sr-only" for="directory-search">搜索题号或题目</label>
    <input id="directory-search" v-model="query" type="search" placeholder="搜索题号或题目" @input="page = 1">
    <p class="directory-count">共 {{ matches.length }} 道题 · 点击继续复习</p>
    <button v-for="q in visible" :key="q.id" class="directory-row" :class="{ current: q.id === currentId }" @click="emit('select', q.id)"><span>第 {{ q.number }} 题</span><strong>{{ q.q }}</strong><small v-if="q.id === currentId">上次阅读</small></button>
    <p v-if="!matches.length" class="notice">没有匹配的题目</p>
    <button v-if="visible.length < matches.length" class="btn directory-more" @click="page++">加载更多题目</button>
  </section>
</template>
<style scoped>
#directory-search{width:100%;min-height:48px;padding:12px 14px;border:1px solid var(--rule);border-radius:10px;background:var(--panel);color:var(--ink);font:16px var(--sans)}.directory-count{font-size:12px;color:var(--ink3);margin:16px 0}.directory-row{display:grid;gap:8px;width:100%;text-align:left;padding:18px 14px;margin-bottom:10px;border:1px solid var(--rule);border-radius:12px;background:var(--panel);color:var(--ink);cursor:pointer}.directory-row>span{font-size:11px;color:var(--blue)}.directory-row strong{font-size:14px;line-height:1.8;font-weight:500;overflow-wrap:anywhere}.directory-row.current{border-color:var(--blue-line);background:var(--blue-soft)}.directory-row small{font-size:10px;color:var(--blue)}.directory-more{width:100%}
</style>
