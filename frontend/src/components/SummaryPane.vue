<template>
  <div class="summary-pane">
    <!-- ===== 当日摘要：天气与降雨 ===== -->
    <section class="sum-card">
      <div class="sum-head">
        <div class="sum-head-main">
          <div class="sum-eyebrow">当日摘要</div>
          <div class="sum-heading">Day {{ day.day_index + 1 }} · {{ day.date }}</div>
        </div>
        <span class="rain-pill" :class="rainPill.tone">{{ rainPill.text }}</span>
      </div>

      <!-- 当日天气 -->
      <div class="day-weather">
        <span class="dw-ic" :class="dayWeather.icon"><AppIcon :name="dayWeather.icon" :size="22" /></span>
        <div class="dw-main">
          <div class="dw-temp-row">
            <span class="dw-temp num">{{ dayWeather.tempText }}</span>
            <span class="dw-desc">{{ dayWeather.desc }}</span>
          </div>
          <div class="dw-meta">
            <span v-if="dayWeather.wind">{{ dayWeather.wind }}<template v-if="dayWeather.rainPeak != null"> · </template></span>
            <span v-if="dayWeather.rainPeak != null" class="num">最高降雨概率 {{ dayWeather.rainPeak }}%</span>
          </div>
        </div>
      </div>

      <!-- 降雨影响结论 -->
      <div class="rain-hero" :class="rainHero.tone">
        <span class="rain-hero-ic"><AppIcon :name="rainHero.icon" :size="18" /></span>
        <div class="rain-hero-main">
          <div class="rain-hero-title">{{ rainHero.title }}</div>
          <div class="rain-hero-text">{{ rainHero.text }}</div>
        </div>
      </div>

      <div v-if="rainAffectedStops.length" class="rain-stop-list">
        <div v-for="stop in rainAffectedStops" :key="stop.id" class="rain-stop">
          <span class="rain-stop-dot" />
          <span class="rain-stop-name">{{ stop.name }}</span>
          <span class="rain-stop-meta num">{{ stop.meta }}</span>
        </div>
      </div>

      <div class="wx-block">
        <div class="wx-block-head">
          <span>逐小时降雨概率</span>
          <span class="wx-ref">{{ analysis.weather.reference_label || '参考点' }} · {{ analysis.weather.updated_at || '--:--' }} 更新</span>
        </div>

        <div v-if="weatherUnavailable" class="weather-state">
          <AppIcon name="rain" :size="16" />
          <span>{{ weatherStateText }}</span>
        </div>
        <template v-else>
          <div class="wx-chart" role="img" aria-label="逐小时降雨概率柱状图">
            <div v-for="slot in chartSlots" :key="slot.start_time" class="wx-col" :title="slotTitle(slot)">
              <span class="wx-val num">{{ slot.probability != null ? `${slot.probability}%` : '—' }}</span>
              <div class="wx-track">
                <div
                  v-if="slot.probability != null"
                  class="wx-bar"
                  :class="{ hit: slot.probability >= threshold }"
                  :style="{ height: barHeight(slot.probability) }"
                />
                <div v-else class="wx-missing" />
              </div>
              <span class="wx-h num">{{ slot.start_time.slice(0, 2) }}</span>
            </div>
          </div>
          <div class="wx-control">
            <div class="wx-control-top">
              <label for="wx-threshold">降雨提醒阈值</label>
              <b class="num">{{ threshold }}%</b>
            </div>
            <input
              id="wx-threshold"
              type="range"
              min="40"
              max="90"
              step="10"
              :value="threshold"
              :aria-valuetext="`${threshold}%`"
              @input="onThresholdInput"
            />
            <div class="wx-hint">{{ thresholdHint }}</div>
          </div>
        </template>
      </div>
    </section>

    <!-- 行程概况 -->
    <section class="sum-card">
      <div class="sum-head">
        <div class="sum-head-main">
          <div class="sum-eyebrow">行程概况</div>
          <div class="sum-heading">当日安排</div>
        </div>
        <span class="day-pill num">{{ stopCount }} 处景点</span>
      </div>

      <div class="stat-grid">
        <div class="stat-cell">
          <span class="stat-label">游玩时长</span>
          <b class="stat-val num">{{ formatMinutes(stayTotal) }}</b>
        </div>
        <div class="stat-cell">
          <span class="stat-label">路程耗时</span>
          <b class="stat-val num">{{ formatMinutes(travelTotal) }}</b>
        </div>
        <div class="stat-cell">
          <span class="stat-label">步行距离</span>
          <b class="stat-val num">{{ formatDistance(walkDist) }}</b>
        </div>
        <div class="stat-cell">
          <span class="stat-label">结束时间</span>
          <b class="stat-val num">{{ endTime }}</b>
        </div>
      </div>

      <div class="route-list">
        <div v-for="(item, idx) in routeStops" :key="item.id" class="route-row">
          <span class="route-idx num" :class="{ first: idx === 0, last: idx === routeStops.length - 1 }">{{ idx + 1 }}</span>
          <div class="route-main">
            <div class="route-name">{{ item.name }}</div>
            <div class="route-meta num">{{ item.timeText }}</div>
          </div>
          <span class="route-tag" :class="item.tone">{{ item.tag }}</span>
        </div>
      </div>
    </section>

    <!-- 餐饮与住宿 -->
    <section class="sum-card">
      <div class="sum-head">
        <div class="sum-head-main">
          <div class="sum-eyebrow">{{ isLastDay ? '餐饮' : '餐饮与住宿' }}</div>
        </div>
      </div>

      <div v-if="mealSchedules.length" class="meal-list">
        <div v-for="m in mealSchedules" :key="m.key" class="meal-item">
          <span class="meal-badge">{{ m.label }}</span>
          <div class="meal-main">
            <div class="meal-name">{{ m.name }}</div>
            <div v-if="m.timeText" class="meal-time num">{{ m.timeText }}</div>
          </div>
          <span v-if="m.cost" class="meal-cost num">¥{{ m.cost }}</span>
        </div>
      </div>
      <div v-else class="sum-empty">模型未返回当日餐饮推荐</div>

      <div v-if="day.hotel" class="stay-card">
        <div class="stay-thumb"><AppIcon name="bed" :size="18" /></div>
        <div class="stay-main">
          <div class="stay-name">{{ day.hotel.name }}</div>
          <div class="stay-meta">
            {{ day.hotel.type || day.accommodation }}
            <template v-if="day.hotel.price_range"><span class="sep">·</span>{{ day.hotel.price_range }}</template>
            <template v-if="day.hotel.rating"><span class="sep">·</span>评分 {{ day.hotel.rating }}</template>
          </div>
          <div v-if="day.hotel.address" class="stay-addr">{{ day.hotel.address }}</div>
        </div>
      </div>
      <div v-else-if="!isLastDay" class="sum-empty">当日住宿未安排（偏好：{{ day.accommodation || '未填写' }}）</div>
    </section>

    <!-- 当日预估花费 -->
    <section class="sum-card">
      <div class="sum-head">
        <div class="sum-head-main">
          <div class="sum-eyebrow">当日预估花费</div>
        </div>
        <span v-if="dayCost.total > 0" class="day-pill num">{{ dayCost.ticketsPending ? '已知约' : '约' }} ¥{{ dayCost.total }}</span>
      </div>
      <div class="cost-grid" :class="{ 'no-stay': isLastDay }">
        <div class="cost-cell">
          <span>门票</span>
          <b class="num">{{ dayCost.ticketsPending ? `已知 ¥${dayCost.tickets} · 部分票价未计入` : `¥${dayCost.tickets}` }}</b>
        </div>
        <div class="cost-cell">
          <span>餐饮</span>
          <b class="num">¥{{ dayCost.meals }}</b>
        </div>
        <div v-if="!isLastDay" class="cost-cell">
          <span>住宿</span>
          <b class="num">{{ dayCost.hotel != null ? `¥${dayCost.hotel}` : '—' }}</b>
        </div>
      </div>
      <p class="cost-note">不含市内交通与购物；全程预算见「全程」。</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import type { AnalyzeResponse, DayPlan, HourlySlot, TripPlan, WeatherInfo } from '@/types'

const props = defineProps<{
  day: DayPlan
  trip?: TripPlan
  analysis: AnalyzeResponse
  threshold: number
}>()

const emit = defineEmits<{
  (e: 'update:threshold', value: number): void
}>()

const isLastDay = computed(() => {
  const days = props.trip?.days ?? []
  return days.length > 0 && props.day.date === days[days.length - 1].date
})

const weatherUnavailable = computed(() => {
  const w = props.analysis.weather
  return w.status !== 'ok' || !w.hours.some(hour => hour.probability != null)
})

const weatherStateText = computed(() => {
  const w = props.analysis.weather
  if (w.status === 'out_of_range') return '所选日期超出逐小时预报窗口，按已有逐小时数据核算'
  if (w.status === 'unavailable') return `逐小时天气未获取到，按已有数据核算${w.message ? `（${w.message}）` : ''}`
  return '所选日期暂无逐小时降雨数据'
})

const chartSlots = computed<HourlySlot[]>(() => {
  const hours = props.analysis.weather.hours || []
  const daySlots = hours.filter((h) => h.start_minute >= 8 * 60 && h.start_minute <= 20 * 60)
  return daySlots.length ? daySlots : hours.slice(0, 16)
})

const peakRainProbability = computed<number | null>(() => {
  const slots = chartSlots.value.filter((s) => s.probability != null)
  if (!slots.length) return null
  return Math.max(...slots.map((s) => s.probability as number))
})

const todayWeather = computed<WeatherInfo | null>(
  () => (props.trip?.weather_info ?? []).find((w) => w.date === props.day.date) ?? null
)

const hourlyWeather = computed(() => {
  const slots = chartSlots.value
  const temps = slots.map((s) => s.temperature).filter((n): n is number => typeof n === 'number')
  const counts = new Map<string, number>()
  slots.forEach((s) => {
    if (s.weather_text) counts.set(s.weather_text, (counts.get(s.weather_text) || 0) + 1)
  })
  let dominant = ''
  let maxCount = 0
  counts.forEach((c, text) => {
    if (c > maxCount) {
      maxCount = c
      dominant = text
    }
  })
  return {
    minTemp: temps.length ? Math.min(...temps) : null,
    maxTemp: temps.length ? Math.max(...temps) : null,
    text: dominant
  }
})

const dayWeather = computed(() => {
  const w = todayWeather.value
  const hw = hourlyWeather.value
  const tempText =
    hw.minTemp != null && hw.maxTemp != null
      ? `${Math.round(hw.minTemp)}° ~ ${Math.round(hw.maxTemp)}°`
      : w?.day_temp != null && w?.night_temp != null
        ? `${w.night_temp}° ~ ${w.day_temp}°`
        : '--'
  let desc = ''
  if (hw.text && hw.text !== '—') {
    desc = hw.text
  } else if (w?.day_weather) {
    desc = w.night_weather && w.night_weather !== w.day_weather ? `${w.day_weather}转${w.night_weather}` : w.day_weather
  } else {
    desc = '天气描述—'
  }
  const wind = w?.wind_direction ? `${w.wind_direction} ${w.wind_power || ''}`.trim() : ''
  const icon = /雨|雷|雪/.test(desc) ? 'rain' : /阴|云|雾|霾/.test(desc) ? 'cloud' : 'sun'
  return {
    tempText,
    desc,
    wind,
    icon,
    rainPeak: weatherUnavailable.value ? null : peakRainProbability.value
  }
})

const rainAlerts = computed(() => (props.analysis.alerts || []).filter((a) => a.type === 'rain'))

const rainAffectedStops = computed(() => {
  const seen = new Set<string>()
  const rows: Array<{ id: string; name: string; meta: string }> = []
  for (const alert of rainAlerts.value) {
    if (seen.has(alert.stop_id)) continue
    seen.add(alert.stop_id)
    const prob = alert.probability != null ? `${alert.probability}%` : ''
    const window = alert.window || ''
    rows.push({
      id: alert.stop_id,
      name: alert.stop_name,
      meta: [window, prob].filter(Boolean).join(' · ') || '户外时段降雨'
    })
  }
  if (!rows.length) {
    for (const stop of props.analysis.baseline.stops) {
      if (!stop.rain_hit) continue
      rows.push({
        id: stop.id,
        name: stop.name,
        meta: [stop.rain_window || '', stop.rain_probability != null ? `${stop.rain_probability}%` : ''].filter(Boolean).join(' · ')
      })
    }
  }
  return rows
})

const rainPill = computed(() => {
  if (weatherUnavailable.value) return { text: '天气未获取', tone: 'pending' }
  if (rainAlerts.value.length) return { text: `${rainAlerts.value.length} 处需关注`, tone: 'warn' }
  if (rainAffectedStops.value.length) return { text: '有降雨风险', tone: 'warn' }
  if (props.analysis.baseline.stops.some(stop => stop.rain_missing)) return { text: '部分时段暂无预报', tone: 'pending' }
  return { text: '无降雨影响', tone: 'ok' }
})

const rainHero = computed(() => {
  if (weatherUnavailable.value) {
    return {
      tone: 'pending',
      icon: 'cloud',
      title: '逐小时降雨数据暂不可用',
      text: weatherStateText.value
    }
  }
  const alertCount = rainAlerts.value.length
  if (alertCount) {
    const names = rainAlerts.value
      .map((a) => `${a.stop_name}${a.window ? `（${a.window}）` : ''}`)
      .slice(0, 3)
      .join('、')
    const locked = rainAlerts.value.some((a) => a.locked)
    return {
      tone: 'warn',
      icon: 'rain',
      title: `当日 ${alertCount} 处行程与降雨窗口重叠`,
      text: `${names}${alertCount > 3 ? ' 等' : ''}${locked ? '，已预约项目按计划前往。' : '，可查看室内备选或跳过该站点。'}`
    }
  }
  const riskStops = rainAffectedStops.value
  if (riskStops.length) {
    return {
      tone: 'warn',
      icon: 'rain',
      title: '当日部分户外行程有降雨风险',
      text: `${riskStops.map((s) => s.name).join('、')} 落在降雨窗口内，请留意行程调整建议。`
    }
  }
  if (props.analysis.baseline.stops.some(stop => stop.rain_missing)) {
    return { tone: 'pending', icon: 'cloud', title: '部分游览时段缺少降雨预报', text: '这些时段暂无逐小时降雨预报。' }
  }
  const peak = peakRainProbability.value
  return {
    tone: 'ok',
    icon: 'sun',
    title: '当日无降雨影响',
    text: peak != null ? `户外行程时段未触发降雨提醒，全天最高降雨概率约 ${peak}%。` : '户外行程时段未触发降雨提醒。'
  }
})

function barHeight(prob: number): string {
  return `${Math.max(4, Math.round(prob * 0.42))}px`
}

function slotTitle(slot: HourlySlot): string {
  if (slot.probability == null) return `${slot.start_time}–${slot.end_time} 降雨概率缺测`
  const temp = slot.temperature != null ? `，${slot.temperature}°C` : ''
  return `${slot.start_time}–${slot.end_time} 降雨概率 ${slot.probability}%，${slot.weather_text}${temp}`
}

const thresholdHint = computed(() => {
  const rainAlert = rainAlerts.value[0]
  if (rainAlert) {
    return `活动时段与降雨窗口重叠且概率不低于 ${props.threshold}% 时提醒，仅影响户外项目；当前 ${rainAlert.stop_name} 已触发。`
  }
  return `当前阈值 ${props.threshold}%，活动时段内没有达到该阈值的户外降雨窗口，不触发降雨提醒。`
})

const plan = computed(() => props.analysis.baseline)
const planStops = computed(() => plan.value.stops)

const stopCount = computed(
  () => planStops.value.filter((s) => !s.is_start && s.kind !== 'hotel').length
)
const stayTotal = computed(() => planStops.value.reduce((sum, s) => sum + (s.stay_minutes || 0), 0))
const travelTotal = computed(() => {
  const total = plan.value.totals?.travel_minutes
  if (total != null) return total
  return props.analysis.baseline.legs.reduce((s, l) => s + (l.duration_minutes || 0), 0)
})
const walkDist = computed(() => plan.value.totals?.walking_distance_meters || 0)
const endTime = computed(() => {
  if (plan.value.end_time !== undefined) return plan.value.end_time || '—'
  const last = planStops.value[planStops.value.length - 1]
  return last?.depart || last?.arrive || '—'
})

const routeStops = computed(() =>
  planStops.value.map((s, idx) => {
    const isStart = idx === 0 && s.is_start
    const isFirstAttraction = idx === 0 && !s.is_start
    const isHotel = s.kind === 'hotel'
    let timeText = ''
    if (isStart) timeText = `${s.arrive || '--:--'} 出发`
    else if (isHotel) timeText = `${s.arrive || '--:--'} 入住`
    else if (isFirstAttraction) timeText = `${s.arrive || '--:--'} 开始 · 停留 ${s.stay_minutes || 0} 分钟`
    else timeText = `${s.arrive || '--:--'} 到达 · 停留 ${s.stay_minutes || 0} 分钟`
    return {
      id: s.id || `stop-${idx}`,
      name: s.name,
      timeText,
      tag: isStart || isFirstAttraction ? '起点' : isHotel ? '住宿' : s.category || '景点',
      tone: isHotel ? 'stay' : isStart || isFirstAttraction ? 'start' : 'sight'
    }
  })
)

const mealTypeLabels: Record<string, string> = {
  breakfast: '早餐',
  lunch: '午餐',
  dinner: '晚餐',
  snack: '小食'
}

const mealSchedules = computed(() => {
  const mealsByType: Record<string, DayPlan['meals'][number]> = {}
  props.day.meals?.forEach((m) => {
    if (m?.type && !mealsByType[m.type]) mealsByType[m.type] = m
  })
  const breaks = plan.value.meal_breaks ?? []
  if (breaks.length) {
    return [...breaks]
      .sort((a, b) => (a.start_seconds ?? 0) - (b.start_seconds ?? 0))
      .map((b) => {
        const meal = mealsByType[b.type]
        return {
          key: `${b.type}-${b.start}`,
          label: mealTypeLabels[b.type] || b.label || b.type,
          name: meal?.name || `${mealTypeLabels[b.type] || b.type}推荐`,
          timeText: `${b.start}–${b.end}`,
          cost: meal?.estimated_cost ?? 0
        }
      })
  }
  return (props.day.meals || []).map((m, idx) => ({
    key: `${m.type}-${idx}`,
    label: mealTypeLabels[m.type] || m.type,
    name: m.name,
    timeText: '',
    cost: m.estimated_cost ?? 0
  }))
})

const dayCost = computed(() => {
  const tickets = (props.day.attractions || []).reduce((sum, a) => sum + (a.ticket_price || 0), 0)
  const meals = (props.day.meals || []).reduce((sum, m) => sum + (m.estimated_cost || 0), 0)
  const hotel = props.day.hotel?.estimated_cost
  const hotelVal = typeof hotel === 'number' ? hotel : null
  const total = tickets + meals + (hotelVal ?? 0)
  const ticketsPending = props.day.attractions.some(attraction => attraction.ticket_price == null)
  return { tickets, ticketsPending, meals, hotel: hotelVal, total }
})

function formatMinutes(mins: number): string {
  if (!mins) return '0 分钟'
  if (mins < 60) return `${Math.round(mins)} 分钟`
  const h = Math.floor(mins / 60)
  const m = Math.round(mins % 60)
  return m ? `${h} 小时 ${m} 分` : `${h} 小时`
}

function formatDistance(meters: number): string {
  if (!meters) return '0 米'
  if (meters >= 1000) return `${(meters / 1000).toFixed(1)} 公里`
  return `${Math.round(meters)} 米`
}

function onThresholdInput(event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  emit('update:threshold', value)
}
</script>

<style scoped>
.summary-pane {
  animation: pane-in var(--wl-dur) var(--wl-ease-out) both;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 2px 14px 18px;
}

.summary-pane .sum-card, .trip-pane .sum-card {
  animation: fade-up .34s var(--wl-ease-out) both;
}
.summary-pane .sum-card:nth-child(2),
.trip-pane .sum-card:nth-child(2) { animation-delay: .05s; }
.summary-pane .sum-card:nth-child(3),
.trip-pane .sum-card:nth-child(3) { animation-delay: .1s; }

.sum-card {
  padding: 14px 14px 13px;
  border-radius: 16px;
  background: linear-gradient(180deg, rgba(255, 255, 255, .9), rgba(255, 255, 255, .78));
  border: 1px solid rgba(255, 255, 255, .7);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .92), 0 1px 2px rgba(0, 0, 0, .04),
    0 8px 24px rgba(0, 0, 0, .05);
}

.sum-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 11px;
}

.sum-head-main {
  min-width: 0;
}

.sum-eyebrow {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: .02em;
  color: var(--wl-muted);
}

.sum-heading {
  margin-top: 2px;
  font-size: 16px;
  font-weight: 700;
  letter-spacing: -.015em;
  color: var(--wl-ink);
  line-height: 1.3;
}

.rain-pill {
  flex: none;
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}

.rain-pill.ok { background: var(--wl-ok-soft); color: var(--wl-ok); }
.rain-pill.warn { background: var(--wl-warn-soft); color: var(--wl-warn); }
.rain-pill.pending { background: var(--wl-fill); color: var(--wl-muted); }

/* 当日天气 */
.day-weather {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 11px 12px;
  border-radius: 14px;
  background: linear-gradient(150deg, rgba(0, 122, 255, .09), rgba(255, 255, 255, .55) 62%, rgba(255, 204, 102, .08));
  margin-bottom: 9px;
}

.dw-ic {
  width: 42px;
  height: 42px;
  flex: none;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: rgba(255, 255, 255, .78);
  color: var(--wl-blue-strong);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .95), 0 1px 3px rgba(0, 0, 0, .07);
}

.dw-ic.sun { color: #D99A54; }
.dw-ic.rain { color: var(--wl-blue-strong); }
.dw-ic.cloud { color: var(--wl-muted); }

.dw-main {
  min-width: 0;
  flex: 1;
}

.dw-temp-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}

.dw-temp {
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -.02em;
  color: var(--wl-ink);
  line-height: 1.2;
}

.dw-desc {
  font-size: 13px;
  font-weight: 600;
  color: var(--wl-text);
}

.dw-meta {
  margin-top: 2px;
  font-size: 11.5px;
  line-height: 1.45;
  color: var(--wl-muted);
}

.rain-hero {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 10px 12px;
  border-radius: 14px;
  background: var(--wl-surface-soft);
}

.rain-hero.ok { background: var(--wl-ok-soft); }
.rain-hero.warn { background: var(--wl-warn-soft); }
.rain-hero.pending { background: var(--wl-fill); }

.rain-hero-ic {
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: rgba(255, 255, 255, .72);
  color: var(--wl-warn);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .9), 0 1px 2px rgba(0, 0, 0, .06);
}

.rain-hero.ok .rain-hero-ic { color: var(--wl-ok); }
.rain-hero.pending .rain-hero-ic { color: var(--wl-muted); }

.rain-hero-main {
  min-width: 0;
}

.rain-hero-title {
  font-size: 12.5px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--wl-ink);
}

.rain-hero.warn .rain-hero-title { color: var(--wl-warn); }
.rain-hero.ok .rain-hero-title { color: var(--wl-ok); }

.rain-hero-text {
  margin-top: 1px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--wl-text);
}

.rain-stop-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 9px;
}

.rain-stop {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 0 4px;
  font-size: 12px;
  color: var(--wl-text);
}

.rain-stop-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--wl-orange);
  flex: none;
}

.rain-stop-name {
  font-weight: 600;
  color: var(--wl-ink);
}

.rain-stop-meta {
  margin-left: auto;
  color: var(--wl-muted);
  font-size: 11.5px;
  white-space: nowrap;
}

.wx-block {
  margin-top: 13px;
}

.wx-block-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-text);
}

.wx-ref {
  font-size: 11px;
  font-weight: 400;
  color: var(--wl-muted);
  white-space: nowrap;
}

.weather-state {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--wl-warn-soft);
  border: 1px solid var(--wl-warn-line);
  color: var(--wl-warn);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.5;
}

.wx-chart {
  display: flex;
  align-items: flex-end;
  gap: 2px;
  height: 108px;
  margin-top: 8px;
  padding: 4px 2px 0;
}

.wx-col {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  gap: 3px;
  height: 100%;
}

.wx-val {
  font-size: 8.5px;
  font-weight: 600;
  color: var(--wl-muted);
  line-height: 1.2;
  white-space: nowrap;
}

.wx-track {
  width: 100%;
  flex: 1;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  border-bottom: 1px solid var(--wl-line);
}

.wx-bar {
  width: 72%;
  min-height: 4px;
  border-radius: 3px 3px 0 0;
  background: #B8DCFF;
}

.wx-bar.hit {
  background: #E0A458;
}

.wx-missing {
  width: 72%;
  height: 20px;
  border: 1px dashed var(--wl-line-strong);
  border-radius: 3px;
  background: repeating-linear-gradient(135deg, #F8F9FA, #F8F9FA 3px, #EEF0F2 3px, #EEF0F2 6px);
  margin-bottom: 2px;
}

.wx-h {
  font-size: 9px;
  color: var(--wl-muted);
  line-height: 1.2;
}

.wx-control {
  margin-top: 10px;
}

.wx-control-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--wl-text);
}

.wx-control-top b {
  font-weight: 700;
  color: var(--wl-ink);
}

.wx-control input[type="range"] {
  width: 100%;
  margin: 8px 0 4px;
  accent-color: var(--wl-blue-strong);
  cursor: pointer;
}

.wx-hint {
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--wl-muted);
}

/* 行程概况 */
.day-pill {
  flex: none;
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
  background: var(--wl-blue-soft);
  color: var(--wl-blue-strong);
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 7px;
}

.stat-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 9px 9px 8px;
  border-radius: 12px;
  background: rgba(255, 255, 255, .68);
  border: 1px solid rgba(0, 0, 0, .04);
}

.stat-label {
  font-size: 10.5px;
  color: var(--wl-muted);
  white-space: nowrap;
}

.stat-val {
  font-size: 13px;
  font-weight: 700;
  color: var(--wl-ink);
  line-height: 1.3;
  white-space: nowrap;
}

.route-list {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
}

.route-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 7px 2px;
}

.route-idx {
  width: 22px;
  height: 22px;
  flex: none;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--wl-blue-soft);
  color: var(--wl-blue-strong);
  font-size: 11px;
  font-weight: 700;
}

.route-idx.first,
.route-idx.last { background: var(--wl-ok-soft); color: var(--wl-ok); }

.route-main {
  min-width: 0;
  flex: 1;
}

.route-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--wl-ink);
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.route-meta {
  margin-top: 1px;
  font-size: 11px;
  color: var(--wl-muted);
  line-height: 1.4;
}

.route-tag {
  flex: none;
  font-size: 10.5px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--wl-blue-soft);
  color: var(--wl-blue-strong);
  white-space: nowrap;
}

.route-tag.stay { background: var(--wl-ok-soft); color: var(--wl-ok); }
.route-tag.start { background: var(--wl-warn-soft); color: var(--wl-warn); }

/* 餐饮与住宿 */
.meal-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.meal-list + .stay-card,
.meal-list + .sum-empty {
  margin-top: 10px;
}

.meal-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px 10px;
  border-radius: 12px;
  background: rgba(255, 255, 255, .68);
  border: 1px solid rgba(0, 0, 0, .04);
}

.meal-badge {
  flex: none;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--wl-warn-soft);
  color: var(--wl-warn);
  font-size: 11px;
  font-weight: 700;
}

.meal-main {
  flex: 1;
  min-width: 0;
}

.meal-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--wl-ink);
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.meal-time {
  margin-top: 1px;
  font-size: 11px;
  color: var(--wl-muted);
}

.meal-cost {
  flex: none;
  font-size: 12px;
  font-weight: 700;
  color: var(--wl-ink);
}

.stay-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 11px;
  border: 1px solid rgba(0, 0, 0, .04);
  border-radius: 12px;
  background: rgba(255, 255, 255, .68);
}

.stay-thumb {
  width: 34px;
  height: 34px;
  flex: none;
  border-radius: 10px;
  background: var(--wl-warn-soft);
  color: var(--wl-warn);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.stay-main { min-width: 0; }

.stay-name {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--wl-ink);
  line-height: 1.4;
}

.stay-meta,
.stay-addr {
  margin-top: 1px;
  font-size: 11.5px;
  color: var(--wl-muted);
  line-height: 1.45;
}

.stay-meta .sep { margin: 0 3px; color: var(--wl-faint); }

/* 当日花费 */
.cost-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7px;
}

.cost-grid.no-stay {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.cost-cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 9px 4px;
  border-radius: 12px;
  background: rgba(255, 255, 255, .68);
  border: 1px solid rgba(0, 0, 0, .04);
}

.cost-cell span {
  font-size: 10.5px;
  color: var(--wl-muted);
}

.cost-cell b {
  font-size: 14px;
  font-weight: 700;
  color: var(--wl-ink);
}

.cost-note {
  margin: 8px 0 0;
  font-size: 10.5px;
  line-height: 1.55;
  color: var(--wl-faint);
}

.equip { display: none; }

@media (max-width: 420px) {
  .stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>