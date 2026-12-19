// 类型定义

export interface Location {
  longitude: number
  latitude: number
}

export interface Attraction {
  name: string
  address: string
  location: Location
  visit_duration: number
  description: string
  category?: string
  rating?: number
  image_url?: string
  ticket_price?: number
  poi_id?: string
  parent_poi_id?: string
  stop_id?: string
  reservation?: { date?: string; time: string; advance_minutes: number } | null
}

export interface Meal {
  type: 'breakfast' | 'lunch' | 'dinner' | 'snack'
  name: string
  address?: string
  location?: Location
  description?: string
  estimated_cost?: number
}

export interface Hotel {
  name: string
  poi_id?: string
  address: string
  location?: Location
  price_range: string
  rating: string
  distance: string
  type: string
  estimated_cost?: number
}

export interface Budget {
  total_attractions: number
  total_hotels: number
  total_meals: number
  total_transportation: number
  total: number
}

export interface DayPlan {
  date: string
  day_index: number
  description: string
  transportation: string
  accommodation: string
  hotel?: Hotel
  hotel_night_id?: string | null
  depart_time?: string
  departure?: {
    name: string
    address: string
    location?: Location | null
    from_first_stop: boolean
    hotel_night_id?: string | null
    status: 'ready' | 'pending'
  } | null
  attractions: Attraction[]
  alternative_poi_ids?: string[]
  meals: Meal[]
}

export interface WeatherInfo {
  date: string
  day_weather: string
  night_weather: string
  day_temp: number | null
  night_temp: number | null
  source?: string
  max_precipitation_probability?: number | null
  wind_direction: string
  wind_power: string
}

export interface RequirementNote {
  requirement: string
  status: 'met' | 'partial' | 'unmet' | string
  note: string
}

export interface TripPlan {
  itinerary_version?: number
  city: string
  start_date: string
  end_date: string
  days: DayPlan[]
  weather_info: WeatherInfo[]
  overall_suggestions: string
  budget?: Budget
  requirement_notes?: RequirementNote[]
}

export type TransportPreference = 'transit' | 'walk' | 'taxi' | 'drive' | 'bicycle'

export interface ReservationEntry {
  key?: number
  name: string
  date: string
  time: string
  advance: number
}

export interface TripFormData {
  city: string
  start_date: string
  end_date: string
  travel_days: number
  transportation: string
  accommodation: string
  preferences: string[]
  free_text_input: string
  current_place?: string
  depart_time?: string
  reservations?: ReservationEntry[]
  /** 兼容旧字段：单预约接口仍读取第一项 */
  reservation_name?: string
  reservation_date?: string
  reservation_time?: string
  reservation_advance?: number
}

export interface TripPrefs {
  transport: TransportPreference
  current_place: string
  depart_time: string
  reservations: ReservationEntry[]
  threshold: number
}

export interface TripPlanResponse {
  success: boolean
  message: string
  data?: TripPlan
}

// ============ 实时核算相关类型 ============

export interface ReservationInfo {
  time: string
  advance_minutes: number
  latest_arrival: string
}

export interface PlanStop {
  id: string
  poi_id?: string
  parent_poi_id?: string
  name: string
  address: string
  longitude: number
  latitude: number
  category: string
  description: string
  visit_duration: number
  indoor: boolean | null
  indoor_confidence: 'confirmed' | 'inferred' | 'pending'
  is_start: boolean
  arrive: string | null
  depart: string | null
  arrive_seconds: number | null
  depart_seconds?: number | null
  earliest_visit?: string | null
  wait_minutes: number
  stay_minutes: number
  rain_hit: boolean
  rain_probability: number | null
  rain_window: string | null
  rain_missing: boolean
  reservation: ReservationInfo | null
  reservation_status: 'none' | 'ok' | 'late' | 'pending'
  slack_minutes: number | null
  late_minutes: number | null
  replaced_from: string | null
  kind?: 'start' | 'attraction' | 'hotel'
  photo_url?: string | null
}

export interface PlanLeg {
  index: number
  from_id: string
  to_id: string
  from_name: string
  to_name: string
  mode: 'walk' | 'transit' | 'drive' | 'bicycle'
  taxi_cost?: number | null
  duration_seconds: number | null
  duration_minutes: number | null
  distance_meters: number | null
  walking_distance_meters: number | null
  transfers: number | null
  line_summary: string
  status: 'verified' | 'pending' | 'estimated'
  status_reason: string
  query_time: string | null
  polylines: number[][][]
  steps: Array<Record<string, any>>
  source: string
  amap_uri: string
}

export interface ReservationSummary {
  stop_id: string
  stop_name: string
  reserved_time: string
  latest_arrival: string
  arrive: string | null
  status: 'ok' | 'late' | 'pending'
  slack_minutes: number | null
  late_minutes: number | null
}

export interface MealBreak {
  type: string
  label: string
  start: string
  end: string
  start_seconds: number
  end_seconds: number
  duration_minutes: number
  after_stop_id: string | null
  after_stop_name?: string | null
  during_visit?: boolean
}

export interface PlanResult {
  stops: PlanStop[]
  legs: PlanLeg[]
  meal_breaks?: MealBreak[]
  end_time?: string | null
  issues?: Array<{ code: string; message: string }>
  reservation: ReservationSummary | null
  reservations?: ReservationSummary[]
  totals: {
    travel_seconds: number
    travel_minutes: number
    walking_distance_meters: number
    wait_minutes: number
    stop_minutes: number
    pending_legs: number
  }
}

export interface AlertItem {
  type: 'rain' | 'reservation' | 'indoor' | 'schedule'
  level: 'warn' | 'danger' | 'neutral'
  locked?: boolean
  stop_id: string
  stop_name: string
  title: string
  detail: string
  window?: string
  probability?: number
  late_minutes?: number | null
}

export interface CandidateItem {
  id: string
  poi_id: string
  name: string
  address: string
  category: string
  distance_meters: number
  longitude: number
  latitude: number
  stay_minutes: number
  open_info: string
  rating: string
  telephone: string
  status: 'ok' | 'reject' | 'pending'
  badge: string
  reason: string
  meta: string
  arrival_at_next: string | null
  next_name: string | null
  next_latest: string | null
  slack_minutes: number | null
  late_minutes: number | null
  replaced_stop_id: string
  replaced_stop_name: string
  releases_reservation?: boolean
  plan: PlanResult
}

export interface SkipOption {
  id: 'skip'
  label: string
  status: 'ok' | 'reject' | 'pending'
  badge: string
  reason: string
  arrival_at_next: string | null
  next_name: string | null
  next_latest: string | null
  slack_minutes: number | null
  late_minutes: number | null
  replaced_stop_id: string
  replaced_stop_name: string
  meta: string
  plan: PlanResult
}

export interface HourlySlot {
  date: string
  start_time: string
  end_time: string
  start_minute: number
  end_minute: number
  probability: number | null
  weather_code: number | null
  weather_text: string
  temperature: number | null
}

export interface WeatherBundle {
  status: string
  message?: string
  updated_at: string
  timezone?: string
  reference?: { latitude: number; longitude: number }
  reference_label?: string
  source?: string
  hours: HourlySlot[]
}

export interface AnalyzeMeta {
  generated_at: string
  elapsed_ms?: number
  query_counts: {
    route_requests: number
    route_cache_hits: number
    nearby_requests: number
    detail_requests: number
    geocode_requests: number
  }
  route_source: string
  weather_source: string
  nearby_source: string
  nearby_time: string | null
  nearby_error?: string
  replacement_mode?: string
}

export interface AnalyzeResponse {
  success: boolean
  message: string
  city: string
  date: string
  start_time: string
  transport: string
  threshold: number
  baseline: PlanResult
  alerts: AlertItem[]
  affected_stop_id: string | null
  weather: WeatherBundle
  candidates: CandidateItem[]
  skip: SkipOption | null
  reservation_skip?: SkipOption | null
  meta: AnalyzeMeta
}
