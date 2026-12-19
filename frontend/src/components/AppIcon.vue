<template>
  <svg
    class="ic"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="strokeWidth"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    v-html="paths"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    name: string
    size?: number | string
    strokeWidth?: number
  }>(),
  { size: 18, strokeWidth: 2 }
)

/**
 * Apple SF Symbols 风格图标：统一 24×24 网格、2px 圆头线宽，
 * 以圆形与圆角矩形为骨架，去掉碎点与多余折线，主体辅以低透明度填充。
 * 共 34 枚：33 枚在用图标 + info 兜底。
 */
const ICONS: Record<string, string> = {
  /* 导航与操作 */
  'arrow-left': '<path d="M19.5 12h-15M10.6 5.8 4.4 12l6.2 6.2"/>',
  'arrow-right': '<path d="M4.5 12h15M13.4 5.8 19.6 12l-6.2 6.2"/>',
  'chevron-down': '<path d="m5.8 9.2 6.2 6.2 6.2-6.2"/>',
  'chevron-right': '<path d="m9.2 5.8 6.2 6.2-6.2 6.2"/>',
  check: '<path d="m4.8 12.8 4.6 4.6L19.4 7"/>',
  x: '<path d="M6.4 6.4l11.2 11.2M17.6 6.4 6.4 17.6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  download: '<path d="M12 3.8v10.9M7.8 10.5 12 14.7l4.2-4.2"/><path d="M4.8 15.6v3.1a2 2 0 0 0 2 2h10.4a2 2 0 0 0 2-2v-3.1"/>',
  external: '<path d="M13.4 4.4h6.2v6.2M19.6 4.4l-8.8 8.8"/><path d="M16.4 13.8v3.6a2.4 2.4 0 0 1-2.4 2.4H6.6a2.4 2.4 0 0 1-2.4-2.4V10a2.4 2.4 0 0 1 2.4-2.4H10"/>',
  sliders: '<path d="M4.2 7h4.6M13.2 7h6.6M4.2 12h8.6M17.2 12h2.6M4.2 17h2M10.2 17h9.6"/><circle cx="11" cy="7" r="2.2" fill="currentColor" fill-opacity=".16"/><circle cx="15" cy="12" r="2.2" fill="currentColor" fill-opacity=".16"/><circle cx="8" cy="17" r="2.2" fill="currentColor" fill-opacity=".16"/>',
  locate: '<path d="M12 2.8 18.8 20.2 12 16.6 5.2 20.2 12 2.8Z" fill="currentColor" fill-opacity=".16"/>',
  layers: '<path d="m12 3.2 8.8 4.7L12 12.6 3.2 7.9 12 3.2Z" fill="currentColor" fill-opacity=".16"/><path d="m3.6 12 8.4 4.5 8.4-4.5M3.6 16.2l8.4 4.5 8.4-4.5"/>',
  /* 出行与路线 */
  walk: '<circle cx="13.2" cy="4.3" r="2.1"/><path d="M11.4 8.4 12 13l-1.8 3.1L9 20.6M12 13l2 3.1 1.6 4.5"/><path d="M11.7 9.6 9 11.3l-1.3 1.8M12.6 9.6l2.7 1.5 1.2 1.9"/>',
  bus: '<rect x="4.2" y="3.2" width="15.6" height="15" rx="4.4" fill="currentColor" fill-opacity=".14"/><path d="M4.2 10.4h15.6M8 20.8l1-2.8M16 20.8l-1-2.8"/><circle cx="8.5" cy="14.1" r="1.05" fill="currentColor" stroke="none"/><circle cx="15.5" cy="14.1" r="1.05" fill="currentColor" stroke="none"/>',
  car: '<path d="M4.2 16.8v-3l1.8-4.4a2.6 2.6 0 0 1 2.4-1.7h6.2a2.6 2.6 0 0 1 2.4 1.6l2 4.5v3a1.2 1.2 0 0 1-1.2 1.2h-1.2a1.2 1.2 0 0 1-1.2-1.2v-.9H7.8v.9a1.2 1.2 0 0 1-1.2 1.2H5.4a1.2 1.2 0 0 1-1.2-1.2Z" fill="currentColor" fill-opacity=".14"/><path d="M4.6 13.2h14.8"/><circle cx="8" cy="14.2" r="1" fill="currentColor" stroke="none"/><circle cx="16" cy="14.2" r="1" fill="currentColor" stroke="none"/>',
  bike: '<circle cx="5.8" cy="16.6" r="3.3"/><circle cx="18.2" cy="16.6" r="3.3"/><path d="M5.8 16.6 9.4 8.8h4.2l2.8 7.8M9.4 8.8h4.4M13.6 11.6h3.2M16.8 11.6l-1.4-6M14 5.6h3.2"/>',
  route: '<circle cx="5.8" cy="5.8" r="2.2"/><circle cx="18.2" cy="18.2" r="2.2" fill="currentColor" stroke="none"/><path d="M8.2 5.8h4.3a4 4 0 0 1 0 8h-1.2a4 4 0 0 0 0 8h4.7"/>',
  flag: '<path d="M5.6 21V4.1"/><path d="M5.6 5.3c2.1-1.3 4.2-1.3 6.3 0s4.2 1.3 6.3 0v8.7c-2.1 1.3-4.2 1.3-6.3 0s-4.2-1.3-6.3 0V5.3Z" fill="currentColor" fill-opacity=".14"/>',
  clock: '<circle cx="12" cy="12" r="8.8" fill="currentColor" fill-opacity=".14"/><path d="M12 7.3v5l3.3 2"/>',
  /* 地点与场景 */
  pin: '<path d="M12 21.4c-3.9-3.9-6.2-7.3-6.2-10.7a6.2 6.2 0 1 1 12.4 0c0 3.4-2.3 6.8-6.2 10.7Z" fill="currentColor" fill-opacity=".14"/><circle cx="12" cy="10.6" r="2.2"/>',
  landmark: '<path d="M12 3.4 3.6 8.2h16.8L12 3.4Z" fill="currentColor" fill-opacity=".14"/><path d="M7.2 10.6v6M12 10.6v6M16.8 10.6v6M4.6 16.8h14.8M3.4 20.4h17.2"/>',
  building: '<rect x="5" y="3.4" width="14" height="17.2" rx="3.6" fill="currentColor" fill-opacity=".14"/><path d="M9.6 20.6v-3.1a1.3 1.3 0 0 1 1.3-1.3h2.2a1.3 1.3 0 0 1 1.3 1.3v3.1"/><circle cx="9.2" cy="8.2" r="1" fill="currentColor" stroke="none"/><circle cx="14.8" cy="8.2" r="1" fill="currentColor" stroke="none"/><circle cx="9.2" cy="12.2" r="1" fill="currentColor" stroke="none"/><circle cx="14.8" cy="12.2" r="1" fill="currentColor" stroke="none"/>',
  trees: '<path d="M12 3.2 6.6 10.8h2.9L5 16.8h14l-4.5-6h2.9L12 3.2Z" fill="currentColor" fill-opacity=".14"/><path d="M12 16.8v3.8M9.6 20.6h4.8"/>',
  utensils: '<path d="M7.2 3.2v5.4a2.4 2.4 0 0 0 4.8 0V3.2M9.6 3.2v17.6"/><path d="M18.6 20.8V3.2c-1.7 1.4-2.7 3.6-2.7 6.2v4.2h2.7"/>',
  bed: '<path d="M3.2 19v-6.5a2.2 2.2 0 0 1 2.2-2.2h13.2a2.2 2.2 0 0 1 2.2 2.2V19" fill="currentColor" fill-opacity=".12"/><path d="M3.2 16.2h17.6M6.6 10.3V8.4a1.6 1.6 0 0 1 1.6-1.6h3.1a1.6 1.6 0 0 1 1.6 1.6v1.9M13.6 10.3V8.4a1.6 1.6 0 0 1 1.6-1.6h1.4a1.6 1.6 0 0 1 1.6 1.6v1.9"/>',
  /* 天气与状态 */
  sun: '<circle cx="12" cy="12" r="4.1" fill="currentColor" fill-opacity=".20"/><path d="M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2M5.4 5.4l1.6 1.6M17 17l1.6 1.6M18.6 5.4 17 7M7 17l-1.6 1.6"/>',
  cloud: '<path d="M7.4 17.4a4.3 4.3 0 0 1 .4-8.6 5.9 5.9 0 0 1 11.3 1.4 3.75 3.75 0 0 1-.6 7.2H7.4Z" fill="currentColor" fill-opacity=".14"/>',
  rain: '<path d="M7.4 15.4a4.3 4.3 0 0 1 .4-8.6 5.9 5.9 0 0 1 11.3 1.4 3.75 3.75 0 0 1-.6 7.2H7.4Z" fill="currentColor" fill-opacity=".14"/><path d="M8.4 18.4v1.8M12 18.4v1.8M15.6 18.4v1.8"/>',
  alert: '<path d="M10.4 4.3 2.9 17.2a1.85 1.85 0 0 0 1.6 2.8h15a1.85 1.85 0 0 0 1.6-2.8L13.6 4.3a1.85 1.85 0 0 0-3.2 0Z" fill="currentColor" fill-opacity=".14"/><path d="M12 9.2v4.2"/><circle cx="12" cy="16.8" r="1.1" fill="currentColor" stroke="none"/>',
  lock: '<rect x="4.9" y="10.4" width="14.2" height="10.4" rx="3.6" fill="currentColor" fill-opacity=".14"/><path d="M8.2 10.4V8a3.8 3.8 0 0 1 7.6 0v2.4"/><circle cx="12" cy="15.6" r="1.2" fill="currentColor" stroke="none"/>',
  /* 时间与记录 */
  calendar: '<rect x="3.6" y="5" width="16.8" height="15.6" rx="4.2" fill="currentColor" fill-opacity=".14"/><path d="M8.2 3.2v3.4M15.8 3.2v3.4M3.6 9.9h16.8"/><circle cx="8.6" cy="14" r="1" fill="currentColor" stroke="none"/><circle cx="12" cy="14" r="1" fill="currentColor" stroke="none"/><circle cx="15.4" cy="14" r="1" fill="currentColor" stroke="none"/>',
  receipt: '<rect x="4.6" y="3.2" width="14.8" height="17.6" rx="4.2" fill="currentColor" fill-opacity=".14"/><path d="M8.2 8.4h7.6M8.2 12.2h7.6M8.2 16h4.6"/>',
  /* 兜底 */
  info: '<circle cx="12" cy="12" r="8.8" fill="currentColor" fill-opacity=".14"/><path d="M12 11.2v5.2"/><circle cx="12" cy="8" r="1.1" fill="currentColor" stroke="none"/>'
}

const paths = computed(() => ICONS[props.name] || ICONS.info)
</script>

<style scoped>
.ic {
  display: block;
  flex: none;
}
</style>
