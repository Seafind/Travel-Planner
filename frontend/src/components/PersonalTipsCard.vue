<template>
  <div class="tips-card">
    <div class="tips-head">
      <span class="tips-ic"><AppIcon name="flag" :size="16" /></span>
      <div class="tips-head-main">
        <div class="tips-eyebrow">个性化提示</div>
        <div class="tips-title">按你的偏好与补充要求整理</div>
      </div>
      <button
        v-if="closable"
        type="button"
        class="icon-btn tips-close"
        aria-label="收起个性化提示"
        title="收起个性化提示"
        @click="$emit('close')"
      >
        <AppIcon name="x" :size="15" />
      </button>
    </div>

    <div class="tips-body scroll-thin">
      <div v-if="issueNotes.length" class="tips-alert" :class="{ danger: unmetNotes.length }">
        <span class="tips-alert-ic"><AppIcon name="alert" :size="16" /></span>
        <div class="tips-alert-main">
          <div class="tips-alert-title">
            {{ unmetNotes.length ? `${unmetNotes.length} 项条件未满足` : `${issueNotes.length} 项条件部分满足` }}
          </div>
          <div class="tips-alert-text">{{ issueNotes[0].requirement }}</div>
        </div>
      </div>

      <ol v-if="suggestionItems.length" class="tips-points">
        <li v-for="(item, idx) in suggestionItems" :key="idx">{{ item }}</li>
      </ol>

      <div v-if="notes.length" class="tips-notes">
        <div class="tips-notes-label">补充要求核对</div>
        <div class="req-list">
          <div v-for="(note, idx) in notes" :key="idx" class="req-row">
            <span class="badge" :class="reqBadge(note.status)">{{ reqLabel(note.status) }}</span>
            <div class="req-main">
              <div class="req-name">{{ note.requirement }}</div>
              <div class="req-note">{{ note.note }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import type { RequirementNote, TripPlan } from '@/types'

const props = withDefaults(
  defineProps<{
    trip: TripPlan
    closable?: boolean
  }>(),
  { closable: false }
)

defineEmits<{
  (e: 'close'): void
}>()

const notes = computed<RequirementNote[]>(() => props.trip.requirement_notes ?? [])
const unmetNotes = computed(() => notes.value.filter((n) => n.status === 'unmet'))
const issueNotes = computed(() => notes.value.filter((n) => n.status === 'unmet' || n.status === 'partial'))

function stripMarker(text: string): string {
  return text.replace(/^\s*\d{1,2}\s*[）).、]\s*/, '').trim()
}

function splitSuggestionPoints(raw: string): string[] {
  const text = (raw || '').trim()
  if (!text) return []
  // 先按换行拆；多行时每行去掉编号前缀
  const lines = text
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean)
  if (lines.length > 1) return lines.map(stripMarker).filter(Boolean)

  // 单段落按编号拆分：只认句首或句末标点/空白后的 1、2、3…，并避开时间、小数、日期里的数字
  const markerRe = /(\d{1,2})(\s*)([）).、])(\s*)/g
  const markers: Array<{ idx: number; end: number; num: number }> = []
  let match: RegExpExecArray | null
  while ((match = markerRe.exec(text)) !== null) {
    const idx = match.index
    const num = Number(match[1])
    const punctuation = match[3]
    const delimEnd = idx + match[1].length + match[2].length + 1
    const end = idx + match[0].length
    const prev = idx > 0 ? text[idx - 1] : ''
    // 编号前必须是开头、换行、空白或句子结束标点，避免切到“17:00）”“3.5”等
    if (prev && !/[。；;！!？?\s]/.test(prev)) continue
    // 仅当点是紧贴数字的小数点（如 3.5）时排除；正常编号“1. 12月”中间有空格或后接中文
    if (punctuation === '.' && /^\d/.test(text.slice(delimEnd))) continue
    markers.push({ idx, end, num })
  }
  // 只接受从 1 开始连续递增的编号序列
  const seq: Array<{ idx: number; end: number; num: number }> = []
  let expected = 1
  for (const marker of markers) {
    if (marker.num === expected) {
      seq.push(marker)
      expected += 1
    }
  }
  if (seq.length < 2) return [stripMarker(text)]
  const parts: string[] = []
  const head = text.slice(0, seq[0].idx).trim()
  if (head) parts.push(stripMarker(head))
  seq.forEach((marker, i) => {
    const nextStart = i + 1 < seq.length ? seq[i + 1].idx : text.length
    const body = text.slice(marker.end, nextStart).trim()
    if (body) parts.push(body)
  })
  return parts.length ? parts : [stripMarker(text)]
}

const suggestionItems = computed<string[]>(() => splitSuggestionPoints(props.trip.overall_suggestions))

function reqLabel(status: string): string {
  if (status === 'met') return '已满足'
  if (status === 'partial') return '部分满足'
  if (status === 'unmet') return '未满足'
  return '待核对'
}

function reqBadge(status: string): string {
  if (status === 'met') return 'badge-ok'
  if (status === 'unmet') return 'badge-danger'
  if (status === 'partial') return 'badge-warn'
  return 'badge-neutral'
}
</script>

<style scoped>
.tips-card {
  display: flex;
  flex-direction: column;
  max-height: 100%;
  min-height: 0;
}

.tips-head {
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 14px 10px 15px;
}

.tips-ic {
  width: 34px;
  height: 34px;
  flex: none;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--wl-blue-strong);
  color: #fff;
  box-shadow: 0 4px 12px rgba(0, 113, 227, .28), inset 0 1px 0 rgba(255, 255, 255, .35);
}

.tips-head-main {
  min-width: 0;
  flex: 1;
}

.tips-eyebrow {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: .02em;
  color: var(--wl-muted);
}

.tips-title {
  margin-top: 1px;
  font-size: 15px;
  font-weight: 700;
  letter-spacing: -.015em;
  color: var(--wl-ink);
  line-height: 1.35;
}

.tips-close {
  width: 30px;
  height: 30px;
}

.tips-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  margin: 0 8px 12px;
  padding: 0 7px 2px;
}

.tips-alert {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 10px;
  padding: 10px 11px;
  border-radius: 12px;
  background: var(--wl-warn-soft);
  border: 1px solid var(--wl-warn-line);
  color: var(--wl-warn);
}

.tips-alert.danger {
  background: var(--wl-danger-soft);
  border-color: var(--wl-danger-line);
  color: var(--wl-danger);
}

.tips-alert-ic {
  flex: none;
  display: inline-flex;
  margin-top: 1px;
}

.tips-alert-main {
  min-width: 0;
}

.tips-alert-title {
  font-size: 12.5px;
  font-weight: 700;
  line-height: 1.4;
}

.tips-alert-text {
  margin-top: 1px;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--wl-text);
  word-break: break-word;
}

.tips-points {
  margin: 0;
  padding: 11px 12px 11px 32px;
  border-radius: 14px;
  background: linear-gradient(155deg, rgba(0, 122, 255, .1), rgba(255, 255, 255, .65) 58%, rgba(155, 126, 219, .08));
  border: 1px solid rgba(76, 143, 224, .16);
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1.7;
  color: var(--wl-ink);
  list-style: decimal;
}

.tips-points li {
  padding-left: 2px;
}

.tips-points li + li {
  margin-top: 7px;
}

.tips-notes {
  margin-top: 12px;
}

.tips-notes-label {
  margin-bottom: 7px;
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-text);
}

.req-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.req-row {
  display: flex;
  align-items: flex-start;
  gap: 7px;
}

.req-row .badge {
  flex: none;
  margin-top: 1px;
  height: 22px;
}

.req-main {
  min-width: 0;
}

.req-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-ink);
  line-height: 1.45;
}

.req-note {
  margin-top: 1px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--wl-muted);
}
</style>
