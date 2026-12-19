<template>
  <a-config-provider :theme="wgTheme">
    <router-view v-slot="{ Component, route }">
      <transition name="page" mode="out-in">
        <component :is="Component" :key="route.name ?? route.path" />
      </transition>
    </router-view>
  </a-config-provider>
</template>

<script setup lang="ts">
import { wgTheme } from '@/theme'
</script>
