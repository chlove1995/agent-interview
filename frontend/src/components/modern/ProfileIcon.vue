<script setup>
import AppIcon from './AppIcon.vue'

defineProps({ name: { type: String, required: true }, tone: { type: String, default: 'soft' } })
</script>

<template>
  <span class="profile-icon" :class="'profile-icon--' + tone" aria-hidden="true">
    <AppIcon :name="name" :size="25" />
  </span>
</template>

<style scoped>
.profile-icon {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 15px;
}
.profile-icon--violet, .profile-icon--amber, .profile-icon--blue {
  color: white;
  background: radial-gradient(ellipse at 20% 0%, #ffffff70, transparent 66%), var(--icon-gradient);
  box-shadow: inset 0 1px 2px #ffffff80, 0 5px 12px #463b9228;
}
.profile-icon--violet { --icon-gradient: linear-gradient(145deg, #828afd, #5927f2); }
.profile-icon--amber { --icon-gradient: linear-gradient(145deg, #ffc267, #fa8b20); }
.profile-icon--blue { --icon-gradient: linear-gradient(145deg, #31c3f1, #1268f3); }
.profile-icon--soft { color: var(--blue); background: var(--sink); }
</style>
