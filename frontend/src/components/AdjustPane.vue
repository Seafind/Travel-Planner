<template>
  <div class="adjust-pane">
    <!-- 已应用方案：状态 + 对照合并展示 -->
    <template v-if="applied">
      <div class="state-card ok">
        <div class="state-title">
          <AppIcon name="check" :size="17" :stroke-width="2.2" />
          <span>{{ appliedTitle }}</span>
        </div>
        <div class="state-text">{{ appliedText }}</div>
        <div class="metric-row">
          <div class="metric">
            <span>{{ appliedKind === 'drop' ? '后续到达' : '预计到达预约站' }}</span>
            <b class="num">{{ appliedMetricArrival }}</b>
          </div>
          <div class="metric">
            <span>{{ appliedKind === 'drop' ? '行程调整' : '预约余量' }}</span>
            <b
              v-if="appliedKind === 'drop'"
              class="num"
            >已释放</b>
            <b v-else-if="appliedReservation?.status === 'ok'" class="ok num">+{{ appliedReservation.slack_minutes }} 分钟</b>
            <b v-else-if="appliedReservation?.status === 'late'" class="bad num">−{{ appliedReservation.late_minutes }} 分钟</b>
            <b v-else class="num">—</b>
          </div>
          <div class="metric">
            <span>{{ appliedKind === 'drop' ? '移除预约站' : appliedKind === 'skip' ? '跳过地点' : '替换地点' }}</span>
            <b>1 处</b>
          </div>
        </div>
      </div>

      <ComparePane
        :applied="true"
        :baseline="analysis.baseline"
        :applied-plan="appliedPlan"
        :applied-kind="appliedKind"
        :applied-candidate="appliedCandidate"
        :affected-stop-id="appliedStopId || analysis.affected_stop_id || undefined"
        :alerts="analysis.alerts"
        @view-route="$emit('view-route')"
        @restore="$emit('restore')"
      />

      <p class="adj-note">
        天气影响只重排受影响的户外站点；预约景点保持锁定，也可在下方恢复原计划后选择移除预约站。
      </p>
    </template>

    <div v-if="applied" class="adj-continue-head">
      <strong>继续调整 · 建议调整</strong>
      <span>基于当前行程重新核算；应用新方案后会继续更新建议。</span>
    </div>
    <div v-if="adjustableStops.length" class="target-picker">
      <div class="adj-label">选择要调整的景点</div>
      <div class="target-chips" role="tablist" aria-label="选择要调整的景点">
        <button
          v-for="s in adjustableStops"
          :key="s.id"
          type="button"
          class="target-chip"
          :class="{ on: activeTargetId === s.id, rain: s.hasRain, locked: s.reserved }"
          role="tab"
          :aria-selected="activeTargetId === s.id"
          :disabled="applying"
          @click="$emit('select-target', s.id)"
        >
          <AppIcon v-if="s.hasRain" name="rain" :size="12" />
          <AppIcon v-else-if="s.reserved" name="lock" :size="12" />
          <span>{{ s.name }}</span>
        </button>
      </div>
      <div class="target-hint">
        <template v-if="activeTargetReserved">
          「{{ activeTarget?.name }}」已预约。替换或移除只更新本行程，场馆预约请自行处理。
        </template>
        <template v-else-if="activeTarget?.hasRain">
          系统已主动为受降雨影响的「{{ activeTarget?.name }}」准备室内备选，也可切换其他景点调整。
        </template>
        <template v-else>
          点任一景点查看周边备选或跳过；受降雨影响的优先给室内备选。
        </template>
      </div>
    </div>

    <div class="adj-content">
      <div
        v-if="!source && suggestionsLoading"
        class="adj-local-skeleton"
        role="status"
        aria-label="正在核算建议调整"
      >
        <div class="skeleton-pane" aria-hidden="true">
          <div class="skeleton sk-next" />
          <div class="skeleton sk-line" />
          <div v-for="i in 5" :key="i" class="sk-row">
            <div class="skeleton sk-time" />
            <div class="skeleton sk-pin" />
            <div class="skeleton sk-card" />
          </div>
        </div>
      </div>
      <div v-else-if="!source" class="state-card loading-card">
        建议调整暂时不可用，已应用行程仍可查看或恢复原计划。
      </div>
      <template v-else>
      <div v-if="reportedAlerts.length" class="adj-head">
        <div class="adj-title">{{ headTitle }}</div>
        <div class="adj-sub">{{ headSub }}</div>
        <div class="alert-pills">
          <span
            v-for="alert in reportedAlerts"
            :key="`${alert.type}-${alert.stop_id}-${alert.locked ? 'locked' : 'open'}`"
            class="alert-pill"
            :class="{ locked: alert.locked }"
          >
            <AppIcon :name="alert.type === 'rain' ? 'rain' : 'clock'" :size="13" />
            {{ alert.title }}<template v-if="alert.locked"> · 已预约照常前往</template>
          </span>
        </div>
      </div>

      <div v-else class="state-card ok">
        <div class="state-title">
          <AppIcon name="check" :size="17" :stroke-width="2.2" />
          <span>{{ verifiedLegs === source.baseline.legs.length ? '路线已核验，可按需替换景点' : '有路段未核对，可预览替换方案' }}</span>
        </div>
        <div class="state-text">{{ calmText }}</div>
        <div class="metric-row">
          <div class="metric">
            <span>已核验路段</span>
            <b class="num">{{ verifiedLegs }} / {{ source.baseline.legs.length }}</b>
          </div>
          <div class="metric">
            <span>降雨阈值</span>
            <b class="num">{{ source.threshold }}%</b>
          </div>
          <div class="metric">
            <span>预约余量</span>
            <b v-if="reservation?.status === 'ok'" class="ok num">+{{ reservation.slack_minutes }} 分钟</b>
            <b v-else class="num">无</b>
          </div>
        </div>
      </div>

      <p v-if="source.meta.nearby_error" class="empty-note">{{ source.meta.nearby_error }}</p>
      <p v-else-if="!source.candidates.length && !activeTargetReserved && activeTarget" class="empty-note">
        附近暂未检索到合适的备选。
      </p>

      <template v-if="options.length">
        <div class="adj-label">{{ optionsLabel }}</div>
        <div class="cand-list" role="radiogroup" aria-label="可选方案">
          <div
            v-for="cand in source.candidates"
            :key="cand.id"
            class="cand-card"
            :class="{ sel: selectedOptionId === cand.id, muted: cand.status !== 'ok' }"
            role="radio"
            :aria-checked="selectedOptionId === cand.id"
            tabindex="0"
            @click="$emit('select-option', cand.id)"
            @keydown.enter.prevent="$emit('select-option', cand.id)"
            @keydown.space.prevent="$emit('select-option', cand.id)"
          >
            <div class="cand-head">
              <span class="radio" />
              <div class="cand-name">
                <span class="cand-title">{{ cand.name }}</span>
                <span class="tag tag-muted">{{ cand.releases_reservation ? '移除预约后替换' : cand.category }}</span>
              </div>
              <span class="cand-status">
                <span class="badge" :class="badgeClass(cand.status)">{{ cand.badge }}</span>
              </span>
            </div>
            <div class="cand-meta">{{ cand.meta }}</div>
            <div class="cand-result" :class="cand.status === 'ok' ? 'ok' : cand.status === 'reject' ? 'warn' : 'muted'">
              {{ cand.reason }}
            </div>
          </div>

          <div
            v-if="source.skip"
            class="cand-card"
            :class="{ sel: selectedOptionId === 'skip', muted: source.skip.status !== 'ok' }"
            role="radio"
            :aria-checked="selectedOptionId === 'skip'"
            tabindex="0"
            @click="$emit('select-option', 'skip')"
            @keydown.enter.prevent="$emit('select-option', 'skip')"
            @keydown.space.prevent="$emit('select-option', 'skip')"
          >
            <div class="cand-head">
              <span class="radio" />
              <div class="cand-name">
                <span class="cand-title">{{ source.skip.label }}</span>
              </div>
              <span class="cand-status">
                <span class="badge" :class="badgeClass(source.skip.status)">{{ source.skip.badge }}</span>
              </span>
            </div>
            <div class="cand-meta">{{ source.skip.meta }}</div>
            <div
              class="cand-result"
              :class="source.skip.status === 'ok' ? 'ok' : source.skip.status === 'reject' ? 'warn' : 'muted'"
            >
              {{ source.skip.reason }}
            </div>
          </div>

          <div
            v-if="source.reservation_skip"
            class="cand-card"
            :class="{
              sel: selectedOptionId === 'drop-reservation',
              muted: source.reservation_skip.status !== 'ok'
            }"
            role="radio"
            :aria-checked="selectedOptionId === 'drop-reservation'"
            tabindex="0"
            @click="$emit('select-option', 'drop-reservation')"
            @keydown.enter.prevent="$emit('select-option', 'drop-reservation')"
            @keydown.space.prevent="$emit('select-option', 'drop-reservation')"
          >
            <div class="cand-head">
              <span class="radio" />
              <div class="cand-name">
                <span class="cand-title">{{ source.reservation_skip.label }}</span>
                <span class="tag tag-muted">预约景点</span>
              </div>
              <span class="cand-status">
                <span class="badge" :class="badgeClass(source.reservation_skip.status)">
                  {{ source.reservation_skip.badge }}
                </span>
              </span>
            </div>
            <div class="cand-meta">{{ source.reservation_skip.meta }}</div>
            <div
              class="cand-result"
              :class="
                source.reservation_skip.status === 'ok'
                  ? 'ok'
                  : source.reservation_skip.status === 'reject'
                    ? 'warn'
                    : 'muted'
              "
            >
              {{ source.reservation_skip.reason }}
            </div>
          </div>
        </div>


        <div class="adj-actions">
          <button
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="!canApply || applying"
            @click="$emit('apply', selectedOptionId)"
          >
            {{ applying ? '正在应用…' : applyButtonText }}
          </button>
          <button type="button" class="btn-text" @click="$emit('keep')">沿用原计划</button>
        </div>
      </template>

      <template v-else-if="reportedAlerts.length">
        <div class="state-card warn">
          <div class="state-title">
            <AppIcon name="alert" :size="17" />
            <span>当前提示没有可替换的户外站点</span>
          </div>
          <div class="state-text">{{ noOptionText }}</div>
        </div>
        <div class="adj-actions">
          <button type="button" class="btn btn-secondary btn-sm" @click="$emit('go-back-home')">返回修改出发条件</button>
          <button type="button" class="btn-text" @click="$emit('keep')">沿用原计划</button>
        </div>
      </template>

      <p v-if="reportedAlerts.length || options.length" class="adj-note">
        本次核算：路段查询 {{ counts.route_requests }} 次，复用 {{ counts.route_cache_hits }} 次；周边搜索
        {{ counts.nearby_requests }} 次；POI 详情 {{ counts.detail_requests }} 次。
        公共交通/打车/自驾等路线耗时为高德路径规划估计值，到达时刻按 {{ source.start_time }} 起算。
      </p>
      </template>
      <div
        v-if="source && suggestionsLoading"
        class="adj-content-mask"
        role="status"
        aria-label="正在核算建议调整"
      >
        <div class="skeleton-pane" aria-hidden="true">
          <div class="skeleton sk-next" />
          <div class="skeleton sk-line" />
          <div v-for="i in 5" :key="i" class="sk-row">
            <div class="skeleton sk-time" />
            <div class="skeleton sk-pin" />
            <div class="skeleton sk-card" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import ComparePane from '@/components/ComparePane.vue'
import type { AnalyzeResponse, CandidateItem, PlanResult } from '@/types'

const props = withDefaults(
  defineProps<{
    analysis: AnalyzeResponse
    selectedOptionId?: string | null
    applied?: boolean
    appliedKind?: 'candidate' | 'skip' | 'drop' | null
    appliedAuto?: boolean
    appliedStopId?: string | null
    appliedPlan?: PlanResult | null
    appliedCandidate?: CandidateItem | null
    radiusMeters?: number
    targetStopId?: string | null
    suggestionsAnalysis?: AnalyzeResponse | null
    suggestionsLoading?: boolean
    applying?: boolean
  }>(),
  {
    selectedOptionId: null,
    applied: false,
    appliedKind: null,
    appliedAuto: false,
    appliedStopId: null,
    appliedPlan: null,
    appliedCandidate: null,
    radiusMeters: 800,
    targetStopId: null,
    suggestionsAnalysis: null,
    suggestionsLoading: false
  }
)

defineEmits<{
  (e: 'select-option', id: string): void
  (e: 'apply', id: string | null): void
  (e: 'restore'): void
  (e: 'keep'): void
  (e: 'view-route'): void
  (e: 'go-back-home'): void
  (e: 'select-target', id: string): void
}>()

const source = computed(() => props.suggestionsAnalysis)

const reportedAlerts = computed(() =>
  (source.value?.alerts ?? []).filter((a) => a.type === 'rain' || a.type === 'reservation')
)
const actionableAlerts = computed(() =>
  reportedAlerts.value.filter((a) => (a.type === 'rain' && !a.locked) || a.type === 'reservation')
)

const options = computed(() => {
  const current = source.value
  const list: Array<{ id: string; status: string }> = (current?.candidates ?? []).map((c) => ({
    id: c.id,
    status: c.status
  }))
  if (current?.skip) list.push({ id: 'skip', status: current.skip.status })
  if (current?.reservation_skip) {
    list.push({ id: 'drop-reservation', status: current.reservation_skip.status })
  }
  return list
})

const canApply = computed(() => options.value.some((o) => o.id === props.selectedOptionId && o.status === 'ok'))

const applyButtonText = computed(() => {
  if (props.selectedOptionId === 'drop-reservation') return '从行程移除预约站'
  if (source.value?.candidates.some(candidate => candidate.id === props.selectedOptionId && candidate.releases_reservation)) return '移除预约并替换'
  return '应用此方案'
})

const adjustableStops = computed(() => {
  const current = source.value
  const baseline = current?.baseline ?? props.appliedPlan ?? props.analysis.baseline
  const rainIds = new Set(
    (current?.alerts ?? []).filter((a) => a.type === 'rain').map((a) => a.stop_id)
  )
  return baseline.stops
    .filter((s) => s.kind !== 'hotel' && !s.is_start && s.kind !== 'start')
    .map((s) => ({
      id: s.id,
      name: s.name,
      hasRain: !!s.rain_hit || rainIds.has(s.id),
      reserved: !!s.reservation
    }))
})

const activeTargetId = computed(
  () => props.targetStopId || source.value?.affected_stop_id || adjustableStops.value[0]?.id || null
)
const activeTarget = computed(
  () => adjustableStops.value.find((s) => s.id === activeTargetId.value) || null
)
const activeTargetReserved = computed(() => !!activeTarget.value?.reserved)

const optionsLabel = computed(() => {
  const current = source.value
  const mode = current?.meta?.replacement_mode
  const name = affectedName.value
  if (current?.candidates?.length) {
    if (mode === 'release-reservation') return `移除行程预约后替换 · ${name}`
    if (mode === 'rain') return `室内备选 · 针对${name}按可达性与绕行排序`
    if (mode === 'prepared-indoor') return `预备室内方案 · 可替换${name}`
    return `周边备选 · 可替换${name}`
  }
  if (current?.reservation_skip) return '预约景点选项'
  return '可选处理方式'
})

const headTitle = computed(() => {
  if (actionableAlerts.value.length > 0) return `检测到 ${actionableAlerts.value.length} 项需要处理`
  if (reportedAlerts.value.some((a) => a.locked)) return '预约景点提示'
  return '行程提示'
})

const headSub = computed(() => {
  if (actionableAlerts.value.length > 0) {
    return '下雨影响的景点会优先给出室内备选，也可切换任意景点调整；预约景点保持锁定，如不去可选择移除预约站'
  }
  return '预约景点下雨仍按预约前往；如改变主意，可在下方选择移除预约站'
})

const affectedName = computed(() => {
  const current = source.value
  const id = current?.affected_stop_id
  return current?.baseline.stops.find((s) => s.id === id)?.name || '当前景点'
})

const reservation = computed(() => source.value?.baseline.reservation ?? null)
const verifiedLegs = computed(
  () => source.value?.baseline.legs.filter((l) => l.status === 'verified').length ?? 0
)
const counts = computed(
  () =>
    source.value?.meta.query_counts ?? {
      route_requests: 0,
      route_cache_hits: 0,
      nearby_requests: 0,
      detail_requests: 0
    }
)

const calmText = computed(() => {
  const current = source.value
  if (!current) return ''
  const rainAlerts = current.alerts.filter((a) => a.type === 'rain')
  if (rainAlerts.length === 0) {
    return `按当前路线与出发时间，活动时段内没有达到 ${current.threshold}% 阈值的户外降雨窗口。下方是${affectedName.value}附近的室内备选，不应用即保持原计划。`
  }
  if (reservation.value?.status === 'ok') {
    return '路线与预约均可按时完成，不需要替换景点。'
  }
  return '所有路线与预约均已核对。'
})

const noOptionText = computed(() => {
  const types = new Set(actionableAlerts.value.map((a) => a.type))
  if (types.has('reservation') && !types.has('rain')) {
    return '当前预约冲突来自路程时间与预约时刻的差距，没有户外站点可替换。可在首页提前出发、缩短停留或调整预约后重新核算。'
  }
  return '当前受影响站点周边没有可用于替换的室内候选，可返回首页调整出发时间或预约条件。'
})

const appliedPlanData = computed<PlanResult | null>(() => props.appliedPlan)
const appliedReservation = computed(() => {
  if (appliedPlanData.value?.reservation) return appliedPlanData.value.reservation
  return props.appliedCandidate?.plan.reservation ?? null
})

const appliedStopName = computed(() => {
  const base = props.analysis.baseline
  const id = props.appliedStopId || props.analysis.affected_stop_id
  return base.stops.find((s) => s.id === id)?.name || '受影响站点'
})

const appliedMetricArrival = computed(() => {
  if (props.appliedKind === 'drop' && appliedPlanData.value) {
    const base = props.analysis.baseline
    const idx = base.stops.findIndex((s) => s.id === (props.appliedStopId || props.analysis.affected_stop_id))
    const nextStop = idx >= 0 ? appliedPlanData.value.stops[idx] : appliedPlanData.value.stops[1]
    return nextStop?.arrive || '—'
  }
  return appliedReservation.value?.arrive || '—'
})

const appliedTitle = computed(() => {
  if (props.appliedKind === 'drop') return '已移除预约站'
  if (props.appliedKind === 'skip') {
    return props.appliedAuto ? '已按当日天气跳过 1 处' : '已应用跳过方案'
  }
  if (props.appliedAuto) return '已按当日天气替换 1 处'
  if (props.appliedCandidate) return `已应用替换方案 · ${props.appliedCandidate.name}`
  return '已应用调整方案'
})

const appliedText = computed(() => {
  const targetName = appliedStopName.value
  const res = props.analysis.baseline.reservation
  const resText = res ? `，${res.stop_name}的 ${res.reserved_time} 预约保持锁定` : ''
  if (props.appliedKind === 'drop') {
    return `已取消${targetName}的预约，后续路线按剩余行程重新核算。`
  }
  if (props.appliedKind === 'skip') {
    return `${targetName}已跳过${resText}。地图与时间轴已切换为新路线。`
  }
  if (props.appliedCandidate) {
    return `${props.appliedAuto ? '按当日天气预报，' : ''}${targetName}已替换为${props.appliedCandidate.name}（${props.appliedCandidate.category}）${resText}。地图与时间轴已切换为新路线。`
  }
  return ''
})

function badgeClass(status: string): string {
  if (status === 'ok') return 'badge-ok'
  if (status === 'reject') return 'badge-warn'
  return 'badge-neutral'
}
</script>

<style scoped>
.adjust-pane {
  padding: 12px 14px 18px;
  animation: pane-in var(--wl-dur) var(--wl-ease-out) both;
}

.cand-card {
  animation: fade-up .28s var(--wl-ease-out) both;
}
.cand-card:nth-child(2) { animation-delay: .035s; }
.cand-card:nth-child(3) { animation-delay: .07s; }
.cand-card:nth-child(4) { animation-delay: .105s; }
.adj-local-skeleton,
.adj-content-mask {
  animation: fade-in .2s var(--wl-ease) both;
}

.adj-content {
  position: relative;
}

.adj-local-skeleton,
.adj-content-mask {
  background: rgba(249, 249, 251, .97);
}

.adj-content-mask {
  position: absolute;
  inset: 0;
  z-index: 2;
  overflow: hidden;
}

.skeleton-pane {
  padding: 4px 0;
}

.sk-next {
  height: 92px;
  border-radius: 12px;
  margin-bottom: 14px;
}

.sk-line {
  width: 42%;
  height: 18px;
  margin-bottom: 12px;
}

.sk-row {
  display: grid;
  grid-template-columns: 42px 26px minmax(0, 1fr);
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
}

.sk-time { height: 14px; }
.sk-pin { width: 22px; height: 22px; border-radius: 50%; }
.sk-card { height: 68px; border-radius: 12px; }

.adj-head {
  padding: 4px 0 10px;
}

.adj-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--wl-ink);
}

.adj-sub {
  margin-top: 2px;
  font-size: 12px;
  color: var(--wl-muted);
}

.alert-pills {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.alert-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 26px;
  padding: 4px 9px;
  border-radius: 8px;
  background: var(--wl-warn-soft);
  border: 1px solid var(--wl-warn-line);
  color: var(--wl-warn);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.35;
}

.alert-pill.locked {
  background: var(--wl-surface-soft);
  border-color: var(--wl-line);
  color: var(--wl-text);
}

.adj-label {
  padding: 10px 0 8px;
  font-size: 12px;
  font-weight: 700;
  color: var(--wl-muted);
}

.cand-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cand-card {
  padding: 12px 14px;
  border-radius: 12px;
  border: 1px solid var(--wl-line);
  background: #fff;
  cursor: pointer;
  transition: border-color .15s var(--wl-ease), background .15s var(--wl-ease), box-shadow .15s var(--wl-ease);
}

.cand-card:hover {
  border-color: var(--wl-line-strong);
  box-shadow: var(--wl-shadow-1);
}

.cand-card.sel {
  border-color: var(--wl-indigo);
  background: var(--wl-indigo-soft);
}

.cand-card.muted {
  background: var(--wl-surface-softer);
}

.cand-card.muted.sel {
  background: var(--wl-indigo-soft);
}

.cand-head {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.radio {
  width: 15px;
  height: 15px;
  margin-top: 2px;
  border-radius: 50%;
  border: 1.5px solid var(--wl-line-strong);
  background: #fff;
  flex: none;
  position: relative;
}

.cand-card.sel .radio {
  border-color: var(--wl-indigo);
}

.cand-card.sel .radio::after {
  content: "";
  position: absolute;
  inset: 2.5px;
  border-radius: 50%;
  background: var(--wl-indigo);
}

.cand-name {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.cand-title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--wl-ink);
}

.cand-status {
  flex: none;
}

.cand-meta {
  margin-top: 5px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--wl-muted);
}

.cand-result {
  margin-top: 4px;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.45;
}

.cand-result.ok { color: var(--wl-ok); }
.cand-result.warn { color: var(--wl-warn); }
.cand-result.muted { color: var(--wl-muted); }

.empty-note {
  margin-top: 8px;
  padding: 9px 11px;
  border-radius: 10px;
  background: var(--wl-surface-soft);
  color: var(--wl-muted);
  font-size: 12px;
  line-height: 1.5;
}

.adj-actions {
  margin-top: 14px;
  display: flex;
  align-items: center;
  gap: 12px;
}

.adj-note {
  margin-top: 16px;
  padding-top: 0;
  font-size: 12px;
  line-height: 1.55;
  color: var(--wl-muted);
}

.state-card {
  margin-top: 12px;
  padding: 14px;
  border-radius: 16px;
  border: 1px solid var(--wl-line);
  background: #fff;
}

.adjust-pane > .state-card:first-child {
  margin-top: 0;
}

.state-card.ok {
  background: var(--wl-ok-soft);
  border-color: var(--wl-ok-line);
}

.state-card.warn {
  background: var(--wl-warn-soft);
  border-color: var(--wl-warn-line);
}

.state-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 700;
  color: var(--wl-ink);
}

.state-card.ok .state-title { color: var(--wl-ok); }
.state-card.warn .state-title { color: var(--wl-warn); }

.state-text {
  margin-top: 6px;
  font-size: 13px;
  line-height: 1.55;
  color: var(--wl-text);
}

.metric-row {
  margin-top: 16px;
  padding-top: 0;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.metric {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.metric span {
  font-size: 11px;
  color: var(--wl-muted);
  line-height: 1.35;
}

.metric b {
  font-size: 14px;
  font-weight: 700;
  color: var(--wl-ink);
  white-space: nowrap;
}

.metric b.ok { color: var(--wl-ok); }
.metric b.bad { color: var(--wl-danger); }

/* 调整对象选择 */
.target-picker {
  margin-bottom: 12px;
}

.target-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 2px 0 4px;
}

.target-chip {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 30px;
  padding: 0 11px;
  border-radius: 999px;
  border: 1px solid var(--wl-line);
  background: rgba(255, 255, 255, .78);
  color: var(--wl-text);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  transition: background .18s var(--wl-ease), color .18s var(--wl-ease), border-color .18s var(--wl-ease), box-shadow .18s var(--wl-ease);
}

.target-chip:hover { border-color: var(--wl-line-strong); color: var(--wl-ink); }

.target-chip.rain {
  border-color: var(--wl-warn-line);
  background: var(--wl-warn-soft);
  color: var(--wl-warn);
}

.target-chip.locked { opacity: .8; }

.target-chip.on {
  background: var(--wl-blue-strong);
  border-color: var(--wl-blue-strong);
  color: #fff;
  opacity: 1;
  box-shadow: 0 3px 10px rgba(0, 113, 227, .24);
}

.target-chip.rain.on {
  background: var(--wl-warn);
  border-color: var(--wl-warn);
  color: #fff;
  box-shadow: 0 3px 10px rgba(178, 80, 0, .22);
}

.target-hint {
  margin-top: 5px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--wl-muted);
}

.adj-continue-head {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--wl-line);
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.adj-continue-head strong { font-size: 13.5px; color: var(--wl-ink); }
.adj-continue-head span { font-size: 11.5px; line-height: 1.5; color: var(--wl-muted); }

.loading-card {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--wl-muted);
}

.spinner {
  width: 12px;
  height: 12px;
  border: 2px solid var(--wl-line-strong);
  border-top-color: var(--wl-blue-strong);
  border-radius: 50%;
  display: inline-block;
  flex: none;
  animation: adj-spin .7s linear infinite;
}

@keyframes adj-spin {
  to { transform: rotate(360deg); }
}
</style>
