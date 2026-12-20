<template>
  <span class="esafe-logo" :class="{ 'esafe-logo--white': white, 'esafe-logo--compact': compact }">
    <img :src="logo" alt="ESAFE" width="144" height="34" />
  </span>
</template>
<script setup>
import logo from '../assets/esafe-solutions-logo.png'
defineProps({ white: Boolean, compact: Boolean })
</script>
<style scoped>
.esafe-logo { display:inline-flex; width:122px; height:32px; overflow:hidden; flex:none; align-items:center; }
.esafe-logo img { display:block; width:122px; height:auto; max-width:none; }
.esafe-logo--white img { filter:brightness(0) invert(1); }
.esafe-logo--compact { width:32px; }
.esafe-logo--compact img { width:102px; }
</style>
