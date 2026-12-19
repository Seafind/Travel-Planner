<template>
  <div class="home-page">
    <main class="home-main">
      <div class="home-grid">
        <section class="home-copy">
          <div class="home-brand-mark">
            <img :src="brandMark" width="56" height="56" alt="行程手册" />
          </div>
          <h1 class="home-h1">行程规划</h1>
          <p class="home-lab">多智能体协作 · 实时路线与天气核验</p>
          <p class="home-sub">
            填写目的地、日期和偏好，生成每天的景点顺序、交通路线、餐饮与住宿，并核对天气和预约。
          </p>
          <ul class="home-facts">
            <li>按片区安排每天的景点顺序</li>
            <li>预约景点按时间锁定，也可放弃</li>
            <li>路线、降雨与室内备选一起核算</li>
          </ul>
        </section>

        <form class="plan-card" :class="{ 'plan-collapsed-view': !formExpanded }" novalidate @submit.prevent="handleSubmit">
          <div class="plan-head">
            <button
              type="button"
              class="plan-head-toggle"
              :aria-expanded="formExpanded"
              aria-controls="plan-form-body"
              @click="togglePlanExpanded()"
            >
              <h2>规划新行程</h2>
              <span class="plan-chip">{{ collapsedSummary }}</span>
              <span class="plan-toggle-icon" :class="{ open: formExpanded }">
                <AppIcon name="chevron-down" :size="16" />
              </span>
            </button>
          </div>

          <div ref="planSwap" class="plan-swap" :class="{ morphing: planSwapping }" @transitionend="onPlanSwapEnd">
          <div class="plan-collapsed" :class="{ active: !formExpanded }" :aria-hidden="formExpanded">
            <div class="pc-grid">
              <div class="pc-item">
                <span>目的地</span>
                <b>{{ form.city || '未填写' }}</b>
              </div>
              <div class="pc-item">
                <span>日期</span>
                <b class="num">{{ form.start_date || '--' }} 至 {{ form.end_date || '--' }} · {{ travelDays }} 天</b>
              </div>
              <div class="pc-item">
                <span>出行偏好</span>
                <b>{{ transportLabels[prefs.transport] }}</b>
              </div>
              <div class="pc-item">
                <span>住宿偏好</span>
                <b>{{ form.accommodation }}</b>
              </div>
              <div class="pc-item">
                <span>预约景点</span>
                <b>{{ reservationSummary || '无' }}</b>
              </div>
              <div class="pc-item">
                <span>首次出发</span>
                <b>{{ prefs.current_place || '首个景点' }} · <span class="num">{{ prefs.depart_time || '09:00' }}</span></b>
              </div>
            </div>
            <div v-if="form.preferences.length || form.free_text_input" class="pc-extra">
              <div v-if="form.preferences.length" class="pc-extra-row">
                <span>旅行偏好</span>
                <div class="pc-tags"><span v-for="tag in form.preferences" :key="tag" class="pc-tag">{{ tag }}</span></div>
              </div>
              <div v-if="form.free_text_input" class="pc-extra-row">
                <span>补充要求</span>
                <p>{{ form.free_text_input }}</p>
              </div>
            </div>
            <button type="button" class="pc-edit" @click="togglePlanExpanded(true)">
              展开修改<AppIcon name="chevron-down" :size="14" />
            </button>
          </div>

          <div id="plan-form-body" class="plan-body" :class="{ active: formExpanded }" :aria-hidden="!formExpanded">
            <div class="field">
              <label for="home-city">目的地</label>
              <div class="input-wrap">
                <span class="input-ic"><AppIcon name="pin" :size="18" /></span>
                <input
                  id="home-city"
                  v-model.trim="form.city"
                  class="input has-icon"
                  :class="{ err: errors.city }"
                  placeholder="想去哪里？例如 上海"
                  autocomplete="off"
                />
              </div>
              <div v-if="errors.city" class="field-error">{{ errors.city }}</div>
            </div>

            <div class="field">
              <div class="field-row field-row-date">
                <div class="field">
                  <label for="home-start">开始日期</label>
                  <DateField
                    id="home-start"
                    v-model="form.start_date"
                    :invalid="!!errors.dates"
                    placeholder="点击选择开始日期"
                  />
                </div>
                <div class="field">
                  <label>结束日期</label>
                  <DateField
                    v-model="form.end_date"
                    :min="form.start_date"
                    align="right"
                    :invalid="!!errors.dates"
                    placeholder="点击选择结束日期"
                  />
                </div>
              </div>
              <p v-if="errors.dates" class="field-error">{{ errors.dates }}</p>
              <p v-else class="field-note">共 {{ travelDays }} 天</p>
            </div>

            <div class="field">
              <span class="field-label">出行偏好</span>
              <div class="seg-grid" role="group" aria-label="出行偏好">
                <button
                  v-for="opt in transportOptions"
                  :key="opt.value"
                  type="button"
                  class="seg-btn"
                  :class="{ on: prefs.transport === opt.value }"
                  :aria-pressed="prefs.transport === opt.value"
                  @click="prefs.transport = opt.value"
                >
                  <AppIcon :name="opt.icon" :size="14" />{{ opt.label }}
                </button>
              </div>
            </div>

            <section class="res-block" aria-label="预约景点">
              <div class="res-head">
                <span class="field-label">预约景点</span>
                <button
                  type="button"
                  class="res-add"
                  :disabled="prefs.reservations.length >= 8"
                  @click="openAddReservation"
                >
                  + 添加预约
                </button>
              </div>
              <div v-if="prefs.reservations.length" class="res-cards">
                <div
                  v-for="(item, idx) in prefs.reservations"
                  :key="item.key"
                  class="res-card"
                  role="button"
                  tabindex="0"
                  :aria-label="`编辑预约 ${item.name}`"
                  @click="openEditReservation(idx)"
                  @keydown.enter.prevent="openEditReservation(idx)"
                  @keydown.space.prevent="openEditReservation(idx)"
                >
                  <div class="res-card-main">
                    <div class="res-card-title">{{ item.name }}</div>
                    <div class="res-card-meta num">
                      <span>{{ item.date }}</span>
                      <span v-if="item.time" class="sep">·</span>
                      <span v-if="item.time">{{ item.time }}</span>
                      <span class="sep">·</span>
                      <span>最迟提前 {{ item.advance }} 分钟</span>
                    </div>
                  </div>
                  <div class="res-card-actions">
                    <button type="button" class="res-card-edit" @click.stop="openEditReservation(idx)">编辑</button>
                    <button type="button" class="res-del" @click.stop="removeReservation(idx)">删除</button>
                  </div>
                </div>
              </div>
              <div v-else class="res-empty">还没有预约景点，点击右上角添加。</div>
              <div v-if="errors.reservations" class="field-error">{{ errors.reservations }}</div>
              <p class="field-note">最多 8 个；同日预约至少间隔 60 分钟。预约景点按时间锁定，不去可在结果页移除。</p>
            </section>

            <Teleport to="body">
              <transition name="res-modal">
                <div v-if="reservationModalOpen" class="res-modal-backdrop" @click.self="closeReservationModal">
                  <div class="res-modal" role="dialog" aria-modal="true" aria-labelledby="res-modal-title">
                    <div class="res-modal-head">
                      <div>
                        <div class="res-modal-eyebrow">预约景点</div>
                        <h3 id="res-modal-title">{{ editingReservationIndex === null ? '添加预约' : '编辑预约' }}</h3>
                      </div>
                      <button type="button" class="icon-btn res-modal-close" aria-label="关闭预约弹窗" @click="closeReservationModal">
                        <AppIcon name="x" :size="16" />
                      </button>
                    </div>
                    <div class="res-modal-body">
                      <div class="field">
                        <label for="res-modal-name">预约景点</label>
                        <input
                          id="res-modal-name"
                          v-model.trim="reservationDraft.name"
                          class="input"
                          :class="{ err: reservationModalError }"
                          placeholder="例如 上海博物馆东馆、豫园"
                          @keydown.enter.prevent="saveReservation"
                        />
                      </div>
                      <div class="res-modal-row">
                        <div class="field">
                          <label>预约日期</label>
                          <DateField
                            v-model="reservationDraft.date"
                            :min="form.start_date"
                            :max="form.end_date"
                            :invalid="!!reservationModalError"
                            placeholder="选择预约日期"
                          />
                        </div>
                        <div class="field">
                          <label for="res-modal-time">预约时间</label>
                          <TimeField
                            id="res-modal-time"
                            v-model="reservationDraft.time"
                            align="right"
                            :invalid="!!reservationModalError"
                            placeholder="选择预约时间"
                          />
                        </div>
                        <div class="field">
                          <label for="res-modal-adv">最迟提前</label>
                          <select id="res-modal-adv" v-model.number="reservationDraft.advance" class="select">
                            <option :value="5">5 分钟</option>
                            <option :value="10">10 分钟</option>
                            <option :value="15">15 分钟</option>
                            <option :value="20">20 分钟</option>
                            <option :value="30">30 分钟</option>
                          </select>
                        </div>
                      </div>
                      <p v-if="reservationModalError" class="field-error res-modal-error" role="alert">{{ reservationModalError }}</p>
                      <p v-else class="field-note">预约景点按时间锁定；最多 8 个，同日预约至少间隔 60 分钟。</p>
                    </div>
                    <div class="res-modal-actions">
                      <button type="button" class="btn btn-secondary btn-sm" @click="closeReservationModal">取消</button>
                      <button type="button" class="btn btn-primary btn-sm" @click="saveReservation">保存预约</button>
                    </div>
                  </div>
                </div>
              </transition>
            </Teleport>

            <div id="advanced-fields" class="optional-fields">
              <div class="field">
                <div class="field-row field-row-trip">
                  <div class="field">
                    <label for="home-place">首次出发地点</label>
                    <input
                      id="home-place"
                      v-model.trim="prefs.current_place"
                      class="input"
                      placeholder="留空则从首个景点开始"
                    />
                  </div>
                  <div class="field field-time">
                    <label for="home-depart">出发时间</label>
                    <TimeField id="home-depart" v-model="prefs.depart_time" placeholder="点击选择时间" />
                  </div>
                  <div class="field">
                    <label for="home-accommodation">住宿偏好</label>
                    <select id="home-accommodation" v-model="form.accommodation" class="select">
                      <option value="经济型酒店">经济型酒店</option>
                      <option value="舒适型酒店">舒适型酒店</option>
                      <option value="豪华酒店">豪华酒店</option>
                      <option value="民宿">民宿</option>
                    </select>
                  </div>
                </div>
                <p class="field-note">仅首日生效；之后每天从上一晚酒店出发。</p>
              </div>

              <div class="field">
                <span class="field-label">旅行偏好</span>
                <div class="chip-row">
                  <button
                    v-for="tag in preferenceTags"
                    :key="tag"
                    type="button"
                    class="chip"
                    :class="{ on: form.preferences.includes(tag) }"
                    :aria-pressed="form.preferences.includes(tag)"
                    @click="togglePreference(tag)"
                  >
                    {{ tag }}
                  </button>
                </div>
              </div>

              <div class="field">
                <label for="home-free">补充要求</label>
                <textarea
                  id="home-free"
                  v-model.trim="form.free_text_input"
                  class="textarea textarea-sm"
                  rows="2"
                  placeholder="例如：想吃本地小吃、少走路、带老人同行、下午想去博物馆"
                />
              </div>
            </div>

          </div>
          </div>

          <button type="submit" class="btn btn-primary btn-lg btn-block plan-cta" :disabled="loading">
            <AppIcon v-if="!loading" name="route" :size="17" />
            <span>{{ loading ? '正在生成' : planButtonText }}</span>
          </button>
        </form>
      </div>
    </main>

    <transition name="fade">
      <div v-if="loading" class="loading-overlay" role="status" aria-live="polite">
        <div class="gen-card">
          <div class="gen-head">
            <img class="gen-logo" :src="brandMark" width="48" height="48" alt="" />
            <div class="gen-heading">
              <div class="gen-title">正在为{{ form.city || '目的地' }}生成行程</div>
              <p class="gen-sub">正在核对景点、住宿和天气，并整理每日路线。</p>
            </div>
            <div class="gen-wait">
              <span class="pulse" aria-hidden="true" />已规划 <b class="num">{{ waitSeconds }}</b> 秒
            </div>
          </div>
          <div class="gen-bar" :style="{ '--gen-progress': `${currentStep / generationSteps.length * 100}%` }" aria-hidden="true">
            <span class="gen-bar-fill" />
          </div>
          <ol class="gen-steps" aria-label="行程生成步骤">
            <li
              v-for="(label, index) in generationSteps"
              :key="label"
              class="gstep"
              :class="{ active: index === currentStep, done: index < currentStep }"
              :aria-current="index === currentStep ? 'step' : undefined"
            >
              <span class="gicon" aria-hidden="true">
                <AppIcon v-if="index < currentStep" class="gen-check" name="check" :size="13" :stroke-width="2.4" />
                <span v-else class="num">{{ index + 1 }}</span>
              </span>
              {{ label }}
            </li>
          </ol>
          <div class="gen-foot">
            <AppIcon name="info" :size="15" />
            <p>完成后进入行程页，再核算逐小时天气、预约余量与补充要求。<strong>请保持页面打开。</strong></p>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import AppIcon from '@/components/AppIcon.vue'
import brandMark from '@/assets/brand/logo-mark.svg'
import DateField from '@/components/DateField.vue'
import TimeField from '@/components/TimeField.vue'
import { generateTripPlan } from '@/services/api'
import type { ReservationEntry, TransportPreference, TripFormData, TripPrefs } from '@/types'

const router = useRouter()
const generationSteps = ['读取出行条件', '核对景点与住宿', '查询天气', '整理片区与顺序']

const preferenceTags = ['历史文化', '自然风光', '美食', '购物', '艺术', '休闲']

const transportOptions: Array<{ value: TransportPreference; label: string; icon: string }> = [
  { value: 'transit', label: '公共交通', icon: 'bus' },
  { value: 'walk', label: '步行', icon: 'walk' },
  { value: 'taxi', label: '打车', icon: 'car' },
  { value: 'drive', label: '自驾', icon: 'car' },
  { value: 'bicycle', label: '骑行', icon: 'bike' }
]

const transportLabels: Record<TransportPreference, string> = {
  transit: '公共交通',
  walk: '步行',
  taxi: '打车',
  drive: '自驾',
  bicycle: '骑行'
}

function todayISO(offsetDays = 0): string {
  const now = new Date()
  now.setDate(now.getDate() + offsetDays)
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

const form = reactive<TripFormData>({
  city: '',
  start_date: todayISO(),
  end_date: todayISO(2),
  travel_days: 1,
  transportation: '公共交通',
  accommodation: '经济型酒店',
  preferences: [],
  free_text_input: ''
})

let reservationKeySeed = 0

const prefs = reactive<TripPrefs>({
  transport: 'transit',
  current_place: '',
  depart_time: '09:00',
  reservations: [],
  threshold: 40
})

const errors = reactive<{ city: string; dates: string; reservations: string }>({
  city: '',
  dates: '',
  reservations: ''
})

const reservationModalOpen = ref(false)
const editingReservationIndex = ref<number | null>(null)
const reservationModalError = ref('')
const reservationDraft = reactive<ReservationEntry>({
  key: 0,
  name: '',
  date: '',
  time: '',
  advance: 10
})

const formExpanded = ref(true)
const planSwap = ref<HTMLElement | null>(null)
const planSwapping = ref(false)
let planSwapTimer: number | undefined
const loading = ref(false)
const waitSeconds = ref(0)
let waitTimer: number | undefined
const currentStep = ref(0)
let planningController: AbortController | undefined

const travelDays = computed(() => {
  if (!form.start_date || !form.end_date) return 1
  const start = new Date(`${form.start_date}T00:00:00`)
  const end = new Date(`${form.end_date}T00:00:00`)
  const diff = Math.round((end.getTime() - start.getTime()) / 86400000)
  return diff >= 0 ? diff + 1 : 1
})

const planButtonText = computed(() => travelDays.value > 1 ? '生成行程计划' : '生成当日计划')

const activeReservations = computed(() =>
  prefs.reservations.filter((item) => item.name.trim() && item.time)
)
const reservationSummary = computed(() =>
  activeReservations.value
    .map((item) => `${item.name}${item.date ? ` · ${item.date.slice(5)}` : ''} ${item.time}`)
    .join('；')
)
const collapsedSummary = computed(() => {
  const city = form.city || '未填目的地'
  const days = `${travelDays.value} 天`
  const res = activeReservations.value.length ? ` · ${activeReservations.value.length} 个预约` : ''
  return `${city} · ${days}${res}`
})

function openAddReservation() {
  if (prefs.reservations.length >= 8) return
  editingReservationIndex.value = null
  Object.assign(reservationDraft, {
    key: 0,
    name: '',
    date: form.start_date || todayISO(),
    time: '',
    advance: 10
  })
  reservationModalError.value = ''
  reservationModalOpen.value = true
}

function openEditReservation(index: number) {
  const item = prefs.reservations[index]
  if (!item) return
  editingReservationIndex.value = index
  Object.assign(reservationDraft, { ...item })
  reservationModalError.value = ''
  reservationModalOpen.value = true
}

function closeReservationModal() {
  reservationModalOpen.value = false
  editingReservationIndex.value = null
  reservationModalError.value = ''
}

function validateReservationDraft(): string {
  const name = reservationDraft.name.trim()
  if (!name) return '请填写预约景点名称'
  if (!reservationDraft.date) return '请选择预约日期'
  if (
    (form.start_date && reservationDraft.date < form.start_date) ||
    (form.end_date && reservationDraft.date > form.end_date)
  ) {
    return '预约日期需要在行程日期范围内'
  }
  const minutes = parseMinutes(reservationDraft.time)
  if (minutes === null) return '请选择预约时间'
  const keyName = name.replace(/\s+/g, '').toLowerCase()
  for (let index = 0; index < prefs.reservations.length; index += 1) {
    if (index === editingReservationIndex.value) continue
    const other = prefs.reservations[index]
    if (other.name.replace(/\s+/g, '').toLowerCase() === keyName) {
      return `预约景点「${name}」重复，请合并或删除重复项`
    }
    if (other.date === reservationDraft.date) {
      const otherMinutes = parseMinutes(other.time)
      if (otherMinutes !== null && Math.abs(otherMinutes - minutes) < 60) {
        return `同一天「${other.name}」与「${name}」的预约时间冲突，请至少间隔 60 分钟`
      }
    }
  }
  return ''
}

function saveReservation() {
  const error = validateReservationDraft()
  if (error) {
    reservationModalError.value = error
    return
  }
  const payload = {
    name: reservationDraft.name.trim(),
    date: reservationDraft.date,
    time: reservationDraft.time,
    advance: Number(reservationDraft.advance) || 10
  }
  if (editingReservationIndex.value === null) {
    reservationKeySeed += 1
    prefs.reservations.push({ key: reservationKeySeed, ...payload })
  } else {
    const item = prefs.reservations[editingReservationIndex.value]
    if (item) Object.assign(item, payload)
  }
  errors.reservations = ''
  closeReservationModal()
}

function removeReservation(index: number) {
  prefs.reservations.splice(index, 1)
  errors.reservations = ''
}

function parseMinutes(value: string): number | null {
  const match = /^(\d{1,2}):(\d{2})$/.exec((value || '').trim())
  if (!match) return null
  const hours = Number(match[1])
  const minutes = Number(match[2])
  if (hours > 23 || minutes > 59) return null
  return hours * 60 + minutes
}

function togglePreference(tag: string) {
  const index = form.preferences.indexOf(tag)
  if (index >= 0) form.preferences.splice(index, 1)
  else form.preferences.push(tag)
}

watch(
  () => form.start_date,
  (value) => {
    if (form.end_date && form.end_date < value) form.end_date = value
    for (const item of prefs.reservations) {
      if (!item.date || item.date < value) item.date = value
    }
  }
)

watch(
  () => form.end_date,
  (value) => {
    if (!value) return
    for (const item of prefs.reservations) {
      if (item.date && item.date > value) item.date = value
    }
  }
)

function validate(): boolean {
  errors.city = form.city ? '' : '请输入目的地城市'
  errors.dates = ''
  errors.reservations = ''
  if (!form.start_date || !form.end_date) {
    errors.dates = '请选择开始和结束日期'
  } else if (form.end_date < form.start_date) {
    errors.dates = '结束日期不能早于开始日期'
  } else if (travelDays.value > 30) {
    errors.dates = '单次行程最多规划 30 天'
  }
  if (!errors.dates) {
    const seen: Array<{ keyName: string; displayName: string; date: string; minutes: number }> = []
    for (let index = 0; index < prefs.reservations.length; index += 1) {
      const item = prefs.reservations[index]
      const name = item.name.trim()
      const hasInput = !!name || !!item.time
      if (!hasInput) continue
      const label = `预约 ${index + 1}`
      if (!name) {
        errors.reservations = `${label}：请填写预约景点名称`
        break
      }
      if (!item.date) {
        errors.reservations = `${label}：请选择预约日期`
        break
      }
      if (item.date < form.start_date || item.date > form.end_date) {
        errors.reservations = `${label}：预约日期需要在行程日期范围内`
        break
      }
      const minutes = parseMinutes(item.time)
      if (minutes === null) {
        errors.reservations = `${label}：请选择预约时间`
        break
      }
      const keyName = name.replace(/\s+/g, '').toLowerCase()
      if (seen.some((entry) => entry.keyName === keyName)) {
        errors.reservations = `预约景点「${name}」重复，请合并或移除重复项`
        break
      }
      const conflict = seen.find((entry) => entry.date === item.date && Math.abs(entry.minutes - minutes) < 60)
      if (conflict) {
        errors.reservations = `同一天「${conflict.displayName}」与「${name}」的预约时间冲突，请至少间隔 60 分钟`
        break
      }
      seen.push({ keyName, displayName: name, date: item.date, minutes })
    }
  }
  return !errors.city && !errors.dates && !errors.reservations
}

async function handleSubmit() {
  if (loading.value) return
  if (!validate()) return

  const activeReservationsPayload = prefs.reservations
    .map((item) => ({
      name: item.name.trim(),
      date: item.date,
      time: item.time,
      advance: Number(item.advance ?? 10)
    }))
    .filter((item) => item.name && item.time)
  const requestData: TripFormData = {
    city: form.city,
    start_date: form.start_date,
    end_date: form.end_date,
    travel_days: travelDays.value,
    transportation: transportLabels[prefs.transport],
    accommodation: form.accommodation,
    preferences: [...form.preferences],
    free_text_input: form.free_text_input,
    current_place: prefs.current_place || '',
    depart_time: prefs.depart_time || '09:00',
    reservations: activeReservationsPayload,
    reservation_name: activeReservationsPayload[0]?.name || '',
    reservation_date: activeReservationsPayload[0]?.date || '',
    reservation_time: activeReservationsPayload[0]?.time || '',
    reservation_advance: activeReservationsPayload[0]?.advance ?? 10
  }

  loading.value = true
  waitSeconds.value = 0
  currentStep.value = 0
  const controller = new AbortController()
  planningController = controller
  const requestId = crypto.randomUUID?.()
    ?? Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
  const started = performance.now()
  // 前 3 项合计 5-7 秒，最后一项约 20 秒；按固定节奏推进，避免后端返回过快导致加载一闪而过。
  const firstThreeMs = 5000 + Math.random() * 2000
  const lastStepMs = 19000 + Math.random() * 2000
  const stepBoundaries = [firstThreeMs * 0.3, firstThreeMs * 0.68, firstThreeMs]
  const totalLoadingMs = firstThreeMs + lastStepMs
  let timelineFinished = false
  let resolveTimeline: () => void = () => {}
  const timelineDone = new Promise<void>((resolve) => {
    resolveTimeline = resolve
  })
  const finishTimeline = () => {
    if (timelineFinished) return
    timelineFinished = true
    resolveTimeline()
  }
  controller.signal.addEventListener('abort', finishTimeline, { once: true })
  waitTimer = window.setInterval(() => {
    const elapsed = performance.now() - started
    waitSeconds.value = Math.floor(elapsed / 1000)
    let step = 0
    while (step < stepBoundaries.length && elapsed >= stepBoundaries[step]) step += 1
    currentStep.value = Math.min(step, generationSteps.length - 1)
    if (elapsed >= totalLoadingMs) finishTimeline()
  }, 100)
  try {
    sessionStorage.setItem('tripFormDraft', JSON.stringify({ form: requestData, prefs: { ...prefs } }))
  } catch {
    // 草稿存储失败时仍可尝试生成。
  }

  try {
    const response = await generateTripPlan(requestData, requestId, controller.signal)
    if (controller.signal.aborted) return
    if (response.success && response.data) {
      await timelineDone
      if (controller.signal.aborted) return
      currentStep.value = generationSteps.length
      sessionStorage.setItem('savedTrip', JSON.stringify({ plan: response.data, prefs: { ...prefs }, form: requestData }))
      sessionStorage.removeItem('tripPlan')
      sessionStorage.removeItem('tripPrefs')
      sessionStorage.removeItem('tripForm')
      sessionStorage.removeItem('tripAdjustments')
      router.push('/result')
    } else {
      message.error(response.message || '未能生成行程，请稍后重试')
    }
  } catch (error: any) {
    if (!controller.signal.aborted) message.error(error?.message || '生成行程失败，请检查后端服务后重试')
  } finally {
    controller.signal.removeEventListener('abort', finishTimeline)
    controller.abort()
    planningController = undefined
    window.clearInterval(waitTimer)
    loading.value = false
  }
}

onBeforeUnmount(() => {
  window.clearTimeout(planSwapTimer)
  planningController?.abort()
  window.clearInterval(waitTimer)
})

onMounted(() => {
  const savedExpanded = sessionStorage.getItem('planFormExpanded')
  if (savedExpanded === '0') formExpanded.value = false
})

watch(formExpanded, (value) => {
  try {
    sessionStorage.setItem('planFormExpanded', value ? '1' : '0')
  } catch {
    // 忽略存储失败
  }
})

function togglePlanExpanded(force?: boolean) {
  const next = force === undefined ? !formExpanded.value : force
  if (next === formExpanded.value) return
  const wrap = planSwap.value
  if (!wrap) {
    formExpanded.value = next
    return
  }
  const from = wrap.getBoundingClientRect().height
  planSwapping.value = true
  wrap.style.height = `${from}px`
  wrap.style.overflow = 'hidden'
  void wrap.offsetHeight
  formExpanded.value = next
  void nextTick(() => {
    const current = planSwap.value
    if (!current) return
    const fromHeight = current.style.height
    current.style.height = ''
    const target = current.getBoundingClientRect().height
    current.style.height = fromHeight
    void current.offsetHeight
    requestAnimationFrame(() => {
      current.style.height = `${target}px`
    })
  })
  window.clearTimeout(planSwapTimer)
  planSwapTimer = window.setTimeout(finishPlanSwap, 420)
}

function finishPlanSwap() {
  const wrap = planSwap.value
  if (wrap) {
    wrap.style.height = ''
    wrap.style.overflow = ''
  }
  planSwapping.value = false
  window.clearTimeout(planSwapTimer)
}

function onPlanSwapEnd(event: TransitionEvent) {
  if (event.target !== planSwap.value || event.propertyName !== 'height' || !planSwapping.value) return
  finishPlanSwap()
}

</script>

<style scoped>
.home-page {
  min-height: 100dvh;
  display: flex;
  flex-direction: column;
  background:
    radial-gradient(900px 520px at 80% 10%, rgba(0, 122, 255, .07), transparent 62%),
    radial-gradient(760px 480px at 10% 92%, rgba(175, 82, 222, .055), transparent 60%),
    #F5F5F7;
}

.home-brand-mark {
  width: 56px;
  height: 56px;
  margin-bottom: 18px;
}

.home-brand-mark img {
  display: block;
  width: 100%;
  height: 100%;
  filter: drop-shadow(0 6px 14px rgba(0, 113, 227, .18));
}

.home-lab {
  margin-top: 10px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: .02em;
  color: #86868B;
}

.home-main {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 4px clamp(16px, 4vw, 40px) 8px;
}

.home-grid {
  width: 100%;
  max-width: 1080px;
  display: grid;
  grid-template-columns: minmax(0, 430px) minmax(0, 570px);
  gap: clamp(28px, 4vw, 56px);
  align-items: center;
  justify-content: center;
}

/* 桌面端正列：固定可用高度，规划卡片展开/收起时左侧文案保持不动 */
@media (min-width: 1041px) {
  .home-grid {
    position: relative;
    height: calc(100dvh - 12px);
    grid-template-columns: minmax(0, 430px) minmax(0, 570px);
  }

  .home-copy {
    position: absolute;
    left: 0;
    top: 50%;
    transform: translateY(-50%);
    width: 430px;
  }

  .plan-card {
    grid-column: 2;
  }
}

@media (min-width: 1041px) and (max-height: 800px) {
  .home-main {
    align-items: flex-start;
  }

  .home-grid {
    align-items: start;
    padding-top: 18px;
  }

  .home-copy {
    top: 18px;
    transform: none;
  }
}

.home-h1 {
  font-size: clamp(38px, 4.2vw, 52px);
  line-height: 1.06;
  font-weight: 700;
  letter-spacing: -.035em;
  color: #1D1D1F;
}

.home-sub {
  max-width: 410px;
  margin-top: 16px;
  font-size: 16px;
  line-height: 1.6;
  color: #6E6E73;
  letter-spacing: -.005em;
}

.home-facts {
  list-style: none;
  margin: 26px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.home-facts li {
  position: relative;
  padding-left: 18px;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.5;
  color: #3A3A3C;
}

.home-facts li::before {
  content: "";
  position: absolute;
  left: 2px;
  top: 7px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--wl-indigo);
}

.plan-card {
  width: 100%;
  padding: 16px 24px;
  background: linear-gradient(180deg, rgba(255, 255, 255, .84), rgba(255, 255, 255, .72));
  backdrop-filter: var(--wl-glass-blur);
  -webkit-backdrop-filter: var(--wl-glass-blur);
  border: 1px solid var(--wl-glass-border);
  border-radius: 22px;
  box-shadow: var(--wl-glass-shadow);
}

.plan-head {
  display: flex;
  align-items: center;
}

.plan-head-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 2px 0;
  border: none;
  background: none;
  text-align: left;
  border-radius: 10px;
}

.plan-head-toggle h2 {
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -.02em;
  color: #1D1D1F;
}

.plan-chip {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  height: 28px;
  padding: 0 12px;
  border-radius: 999px;
  background: #F2F2F7;
  color: #6E6E73;
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
}

.plan-toggle-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: 50%;
  background: #F2F2F7;
  color: #6E6E73;
  transition: transform .2s var(--wl-ease), background .15s var(--wl-ease);
}

.plan-toggle-icon.open { transform: rotate(180deg); }

.plan-body {
  margin-top: 12px;
}

.res-block {
  margin-bottom: 12px;
}

.res-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
}

.plan-card .res-head .field-label {
  margin-bottom: 0;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
  color: #6E6E73;
}

.res-add {
  height: 28px;
  padding: 0 11px;
  border-radius: 999px;
  border: 1px solid var(--wl-blue-line);
  background: var(--wl-blue-soft);
  color: var(--wl-blue-strong);
  font-size: 12px;
  font-weight: 600;
}

.res-add:disabled {
  opacity: .5;
  cursor: not-allowed;
}

.res-block .res-cards {
  display: grid;
  gap: 8px;
}

.res-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--wl-line);
  border-radius: 12px;
  background: rgba(255, 255, 255, .68);
  cursor: pointer;
  transition: border-color .15s var(--wl-ease), background .15s var(--wl-ease);
}

.res-card:hover,
.res-card:focus-visible {
  border-color: var(--wl-blue-line);
  background: rgba(255, 255, 255, .92);
  outline: none;
}

.res-card-main {
  flex: 1;
  min-width: 0;
}

.res-card-title {
  font-size: 13px;
  font-weight: 600;
  color: #1D1D1F;
  line-height: 1.45;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.res-card-meta {
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
  color: #6E6E73;
  white-space: normal;
  word-break: break-word;
}

.res-card-meta .sep {
  margin: 0 4px;
  color: #A1A1A6;
}

.res-card-actions {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.res-card-edit {
  border: none;
  background: none;
  padding: 3px 5px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-blue-strong);
}

.res-card-edit:hover { background: var(--wl-blue-soft); }

.res-del {
  border: none;
  background: none;
  padding: 3px 5px;
  border-radius: 6px;
  font-size: 12px;
  color: #C2410C;
  font-weight: 600;
}

.res-del:hover { background: rgba(194, 65, 12, .08); }

.res-empty {
  padding: 10px 12px;
  border: 1px dashed var(--wl-line-strong, #D6D6DB);
  border-radius: 12px;
  background: rgba(255, 255, 255, .42);
  font-size: 12px;
  line-height: 1.55;
  color: #86868B;
}

/* 预约编辑弹窗 */
.res-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 18px;
  background: rgba(29, 29, 31, .28);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
}

.res-modal {
  width: min(520px, 100%);
  max-height: min(86dvh, 620px);
  overflow-y: auto;
  padding: 20px 20px 16px;
  border-radius: 22px;
  border: 1px solid rgba(255, 255, 255, .72);
  background: rgba(255, 255, 255, .97);
  box-shadow: 0 24px 70px rgba(0, 0, 0, .22);
}

.res-modal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.res-modal-eyebrow {
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
  letter-spacing: .02em;
  color: #86868B;
}

.res-modal-head h3 {
  margin: 3px 0 0;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -.02em;
  color: #1D1D1F;
}

.res-modal-close {
  width: 30px;
  height: 30px;
  flex: none;
}

.res-modal-body {
  margin-top: 16px;
}

.res-modal-body > .field {
  margin-bottom: 12px;
}

.res-modal-row {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1.25fr) minmax(0, 0.85fr);
  gap: 10px;
}

.res-modal-row .field {
  min-width: 0;
  margin-bottom: 0;
}

.res-modal-body .field-note,
.res-modal-body .field-error {
  margin: 8px 0 0;
}

.res-modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
}

.res-modal-enter-active,
.res-modal-leave-active {
  transition: opacity .18s var(--wl-ease);
}

.res-modal-enter-active .res-modal,
.res-modal-leave-active .res-modal {
  transition: transform .18s var(--wl-ease);
}

.res-modal-enter-from,
.res-modal-leave-to {
  opacity: 0;
}

.res-modal-enter-from .res-modal,
.res-modal-leave-to .res-modal {
  transform: translateY(8px) scale(.985);
}

@media (max-width: 520px) {
  .res-modal-row {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  }
  .res-modal-row .field:first-child {
    grid-column: 1 / -1;
  }
}

/* 收起后的信息摘要 */
.plan-collapsed {
  margin-top: 18px;
  padding-top: 2px;
}

.pc-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 18px;
}

.pc-item {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.pc-item span,
.pc-extra-row > span {
  font-size: 12px;
  font-weight: 600;
  line-height: 1.45;
  color: #86868B;
}

.pc-item b {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.4;
  color: #1D1D1F;
  word-break: break-word;
}

.pc-extra {
  margin-top: 16px;
  padding-top: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.pc-extra-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.pc-extra-row p {
  font-size: 13px;
  line-height: 1.5;
  color: #1D1D1F;
}

.pc-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.pc-tag {
  display: inline-flex;
  align-items: center;
  height: 26px;
  padding: 0 10px;
  border-radius: 999px;
  background: #F2F2F7;
  color: #3A3A3C;
  font-size: 12px;
  font-weight: 600;
}

.pc-edit {
  margin-top: 14px;
  width: 100%;
  height: 38px;
  border: 1px solid rgba(0, 0, 0, .1);
  border-radius: 12px;
  background: #F9F9FB;
  color: #1D1D1F;
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  transition: background .15s var(--wl-ease);
}

.pc-edit:hover { background: #F2F2F7; }
.pc-edit svg { transition: transform .22s var(--wl-ease); }
.pc-edit:hover svg { transform: translateY(1px); }

.plan-card .field {
  margin-bottom: 12px;
}

.plan-card .input,
.plan-card .select {
  height: 40px;
  font-size: 13px;
  border-radius: 10px;
  border-color: rgba(0, 0, 0, .14);
}

.plan-card :deep(.date-field),
.plan-card :deep(.time-field) {
  height: 40px;
}

.plan-card .input.has-icon { font-size: 14px; }

.plan-card .field > label,
.plan-card .field-label {
  margin-bottom: 6px;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
  color: #6E6E73;
}

.field-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 10px;
  margin-bottom: 12px;
}

.field-row-date {
  margin-bottom: 0;
}

.field-row .field {
  margin-bottom: 0;
}

.field-row-res {
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr) minmax(0, 0.9fr);
}

.field-row-trip {
  grid-template-columns: minmax(0, 1.25fr) minmax(0, 0.8fr) minmax(0, 1fr);
}

.field-note {
  margin: 8px 0 0;
  font-size: 12px;
  line-height: 1.55;
  color: #86868B;
}

.field-error {
  margin: 6px 0 0;
}

.seg-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 2px;
  padding: 3px;
  border-radius: 12px;
  background: #F2F2F7;
}

.seg-btn {
  height: 34px;
  padding: 0 4px;
  border-radius: 9px;
  border: none;
  background: transparent;
  color: #3A3A3C;
  font-size: 12px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  white-space: nowrap;
  transition: background .15s var(--wl-ease), color .15s var(--wl-ease), box-shadow .15s var(--wl-ease);
}

.seg-btn:hover { color: #1D1D1F; }

.seg-btn.on {
  background: #fff;
  color: #1D1D1F;
  font-weight: 600;
  box-shadow: 0 1px 3px rgba(0, 0, 0, .12), 0 0 0 .5px rgba(0, 0, 0, .04);
}

.textarea-sm {
  min-height: 48px;
  height: 48px;
  padding: 9px 12px;
  font-size: 13px;
  line-height: 1.45;
  border-radius: 10px;
  border-color: rgba(0, 0, 0, .14);
}

.plan-cta {
  height: 44px;
  margin-top: 4px;
  font-size: 15px;
  font-weight: 600;
  border-radius: 12px;
}

.plan-collapsed-view .plan-cta {
  margin-top: 10px;
}

.plan-swap {
  position: relative;
  transition: height .34s cubic-bezier(.4, 0, .2, 1);
}

.plan-swap > .plan-collapsed,
.plan-swap > .plan-body {
  transition: opacity .2s var(--wl-ease), transform .26s var(--wl-ease), visibility 0s linear .2s;
}

.plan-swap > .plan-collapsed {
  position: absolute;
  inset: 0;
  margin-top: 0;
  padding-top: 18px;
  overflow: hidden;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transform: translateY(-6px);
  animation: none;
}

.plan-swap > .plan-collapsed.active {
  position: static;
  overflow: visible;
  opacity: 1;
  visibility: visible;
  pointer-events: auto;
  transform: none;
  transition-delay: 0s;
}

.plan-swap > .plan-body {
  position: absolute;
  inset: 0;
  margin-top: 0;
  padding-top: 12px;
  overflow: hidden;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transform: translateY(6px);
  animation: none;
}

.plan-swap > .plan-body.active {
  position: static;
  overflow: visible;
  opacity: 1;
  visibility: visible;
  pointer-events: auto;
  transform: none;
  transition-delay: 0s;
}

@media (prefers-reduced-motion: reduce) {
  .plan-swap,
  .plan-swap > .plan-collapsed,
  .plan-swap > .plan-body { transition: none; }
}


.loading-overlay {
  position: fixed;
  inset: 0;
  z-index: 80;
  background:
    radial-gradient(760px 420px at 50% 0%, rgba(0, 122, 255, .10), transparent 64%),
    rgba(245, 245, 247, .94);
  backdrop-filter: blur(20px) saturate(160%);
  -webkit-backdrop-filter: blur(20px) saturate(160%);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

.gen-card {
  position: relative;
  width: min(580px, 100%);
  padding: 28px 30px 22px;
  border-radius: 28px;
  border: 1px solid rgba(255, 255, 255, .9);
  background: rgba(255, 255, 255, .94);
  backdrop-filter: blur(30px) saturate(180%);
  -webkit-backdrop-filter: blur(30px) saturate(180%);
  box-shadow: inset 0 1px 0 #fff, 0 0 0 .5px rgba(0, 0, 0, .05),
    0 26px 64px rgba(0, 20, 60, .13), 0 4px 12px rgba(0, 0, 0, .04);
}

.gen-head {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}

.gen-logo {
  width: 48px;
  height: 48px;
  flex: none;
  display: block;
  filter: drop-shadow(0 4px 8px rgba(0, 60, 150, .14));
}

.gen-heading { flex: 1; min-width: 0; }

.gen-title {
  font-size: 22px;
  line-height: 1.28;
  font-weight: 700;
  letter-spacing: -.025em;
  color: var(--wl-ink);
}

.gen-sub {
  margin-top: 4px;
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--wl-muted);
}

.gen-wait {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  margin-top: 2px;
  padding: 0 12px;
  border-radius: 999px;
  background: var(--wl-blue-soft);
  color: var(--wl-blue-deep);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.gen-wait b { font-size: 12.5px; font-weight: 700; }

.pulse {
  position: relative;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--wl-blue);
  flex: none;
}
.pulse::after {
  content: "";
  position: absolute;
  inset: -3px;
  border-radius: 50%;
  background: rgba(0, 122, 255, .28);
  animation: pulse 1.8s ease-out infinite;
}
@keyframes pulse {
  0% { transform: scale(.6); opacity: .9; }
  70%, 100% { transform: scale(1.9); opacity: 0; }
}

.gen-bar {
  position: relative;
  margin-top: 20px;
  height: 4px;
  border-radius: 999px;
  background: #E6E7EC;
  overflow: hidden;
}
.gen-bar-fill {
  display: block;
  width: var(--gen-progress);
  height: 100%;
  border-radius: 999px;
  background: var(--wl-blue);
  transition: width .45s var(--wl-ease);
}

.gen-steps {
  display: grid;
  gap: 4px;
  margin: 14px 0 0;
  padding: 0;
  list-style: none;
}
.gstep {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 44px;
  padding: 0 10px;
  border-radius: 14px;
  font-size: 14px;
  color: var(--wl-faint);
  transition: background .25s ease, color .25s ease;
}
.gstep.active {
  background: var(--wl-blue-soft);
  color: var(--wl-ink);
  font-weight: 650;
}
.gstep.done { color: var(--wl-muted); }
.gicon {
  width: 24px;
  height: 24px;
  flex: none;
  display: grid;
  place-items: center;
  border: 1.5px solid #D6D6DB;
  border-radius: 50%;
  font-size: 11.5px;
}
.gstep.done .gicon {
  border-color: transparent;
  background: var(--wl-blue-soft);
  color: var(--wl-blue-strong);
}
.gstep.active .gicon {
  position: relative;
  border: 1.5px solid rgba(0, 113, 227, .22);
  background: #fff;
  color: var(--wl-blue-strong);
  font-weight: 700;
}
.gstep.active .gicon::after {
  content: "";
  position: absolute;
  inset: -1.5px;
  border-radius: 50%;
  border: 2px solid transparent;
  border-top-color: var(--wl-blue-strong);
  border-right-color: var(--wl-blue-strong);
  animation: gen-spin .8s linear infinite;
}
.gen-check { animation: gen-check-in .24s var(--wl-ease) both; }
@keyframes gen-spin { to { transform: rotate(360deg); } }
@keyframes gen-check-in {
  from { opacity: 0; transform: scale(.65); }
  to { opacity: 1; transform: scale(1); }
}

.gen-foot {
  margin-top: 18px;
  padding-top: 15px;
  border-top: 1px solid rgba(60, 60, 67, .10);
  display: flex;
  align-items: flex-start;
  gap: 8px;
  color: var(--wl-faint);
}
.gen-foot > :first-child { margin-top: 1px; }
.gen-foot p {
  font-size: 12px;
  line-height: 1.65;
  color: var(--wl-faint);
}
.gen-foot strong { color: #4A4A4E; font-weight: 600; }

.fade-enter-active, .fade-leave-active { transition: opacity .22s var(--wl-ease); }
.fade-enter-active .gen-card, .fade-leave-active .gen-card { transition: transform .22s var(--wl-ease); }
.fade-enter-from, .fade-leave-to { opacity: 0; }
.fade-enter-from .gen-card { transform: translateY(8px) scale(.985); }
.fade-leave-to .gen-card { transform: translateY(-4px); }

@media (prefers-reduced-motion: reduce) {
  .pulse::after, .gen-check, .gstep.active .gicon::after { animation: none; }
  .gen-bar-fill, .gstep, .fade-enter-active .gen-card, .fade-leave-active .gen-card {
    transition: none;
  }
  .fade-enter-from .gen-card, .fade-leave-to .gen-card { transform: none; }
}

.optional-fields { display: grid; gap: 0; }

@media (max-width: 1040px) {
  .home-main {
    align-items: flex-start;
    padding-top: 8px;
  }

  .home-grid {
    max-width: 580px;
    grid-template-columns: minmax(0, 1fr);
    gap: 22px;
    height: auto;
    padding-top: 0;
  }

  .home-copy {
    position: static;
    transform: none;
    width: auto;
  }

  .plan-card {
    grid-column: auto;
  }

  .home-sub { max-width: none; }
  .home-facts { margin-top: 18px; }
}

@media (max-width: 640px) {
  .gen-card { padding: 22px 18px 18px; border-radius: 24px; }
  .gen-head { flex-wrap: wrap; }
  .gen-logo { width: 44px; height: 44px; }
  .gen-heading { flex: 1 1 calc(100% - 58px); }
  .gen-wait { order: 3; margin-top: 0; margin-left: 58px; }
  .gen-title { font-size: 20px; }
  .gen-foot p { font-size: 11.5px; }
}

@media (max-width: 520px) {
  .home-main { padding: 4px 14px 24px; }
  .home-brand-mark { width: 46px; height: 46px; margin-bottom: 14px; }
  .home-h1 { font-size: 34px; }
  .home-sub { font-size: 15px; }
  .home-facts { display: none; }
  .plan-card { padding: 16px 14px; border-radius: 18px; }
  .pc-grid { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .seg-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .field-row-res { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
  .field-row-res .field:first-child { grid-column: 1 / -1; }
  .field-row-trip { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
  .field-row-trip .field:first-child { grid-column: 1 / -1; }
}
</style>
