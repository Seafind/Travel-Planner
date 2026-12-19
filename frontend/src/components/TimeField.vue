<template>
  <div ref="root" class="tf-wrap">
    <button
      :id="id"
      type="button"
      class="time-field"
      :class="{ invalid: invalid, open: open }"
      :aria-expanded="open"
      aria-haspopup="dialog"
      @click="toggle"
    >
      <AppIcon name="clock" :size="15" />
      <span class="tf-value num" :class="{ placeholder: !display }">{{ display || placeholder }}</span>
      <AppIcon name="chevron-down" :size="14" class="tf-caret" />
    </button>

    <transition name="tp">
      <div
        v-if="open"
        class="time-pop"
        :class="{ 'align-right': align === 'right' }"
        role="dialog"
        aria-label="选择时间"
      >
        <div class="tp-head">
          <span class="tp-title">选择时间</span>
          <span class="tp-preview num">{{ display || '--:--' }}</span>
        </div>
        <div class="tp-columns">
          <div class="tp-col">
            <div class="tp-col-label">时</div>
            <div ref="hourList" class="tp-scroll scroll-thin">
              <button
                v-for="h in hours"
                :key="h"
                type="button"
                class="tp-item num"
                :class="{ on: h === hour }"
                :aria-pressed="h === hour"
                @click="pick(h, minute)"
              >
                {{ pad(h) }}
              </button>
            </div>
          </div>
          <div class="tp-col">
            <div class="tp-col-label">分</div>
            <div ref="minuteList" class="tp-scroll scroll-thin">
              <button
                v-for="m in minuteOptions"
                :key="m"
                type="button"
                class="tp-item num"
                :class="{ on: m === minute }"
                :aria-pressed="m === minute"
                @click="pick(hour, m, true)"
              >
                {{ pad(m) }}
              </button>
            </div>
          </div>
        </div>
        <div class="tp-foot">
          <button type="button" class="text-link" @click="close">取消</button>
          <button type="button" class="tp-done" @click="close">完成</button>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from '@/components/AppIcon.vue'

const props = withDefaults(
  defineProps<{
    modelValue?: string
    id?: string
    placeholder?: string
    invalid?: boolean
    align?: 'left' | 'right'
  }>(),
  {
    modelValue: '',
    id: undefined,
    placeholder: '选择时间',
    invalid: false,
    align: 'left'
  }
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
}>()

const root = ref<HTMLDivElement | null>(null)
const hourList = ref<HTMLDivElement | null>(null)
const minuteList = ref<HTMLDivElement | null>(null)
const open = ref(false)

const hours = Array.from({ length: 24 }, (_, i) => i)
const minuteOptions = computed(() => {
  const list = Array.from({ length: 12 }, (_, i) => i * 5)
  if (props.modelValue && !list.includes(minute.value)) {
    list.push(minute.value)
    list.sort((a, b) => a - b)
  }
  return list
})

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

function parseTime(value: string | undefined): { h: number; m: number } | null {
  if (!value) return null
  const match = /^(\d{1,2}):(\d{1,2})/.exec(value.trim())
  if (!match) return null
  const h = Number(match[1])
  const m = Number(match[2])
  if (!Number.isFinite(h) || !Number.isFinite(m) || h > 23 || m > 59) return null
  return { h, m }
}

const parsed = computed(() => parseTime(props.modelValue))
const hour = computed(() => parsed.value?.h ?? 9)
const minute = computed(() => parsed.value?.m ?? 0)
const display = computed(() => {
  if (!parsed.value) return ''
  return `${pad(parsed.value.h)}:${pad(parsed.value.m)}`
})

function scrollSelectedIntoView() {
  nextTick(() => {
    const hEl = hourList.value?.querySelector('.tp-item.on') as HTMLElement | null
    const mEl = minuteList.value?.querySelector('.tp-item.on') as HTMLElement | null
    hEl?.scrollIntoView({ block: 'center' })
    mEl?.scrollIntoView({ block: 'center' })
  })
}

function toggle() {
  open.value = !open.value
  if (open.value) scrollSelectedIntoView()
}

function close() {
  open.value = false
}

function pick(h: number, m: number, commit = false) {
  emit('update:modelValue', `${pad(h)}:${pad(m)}`)
  if (commit) open.value = false
}

function onDocMouseDown(event: MouseEvent) {
  if (!open.value) return
  const target = event.target as Node | null
  if (root.value && target && !root.value.contains(target)) open.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) open.value = false
}

onMounted(() => {
  document.addEventListener('mousedown', onDocMouseDown)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('mousedown', onDocMouseDown)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.tf-wrap {
  position: relative;
  width: 100%;
  min-width: 0;
}

.time-field {
  width: 100%;
  height: 42px;
  padding: 0 11px;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border: 1px solid rgba(0, 0, 0, .14);
  border-radius: 10px;
  background: #fff;
  color: var(--wl-ink);
  font-size: 13px;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  transition: border-color .15s var(--wl-ease), box-shadow .15s var(--wl-ease), background .15s var(--wl-ease);
}

.time-field:hover {
  border-color: rgba(0, 0, 0, .26);
}

.time-field.open,
.time-field:focus-visible {
  outline: none;
  border-color: var(--wl-indigo);
  box-shadow: 0 0 0 3px rgba(0, 122, 255, .16);
}

.time-field.invalid {
  border-color: var(--wl-danger);
  box-shadow: 0 0 0 3px rgba(201, 42, 42, .12);
}

.time-field > svg:first-child {
  flex: none;
  color: var(--wl-muted);
}

.tf-value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tf-value.placeholder { color: var(--wl-faint); }

.tf-caret {
  flex: none;
  color: var(--wl-muted);
  transition: transform .18s var(--wl-ease);
}

.time-field.open .tf-caret { transform: rotate(180deg); }

.time-pop {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  z-index: 70;
  width: 228px;
  padding: 10px;
  background: rgba(255, 255, 255, .96);
  backdrop-filter: blur(24px) saturate(180%);
  -webkit-backdrop-filter: blur(24px) saturate(180%);
  border: 1px solid rgba(0, 0, 0, .08);
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, .18), 0 2px 8px rgba(0, 0, 0, .06);
}

.time-pop.align-right { left: auto; right: 0; }

.tp-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 2px 6px 8px;
}

.tp-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-muted);
}

.tp-preview {
  font-size: 17px;
  font-weight: 700;
  color: var(--wl-ink);
  letter-spacing: -.01em;
}

.tp-columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  padding: 6px;
  border-radius: 12px;
  background: rgba(0, 0, 0, .035);
}

.tp-col { min-width: 0; }

.tp-col-label {
  padding: 2px 0 4px;
  text-align: center;
  font-size: 10px;
  font-weight: 600;
  color: var(--wl-muted);
}

.tp-scroll {
  height: 156px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 2px;
  scrollbar-width: none;
}

.tp-scroll::-webkit-scrollbar { display: none; }

.tp-item {
  flex: none;
  height: 28px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--wl-text);
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background .12s var(--wl-ease), color .12s var(--wl-ease);
}

.tp-item:hover { background: rgba(0, 0, 0, .05); }

.tp-item.on {
  background: var(--wl-ink);
  color: #fff;
}

.tp-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 4px 0;
}

.tp-done {
  height: 28px;
  padding: 0 12px;
  border: none;
  border-radius: 999px;
  background: var(--wl-coral-btn);
  color: #fff;
  font-size: 12px;
  font-weight: 600;
}

.tp-done:hover { background: var(--wl-coral-btn-hover); }

.tp-enter-active,
.tp-leave-active {
  transition: opacity .14s var(--wl-ease), transform .14s var(--wl-ease);
}

.tp-enter-from,
.tp-leave-to {
  opacity: 0;
  transform: translateY(-4px) scale(.98);
}

@media (max-width: 520px) {
  .time-pop,
  .time-pop.align-right {
    position: fixed;
    left: 12px;
    right: 12px;
    bottom: 14px;
    top: auto;
    width: auto;
    padding: 12px 14px 12px;
    border-radius: 20px;
  }

  .tp-scroll { height: 180px; }
  .tp-item { height: 34px; font-size: 14px; }
}
</style>
