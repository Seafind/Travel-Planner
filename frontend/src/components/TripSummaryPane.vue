<template>
  <div class="trip-pane">
    <!-- 总览 -->
    <section class="sum-card trip-hero">
      <div class="th-main">
        <div class="sum-eyebrow">全程摘要</div>
        <div class="th-title">{{ trip.city }} · {{ dayCount }} 天行程</div>
        <div class="th-range num">{{ trip.start_date }} 至 {{ trip.end_date }}</div>
      </div>
      <div class="th-stats">
        <div class="th-stat">
          <b class="num">{{ dayCount }}</b>
          <span>天数</span>
        </div>
        <div class="th-stat">
          <b class="num">{{ attractionCount }}</b>
          <span>景点</span>
        </div>
        <div class="th-stat">
          <b class="num">{{ hotelNightCount }}</b>
          <span>住宿晚数</span>
        </div>
      </div>
    </section>

    <!-- 预算 -->
    <section class="sum-card">
      <div class="sum-head">
        <div class="sum-head-main">
          <div class="sum-eyebrow">{{ hasAdjustments ? '原计划预算' : '全程预算' }}</div>
          <div class="sum-heading">花费构成</div>
        </div>
        <span v-if="budget" class="day-pill num">日均 ¥{{ perDayBudget }}</span>
      </div>

      <template v-if="budget">
        <div class="budget-hero">
          <div class="budget-hero-top">
            <span class="budget-label">全程合计</span>
          </div>
          <div class="budget-total num">¥{{ budget.total.toLocaleString() }}</div>
          <div class="budget-bar" aria-hidden="true">
            <span
              v-for="item in budgetItems"
              :key="item.key"
              class="budget-seg"
              :style="{ width: `${item.share}%`, background: item.color }"
            />
          </div>
        </div>

        <div class="budget-grid">
          <div v-for="item in budgetItems" :key="item.key" class="budget-item">
            <span class="budget-dot" :style="{ background: item.color }" />
            <div class="budget-item-main">
              <div class="budget-item-label">{{ item.label }}</div>
              <div class="budget-item-val num">¥{{ item.value.toLocaleString() }}</div>
            </div>
            <span class="budget-share num">{{ item.share }}%</span>
          </div>
        </div>
      </template>
      <div v-else class="sum-empty">模型未返回全程预算明细</div>
    </section>

    <!-- 全程天气 -->
    <section class="sum-card">
      <div class="sum-head">
        <div class="sum-head-main">
          <div class="sum-eyebrow">全程天气</div>
        </div>
      </div>
      <div v-if="!weatherRows.length" class="sum-empty">所选日期暂无逐小时天气数据</div>
      <div v-else class="weather-rows">
        <div v-for="w in weatherRows" :key="w.date" class="weather-row">
          <span class="wr-date num">{{ monthDay(w.date) }}</span>
          <span class="wr-desc">{{ w.text }}</span>
          <span class="wr-temp num">{{ w.temp }}</span>
          <span v-if="w.wind" class="wr-wind">{{ w.wind }}</span>
        </div>
      </div>
    </section>

    <!-- 行程与住宿 -->
    <section class="sum-card">
      <div class="sum-head">
        <div class="sum-head-main">
          <div class="sum-eyebrow">行程安排</div>
        </div>
      </div>
      <div v-if="!trip.days.length" class="sum-empty">暂无行程数据</div>
      <div v-else class="date-rows">
        <div v-for="(d, index) in trip.days" :key="d.date" class="date-row">
          <div class="date-row-head">
            <span class="date-label num">{{ monthDay(d.date) }}</span>
            <span class="date-count">{{ d.attractions.length }} 处景点</span>
          </div>
          <div class="date-row-body">
            <span v-if="d.hotel?.name || index !== dayCount - 1" class="date-hotel">
              <AppIcon v-if="d.hotel?.name" name="bed" :size="13" />
              {{ d.hotel?.name || '当晚住宿未安排' }}
            </span>
            <span class="date-names">{{ d.attractions.map((a) => a.name).join('、') || '自由安排' }}</span>
          </div>
        </div>
      </div>

      <template v-if="allAttractions.length">
        <div class="chip-title">景点清单</div>
        <div class="chip-wrap">
          <span v-for="name in allAttractions" :key="name" class="trip-chip">{{ name }}</span>
        </div>
      </template>

      <template v-if="hotelRows.length">
        <div class="chip-title">住宿安排</div>
        <div class="hotel-rows">
          <div v-for="h in hotelRows" :key="h.name" class="hotel-row">
            <span class="hotel-ic"><AppIcon name="bed" :size="14" /></span>
            <div class="hotel-main">
              <div class="hotel-name">{{ h.name }}</div>
              <div class="hotel-meta">{{ h.meta }}</div>
            </div>
          </div>
        </div>
      </template>
    </section>

    <!-- 数据来源 -->
    <section v-if="analysis" class="sum-card sum-card-quiet">
      <div class="source-row">
        <span>高德路径规划 2.0（按出行偏好）</span>
        <b class="num">{{ routeTimes }}</b>
      </div>
      <div class="source-row">
        <span>Open-Meteo 逐小时预报</span>
        <b class="num">{{ analysis.weather.updated_at || '--:--' }} 更新</b>
      </div>
      <div class="source-row">
        <span>本次请求统计</span>
        <b class="num">{{ counts.route_requests }} 路段 · {{ counts.nearby_requests }} 周边 · {{ counts.detail_requests }} 详情</b>
      </div>
      <p class="sum-note">
        预算为模型按人均衡估算，路线耗时来自接口估计值；当日降雨与路线以对应日期的实时核算为准。
      </p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import type { AnalyzeResponse, Budget, TripPlan } from '@/types'

const props = defineProps<{
  trip: TripPlan
  analysis?: AnalyzeResponse | null
  hasAdjustments?: boolean
}>()

const dayCount = computed(() => props.trip.days.length)
const budget = computed<Budget | null>(() => props.trip.budget ?? null)
const analysis = computed(() => props.analysis ?? null)
const counts = computed(() => analysis.value?.meta.query_counts ?? { route_requests: 0, nearby_requests: 0, detail_requests: 0 })

const perDayBudget = computed(() => (budget.value && dayCount.value ? Math.round(budget.value.total / dayCount.value) : 0))

const budgetItems = computed(() => {
  const b = budget.value
  if (!b) return []
  const total = b.total || 1
  const rows = [
    { key: 'attractions', label: '景点门票', value: b.total_attractions, color: '#4C8FE0' },
    { key: 'hotels', label: '酒店住宿', value: b.total_hotels, color: '#9B7EDB' },
    { key: 'meals', label: '餐饮', value: b.total_meals, color: '#D99A54' },
    { key: 'transport', label: '市内交通', value: b.total_transportation, color: '#3E9FAD' }
  ]
  return rows.map((r) => ({ ...r, share: Math.round((r.value / total) * 100) }))
})

const attractionCount = computed(() => props.trip.days.reduce((sum, d) => sum + d.attractions.length, 0))
const hotelNightCount = computed(
  () => props.trip.days.filter((d) => d.hotel?.name).length
)

const allAttractions = computed(() => {
  const seen = new Set<string>()
  const names: string[] = []
  props.trip.days.forEach((d) => {
    d.attractions.forEach((a) => {
      if (!seen.has(a.name)) {
        seen.add(a.name)
        names.push(a.name)
      }
    })
  })
  return names
})

const hotelRows = computed(() => {
  const seen = new Set<string>()
  const rows: Array<{ name: string; meta: string }> = []
  props.trip.days.forEach((d) => {
    const name = d.hotel?.name
    if (!name || seen.has(name)) return
    seen.add(name)
    const h = d.hotel!
    const metaParts = [h.type, h.price_range, h.rating ? `评分 ${h.rating}` : ''].filter(Boolean)
    rows.push({ name, meta: metaParts.join(' · ') || h.address || d.accommodation || '' })
  })
  return rows
})

const weatherRows = computed(() => props.trip.days.map(day => {
  const weather = props.trip.weather_info.find(item => item.date === day.date)
  if (!weather) return { date: day.date, text: '天气暂无', temp: '—', wind: '' }
  const text = weather.night_weather && weather.night_weather !== weather.day_weather
    ? `${weather.day_weather}转${weather.night_weather}` : weather.day_weather
  return {
    date: day.date,
    text: text || '天气暂无',
    temp: weather.day_temp != null && weather.night_temp != null ? `${weather.night_temp}° ~ ${weather.day_temp}°` : '—',
    wind: weather.source || [weather.wind_direction, weather.wind_power].filter(Boolean).join(' ')
  }
}))

const routeTimes = computed(() => {
  const times = (props.analysis?.baseline.legs ?? []).map((l) => l.query_time).filter(Boolean) as string[]
  if (!times.length) return '未查询'
  const sorted = [...times].sort()
  if (sorted.length === 1) return sorted[0]
  return `${sorted[0].slice(0, 5)}–${sorted[sorted.length - 1].slice(0, 5)}`
})

function monthDay(date: string): string {
  const parts = (date || '').split('-')
  if (parts.length < 3) return date
  return `${Number(parts[1])}月${Number(parts[2])}日`
}

</script>

<style scoped>
.trip-pane {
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

.sum-card-quiet {
  padding-bottom: 13px;
  background: rgba(255, 255, 255, .55);
  box-shadow: none;
}

.trip-hero {
  background: linear-gradient(150deg, rgba(0, 122, 255, .12), rgba(255, 255, 255, .72) 58%, rgba(155, 126, 219, .1));
}

.th-main {
  min-width: 0;
}

.sum-eyebrow {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: .02em;
  color: var(--wl-muted);
}

.th-title {
  margin-top: 3px;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -.02em;
  color: var(--wl-ink);
  line-height: 1.3;
}

.th-range {
  margin-top: 3px;
  font-size: 12px;
  color: var(--wl-muted);
}

.th-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-top: 13px;
}

.th-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 9px 4px;
  border-radius: 13px;
  background: rgba(255, 255, 255, .68);
  border: 1px solid rgba(255, 255, 255, .7);
}

.th-stat b {
  font-size: 19px;
  font-weight: 700;
  color: var(--wl-ink);
  line-height: 1.2;
}

.th-stat span {
  font-size: 11px;
  color: var(--wl-muted);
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

.sum-heading {
  margin-top: 2px;
  font-size: 16px;
  font-weight: 700;
  letter-spacing: -.015em;
  color: var(--wl-ink);
  line-height: 1.3;
}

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

/* 预算 */
.budget-hero {
  padding: 13px 14px 14px;
  border-radius: 16px;
  background: linear-gradient(160deg, rgba(0, 122, 255, .1), rgba(0, 122, 255, .03) 58%, rgba(155, 126, 219, .07));
}

.budget-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-text);
}

.budget-total {
  margin-top: 2px;
  font-size: 32px;
  font-weight: 700;
  letter-spacing: -.03em;
  line-height: 1.15;
  color: var(--wl-ink);
}

.budget-bar {
  display: flex;
  gap: 2px;
  height: 7px;
  margin-top: 12px;
  border-radius: 999px;
  overflow: hidden;
  background: rgba(0, 0, 0, .04);
}

.budget-seg {
  display: block;
  height: 100%;
  min-width: 3px;
}

.budget-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-top: 11px;
}

.budget-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 10px;
  border-radius: 12px;
  background: rgba(255, 255, 255, .72);
  border: 1px solid rgba(0, 0, 0, .04);
}

.budget-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex: none;
}

.budget-item-main {
  min-width: 0;
  flex: 1;
}

.budget-item-label {
  font-size: 11px;
  color: var(--wl-muted);
  line-height: 1.3;
}

.budget-item-val {
  margin-top: 1px;
  font-size: 14px;
  font-weight: 700;
  color: var(--wl-ink);
  line-height: 1.3;
}

.budget-share {
  flex: none;
  font-size: 11px;
  font-weight: 600;
  color: var(--wl-faint);
}

/* 天气 */
.weather-rows {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.weather-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 12px;
  background: rgba(255, 255, 255, .68);
  border: 1px solid rgba(0, 0, 0, .04);
  font-size: 12px;
}

.wr-date {
  flex: none;
  min-width: 58px;
  font-weight: 600;
  color: var(--wl-ink);
}

.wr-desc {
  flex: 1;
  min-width: 0;
  color: var(--wl-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.wr-temp {
  flex: none;
  font-weight: 600;
  color: var(--wl-ink);
}

.wr-wind {
  flex: none;
  font-size: 11px;
  color: var(--wl-muted);
}

/* 行程安排 */
.date-rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.date-row {
  padding: 9px 11px;
  border-radius: 13px;
  background: rgba(255, 255, 255, .68);
  border: 1px solid rgba(0, 0, 0, .04);
}

.date-row-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.date-label {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--wl-ink);
}

.date-count {
  font-size: 11px;
  color: var(--wl-muted);
}

.date-row-body {
  margin-top: 3px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.date-hotel {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--wl-text);
}

.date-names {
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--wl-muted);
}

.chip-title {
  margin-top: 13px;
  margin-bottom: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-text);
}

.chip-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.trip-chip {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 10px;
  border-radius: 999px;
  background: var(--wl-blue-soft);
  color: var(--wl-blue-strong);
  font-size: 11.5px;
  font-weight: 600;
}

.hotel-rows {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.hotel-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px 10px;
  border-radius: 12px;
  background: rgba(255, 255, 255, .68);
  border: 1px solid rgba(0, 0, 0, .04);
}

.hotel-ic {
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: 9px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--wl-warn-soft);
  color: var(--wl-warn);
}

.hotel-main {
  min-width: 0;
}

.hotel-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--wl-ink);
  line-height: 1.4;
}

.hotel-meta {
  margin-top: 1px;
  font-size: 11px;
  color: var(--wl-muted);
  line-height: 1.4;
}

.source-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 3px 0;
  font-size: 11.5px;
  color: var(--wl-muted);
}

.source-row b {
  font-weight: 600;
  color: var(--wl-text);
  text-align: right;
}

.sum-note {
  margin-top: 8px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--wl-muted);
}

@media (max-width: 420px) {
  .budget-total { font-size: 28px; }
  .budget-grid { grid-template-columns: 1fr; }
  .wr-wind { display: none; }
}
</style>
