<script setup>
import robotMascotUrl from './robot-mascot.png'
</script>

<template>
  <img class="robot-mascot" :src="robotMascotUrl" alt="" width="1536" height="1024" />
</template>

<style scoped>
.robot-mascot {
  object-fit: contain;
}
</style>
