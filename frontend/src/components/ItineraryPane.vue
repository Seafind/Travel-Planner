<template>
  <div class="itinerary-pane">
    <!-- 下一站条 -->
    <section v-if="firstStop" class="next-stop" :class="{ warn: nextWarn }">
      <div class="next-top">
        <span class="next-eyebrow">
          <span class="dot" />
          <span class="num">下一站 · {{ firstStop.arrive || '—' }} 到达</span>
        </span>
        <span class="next-badge" :class="nextBadge.tone">{{ nextBadge.text }}</span>
      </div>
      <div class="next-name">{{ firstStop.name }}</div>
      <div class="next-bottom">
        <span class="next-meta">
          <template v-if="reservationInfo">
            <template v-if="reservationInfo.status === 'ok'">
              预约 {{ reservationInfo.reserved_time }}（{{ reservationInfo.stop_name }}）· 余量
              <b class="ok num">+{{ reservationInfo.slack_minutes }} 分钟</b>
            </template>
            <template v-else-if="reservationInfo.status === 'late'">
              预约 {{ reservationInfo.reserved_time }}（{{ reservationInfo.stop_name }}）· 余量
              <b class="bad num">−{{ reservationInfo.late_minutes }} 分钟</b>
            </template>
            <template v-else>预约 {{ reservationInfo.stop_name }} 可达性—</template>
          </template>
          <template v-else>
            {{ firstStop.indoor === true ? '室内' : firstStop.indoor === false ? '户外' : '属性未标注' }} · 停留 {{ firstStop.stay_minutes }} 分钟
          </template>
        </span>
        <button v-if="appliedLabel" type="button" class="text-link" @click="$emit('go-adjust')">
          调整与对照<AppIcon name="arrow-right" :size="13" />
        </button>
        <button v-else type="button" class="text-link" @click="$emit('select-leg', 0)">
          查看路段<AppIcon name="arrow-right" :size="13" />
        </button>
      </div>
    </section>

    <!-- 原计划告警（未应用调整时） -->
    <div v-if="visibleAlerts.length && (!appliedLabel || visibleAlerts.some(alert => alert.type === 'schedule'))" class="alert-card" :class="{ danger: alertCardDanger }">
      <span class="alert-ic"><AppIcon :name="alertCardIcon" :size="18" /></span>
      <div class="alert-body">
        <div class="alert-text">
          <template v-for="(alert, idx) in visibleAlerts" :key="`${alert.type}-${alert.stop_id}`">
            <span v-if="idx > 0">；</span>{{ alert.title }}<template v-if="alert.locked">（已预约，照常前往）</template>
          </template>
          <template v-if="visibleAlerts.length">。</template>
        </div>
        <button type="button" class="text-link" @click="$emit('go-adjust', alertTargetId)">
          {{ actionLabel }}<AppIcon name="arrow-right" :size="13" />
        </button>
      </div>
    </div>

    <!-- 日期标题 -->
    <div class="day-head">
      <div class="day-title">
        <b>Day {{ dayNumber }}</b>
        <span>{{ dateLabel }} · {{ plan.stops.filter(stop => !stop.is_start && stop.kind !== 'hotel').length }} 项</span>
      </div>
      <button type="button" class="compact-btn" @click="$emit('toggle-compact')">
        <AppIcon name="layers" :size="14" />
        {{ compact ? '展开视图' : '紧凑视图' }}
      </button>
    </div>

    <!-- 时间轴 -->
    <div class="timeline" :class="{ compact }">
      <!-- 早于首个站点的餐饮（如出发前早餐） -->
      <div v-for="mealRow in mealRowsByIndex[-1] || []" :key="mealRow.key" class="tl-meal">
        <div class="tl-time meal-time">{{ mealRow.label }}</div>
        <div class="rail">
          <span class="meal-dot"><AppIcon name="utensils" :size="12" /></span>
        </div>
        <div class="meal-card">
          <div class="meal-main">
            <div class="meal-title">{{ mealRow.meal.name }}</div>
            <div v-if="mealRow.duringVisit" class="meal-meta">游览期间就近用餐，时间已计入当日安排</div>
            <div v-else-if="mealRow.meal.description" class="meal-meta">{{ mealRow.meal.description }}</div>
          </div>
          <span class="meal-side">
            <span v-if="mealRow.timeText" class="meal-clock num">{{ mealRow.timeText }}</span>
            <span v-if="mealRow.meal.estimated_cost" class="meal-cost num">¥{{ mealRow.meal.estimated_cost }}</span>
          </span>
        </div>
      </div>

      <template v-for="(stop, idx) in plan.stops" :key="stop.id">
        <!-- 交通路段：与景点卡片同列同宽 -->
        <div v-if="idx > 0 && plan.legs[idx - 1]" class="tl-leg">
          <div class="tl-time" />
          <div class="rail" />
          <div class="tl-leg-content">
            <button
              type="button"
              class="leg-card"
              :data-leg-index="plan.legs[idx - 1].index"
              :class="{
                active: selectedLegKey === plan.legs[idx - 1].index,
                faded: selectedLegKey != null && selectedLegKey !== plan.legs[idx - 1].index
              }"
              :style="{ '--leg-color': legColors?.[plan.legs[idx - 1].index] || 'var(--wl-blue)' }"
              :aria-pressed="selectedLegKey === plan.legs[idx - 1].index"
              @click="$emit('select-leg', plan.legs[idx - 1].index)"
            >
              <span class="leg-ic">
                <AppIcon :name="modeIcon(plan.legs[idx - 1].mode)" :size="16" />
              </span>
              <span class="leg-main">
                <span class="leg-title">{{ legTitle(plan.legs[idx - 1]) }}</span>
                <span class="leg-sub">{{ legSub(plan.legs[idx - 1]) }}</span>
              </span>
              <span v-if="plan.legs[idx - 1].status !== 'verified'" class="tag tag-amber">—</span>
              <AppIcon name="chevron-right" :size="14" class="leg-arrow" />
            </button>
          </div>
        </div>

        <!-- 站点（景点 / 起点 / 酒店） -->
        <div
          class="tl-item"
          :class="{
            first: idx === 0,
            selected: selectedStopId === stop.id,
            'is-next': idx === 1,
            'is-last': idx === plan.stops.length - 1
          }"
          role="button"
          tabindex="0"
          :aria-label="`${stop.arrive || '—'} ${stop.name}`"
          @click="$emit('select-stop', stop.id)"
          @keydown.enter.prevent="$emit('select-stop', stop.id)"
          @keydown.space.prevent="$emit('select-stop', stop.id)"
        >
          <div class="tl-time num">{{ stop.kind === 'hotel' ? (stop.arrive || '--:--') : (stop.arrive || '—') }}</div>
          <div class="rail">
            <span
              class="pin-dot"
              :class="{
                coral: idx === 1 && !stop.rain_hit && stop.kind !== 'hotel',
                amber: stop.rain_hit,
                hotel: stop.kind === 'hotel',
                start: idx === 0,
                replaced: !!stop.replaced_from
              }"
            >
              {{ idx + 1 }}
            </span>
          </div>
          <div class="stop-card" :class="{ 'hotel-card': stop.kind === 'hotel' }">
            <div class="stop-main">
              <div class="stop-title-row">
                <span class="stop-name">{{ stop.name }}</span>
                <span v-if="idx === 0" class="tag tag-muted">{{ stop.is_start ? '出发' : '起点' }}</span>
                <span v-if="stop.kind === 'hotel'" class="tag tag-ok">住宿</span>
                <span v-if="stop.replaced_from" class="tag tag-indigo">换入</span>
                <span v-if="stop.reservation" class="tag tag-indigo">
                  <AppIcon name="lock" :size="11" />已锁定
                </span>
                <span v-if="stop.rain_hit" class="tag tag-amber">
                  <AppIcon name="rain" :size="11" />降雨 {{ stop.rain_probability }}%
                </span>
                <span v-else-if="stop.rain_missing && stop.indoor !== true" class="tag tag-muted">天气暂无</span>
                <button
                  v-if="canAdjust(stop, idx)"
                  type="button"
                  class="stop-adjust"
                  :title="`调整 ${stop.name}`"
                  :aria-label="`调整 ${stop.name}`"
                  @click.stop="$emit('adjust-stop', stop.id)"
                >
                  <AppIcon name="sliders" :size="11" />
                  <span>调整</span>
                </button>
              </div>

              <div class="stop-meta">
                <template v-if="idx === 0 && stop.is_start">
                  {{ dayNumber > 1 ? '前一晚酒店' : '首次出发地点' }} · {{ stop.arrive || '--:--' }} 出发
                </template>
                <template v-else-if="stop.kind === 'hotel'">
                  {{ stop.address || '当日入住酒店' }} · {{ stop.arrive || '--:--' }} 入住
                </template>
                <template v-else>
                  {{ provinceLabel(stop) }}<span class="sep">·</span>停留 {{ stop.stay_minutes }} 分钟
                  <template v-if="stop.wait_minutes > 0">
                    <span class="sep">·</span>等候 {{ stop.wait_minutes }} 分钟
                  </template>
                </template>
              </div>

              <!-- 预约核查行 -->
              <div
                v-if="stop.reservation"
                class="stop-extra num"
                :class="stop.reservation_status === 'ok' ? 'ok' : stop.reservation_status === 'late' ? 'bad' : 'pending'"
              >
                <template v-if="stop.reservation_status === 'ok'">
                  预计 {{ stop.arrive }} 到达<span class="sep">·</span>预约余量 +{{ stop.slack_minutes }} 分钟
                  <span class="muted">（最迟 {{ stop.reservation.latest_arrival }}）</span>
                </template>
                <template v-else-if="stop.reservation_status === 'late'">
                  预计 {{ stop.arrive }} 到达<span class="sep">·</span>迟到 {{ stop.late_minutes }} 分钟
                  <span class="muted">（最迟 {{ stop.reservation.latest_arrival }}）</span>
                </template>
                <template v-else>预约最迟 {{ stop.reservation.latest_arrival }} 到达</template>
              </div>

              <div v-if="stop.replaced_from" class="stop-extra muted">
                替换原计划中的{{ replacedFromName || '前一站点' }}
              </div>
              <div v-if="stop.indoor === null" class="stop-extra pending">室内外属性未标注</div>
            </div>

            <div class="stop-thumb" :class="thumbTone(stop)">
              <img
                v-if="photoFor(stop)"
                :src="photoFor(stop)!.photo_url || ''"
                :alt="`${stop.name} 配图`"
                :title="photoFor(stop)?.credit || ''"
                loading="lazy"
                @error="markPhotoError(stopPhotoKey(stop))"
              />
              <span v-else-if="loadingPhotos.has(stopPhotoKey(stop))" class="photo-spinner" role="status" aria-label="正在读取景点图片" />
              <AppIcon v-else :name="thumbIcon(stop)" :size="22" />
            </div>
          </div>
        </div>

        <!-- 降雨带 -->
        <div v-if="stop.rain_hit" class="tl-rain">
          <div class="tl-time" />
          <div class="rail" />
          <div class="rain-band">
            <AppIcon name="rain" :size="15" />
            <span class="rain-text">
              {{ stop.rain_window }} 降雨概率 {{ stop.rain_probability }}%，{{ stop.name }}为户外项目
              <template v-if="stop.reservation">，已预约仍按计划前往</template>
            </span>
            <button
              v-if="!appliedLabel || stop.reservation"
              type="button"
              class="text-link"
              @click="$emit('go-adjust', stop.id)"
            >
              {{ stop.reservation ? '预约选项' : '查看室内备选' }}
            </button>
          </div>
        </div>

        <!-- 餐饮安排（按时间插在站点之间） -->
        <div v-for="mealRow in mealRowsByIndex[idx] || []" :key="mealRow.key" class="tl-meal">
          <div class="tl-time meal-time">{{ mealRow.label }}</div>
          <div class="rail">
            <span class="meal-dot"><AppIcon name="utensils" :size="12" /></span>
          </div>
          <div class="meal-card">
            <div class="meal-main">
              <div class="meal-title">{{ mealRow.meal.name }}</div>
              <div v-if="mealRow.duringVisit" class="meal-meta">游览期间就近用餐，时间已计入当日安排</div>
              <div v-else-if="mealRow.meal.description" class="meal-meta">{{ mealRow.meal.description }}</div>
            </div>
            <span class="meal-side">
              <span v-if="mealRow.timeText" class="meal-clock num">{{ mealRow.timeText }}</span>
              <span v-if="mealRow.meal.estimated_cost" class="meal-cost num">¥{{ mealRow.meal.estimated_cost }}</span>
            </span>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import type { AlertItem, Meal, PlanLeg, PlanResult, PlanStop } from '@/types'
import { stopPhotoKey, type PhotoInfo } from '@/services/api'

const props = withDefaults(
  defineProps<{
    plan: PlanResult
    alerts?: AlertItem[]
    selectedStopId?: string | null
    selectedLegKey?: number | null
    compact?: boolean
    dayNumber?: number
    dateLabel?: string
    appliedLabel?: string
    replacedFromName?: string
    photos?: Record<string, PhotoInfo>
    loadingPhotos?: Set<string>
    actionLabel?: string
    meals?: Meal[]
    legColors?: Record<number, string>
  }>(),
  {
    alerts: () => [],
    selectedStopId: null,
    selectedLegKey: null,
    compact: false,
    dayNumber: 1,
    dateLabel: '',
    appliedLabel: '',
    replacedFromName: '',
    photos: () => ({}),
    loadingPhotos: () => new Set<string>(),
    actionLabel: '查看调整建议',
    meals: () => [],
    legColors: () => ({})
  }
)

function canAdjust(stop: PlanStop, idx: number): boolean {
  if (stop.kind === 'hotel' || stop.kind === 'start') return false
  if (idx === 0 && stop.is_start) return false
  return true
}

defineEmits<{
  (e: 'select-stop', id: string): void
  (e: 'select-leg', index: number): void
  (e: 'adjust-stop', id: string): void
  (e: 'go-adjust', stopId?: string): void
  (e: 'toggle-compact'): void
}>()

const failedPhotos = reactive<Record<string, boolean>>({})

const firstStop = computed<PlanStop | null>(() => props.plan.stops[1] ?? null)
const reservationInfo = computed(() => props.plan.reservation)

const nextWarn = computed(() => {
  const first = firstStop.value
  if (!first) return false
  if (first.rain_hit && !first.reservation) return true
  if (first.reservation_status === 'late' || first.reservation_status === 'pending') return true
  return false
})

const nextBadge = computed(() => {
  if (props.appliedLabel) return { text: props.appliedLabel, tone: '' }
  if (nextWarn.value) {
    const info = reservationInfo.value
    if (info?.status === 'late') return { text: `需调整 · 迟到 ${info.late_minutes} 分钟`, tone: 'warn' }
    return { text: '需调整', tone: 'warn' }
  }
  return { text: '按计划', tone: '' }
})

const visibleAlerts = computed(() =>
  [
    ...props.alerts.filter(alert => alert.type === 'schedule'),
    ...props.alerts.filter(alert => alert.type === 'rain' || alert.type === 'reservation')
  ].slice(0, 2)
)

// 告警入口优先定位到告警涉及的景点，降雨影响直接打开对应站点的室内备选
const alertTargetId = computed<string | undefined>(() => {
  const allowed = new Set(
    props.plan.stops.filter((stop, idx) => canAdjust(stop, idx)).map(stop => stop.id)
  )
  const hit = visibleAlerts.value.find(alert => alert.stop_id && allowed.has(alert.stop_id))
  return hit?.stop_id
})
const alertCardDanger = computed(() => visibleAlerts.value.some(alert => alert.level === 'danger'))
const alertCardIcon = computed(() => visibleAlerts.value.every(alert => alert.type === 'rain') ? 'rain' : 'alert')

const mealLabels: Record<string, string> = {
  breakfast: '早餐',
  lunch: '午餐',
  dinner: '晚餐',
  snack: '小食'
}

interface MealRow {
  key: string
  label: string
  meal: Meal
  order: number
  timeText?: string
  startSeconds?: number
  duringVisit?: boolean
}

const mealRowsByIndex = computed<Record<number, MealRow[]>>(() => {
  const stops = props.plan.stops
  const result: Record<number, MealRow[]> = {}
  if (!stops.length) return result
  const byType: Record<string, Meal> = {}
  props.meals.forEach((m) => {
    if (m && m.type && !byType[m.type]) byType[m.type] = m
  })
  const breaks = props.plan.meal_breaks ?? []
  if (breaks.length) {
    // 按实际开始时间排序，并把早于所挂站点到达时刻的餐食提前到到站之前
    const sorted = [...breaks].sort((a, b) => (a.start_seconds ?? 0) - (b.start_seconds ?? 0))
    sorted.forEach((b, order) => {
      const rawIdx = stops.findIndex((s) => s.id === b.after_stop_id)
      const idx = Math.max(0, rawIdx)
      const arriveSec = stops[idx]?.arrive_seconds
      let bucket = idx
      if (arriveSec != null && b.start_seconds != null && b.start_seconds < arriveSec) {
        bucket = idx - 1
      }
      const meal = byType[b.type] ?? { type: b.type as Meal['type'], name: b.label || mealLabels[b.type] || b.type }
      if (!result[bucket]) result[bucket] = []
      result[bucket].push({
        key: `${b.type}-${bucket}`,
        label: mealLabels[b.type] || b.label || b.type,
        meal,
        order,
        timeText: `${b.start}–${b.end}`,
        startSeconds: b.start_seconds,
        duringVisit: b.during_visit
      })
    })
    Object.values(result).forEach((rows) =>
      rows.sort((a, b) => (a.startSeconds ?? 0) - (b.startSeconds ?? 0) || a.order - b.order)
    )
    return result
  }
  if (!props.meals.length) return result

  const hotelIdx = stops.findIndex((s, i) => i > 0 && s.kind === 'hotel')
  const maxAttractionIdx = hotelIdx >= 0 ? hotelIdx - 1 : stops.length - 1
  let lastAttraction = 0
  for (let i = stops.length - 1; i >= 1; i--) {
    if (stops[i].kind !== 'hotel') {
      lastAttraction = i
      break
    }
  }

  let lunchAfter = 0
  for (let i = 1; i <= maxAttractionIdx; i++) {
    const sec = stops[i].arrive_seconds
    if (sec != null && sec / 60 <= 13 * 60 + 30) lunchAfter = Math.max(lunchAfter, i)
  }
  const dinnerAfter = Math.max(1, lastAttraction)

  const push = (idx: number, type: string, order: number) => {
    const meal = byType[type]
    if (!meal) return
    if (!result[idx]) result[idx] = []
    result[idx].push({ key: `${type}-${idx}`, label: mealLabels[type] || type, meal, order })
  }
  push(-1, 'breakfast', 0)
  push(lunchAfter, 'lunch', 1)
  push(lunchAfter, 'snack', 2)
  push(dinnerAfter, 'dinner', 3)
  Object.values(result).forEach((rows) => rows.sort((a, b) => a.order - b.order))
  return result
})

function modeIcon(mode: string): string {
  if (mode === 'walk') return 'walk'
  if (mode === 'drive') return 'car'
  if (mode === 'bicycle') return 'bike'
  return 'bus'
}

function formatDist(meters: number): string {
  if (meters >= 1000) return `${(meters / 1000).toFixed(1)} 公里`
  return `${Math.round(meters)} 米`
}

function legTitle(leg: PlanLeg): string {
  if (leg.mode === 'walk') return '步行'
  if (leg.mode === 'bicycle') return '骑行'
  if (leg.mode === 'drive') return leg.line_summary || '驾车'
  return leg.line_summary || '公共交通'
}

function legSub(leg: PlanLeg): string {
  if (leg.status !== 'verified' || leg.duration_minutes == null) {
    return leg.status_reason || '路线耗时—'
  }
  const parts = [`约 ${leg.duration_minutes} 分钟`]
  if (leg.distance_meters != null) parts.push(formatDist(leg.distance_meters))
  if (leg.mode === 'transit') {
    parts.push(`换乘 ${leg.transfers ?? 0} 次`)
    if (leg.walking_distance_meters) parts.push(`步行 ${Math.round(leg.walking_distance_meters)} 米`)
  }
  if (leg.mode === 'drive' && leg.taxi_cost) parts.push(`约 ¥${Math.round(leg.taxi_cost)}`)
  return parts.join(' · ')
}

function provinceLabel(stop: PlanStop): string {
  const indoor = stop.indoor === true ? '室内' : stop.indoor === false ? '户外' : '属性未标注'
  const cat = stop.category && stop.category !== '景点' ? `${stop.category} · ` : ''
  return `${cat}${indoor}`
}

function photoFor(stop: PlanStop): PhotoInfo | null {
  if (failedPhotos[stopPhotoKey(stop)]) return null
  const info = props.photos[stopPhotoKey(stop)]
  return info?.photo_url ? info : null
}

function markPhotoError(name: string) {
  failedPhotos[name] = true
}

function thumbIcon(stop: PlanStop): string {
  if (stop.kind === 'hotel') return 'bed'
  const text = `${stop.name} ${stop.category}`
  if (stop.is_start) return 'flag'
  if (/酒店|宾馆|住宿/.test(text)) return 'bed'
  if (/餐|美食|小吃|食/.test(text)) return 'utensils'
  if (/公园|园林|植物|山|湖|湿地|园/.test(text)) return 'trees'
  if (/街|步行街|广场|外滩/.test(text)) return 'building'
  return 'landmark'
}

function thumbTone(stop: PlanStop): string {
  if (stop.kind === 'hotel' || stop.is_start) return 'tone-green'
  const icon = thumbIcon(stop)
  if (icon === 'trees') return 'tone-green'
  if (icon === 'bed' || icon === 'utensils') return 'tone-warm'
  if (icon === 'flag') return 'tone-coral'
  return 'tone-indigo'
}
</script>

<style scoped>
.photo-spinner {
  width: 18px;
  height: 18px;
  border: 2px solid currentColor;
  border-right-color: transparent;
  border-radius: 50%;
  animation: photo-spin .75s linear infinite;
}
@keyframes photo-spin { to { transform: rotate(360deg); } }

.itinerary-pane {
  padding-bottom: 13px;
  animation: pane-in var(--wl-dur) var(--wl-ease-out) both;
}

.next-stop {
  margin: 12px 14px 6px;
  padding: 13px 14px;
  border-radius: 16px;
  background: #fff;
  border: 1px solid rgba(0, 0, 0, .07);
  box-shadow: 0 2px 10px rgba(0, 0, 0, .04);
}

.next-stop.warn {
  background: var(--wl-warn-soft);
  border-color: var(--wl-warn-line);
  box-shadow: none;
}

.next-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.next-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 700;
  color: var(--wl-coral-text);
  white-space: nowrap;
}

.next-eyebrow .dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--wl-coral);
}

.next-stop.warn .next-eyebrow { color: var(--wl-warn); }
.next-stop.warn .next-eyebrow .dot { background: var(--wl-warn); }

.next-badge {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  background: #fff;
  border: 1px solid var(--wl-indigo-line);
  color: var(--wl-indigo);
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}

.next-badge.warn {
  border-color: var(--wl-warn-line);
  color: var(--wl-warn);
}

.next-name {
  margin-top: 7px;
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -.015em;
  line-height: 1.3;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.next-bottom {
  margin-top: 6px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.next-meta {
  font-size: 12px;
  color: var(--wl-text);
}

.next-meta .ok { color: var(--wl-ok); }
.next-meta .bad { color: var(--wl-danger); }

.alert-card {
  margin: 8px 14px 4px;
  padding: 10px 14px;
  display: flex;
  gap: 8px;
  border-radius: 12px;
  background: var(--wl-warn-soft);
  border: 1px solid var(--wl-warn-line);
}

.alert-card.danger {
  background: var(--wl-danger-soft);
  border-color: var(--wl-danger-line);
}

.alert-ic {
  color: var(--wl-warn);
  margin-top: 1px;
  flex: none;
  display: inline-flex;
}

.alert-card.danger .alert-ic { color: var(--wl-danger); }

.alert-body {
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}

.alert-text {
  font-size: 12px;
  font-weight: 600;
  line-height: 1.5;
  color: var(--wl-warn);
}

.alert-card.danger .alert-text { color: var(--wl-danger); }

.day-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 14px 4px;
}

.day-title {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.day-title b {
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -.02em;
}

.day-title span {
  font-size: 13px;
  color: var(--wl-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.compact-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: none;
  padding: 4px 2px;
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-muted);
  white-space: nowrap;
  border-radius: 4px;
}

.compact-btn:hover { color: var(--wl-ink); }

.timeline {
  position: relative;
  padding: 2px 14px 6px;
}

/* 贯穿整条时间轴的连续细线：由单一伪元素绘制，避免每行虚线相位错位产生断节 */
.timeline::before {
  content: "";
  position: absolute;
  left: 76.25px;
  top: 6px;
  bottom: 10px;
  width: 1.5px;
  border-radius: 1px;
  pointer-events: none;
  background: linear-gradient(
    180deg,
    rgba(60, 60, 67, 0) 0%,
    rgba(60, 60, 67, .17) 18px,
    rgba(60, 60, 67, .17) calc(100% - 20px),
    rgba(60, 60, 67, 0) 100%
  );
  z-index: 0;
}

.tl-item {
  animation: fade-up .32s var(--wl-ease-out) both;
}

.timeline > * {
  position: relative;
  z-index: 1;
}

.tl-item,
.tl-leg,
.tl-rain,
.tl-meal {
  display: grid;
  grid-template-columns: 42px 26px minmax(0, 1fr);
  column-gap: 8px;
  align-items: start;
  position: relative;
}

.tl-time {
  padding-top: 11px;
  text-align: right;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.3;
  color: var(--wl-ink);
  white-space: nowrap;
}

.tl-item.first .tl-time,
.tl-leg .tl-time {
  color: var(--wl-muted);
  font-weight: 600;
}

.rail {
  position: relative;
  align-self: stretch;
  display: flex;
  justify-content: center;
  padding-top: 9px;
}

.pin-dot {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--wl-indigo);
  color: #fff;
  border: 2px solid #fff;
  box-shadow: 0 1px 3px rgba(33, 37, 41, .28);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
  position: relative;
  z-index: 1;
  transition: transform .15s var(--wl-ease);
}

.pin-dot.coral { background: var(--wl-coral); }
.pin-dot.amber { background: var(--wl-warn); }
.pin-dot.hotel { background: var(--wl-ok); }
.pin-dot.start { background: var(--wl-indigo); }

.tl-item.selected .pin-dot {
  transform: scale(1.15);
  box-shadow: 0 0 0 3px rgba(0, 113, 227, .18), 0 1px 3px rgba(0, 0, 0, .25);
}

.stop-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 5px;
  padding: 11px 12px;
  background: #fff;
  border: 1px solid rgba(0, 0, 0, .07);
  border-radius: 14px;
  cursor: pointer;
  transition: border-color .15s var(--wl-ease), background .15s var(--wl-ease), box-shadow .15s var(--wl-ease);
}

.stop-card.hotel-card {
  background: rgba(0, 0, 0, .025);
}

.tl-item:hover .stop-card {
  border-color: var(--wl-line-strong);
  box-shadow: var(--wl-shadow-1);
}

.tl-item.selected .stop-card {
  border-color: var(--wl-indigo);
  background: var(--wl-blue-soft);
  box-shadow: 0 0 0 3px rgba(0, 122, 255, .10);
}

.stop-main {
  min-width: 0;
  flex: 1;
}

.stop-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.stop-name {
  font-size: 15px;
  font-weight: 600;
  line-height: 1.35;
  color: var(--wl-ink);
}

.stop-adjust {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  height: 22px;
  padding: 0 8px;
  margin-left: auto;
  border: 1px solid var(--wl-blue-line);
  border-radius: 999px;
  background: var(--wl-blue-soft);
  color: var(--wl-blue-strong);
  font-size: 11px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
  transition: background .15s var(--wl-ease), box-shadow .15s var(--wl-ease), transform .15s var(--wl-ease);
}

.stop-adjust:hover {
  background: #DCEBFF;
  box-shadow: 0 2px 8px rgba(0, 113, 227, .16);
}

.stop-adjust:active { transform: scale(.94); }

.stop-meta {
  margin-top: 3px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--wl-muted);
}

.sep {
  margin: 0 4px;
  color: var(--wl-faint);
}

.stop-extra {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.45;
  font-weight: 600;
}

.stop-extra.ok { color: var(--wl-ok); }
.stop-extra.bad { color: var(--wl-danger); }
.stop-extra.pending { color: var(--wl-warn); }
.stop-extra.muted { color: var(--wl-muted); font-weight: 400; }

.stop-extra .muted {
  color: var(--wl-muted);
  font-weight: 400;
}

.stop-thumb {
  width: 56px;
  height: 56px;
  flex: none;
  border-radius: 10px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.stop-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.tone-indigo { background: var(--wl-blue-soft); color: var(--wl-blue-strong); }
.tone-coral { background: var(--wl-blue-soft); color: var(--wl-blue-strong); }
.tone-green { background: var(--wl-ok-soft); color: var(--wl-ok); }
.tone-warm { background: var(--wl-warn-soft); color: var(--wl-warn); }

/* ===== 交通卡片（与景点卡片同列同宽） ===== */
.tl-leg {
  padding: 2px 0;
}

.tl-leg-content {
  padding: 2px 0 4px;
  display: flex;
  align-items: center;
}

.leg-card {
  --leg-color: var(--wl-blue);
  width: 100%;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border: 1px solid rgba(0, 0, 0, .06);
  border-radius: 14px;
  background: rgba(0, 0, 0, .022);
  color: var(--wl-text);
  text-align: left;
  transition: border-color .22s var(--wl-ease), background .22s var(--wl-ease),
    box-shadow .22s var(--wl-ease), opacity .22s var(--wl-ease), transform .16s var(--wl-ease);
}

.leg-card:hover {
  border-color: var(--wl-line-strong);
  box-shadow: var(--wl-shadow-1);
}

.leg-card:active { transform: scale(.992); }

.leg-card.faded { opacity: .68; }
.leg-card.faded:hover { opacity: .9; }

.leg-card.active {
  background: #fff;
  border-color: var(--leg-color);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--leg-color) 16%, transparent);
}

.leg-ic {
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: 9px;
  background: color-mix(in srgb, var(--leg-color) 12%, #fff);
  color: var(--leg-color);
  box-shadow: 0 1px 2px rgba(0, 0, 0, .06);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background .22s var(--wl-ease), color .22s var(--wl-ease);
}

.leg-card.active .leg-ic {
  background: var(--leg-color);
  color: #fff;
}

.leg-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.leg-title {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.35;
  color: var(--wl-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.leg-sub {
  font-size: 11px;
  line-height: 1.4;
  color: var(--wl-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.leg-arrow {
  flex: none;
  color: var(--wl-faint);
}

.leg-card.active .leg-arrow { color: var(--leg-color); }

.tl-rain {
  padding: 4px 0 6px;
}

.tl-rain .rail {
  padding-top: 0;
}

.rain-band {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--wl-warn-soft);
  border: 1px solid var(--wl-warn-line);
  color: var(--wl-warn);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.45;
}

.rain-band .text-link {
  margin-left: auto;
}

.rain-text {
  flex: 1;
  min-width: 160px;
}

/* ===== 餐饮卡片 ===== */
.tl-meal {
  padding: 2px 0 4px;
}

.meal-time {
  padding-top: 11px;
  font-size: 11px;
  color: var(--wl-muted);
  font-weight: 600;
}

.meal-side {
  flex: none;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
}

.meal-clock {
  font-size: 10px;
  font-weight: 600;
  color: var(--wl-warn);
  white-space: nowrap;
  letter-spacing: -.01em;
}

.meal-dot {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #D99A54;
  border: 1px solid rgba(217, 154, 84, .28);
  color: #fff;
  box-shadow: 0 1px 3px rgba(255, 149, 0, .25);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  position: relative;
  z-index: 1;
  margin-top: 5px;
}

.meal-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 11px;
  border: 1px solid rgba(0, 0, 0, .06);
  border-radius: 12px;
  background: #fff;
}

.meal-main {
  min-width: 0;
}

.meal-title {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.35;
  color: var(--wl-ink);
}

.meal-meta {
  margin-top: 2px;
  font-size: 11px;
  line-height: 1.45;
  color: var(--wl-muted);
}

.meal-cost {
  flex: none;
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-muted);
}

/* 紧凑视图 */
.timeline.compact .stop-thumb,
.timeline.compact .stop-meta,
.timeline.compact .stop-extra.muted,
.timeline.compact .meal-meta {
  display: none;
}

.timeline.compact .stop-card {
  padding: 7px 10px;
}

@media (max-width: 520px) {
  .timeline::before { left: 60.25px; }

  .tl-item, .tl-leg, .tl-rain, .tl-meal {
    grid-template-columns: 38px 22px minmax(0, 1fr);
    column-gap: 6px;
  }
  .timeline { padding-left: 6px; padding-right: 6px; }
  .stop-thumb { width: 46px; height: 46px; }
}
</style>
