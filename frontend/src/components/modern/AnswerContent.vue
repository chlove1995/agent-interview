<script setup>
import { computed, defineAsyncComponent } from 'vue'
import { isMarkdownAnswer } from '../../bank.js'
import TermText from './TermText.vue'

const props = defineProps({ q: { type: Object, required: true }, text: String })
const emit = defineEmits(['term'])
const MarkdownAnswer = defineAsyncComponent(() => import('./MarkdownAnswer.vue'))
const answerParagraphs = computed(() => String(props.text ?? '').split(/\r?\n/).filter(line => line.trim()))
const referenceLinks = computed(() =>
  (Array.isArray(props.q.answer_sources) ? props.q.answer_sources : [])
    .filter(link => typeof link === 'string' && /^https:\/\//i.test(link)))
</script>

<template>
  <MarkdownAnswer v-if="isMarkdownAnswer(q.reference_answer, q.answer_format)" :text="text" />
  <template v-else>
    <p v-for="(paragraph, index) in answerParagraphs" :key="index" class="answer-prose"><TermText :text="paragraph" @term="emit('term', $event)" /></p>
  </template>
  <pre v-if="q.pre"><TermText :text="q.pre" @term="emit('term', $event)" /></pre>
  <details v-if="q.f || referenceLinks.length || q.file" class="answer-details"><summary>追问与参考资料</summary><p v-if="q.f"><TermText :text="q.f" @term="emit('term', $event)" /></p><p v-if="q.file" class="source-file">{{ q.file }}</p><a v-for="(link, i) in referenceLinks" :key="link" :href="link" target="_blank" rel="noopener noreferrer">参考资料 {{ i + 1 }} ↗</a></details>
</template>
