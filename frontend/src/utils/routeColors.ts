import type { PlanLeg, PlanResult, PlanStop } from '@/types'

/**
 * 柔和的 Apple 风格调色板。同一天内按目的地类型与顺序为每段路程分配颜色：
 * 景点路段在蓝、紫、青、靛之间轮换，餐饮路段固定暖橙，住宿路段固定柔绿。
 * 避免使用高饱和的红、粉，以免在地图上被误读为拥堵或警示。
 */
export const ROUTE_SIGHT_COLORS = ['#4C8FE0', '#9B7EDB', '#3E9FAD', '#6F7FDB']
export const ROUTE_DINING_COLOR = '#D99A54'
export const ROUTE_HOTEL_COLOR = '#55AE86'
export const ROUTE_FALLBACK_COLOR = '#4C8FE0'

export function isDiningStop(stop: PlanStop | undefined | null): boolean {
  if (!stop) return false
  if (stop.kind === 'hotel') return false
  const text = `${stop.name} ${stop.category ?? ''}`
  return /餐饮|美食|小吃|餐厅|餐|食堂|食|咖啡|茶/.test(text)
}

export function legColorMap(plan: PlanResult | null | undefined): Record<number, string> {
  const colors: Record<number, string> = {}
  if (!plan) return colors
  const stopById = new Map(plan.stops.map((s) => [s.id, s]))
  let sightIndex = 0
  plan.legs.forEach((leg: PlanLeg, order: number) => {
    const dest = stopById.get(leg.to_id) ?? plan.stops[order + 1]
    let color: string
    if (dest?.kind === 'hotel') {
      color = ROUTE_HOTEL_COLOR
    } else if (isDiningStop(dest)) {
      color = ROUTE_DINING_COLOR
    } else {
      color = ROUTE_SIGHT_COLORS[sightIndex % ROUTE_SIGHT_COLORS.length]
      sightIndex += 1
    }
    colors[leg.index] = color
  })
  return colors
}
