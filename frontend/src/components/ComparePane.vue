<template>
  <div class="compare-pane">
    <template v-if="!applied || !appliedPlan">
      <div class="compare-head">
        <div class="compare-title">改前改后</div>
        <div class="compare-sub">应用调整后，这里会列出保留、替换与时间变化</div>
      </div>
      <div class="empty-card">
        <div class="empty-title">还没有应用调整</div>
        <div class="empty-text">先在「调整」页签查看室内备选，应用一个可行方案后再回到这里对照原计划。</div>
        <button type="button" class="btn btn-secondary btn-sm" @click="$emit('go-adjust')">查看调整建议</button>
      </div>
    </template>

    <template v-else>
      <div class="compare-head">
        <div class="compare-title">{{ summaryTitle }}</div>
        <div class="compare-sub">{{ summarySub }}</div>
      </div>

      <div class="change-card" tabindex="0">
        <div class="change-top">
          <span class="chg-old">{{ oldStop?.name || '原计划站点' }}</span>
          <AppIcon name="arrow-right" :size="15" />
          <span class="chg-new">{{ changeNewLabel }}</span>
          <span class="chg-time num">{{ changeTimeRange }}</span>
        </div>
        <div class="change-meta">
          <template v-if="appliedReservation">
            预计到馆 <b class="num">{{ appliedReservation.arrive || '—' }}</b>
            <span class="muted">（原 {{ baselineReservation?.arrive || '—' }}）</span>
            <span class="sep">·</span>
            <template v-if="baselineReservation?.status === 'late' && appliedReservation.status === 'ok'">
              预约余量 <b class="good num">+{{ appliedReservation.slack_minutes }} 分钟</b>
              <span class="muted">（原迟到 {{ baselineReservation.late_minutes }} 分钟）</span>
            </template>
            <template v-else-if="appliedReservation.status === 'ok'">
              预约余量 <b class="good num">+{{ appliedReservation.slack_minutes }} 分钟</b>
              <span class="muted">（原 +{{ baselineReservation?.slack_minutes ?? 0 }} 分钟）</span>
            </template>
            <template v-else>
              预约时间—
            </template>
            <br />
          </template>
          总交通 <b class="num">{{ appliedPlan.totals.travel_minutes }}</b> 分钟
          <span class="muted">（原 {{ baseline.totals.travel_minutes }} 分钟）</span>
          <span class="sep">·</span>
          步行 <b class="num">{{ appliedPlan.totals.walking_distance_meters }}</b> 米
          <span class="muted">（原 {{ baseline.totals.walking_distance_meters }} 米）</span>
          <span v-if="travelDeltaText"><span class="sep">·</span>{{ travelDeltaText }}</span>
          <br />
          <span class="reason-text">原因：{{ changeReason }}</span>
        </div>
        <div class="change-actions">
          <button type="button" class="btn btn-primary btn-sm" @click="$emit('view-route')">查看新路线</button>
          <button type="button" class="btn-text" @click="$emit('restore')">恢复原计划</button>
        </div>
      </div>

      <div class="keep-label">以下安排保持不变</div>
      <div class="keep-card">
        <div v-for="row in keepRows" :key="row.key" class="keep-row">
          <AppIcon name="check" :size="13" :stroke-width="2.4" />
          <span>
            <b class="num">{{ row.arrive || '--:--' }}</b>
            {{ row.name }}{{ row.suffix }}
          </span>
        </div>
      </div>

      <div class="map-hint">
        地图同时显示原计划（灰色虚线）与新方案（靛蓝实线），可用左上角图层开关隐藏其中一条。
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import type { AlertItem, CandidateItem, PlanResult, PlanStop } from '@/types'

const props = withDefaults(
  defineProps<{
    applied: boolean
    baseline: PlanResult
    appliedPlan?: PlanResult | null
    appliedKind?: 'candidate' | 'skip' | 'drop' | null
    appliedCandidate?: CandidateItem | null
    affectedStopId?: string | null
    alerts?: AlertItem[]
  }>(),
  {
    appliedPlan: null,
    appliedKind: null,
    appliedCandidate: null,
    affectedStopId: null,
    alerts: () => []
  }
)

defineEmits<{
  (e: 'go-adjust'): void
  (e: 'view-route'): void
  (e: 'restore'): void
}>()

function toMinutes(value: string | null | undefined): number | null {
  if (!value || !/^\d{1,2}:\d{2}$/.test(value)) return null
  const [h, m] = value.split(':').map(Number)
  return h * 60 + m
}

const baselineReservation = computed(() => props.baseline.reservation)
const appliedReservation = computed(() => props.appliedPlan?.reservation ?? null)
const oldStop = computed<PlanStop | null>(() => {
  if (!props.affectedStopId) {
    return props.baseline.stops.find((s) => !props.appliedPlan?.stops.some((n) => n.id === s.id) && !s.is_start) ?? null
  }
  return props.baseline.stops.find((s) => s.id === props.affectedStopId) ?? null
})

const affectedBaselineIndex = computed(() => {
  if (!oldStop.value) return -1
  return props.baseline.stops.findIndex((s) => s.id === oldStop.value!.id)
})

const addedStop = computed<PlanStop | null>(() => {
  return props.appliedPlan?.stops.find((s) => !!s.replaced_from) ?? null
})

const nextAppliedStop = computed<PlanStop | null>(() => {
  if (!props.appliedPlan || affectedBaselineIndex.value < 0) return null
  // 跳过时，原受影响站点位置由下一站顶替；替换时为新增候选
  if (props.appliedKind === 'skip' || props.appliedKind === 'drop') {
    return props.appliedPlan.stops[affectedBaselineIndex.value] ?? null
  }
  return props.appliedPlan.stops[affectedBaselineIndex.value + 1] ?? null
})

const changeNewLabel = computed(() => {
  if (props.appliedKind === 'drop') return '移除预约站'
  if (props.appliedKind === 'skip') {
    return nextAppliedStop.value ? `直达${nextAppliedStop.value.name}` : '跳过该站点'
  }
  return addedStop.value?.name || props.appliedCandidate?.name || '新方案'
})

const changeNewStop = computed(() =>
  props.appliedKind === 'skip' || props.appliedKind === 'drop' ? nextAppliedStop.value : addedStop.value
)

const changeTimeRange = computed(() => {
  const oldTime = oldStop.value?.arrive
  const newTime = changeNewStop.value?.arrive
  if (props.appliedKind === 'skip' || props.appliedKind === 'drop') {
    const nextBase = props.baseline.stops[affectedBaselineIndex.value + 1]
    return `${nextBase?.arrive || oldTime || '--:--'} → ${newTime || '—'}`
  }
  return `${oldTime || '--:--'} → ${newTime || '—'}`
})

const keepRows = computed(() => {
  if (!props.appliedPlan) return []
  const rows: Array<{ key: string; arrive: string | null; name: string; suffix: string }> = []
  props.appliedPlan.stops.forEach((stop) => {
    if (stop.replaced_from) return
    if (props.affectedStopId && stop.id === props.affectedStopId) return
    if (stop.is_start) {
      rows.push({ key: stop.id, arrive: stop.arrive, name: stop.name, suffix: '出发' })
      return
    }
    const suffixParts: string[] = []
    if (stop.reservation) suffixParts.push(`预约 ${stop.reservation.time}（已锁定）`)
    else suffixParts.push(`停留 ${stop.stay_minutes} 分钟`)
    rows.push({ key: stop.id, arrive: stop.arrive, name: stop.name, suffix: suffixParts.join(' · ') })
  })
  return rows
})

const keptCount = computed(() => {
  if (!props.appliedPlan) return 0
  const baselineIds = new Set(props.baseline.stops.map((s) => s.id))
  return props.appliedPlan.stops.filter((s) => baselineIds.has(s.id) && !s.is_start).length
})

const reservationDiff = computed(() => {
  const oldArr = baselineReservation.value?.arrive
  const newArr = appliedReservation.value?.arrive
  const a = toMinutes(oldArr)
  const b = toMinutes(newArr)
  if (a == null || b == null) return null
  return a - b // 正数表示提前
})

const summaryTitle = computed(() => {
  const changedLabel =
    props.appliedKind === 'drop' ? '移除预约站 1' : props.appliedKind === 'skip' ? '跳过 1' : '替换 1'
  const parts = [`保留 ${keptCount.value}`, changedLabel]
  const diff = reservationDiff.value
  if (diff != null && diff !== 0) {
    parts.push(diff > 0 ? `到馆提前 ${diff} 分钟` : `到馆晚 ${Math.abs(diff)} 分钟`)
  }
  return parts.join(' · ')
})

const summarySub = computed(() => {
  const res = appliedReservation.value
  const base = baselineReservation.value
  if (props.appliedKind === 'drop' && oldStop.value) {
    return `已取消 ${oldStop.value.name} 的预约，后续路线按剩余行程继续`
  }
  if (res) {
    if (res.status === 'ok') {
      const oldText = base
        ? base.status === 'late'
          ? `原计划迟到 ${base.late_minutes} 分钟`
          : `原计划余量 +${base.slack_minutes} 分钟`
        : ''
      return `预约仍可赶上，余量 +${res.slack_minutes} 分钟${oldText ? `（${oldText}）` : ''}`
    }
    if (res.status === 'late') {
      return `预约仍会迟到 ${res.late_minutes} 分钟，可返回调整页重新选择`
    }
    return '预约可达性—'
  }
  const diff = props.baseline.totals.travel_minutes - (props.appliedPlan?.totals.travel_minutes ?? 0)
  if (diff > 0) return `总交通时间减少 ${diff} 分钟`
  if (diff < 0) return `总交通时间增加 ${Math.abs(diff)} 分钟`
  return '总交通时间与变化前一致'
})

const travelDeltaText = computed(() => {
  if (!props.appliedPlan) return ''
  const diff = props.appliedPlan.totals.travel_minutes - props.baseline.totals.travel_minutes
  if (diff === 0) return '交通时间不变'
  return diff > 0 ? `交通多 ${diff} 分钟` : `交通少 ${Math.abs(diff)} 分钟`
})

const changeReason = computed(() => {
  const rain = props.alerts.find((a) => a.type === 'rain')
  const parts: string[] = []
  if (rain) parts.push(`${rain.title}，${rain.detail}`)
  if (props.appliedCandidate?.reason) parts.push(props.appliedCandidate.reason)
  if (!parts.length) parts.push('按当前预约与天气条件重排受影响站点')
  return parts.join(' ')
})

</script>

<style scoped>
.compare-pane {
  padding: 0 0 8px;
  animation: pane-in var(--wl-dur) var(--wl-ease-out) both;
}

.compare-head {
  padding: 14px 0 10px;
}

.compare-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--wl-ink);
  line-height: 1.4;
}

.compare-sub {
  margin-top: 2px;
  font-size: 12px;
  color: var(--wl-muted);
  line-height: 1.5;
}

.empty-card {
  padding: 16px 14px;
  border-radius: 12px;
  border: 1px solid var(--wl-line);
  background: var(--wl-surface-softer);
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.empty-title {
  font-size: 14px;
  font-weight: 700;
}

.empty-text {
  font-size: 13px;
  line-height: 1.55;
  color: var(--wl-muted);
}

.change-card {
  padding: 12px 14px;
  border-radius: 12px;
  border: 1px solid var(--wl-line);
  background: #fff;
  transition: border-color .15s var(--wl-ease), box-shadow .15s var(--wl-ease);
}

.change-card:hover {
  border-color: var(--wl-indigo-line);
  box-shadow: var(--wl-shadow-1);
}

.change-top {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
}

.chg-old {
  color: var(--wl-muted);
  text-decoration: line-through;
  text-decoration-color: var(--wl-faint);
}

.chg-new {
  color: var(--wl-ink);
}

.chg-time {
  margin-left: auto;
  font-size: 12px;
  font-weight: 700;
  color: var(--wl-indigo);
  white-space: nowrap;
}

.change-meta {
  margin-top: 7px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--wl-text);
}

.change-meta b { font-weight: 700; }
.change-meta .good { color: var(--wl-ok); }
.change-meta .muted { color: var(--wl-muted); font-weight: 400; }
.change-meta .sep { margin: 0 4px; color: var(--wl-faint); }

.reason-text {
  color: var(--wl-muted);
}

.change-actions {
  margin-top: 10px;
  display: flex;
  align-items: center;
  gap: 12px;
}

.keep-label {
  margin: 14px 0 6px;
  font-size: 12px;
  font-weight: 700;
  color: var(--wl-muted);
}

.keep-card {
  padding: 6px 14px;
  border-radius: 12px;
  background: var(--wl-surface-softer);
  border: 1px solid var(--wl-line);
}

.keep-row {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 5px 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--wl-text);
}

.keep-row + .keep-row {
  margin-top: 10px;
  padding-top: 10px;
}

.keep-row > svg {
  margin-top: 3px;
  color: var(--wl-ok);
  flex: none;
}

.keep-row b {
  font-weight: 700;
  color: var(--wl-ink);
  margin-right: 3px;
}

.map-hint {
  margin: 12px 0 0;
  font-size: 12px;
  line-height: 1.55;
  color: var(--wl-muted);
}
</style>
