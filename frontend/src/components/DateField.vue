<template>
  <div ref="root" class="df-wrap">
    <button
      :id="id"
      type="button"
      class="date-field"
      :class="{ invalid: invalid, open: open }"
      :aria-expanded="open"
      aria-haspopup="dialog"
      @click="toggle"
    >
      <AppIcon name="calendar" :size="15" />
      <span class="df-value num" :class="{ placeholder: !display }">{{ display || placeholder }}</span>
      <AppIcon name="chevron-down" :size="14" class="df-caret" />
    </button>

    <transition name="dp">
      <div
        v-if="open"
        class="date-pop"
        :class="{ 'align-right': align === 'right' }"
        role="dialog"
        :aria-label="`选择日期${id ? '：' + id : ''}`"
      >
        <div class="dp-head">
          <button type="button" class="dp-nav" aria-label="上个月" @click="shiftMonth(-1)">
            <AppIcon name="arrow-left" :size="15" />
          </button>
          <div class="dp-title">{{ viewYear }}年{{ viewMonth + 1 }}月</div>
          <button type="button" class="dp-nav" aria-label="下个月" @click="shiftMonth(1)">
            <AppIcon name="arrow-right" :size="15" />
          </button>
        </div>
        <div class="dp-week" aria-hidden="true">
          <span v-for="w in weekdays" :key="w">{{ w }}</span>
        </div>
        <div class="dp-grid">
          <button
            v-for="(cell, idx) in cells"
            :key="idx"
            type="button"
            class="dp-day num"
            :class="{
              blank: !cell.date,
              selected: cell.date && cell.date === props.modelValue,
              today: cell.isToday
            }"
            :disabled="!cell.date || cell.disabled"
            :aria-label="cell.date || undefined"
            :aria-pressed="cell.date === props.modelValue"
            @click="cell.date && pick(cell.date)"
          >
            {{ cell.day }}
          </button>
        </div>
        <div class="dp-foot">
          <button type="button" class="text-link" :disabled="todayDisabled" @click="pickToday">选择今天</button>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppIcon from '@/components/AppIcon.vue'

const props = withDefaults(
  defineProps<{
    modelValue?: string
    id?: string
    placeholder?: string
    min?: string
    max?: string
    invalid?: boolean
    align?: 'left' | 'right'
  }>(),
  {
    modelValue: '',
    id: undefined,
    placeholder: '选择日期',
    min: undefined,
    max: undefined,
    invalid: false,
    align: 'left'
  }
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
}>()

const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const root = ref<HTMLDivElement | null>(null)
const open = ref(false)

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

function toISO(dt: Date): string {
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}`
}

function todayISO(): string {
  return toISO(new Date())
}

function parseISO(value: string | undefined): Date | null {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null
  const dt = new Date(`${value}T00:00:00`)
  return Number.isNaN(dt.getTime()) ? null : dt
}

const initial = parseISO(props.modelValue) ?? new Date()
const viewYear = ref(initial.getFullYear())
const viewMonth = ref(initial.getMonth())

const display = computed(() => {
  const dt = parseISO(props.modelValue)
  if (!dt) return ''
  return props.modelValue
})

const cells = computed(() => {
  const y = viewYear.value
  const m = viewMonth.value
  const firstOffset = (new Date(y, m, 1).getDay() + 6) % 7
  const daysInMonth = new Date(y, m + 1, 0).getDate()
  const today = todayISO()
  const result: Array<{ date?: string; day?: number; disabled?: boolean; isToday?: boolean }> = []
  for (let i = 0; i < 42; i++) {
    const day = i - firstOffset + 1
    if (day < 1 || day > daysInMonth) {
      result.push({})
      continue
    }
    const iso = `${y}-${pad(m + 1)}-${pad(day)}`
    const disabled = (!!props.min && iso < props.min) || (!!props.max && iso > props.max)
    result.push({ date: iso, day, disabled, isToday: iso === today })
  }
  return result
})

const todayDisabled = computed(() => {
  const t = todayISO()
  return (!!props.min && t < props.min) || (!!props.max && t > props.max)
})

function toggle() {
  open.value = !open.value
  if (open.value) {
    const dt = parseISO(props.modelValue) ?? new Date()
    viewYear.value = dt.getFullYear()
    viewMonth.value = dt.getMonth()
  }
}

function shiftMonth(delta: number) {
  const dt = new Date(viewYear.value, viewMonth.value + delta, 1)
  viewYear.value = dt.getFullYear()
  viewMonth.value = dt.getMonth()
}

function pick(value: string) {
  emit('update:modelValue', value)
  open.value = false
}

function pickToday() {
  if (!todayDisabled.value) pick(todayISO())
}

function onDocMouseDown(event: MouseEvent) {
  if (!open.value) return
  const target = event.target as Node | null
  if (root.value && target && !root.value.contains(target)) open.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) open.value = false
}

watch(
  () => props.modelValue,
  (value) => {
    if (!open.value) return
    const dt = parseISO(value)
    if (dt) {
      viewYear.value = dt.getFullYear()
      viewMonth.value = dt.getMonth()
    }
  }
)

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
.df-wrap {
  position: relative;
  width: 100%;
  min-width: 0;
}

.date-field {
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
  transition: border-color .15s var(--wl-ease), box-shadow .15s var(--wl-ease);
}

.date-field:hover { border-color: rgba(0, 0, 0, .26); }
.date-field.open,
.date-field:focus-visible {
  outline: none;
  border-color: var(--wl-indigo);
  box-shadow: 0 0 0 3px rgba(0, 122, 255, .16);
}
.date-field.invalid {
  border-color: var(--wl-danger);
  box-shadow: 0 0 0 3px rgba(215, 0, 21, .12);
}
.date-field > svg:first-child { flex: none; color: var(--wl-muted); }
.df-value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.df-value.placeholder { color: var(--wl-faint); }
.df-caret {
  flex: none;
  color: var(--wl-muted);
  transition: transform .15s var(--wl-ease);
}
.date-field.open .df-caret { transform: rotate(180deg); }

.date-pop {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  z-index: 70;
  width: 268px;
  padding: 12px 12px 10px;
  background: rgba(255, 255, 255, .96);
  backdrop-filter: blur(24px) saturate(180%);
  -webkit-backdrop-filter: blur(24px) saturate(180%);
  border: 1px solid rgba(0, 0, 0, .08);
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, .18), 0 2px 8px rgba(0, 0, 0, .06);
}

.date-pop.align-right { left: auto; right: 0; }

.dp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.dp-nav {
  width: 28px;
  height: 28px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: var(--wl-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.dp-nav:hover { background: var(--wl-surface-soft); color: var(--wl-ink); }

.dp-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--wl-ink);
}

.dp-week,
.dp-grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 2px;
}

.dp-week span {
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 600;
  color: var(--wl-muted);
}

.dp-day {
  height: 30px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: var(--wl-text);
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.dp-day:hover:not(:disabled) { background: var(--wl-surface-soft); color: var(--wl-ink); }
.dp-day.today { box-shadow: inset 0 0 0 1px var(--wl-indigo-line); color: var(--wl-indigo); font-weight: 700; }
.dp-day.selected { background: var(--wl-indigo); color: #fff; box-shadow: none; }
.dp-day.selected:hover { background: #0064C8; }
.dp-day:disabled { opacity: .32; cursor: not-allowed; }
.dp-day.blank { visibility: hidden; }

.dp-foot {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
  padding-top: 0;
}
.dp-foot button:disabled { opacity: .4; cursor: not-allowed; }

.dp-enter-active, .dp-leave-active { transition: opacity .12s var(--wl-ease), transform .12s var(--wl-ease); }
.dp-enter-from, .dp-leave-to { opacity: 0; transform: translateY(-4px); }

@media (max-width: 520px) {
  .date-pop,
  .date-pop.align-right {
    position: fixed;
    left: 12px;
    right: 12px;
    bottom: 14px;
    top: auto;
    width: auto;
    padding: 12px 14px 10px;
    border-radius: 16px;
    box-shadow: var(--wl-shadow-3);
  }
  .dp-day { height: 38px; font-size: 13px; }
  .date-pop { border-radius: 20px; }
}
</style>
