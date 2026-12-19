import axios from 'axios'
import type {
  AnalyzeResponse,
  HourlySlot,
  TripFormData,
  TripPlanResponse
} from '@/types'

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? '' : 'http://127.0.0.1:8001')).replace(/\/$/, '')

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 180000,
  headers: { 'Content-Type': 'application/json' }
})

function errorMessage(error: any, fallback: string): string {
  const detail = error?.response?.data?.detail
  if (Array.isArray(detail)) return detail.map(item => String(item.msg).replace(/^Value error, /, '')).join('。')
  if (error?.code === 'ECONNABORTED' || error?.code === 'ETIMEDOUT') return '本次刷新耗时较长，请稍后重试。'
  return (typeof detail === 'string' && detail) || error?.message || fallback
}

/** 生成旅行计划（原有多智能体链路） */
export async function generateTripPlan(
  formData: TripFormData, requestId?: string, signal?: AbortSignal
): Promise<TripPlanResponse> {
  try {
    const response = await apiClient.post<TripPlanResponse>('/api/trip/plan', formData, {
      params: { request_id: requestId }, signal
    })
    return response.data
  } catch (error: any) {
    if (error?.code === 'ECONNABORTED') throw new Error('行程生成等待超时，请稍后重试。')
    throw new Error(errorMessage(error, '生成旅行计划失败'))
  }
}

export async function fetchPlanningStep(requestId: string, signal: AbortSignal): Promise<number | null> {
  const response = await apiClient.get<{ step: number | null }>(`/api/trip/plan/progress/${requestId}`, {
    signal, timeout: 4000
  })
  return response.data.step
}

export interface AnalyzeStopInput {
  id: string
  poi_id?: string
  parent_poi_id?: string
  name: string
  address: string
  longitude: number
  latitude: number
  visit_duration: number
  category?: string
  description?: string
  indoor?: boolean | null
  reservation?: { time: string; advance_minutes: number; date?: string } | null
  replaced_from?: string | null
  kind?: 'attraction' | 'hotel'
  earliest_visit?: string | null
}

export interface AnalyzeRequest {
  city: string
  date: string
  day_number?: number
  start_time: string
  start_location: {
    name: string
    address?: string
    longitude?: number | null
    latitude?: number | null
    category?: string
  }
  transport: string
  stops: AnalyzeStopInput[]
  meals?: Array<{ type: string; name?: string; duration_minutes?: number }>
  start_from_first_stop?: boolean
  target_stop_id?: string | null
  threshold: number
  radius?: number
  max_candidates?: number
  alternative_keywords?: string
  alternative_poi_ids?: string[]
  include_alternatives?: boolean
}

/** 实时核算：路线、逐小时天气、预约余量与周边室内备选 */
export async function analyzeTrip(payload: AnalyzeRequest, signal?: AbortSignal, refresh = false): Promise<AnalyzeResponse> {
  try {
    const response = await apiClient.post<AnalyzeResponse>('/api/live/trip/analyze', payload, {
      timeout: 1500,
      params: refresh ? { refresh: true } : undefined,
      signal
    })
    return response.data
  } catch (error: any) {
    throw new Error(errorMessage(error, '行程核算失败'))
  }
}

export interface RevisionPreview {
  change: string
  can_apply: boolean
  blockers: string[]
  warnings: string[]
  analysis: AnalyzeResponse
  payload: AnalyzeRequest
}

export async function previewTripRevision(
  itinerary: AnalyzeRequest,
  instruction: string,
  signal: AbortSignal
): Promise<RevisionPreview> {
  try {
    const response = await apiClient.post<RevisionPreview>(
      '/api/live/trip/revise', { itinerary, instruction }, { signal, timeout: 1500 }
    )
    return response.data
  } catch (error: any) {
    throw new Error(errorMessage(error, '生成调整预览失败'))
  }
}

/** 逐小时天气 */
export async function fetchHourlyWeather(
  lat: number,
  lng: number,
  startDate: string,
  endDate: string,
  signal?: AbortSignal
): Promise<{ status: string; updated_at: string; hours: HourlySlot[] }> {
  const response = await apiClient.get('/api/live/weather/hourly', {
    params: { lat, lng, start_date: startDate, end_date: endDate }, signal
  })
  return response.data
}

export interface PhotoInfo {
  name: string
  photo_url: string | null
  credit: string | null
  credit_url: string | null
  source?: string | null
}

const photoCache = new Map<string, PhotoInfo>()

/** 获取景点配图，带前端缓存；失败时返回 null，不阻塞页面 */
export const stopPhotoKey = (stop: { name: string; poi_id?: string }) => stop.poi_id || stop.name

export async function fetchAttractionPhoto(
  name: string, city: string, poiId?: string, amapOnly = false
): Promise<PhotoInfo | null> {
  const params = new URLSearchParams({ name, city })
  if (poiId) params.set('poi_id', poiId)
  if (amapOnly) params.set('amap_only', 'true')
  const query = params.toString()
  if (photoCache.has(query)) return photoCache.get(query) ?? null
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/poi/photo?${query}`,
      { signal: AbortSignal.timeout(3000) }
    )
    if (!response.ok) return null
    const payload = await response.json()
    const data: PhotoInfo | null = payload?.data?.photo_url ? payload.data : null
    if (data) photoCache.set(query, data)
    return data
  } catch {
    return null
  }
}

/** 健康检查 */
export async function healthCheck(): Promise<any> {
  const response = await apiClient.get('/health')
  return response.data
}

export default apiClient
