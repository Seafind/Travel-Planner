import type { AnalyzeRequest, AnalyzeStopInput } from '@/services/api'
import type { HourlySlot, PlanLeg, PlanResult, PlanStop, TripPlan, TripPrefs } from '@/types'

const normalizeName = (value: string) => value.toLowerCase().replace(/[\s()（）·•\-—]/g, '')

export function buildDayRequest(plan: TripPlan, index: number, prefs: TripPrefs, threshold: number): AnalyzeRequest {
  const day = plan.days[index]
  const previousHotel = plan.days[index - 1]?.hotel
  const firstPlace = day.attractions[0]
  // Migrate plans saved before the server started supplying a departure.
  const legacyDeparture = index > 0
    ? { name: previousHotel?.name || '前一晚住宿未安排', address: previousHotel?.address, location: previousHotel?.location, from_first_stop: false }
    : prefs.current_place
      ? { name: prefs.current_place, address: '', location: undefined, from_first_stop: false }
      : { name: firstPlace?.name || '计划出发地', address: firstPlace?.address, location: firstPlace?.location, from_first_stop: true }
  const departure = day.departure ?? legacyDeparture
  const stops: AnalyzeStopInput[] = day.attractions.map((attraction, position) => {
    const matchingReservations = !plan.itinerary_version
      ? prefs.reservations.filter(item => (item.date || plan.start_date) === day.date
        && normalizeName(item.name) === normalizeName(attraction.name))
      : []
    const old = matchingReservations.length === 1 ? matchingReservations[0] : undefined
    return {
      id: attraction.stop_id || `a${position}`,
      poi_id: attraction.poi_id,
      parent_poi_id: attraction.parent_poi_id,
      name: attraction.name,
      address: attraction.address,
      ...attraction.location,
      visit_duration: attraction.visit_duration,
      category: attraction.category,
      description: attraction.description,
      kind: 'attraction',
      reservation: attraction.reservation ?? (old
        ? { time: old.time, advance_minutes: old.advance, date: day.date }
        : null)
    }
  })

  const hotel = day.hotel
  if (hotel?.location) {
    stops.push({
      id: day.hotel_night_id || 'hotel-end',
      poi_id: hotel.poi_id,
      name: hotel.name,
      address: hotel.address,
      ...hotel.location,
      kind: 'hotel',
      visit_duration: 0,
      category: '住宿',
      description: [hotel.type || '酒店', hotel.price_range, hotel.rating && `评分 ${hotel.rating}`].filter(Boolean).join(' · '),
      indoor: true
    })
  }
  return {
    city: plan.city,
    date: day.date,
    day_number: index + 1,
    start_time: day.depart_time ?? (index === 0 ? prefs.depart_time || '09:00' : '09:00'),
    start_location: {
      name: departure.name,
      address: departure.address,
      ...(departure.location ?? {}),
      category: index > 0 ? '前一晚酒店' : '计划出发地'
    },
    transport: prefs.transport,
    stops,
    meals: day.meals.map(meal => ({ type: meal.type, name: meal.name })),
    start_from_first_stop: departure.from_first_stop,
    threshold,
    radius: 800,
    max_candidates: 5,
    alternative_poi_ids: day.alternative_poi_ids,
    include_alternatives: false
  }
}

export function unverifiedDay(request: AnalyzeRequest | null): PlanResult {
  const undated = {
    arrive: null, depart: null, arrive_seconds: null, wait_minutes: 0,
    rain_hit: false, rain_probability: null, rain_window: null, rain_missing: true,
    slack_minutes: null, late_minutes: null, replaced_from: null
  }
  const stops: PlanStop[] = (request?.stops ?? []).map(stop => ({
    ...undated, ...stop, address: stop.address || '', category: stop.category || '景点',
    description: stop.description || '', is_start: false, indoor: stop.indoor ?? null,
    indoor_confidence: stop.kind === 'hotel' ? 'confirmed' : 'pending',
    stay_minutes: stop.visit_duration,
    reservation: stop.reservation ? { ...stop.reservation, latest_arrival: '—' } : null,
    reservation_status: stop.reservation ? 'pending' : 'none'
  }))

  const start = request?.start_location
  if (request && !request.start_from_first_stop && start?.longitude != null && start.latitude != null) {
    stops.unshift({
      ...undated, id: 'start', name: start.name, address: start.address || '',
      longitude: start.longitude, latitude: start.latitude, category: start.category || '计划出发地',
      description: '', kind: 'start', visit_duration: 0, stay_minutes: 0, is_start: true,
      arrive: request.start_time, depart: request.start_time, indoor: true, indoor_confidence: 'confirmed',
      reservation: null, reservation_status: 'none'
    })
  }
  const legs: PlanLeg[] = stops.slice(1).map((stop, index) => ({
    index, from_id: stops[index].id, from_name: stops[index].name, to_id: stop.id, to_name: stop.name,
    mode: 'walk', status: 'pending', line_summary: '待核算', status_reason: '路线尚未核算',
    duration_seconds: null, duration_minutes: null, distance_meters: null, walking_distance_meters: null,
    transfers: null, query_time: null, polylines: [], steps: [], source: '', amap_uri: ''
  }))
  return {
    stops, legs, reservation: null,
    totals: { travel_seconds: 0, travel_minutes: 0, walking_distance_meters: 0, wait_minutes: 0,
      stop_minutes: stops.reduce((sum, stop) => sum + stop.stay_minutes, 0), pending_legs: legs.length }
  }
}

export function stopsFromPlan(plan: PlanResult): AnalyzeRequest['stops'] {
  return plan.stops.filter(stop => !stop.is_start).map(stop => ({
    id: stop.id, poi_id: stop.poi_id, parent_poi_id: stop.parent_poi_id, name: stop.name, address: stop.address,
    longitude: stop.longitude, latitude: stop.latitude, visit_duration: stop.visit_duration,
    category: stop.category, description: stop.description,
    indoor: stop.indoor_confidence === 'confirmed' ? stop.indoor : null,
    reservation: stop.reservation,
    replaced_from: stop.replaced_from, earliest_visit: stop.earliest_visit,
    kind: stop.kind === 'hotel' ? 'hotel' : 'attraction'
  }))
}


export function showRainAtThreshold(plan: PlanResult, hours: HourlySlot[], threshold: number): PlanResult {
  return {
    ...plan,
    stops: plan.stops.map(stop => {
      if (stop.indoor !== false || stop.arrive_seconds == null) return stop
      const start = stop.arrive_seconds
      const end = stop.depart_seconds ?? Number(stop.depart?.split(':').reduce((minutes, part) => minutes * 60 + Number(part), 0)) * 60
      if (!Number.isFinite(end)) return stop
      const overlapping = hours.filter(hour =>
        hour.probability != null && start < hour.end_minute * 60 && end > hour.start_minute * 60
      )
      const hits = overlapping.filter(hour => (hour.probability ?? 0) >= threshold)
      const covered = overlapping.reduce(
        (total, hour) => total + Math.min(end, hour.end_minute * 60) - Math.max(start, hour.start_minute * 60), 0
      )
      return {
        ...stop,
        rain_hit: hits.length > 0,
        rain_probability: overlapping.length ? Math.max(...overlapping.map(hour => hour.probability ?? 0)) : null,
        rain_window: hits.length ? [hits[0].start_time, hits[hits.length - 1].end_time].join('–') : null,
        rain_missing: covered < end - start
      }
    })
  }
}
