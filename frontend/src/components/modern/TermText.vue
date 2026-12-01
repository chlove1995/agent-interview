<script setup>
import { computed } from 'vue'
import { isTerm, splitEnglish } from '../../terms.js'
const props = defineProps({ text: String })
defineEmits(['term'])
const parts = computed(() => splitEnglish(props.text))
</script>
<template><template v-for="(part, i) in parts" :key="i"><button v-if="part.english && isTerm(part.text)" class="inline-term" :aria-label="`学习英文 ${part.text}`" @click="$emit('term', part.text)">{{ part.text }}</button><template v-else>{{ part.text }}</template></template></template>
