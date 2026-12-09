<script setup>
import { computed } from 'vue'
import { renderAnswerMarkdown } from '../../answerMarkdown.js'

const props = defineProps({ text: { type: String, required: true } })
const content = computed(() => renderAnswerMarkdown(props.text))
</script>

<template>
  <div class="answer-markdown" v-html="content"></div>
</template>
