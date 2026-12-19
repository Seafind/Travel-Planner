<template>
  <div class="result-map">
    <div ref="mapEl" class="map-canvas" :class="{ hidden: fallback || loading }" />

    <div v-if="loading" class="map-state">
      <div class="map-state-card">
        <span class="spinner" />
        <span>正在加载地图</span>
      </div>
    </div>

    <div v-else-if="fallback" class="map-state map-fallback">
      <svg class="fallback-svg" viewBox="0 0 800 520" preserveAspectRatio="xMidYMid meet" aria-label="站点与路线示意图">
        <rect width="800" height="520" fill="#F5F5F7" />
        <g fill="none" stroke="#FFFFFF" stroke-width="10" stroke-linecap="round" opacity=".9">
          <path d="M-20 130 C 220 150, 520 110, 820 140" />
          <path d="M-20 300 C 260 320, 520 280, 820 310" />
          <path d="M-20 430 C 240 450, 560 410, 820 440" />
          <path d="M200 -20 C 215 180, 185 360, 200 540" />
          <path d="M480 -20 C 500 190, 465 350, 490 540" />
        </g>
        <g v-if="props.showOld && props.oldPlan" fill="none" stroke="#A1A1A6" stroke-width="3" stroke-dasharray="7 7" opacity=".85">
          <polyline
            v-for="(line, idx) in oldFallbackLines"
            :key="`old-${idx}`"
            :points="line"
            stroke-linejoin="round"
            stroke-linecap="round"
          />
        </g>
        <g
          v-for="(line, idx) in fallbackLegs"
          :key="`leg-${idx}`"
          fill="none"
          :stroke="line.color"
          :stroke-width="line.selected ? 8 : 5"
          :stroke-opacity="line.selected ? 1 : line.dim ? .55 : .92"
          stroke-linejoin="round"
          stroke-linecap="round"
        >
          <polyline v-for="(pts, j) in line.paths" :key="j" :points="pts" />
        </g>
        <g v-for="(item, idx) in fallbackMarkers" :key="item.id" :opacity="item.dim ? .58 : 1"
          role="button" tabindex="0" :aria-label="item.name"
          @click="emit('select-stop', item.id)" @keydown.enter.prevent="emit('select-stop', item.id)"
          @keydown.space.prevent="emit('select-stop', item.id)"
        >
          <circle
            :cx="item.x"
            :cy="item.y"
            :r="item.selected || idx === 1 ? 13 : 11"
            :fill="item.color"
            stroke="#fff"
            stroke-width="2.5"
          />
          <text :x="item.x" :y="item.y + 4" text-anchor="middle" fill="#fff" font-size="11" font-weight="700">{{ idx + 1 }}</text>
          <text v-if="props.showLabels" :x="item.x" :y="item.y + 28" text-anchor="middle" fill="#212529" font-size="11" font-weight="600">{{ item.name }}</text>
        </g>
      </svg>
      <div class="map-state-card fallback-note">地图组件未加载，当前显示站点与路线示意</div>
    </div>

    <div class="map-ctl" aria-label="地图缩放与视野">
      <button type="button" class="map-ctl-btn" title="放大" aria-label="放大地图" :disabled="fallback || loading" @click="zoomIn">
        <AppIcon name="plus" :size="16" />
      </button>
      <button type="button" class="map-ctl-btn" title="缩小" aria-label="缩小地图" :disabled="fallback || loading" @click="zoomOut">
        <AppIcon name="minus" :size="16" />
      </button>
      <button type="button" class="map-ctl-btn" title="回到完整路线" aria-label="回到完整路线" :disabled="fallback || loading" @click="fitView(true)">
        <AppIcon name="locate" :size="16" />
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AMapLoader from '@amap/amap-jsapi-loader'
import AppIcon from '@/components/AppIcon.vue'
import type { PlanLeg, PlanResult, PlanStop } from '@/types'

const props = withDefaults(
  defineProps<{
    plan: PlanResult | null
    oldPlan?: PlanResult | null
    showOld?: boolean
    selectedStopId?: string | null
    focusTarget?: { id: string; longitude: number; latitude: number } | null
    selectedLegKey?: number | null
    showLabels?: boolean
    legColors?: Record<number, string>
    panelOpen?: boolean
    detailOpen?: boolean
  }>(),
  {
    oldPlan: null,
    showOld: false,
    selectedStopId: null,
    focusTarget: null,
    selectedLegKey: null,
    showLabels: true,
    legColors: () => ({}),
    panelOpen: true,
    detailOpen: false
  }
)

const emit = defineEmits<{
  (e: 'select-stop', id: string): void
  (e: 'select-leg', index: number): void
}>()

const mapEl = ref<HTMLDivElement | null>(null)
const loading = ref(true)
const fallback = ref(false)

let amap: any = null
let map: any = null
let markers: any[] = []
let solidLines: any[] = []
let legLines = new Map<number, any[]>()
let oldLines: any[] = []
let oldRouteLines: any[] = []
let oldMarkers: any[] = []
let resizeObserver: ResizeObserver | null = null

function escapeHtml(text: string): string {
  return String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function pinHtml(stop: PlanStop, index: number, isOld = false, dimmed = false): string {
  const classes = ['amap-pin']
  if (isOld) {
    classes.push('is-old')
  } else {
    if (stop.kind === 'hotel') classes.push('is-hotel')
    else if (index === 2) classes.push('is-next')
    if (stop.rain_hit) classes.push('is-rain')
    if (props.selectedStopId === stop.id) classes.push('is-selected')
    if (dimmed) classes.push('is-dim')
  }
  const label = isOld ? `${stop.name}（原）` : stop.name
  const labelHtml = props.showLabels || isOld ? `<span class="amap-pin__label">${escapeHtml(label)}</span>` : ''
  return `<div class="${classes.join(' ')}">
    <span class="amap-pin__num">${isOld ? '原' : index}</span>
    ${labelHtml}
  </div>`
}

function legColor(leg: PlanLeg): string {
  return props.legColors?.[leg.index] || '#4C8FE0'
}

function activeLeg(): PlanLeg | null {
  if (props.selectedLegKey == null || !props.plan) return null
  return props.plan.legs.find((l) => l.index === props.selectedLegKey) ?? null
}

function isStopDimmed(stopId: string): boolean {
  const leg = activeLeg()
  return !!leg && leg.from_id !== stopId && leg.to_id !== stopId
}

function applyLegEmphasis() {
  if (!map || !props.plan) return
  const selectedKey = props.selectedLegKey
  const hasSelection = selectedKey != null
  const leg = activeLeg()
  let cursor = 0
  props.plan.legs.forEach((item) => {
    const selected = hasSelection && item.index === selectedKey
    item.polylines.forEach(() => {
      const casing = solidLines[cursor]
      const main = solidLines[cursor + 1]
      if (main) {
        main.setOptions({
          strokeColor: legColor(item),
          strokeWeight: selected ? 8 : 5,
          strokeOpacity: selected ? 1 : hasSelection ? 0.55 : 0.92
        })
        if (typeof main.setzIndex === 'function') main.setzIndex(selected ? 33 : 31)
      }
      if (casing) {
        casing.setOptions({
          strokeWeight: selected ? 11.5 : 8,
          strokeOpacity: selected ? 0.96 : hasSelection ? 0.6 : 0.92
        })
      }
      cursor += 2
    })
  })
  oldRouteLines.forEach((line) => line.setOptions?.({ strokeOpacity: hasSelection ? 0.4 : 0.9 }))
  props.plan.stops.forEach((stop, idx) => {
    const marker = markers[idx]
    if (!marker) return
    const dim = hasSelection && leg != null && stop.id !== leg.from_id && stop.id !== leg.to_id
    marker.setContent(pinHtml(stop, idx + 1, false, !!dim))
  })
}

function clearOverlays() {
  if (!map) return
  const all = [...markers, ...solidLines, ...oldLines]
  if (all.length) map.remove(all)
  markers = []
  solidLines = []
  legLines = new Map()
  oldLines = []
  oldRouteLines = []
  oldMarkers = []
}

function draw() {
  if (!map || !props.plan) return
  clearOverlays()
  const currentIds = new Set(props.plan.stops.map((s) => s.id))

  // 原计划：灰色虚线 + 被替换/跳过的原站点标注
  if (props.showOld && props.oldPlan) {
    props.oldPlan.legs.forEach((leg: PlanLeg) => {
      leg.polylines.forEach((path) => {
        if (!path || path.length < 2) return
        const line = new amap.Polyline({
          path,
          strokeColor: '#A1A1A6',
          strokeWeight: 3,
          strokeOpacity: 0.9,
          strokeStyle: 'dashed',
          strokeDasharray: [6, 6],
          lineJoin: 'round',
          zIndex: 20,
          showDir: false
        })
        map.add(line)
        oldLines.push(line)
        oldRouteLines.push(line)
      })
    })
    props.oldPlan.stops.forEach((stop) => {
      if (stop.is_start || currentIds.has(stop.id)) return
      const marker = new amap.Marker({
        position: [stop.longitude, stop.latitude],
        anchor: 'bottom-center',
        offset: new amap.Pixel(24, 2),
        content: pinHtml(stop, 0, true),
        zIndex: 110
      })
      map.add(marker)
      oldLines.push(marker)
      oldMarkers.push(marker)
    })
  }

  // 当前方案：每段路程独立配色，选中路段高亮、其余路段与站点降低明度
  const hasSelection = props.selectedLegKey != null
  legLines = new Map()
  props.plan.legs.forEach((leg: PlanLeg) => {
    const isSelected = props.selectedLegKey === leg.index
    const isDimmed = hasSelection && !isSelected
    leg.polylines.forEach((path) => {
      if (!path || path.length < 2) return
      const casing = new amap.Polyline({
        path,
        strokeColor: '#FFFFFF',
        strokeWeight: isSelected ? 11.5 : 8,
        strokeOpacity: isSelected ? 0.96 : isDimmed ? 0.6 : 0.92,
        lineJoin: 'round',
        zIndex: 30,
        showDir: false
      })
      const main = new amap.Polyline({
        path,
        strokeColor: legColor(leg),
        strokeWeight: isSelected ? 8 : 5,
        strokeOpacity: isSelected ? 1 : isDimmed ? 0.55 : 0.92,
        lineJoin: 'round',
        zIndex: isSelected ? 33 : 31,
        cursor: 'pointer',
        showDir: false
      })
      main.on('click', () => emit('select-leg', leg.index))
      map.add([casing, main])
      solidLines.push(casing, main)
      const bucket = legLines.get(leg.index) || []
      bucket.push(main)
      legLines.set(leg.index, bucket)
    })
  })

  // 站点标记
  props.plan.stops.forEach((stop, idx) => {
    const marker = new amap.Marker({
      position: [stop.longitude, stop.latitude],
      anchor: 'bottom-center',
      content: pinHtml(stop, idx + 1, false, isStopDimmed(stop.id)),
      zIndex: 120 + idx,
      title: `${idx + 1}. ${stop.name}`
    })
    marker.on('click', () => emit('select-stop', stop.id))
    map.add(marker)
    markers.push(marker)
  })

  fitView(false)
  if (props.focusTarget) centerOnTarget(props.focusTarget)
}

// 地图容器内当前真正可见的区域（扣掉左侧面板、顶栏与地图胶囊、底部图例和右侧弹层）
function visibleMapFrame() {
  const el = mapEl.value
  if (!el || !map) return null
  const rect = el.getBoundingClientRect()
  const width = el.clientWidth
  const height = el.clientHeight
  if (!width || !height) return null
  const mobile = window.matchMedia('(max-width: 960px)').matches
  let left = mobile ? 10 : 16
  let right = width - (mobile ? 10 : 24)
  let top = 64
  let bottom = height - 20
  const workspace = el.closest('.workspace') as HTMLElement | null
  const panel = workspace?.querySelector('.panel') as HTMLElement | null
  if (props.panelOpen && panel) {
    const box = panel.getBoundingClientRect()
    if (box.width && box.height) {
      if (mobile) bottom = Math.min(bottom, box.top - rect.top - 12)
      else left = Math.max(left, box.right - rect.left + 12)
    }
  }
  const topbar = document.querySelector('.topbar') as HTMLElement | null
  if (topbar) {
    const box = topbar.getBoundingClientRect()
    if (box.height) top = Math.max(top, box.bottom - rect.top + 10)
  }
  const chips = workspace?.querySelector('.map-chips') as HTMLElement | null
  if (chips) {
    const box = chips.getBoundingClientRect()
    if (box.width && box.height) top = Math.max(top, box.bottom - rect.top + 12)
  }
  const legend = workspace?.querySelector('.map-legend') as HTMLElement | null
  if (legend) {
    const box = legend.getBoundingClientRect()
    if (box.width && box.height && box.top > rect.top) bottom = Math.min(bottom, box.top - rect.top - 12)
  }
  const controls = workspace?.querySelector('.map-ctl') as HTMLElement | null
  if (controls) {
    const box = controls.getBoundingClientRect()
    if (box.width && box.height && box.top > rect.top) bottom = Math.min(bottom, box.top - rect.top - 12)
  }
  workspace?.querySelectorAll('.stop-popup, .leg-popup, .trip-popup').forEach((node) => {
    const popup = node as HTMLElement
    const box = popup.getBoundingClientRect()
    const style = getComputedStyle(popup)
    if (!box.width || !box.height || style.display === 'none' || style.visibility === 'hidden') return
    if (box.left > rect.left + rect.width * 0.5) {
      right = Math.min(right, box.left - rect.left - 14)
    } else if (box.right < rect.left + rect.width * 0.5) {
      left = Math.max(left, box.right - rect.left + 14)
    } else {
      bottom = Math.min(bottom, box.top - rect.top - 12)
    }
  })
  if (right - left < 160) left = Math.max(10, right - 160)
  if (bottom - top < 140) top = Math.max(10, bottom - 140)
  return { width, height, left, right, top, bottom }
}

function viewPadding(): [number, number, number, number] {
  const frame = visibleMapFrame()
  if (!frame) return [74, 72, 36, 24]
  return [
    Math.round(frame.top),
    Math.round(frame.height - frame.bottom),
    Math.round(frame.left),
    Math.round(frame.width - frame.right)
  ]
}

function fitView(animate = true) {
  if (!map) return
  const overlays = [...markers, ...solidLines.filter((_, i) => i % 2 === 0), ...oldLines.filter((o) => o instanceof amap.Polyline)]
  if (props.plan && props.plan.stops.length) {
    // 仅含一个站点时也给出合理视野
    if (overlays.length) {
      map.setFitView(overlays, !animate, viewPadding(), 15)
    } else {
      map.setZoomAndCenter(14, [props.plan.stops[0].longitude, props.plan.stops[0].latitude], !animate)
    }
  }
}

function focusLeg(leg: PlanLeg) {
  if (!map || !props.plan) return
  const lines = legLines.get(leg.index) || []
  if (lines.length) {
    map.setFitView(lines, false, viewPadding(), 16)
    return
  }
  const fromIndex = props.plan.stops.findIndex((stop) => stop.id === leg.from_id)
  const toIndex = props.plan.stops.findIndex((stop) => stop.id === leg.to_id)
  const pair = [markers[fromIndex], markers[toIndex]].filter(Boolean)
  if (pair.length) map.setFitView(pair, false, viewPadding(), 16)
}

function zoomIn() {
  if (map) map.zoomIn()
}

function zoomOut() {
  if (map) map.zoomOut()
}

function centerOnTarget(target: { id: string; longitude: number; latitude: number } | null | undefined) {
  if (!map || !target) return
  // 同步标记选中态（候选预览替换了原景点时仍保留原坐标用于居中）
  if (props.plan) {
    props.plan.stops.forEach((s, idx) => {
      const marker = markers[idx]
      if (marker) marker.setContent(pinHtml(s, idx + 1))
    })
  }
  const frame = visibleMapFrame()
  if (!frame) {
    map.setCenter([target.longitude, target.latitude], true)
    return
  }
  // 目标点落在可见地图区域的中心，而不是整个容器中心（避免压在左侧面板或右侧详情下）
  const currentZoom = typeof map.getZoom === 'function' ? map.getZoom() : 0
  if (currentZoom < 14 && typeof map.setZoomAndCenter === 'function') {
    map.setZoomAndCenter(14, [target.longitude, target.latitude], true)
  }
  const targetX = (frame.left + frame.right) / 2
  const targetY = (frame.top + frame.bottom) / 2
  if (typeof map.lngLatToContainer === 'function' && typeof map.containerToLngLat === 'function') {
    const current = map.lngLatToContainer(new amap.LngLat(target.longitude, target.latitude))
    const centerX = frame.width / 2
    const centerY = frame.height / 2
    const newCenter = map.containerToLngLat(
      new amap.Pixel(centerX + (current.x - targetX), centerY + (current.y - targetY))
    )
    if (newCenter) {
      map.setCenter(newCenter, true)
      return
    }
  }
  map.setCenter([target.longitude, target.latitude], true)
}

// ===== 降级 SVG =====
const fallbackProjection = computed(() => {
  const stops = [...(props.plan?.stops ?? []), ...(props.showOld ? props.oldPlan?.stops ?? [] : [])]
  if (!stops.length) return () => ({ x: 400, y: 260 })
  const lngs = stops.map(stop => stop.longitude)
  const lats = stops.map(stop => stop.latitude)
  const minLng = Math.min(...lngs)
  const maxLng = Math.max(...lngs)
  const minLat = Math.min(...lats)
  const maxLat = Math.max(...lats)
  const padX = maxLng === minLng ? 0.01 : (maxLng - minLng) * 0.16
  const padY = maxLat === minLat ? 0.01 : (maxLat - minLat) * 0.18
  const spanLng = maxLng - minLng + padX * 2
  const spanLat = maxLat - minLat + padY * 2
  return (lng: number, lat: number) => ({
    x: 80 + ((lng - minLng + padX) / spanLng) * 640,
    y: 420 - ((lat - minLat + padY) / spanLat) * 320
  })
})

const fallbackPoints = computed(() => (props.plan?.stops ?? []).map(stop => ({
  id: stop.id, name: stop.name, rain: stop.rain_hit, ...fallbackProjection.value(stop.longitude, stop.latitude)
})))

function projectPath(path: number[][]): string {
  return path.map(([lng, lat]) => {
    const { x, y } = fallbackProjection.value(lng, lat)
    return `${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
}

const fallbackLegs = computed(() => {
  const plan = props.plan
  const pts = fallbackPoints.value
  if (!plan || pts.length < 2) return []
  const lookup = new Map(pts.map((p) => [p.id, p]))
  const hasSelection = props.selectedLegKey != null
  return plan.legs
    .map((leg) => {
      const a = lookup.get(leg.from_id)
      const b = lookup.get(leg.to_id)
      if (!a || !b) return null
      const paths: string[] = []
      const hasGeometry = leg.polylines.some((p) => p && p.length >= 2)
      if (hasGeometry) {
        leg.polylines.forEach((path) => {
          if (!path || path.length < 2) return
          paths.push(projectPath(path))
        })
      } else {
        paths.push(`${a.x.toFixed(1)},${a.y.toFixed(1)} ${b.x.toFixed(1)},${b.y.toFixed(1)}`)
      }
      const selected = props.selectedLegKey === leg.index
      const dim = hasSelection && !selected
      return { color: legColor(leg), selected, dim, paths }
    })
    .filter(Boolean) as Array<{ color: string; selected: boolean; dim: boolean; paths: string[] }>
})

const fallbackMarkers = computed(() => {
  const leg = activeLeg()
  return fallbackPoints.value.map((p, idx) => {
    const dim = !!leg && p.id !== leg.from_id && p.id !== leg.to_id
    const selected = !!leg && (p.id === leg.from_id || p.id === leg.to_id)
    const color = p.rain ? '#B25000' : idx > 0 ? props.legColors?.[idx - 1] || '#4C8FE0' : '#4C8FE0'
    return { ...p, color, dim, selected }
  })
})

const oldFallbackLines = computed(() => {
  const oldPlan = props.oldPlan
  if (!oldPlan) return []
  const stops = new Map(oldPlan.stops.map(stop => [stop.id, stop]))
  return oldPlan.legs.flatMap(leg => {
    const paths = leg.polylines.filter(path => path.length >= 2)
    if (paths.length) return paths.map(projectPath)
    const from = stops.get(leg.from_id)
    const to = stops.get(leg.to_id)
    return from && to ? [projectPath([[from.longitude, from.latitude], [to.longitude, to.latitude]])] : []
  })
})


async function initMap() {
  const key = import.meta.env.VITE_AMAP_WEB_JS_KEY
  if (!key || !mapEl.value) {
    fallback.value = true
    loading.value = false
    return
  }
  try {
    amap = await AMapLoader.load({ key, version: '2.0' })
    map = new amap.Map(mapEl.value, {
      zoom: 13,
      viewMode: '2D',
      resizeEnable: true,
      mapStyle: 'amap://styles/normal'
    })
    loading.value = false
    draw()
    resizeObserver = new ResizeObserver(() => {
      if (!map) return
      map.resize()
      fitView(false)
    })
    resizeObserver.observe(mapEl.value)
  } catch (error) {
    console.warn('地图加载失败，使用示意图降级', error)
    fallback.value = true
    loading.value = false
  }
}

watch(
  () => [props.plan, props.oldPlan, props.showOld],
  () => {
    if (map) draw()
  },
  { deep: true }
)

watch(
  () => props.selectedLegKey,
  (key) => {
    applyLegEmphasis()
    if (key == null) return
    const leg = activeLeg()
    if (leg) focusLeg(leg)
  }
)

watch(
  () => props.showLabels,
  () => {
    if (!map || !props.plan) return
    props.plan.stops.forEach((s, idx) => {
      const marker = markers[idx]
      if (!marker) return
      const html = pinHtml(s, idx + 1, false, isStopDimmed(s.id))
      marker.setContent(props.showLabels ? html : html.replace(/<span class="amap-pin__label">[\s\S]*?<\/span>/, ''))
    })
  }
)

watch(
  () => props.focusTarget,
  (target) => {
    if (target) {
      // 等详情弹层或面板布局更新后再居中
      requestAnimationFrame(() => centerOnTarget(target))
    }
  }
)

watch(
  () => [props.panelOpen, props.detailOpen],
  () => {
    if (props.selectedLegKey != null) {
      const leg = activeLeg()
      if (leg) focusLeg(leg)
      return
    }
    if (props.focusTarget) {
      centerOnTarget(props.focusTarget)
      return
    }
    fitView(false)
  },
  { flush: 'post' }
)

onMounted(initMap)

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  if (map) {
    map.destroy()
    map = null
  }
})
</script>

<style scoped>
.result-map {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 260px;
  background: #F5F5F7;
  overflow: hidden;
}

.map-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.map-canvas.hidden {
  visibility: hidden;
}

.map-state {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #F5F5F7;
}

.map-state-card {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 999px;
  background: #fff;
  border: 1px solid var(--wl-line);
  box-shadow: var(--wl-shadow-1);
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-muted);
}

.spinner {
  width: 12px;
  height: 12px;
  border: 2px solid var(--wl-coral-line);
  border-top-color: var(--wl-coral);
  border-radius: 50%;
  animation: spin .7s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.map-fallback {
  flex-direction: column;
  gap: 10px;
}

.fallback-svg {
  width: 100%;
  height: 100%;
  max-height: 100%;
  padding: var(--fallback-padding, 48px 0 0);
  display: block;
}

.fallback-note {
  position: absolute;
  bottom: var(--fallback-note-bottom, 16px);
  left: var(--fallback-note-left, 16px);
  box-shadow: var(--wl-shadow-1);
}

.map-ctl {
  position: absolute;
  right: 16px;
  bottom: 28px;
  z-index: 5;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, rgba(255, 255, 255, .78), rgba(255, 255, 255, .62));
  backdrop-filter: var(--wl-glass-blur);
  -webkit-backdrop-filter: var(--wl-glass-blur);
  border: 1px solid var(--wl-glass-border);
  border-radius: 14px;
  box-shadow: var(--wl-glass-shadow);
  overflow: hidden;
}

.map-ctl-btn {
  width: 34px;
  height: 34px;
  border: none;
  background: transparent;
  color: var(--wl-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background .15s var(--wl-ease), color .15s var(--wl-ease);
}

.map-ctl-btn + .map-ctl-btn {
  border-top: 1px solid rgba(0, 0, 0, .05);
}

.map-ctl-btn:hover:not(:disabled) {
  background: var(--wl-surface-soft);
  color: var(--wl-ink);
}

.map-ctl-btn:disabled {
  opacity: .4;
  cursor: not-allowed;
}

@media (max-width: 960px) {
  .map-ctl {
    right: 10px;
    bottom: 10px;
  }
}
</style>
