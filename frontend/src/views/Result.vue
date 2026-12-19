<template>
  <div class="result-page">
    <header class="topbar">
      <div class="topbar-left">
        <button type="button" class="icon-btn" title="返回修改输入" aria-label="返回修改输入" @click="goBack">
          <AppIcon name="arrow-left" :size="18" />
        </button>
        <span class="trip-title">{{ headerTitle }}</span>
        <span v-if="dateLabel" class="trip-date">{{ dateLabel }}</span>
        <span class="saved">已保存</span>
      </div>
      <div class="topbar-right">
        <span class="badge" :class="statusBadge.cls"><span class="dot" />{{ statusBadge.text }}</span>
        <button
          v-if="hasPersonalTips"
          type="button"
          class="btn btn-secondary btn-export trip-btn desktop-tips"
          :class="{ active: showTripPopup }"
          :aria-pressed="showTripPopup"
          title="显示或收起个性化提示"
          aria-label="显示或收起个性化提示"
          @click="toggleTripTips"
        >
          <AppIcon name="flag" :size="15" />
          <span>提示</span>
        </button>
        <a-dropdown :trigger="['click']" placement="bottomRight">
          <button type="button" class="btn btn-secondary btn-export" aria-label="行程操作">
            <AppIcon name="download" :size="15" />
            <span class="export-label">导出</span>
          </button>
          <template #overlay>
            <a-menu @click="handleExport">
              <a-menu-item v-if="hasPersonalTips" key="tips" class="mobile-menu-item">个性化提示</a-menu-item>
              <a-menu-item key="txt">导出文本行程（.txt）</a-menu-item>
              <a-menu-item key="print">打印 / 另存为 PDF</a-menu-item>
            </a-menu>
          </template>
        </a-dropdown>
      </div>
    </header>

    <div v-if="!tripPlan" class="missing-state">
      <div class="missing-card">
        <div class="missing-title">没有找到行程数据</div>
        <div class="missing-text">请先回首页生成一份行程。</div>
        <button type="button" class="btn btn-primary btn-sm" @click="goBack">返回首页</button>
      </div>
    </div>

    <div v-else class="workspace" :class="{ 'panel-closed': !panelOpen, 'detail-open': selectedStopDetail || selectedLegDetail || showTripPopup }">
      <aside v-show="panelOpen" class="panel">
        <button type="button" class="sheet-handle" aria-label="收起行程面板，查看地图" @click="panelOpen = false" />
        <div class="tabs" role="tablist" aria-label="行程视图">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            type="button"
            class="tab"
            :class="{ active: activeTab === tab.key }"
            role="tab"
            :aria-selected="activeTab === tab.key"
            @click="switchTab(tab.key)"
          >
            {{ tab.label }}
            <span v-if="tab.key === 'adjust' && showAdjustDot" class="tab-dot" />
          </button>
          <button
            type="button"
            class="icon-btn panel-collapse"
            title="收起侧栏"
            aria-label="收起侧栏"
            @click="panelOpen = false"
          >
            <AppIcon name="arrow-left" :size="16" />
          </button>
        </div>

        <div v-if="tripPlan.days.length > 1 && activeTab !== 'trip'" class="day-switch" role="tablist" aria-label="选择日期">
          <button
            v-for="(d, idx) in tripPlan.days"
            :key="d.date"
            type="button"
            class="day-chip"
            :class="{ on: idx === dayIndex }"
            role="tab"
            :aria-selected="idx === dayIndex"
            @click="switchDay(idx)"
          >
            Day {{ idx + 1 }}<span class="num">{{ shortDate(d.date) }}</span>
          </button>
        </div>

        <button
          v-if="unmetRequirementNotes.length"
          type="button"
          class="req-alert no-print"
          role="alert"
          @click="openTripOverview"
        >
          <span class="req-alert-ic"><AppIcon name="alert" :size="16" /></span>
          <span class="req-alert-main">
            <span class="req-alert-title">{{ unmetRequirementNotes.length }} 项条件未满足</span>
            <span class="req-alert-text">{{ unmetRequirementNotes[0].note }}</span>
          </span>
          <AppIcon name="chevron-right" :size="14" class="req-alert-arrow" />
        </button>

        <div class="panel-body-wrap">
        <div ref="panelBody" class="panel-body scroll-thin">
          <!-- 首次核算骨架 -->
          <div v-if="inlineSkeleton" class="skeleton-pane" aria-label="正在核算当日路线">
            <div class="skeleton sk-next" />
            <div class="skeleton sk-line" />
            <div v-for="i in 5" :key="i" class="sk-row">
              <div class="skeleton sk-time" />
              <div class="skeleton sk-pin" />
              <div class="skeleton sk-card" />
            </div>
          </div>

          <template v-else>
            <div v-if="showErrorBanner" class="refresh-bar error">
              <AppIcon name="alert" :size="15" />
              <span class="bar-text">{{ errorBannerText }}</span>
              <button type="button" class="text-link bar-action" @click="retryAnalyze">重试</button>
            </div>
            <div v-else-if="loading && analysis" class="refresh-bar">
              <span class="spinner sm" />
              <span>正在重新核算路线与天气…</span>
            </div>

            <ItineraryPane
              v-if="activeTab === 'itinerary'"
              :plan="currentPlan"
              :alerts="currentAnalysis?.alerts ?? []"
              :selected-stop-id="selectedStopId"
              :selected-leg-key="selectedLegKey"
              :compact="compact"
              :day-number="dayIndex + 1"
              :date-label="dateLabel"
              :applied-label="appliedNextLabel"
              :replaced-from-name="appliedReplacedName"
              :photos="photos"
              :loading-photos="loadingPhotos"
              :meals="day?.meals ?? []"
              :leg-colors="currentLegColors"
              :action-label="itineraryActionLabel"
              @select-stop="selectStop"
              @select-leg="selectLeg"
              @adjust-stop="selectAdjustTarget"
              @go-adjust="goAdjust"
              @toggle-compact="compact = !compact"
            />

            <template v-else-if="activeTab === 'adjust'">
              <form class="revision-card" @submit.prevent="requestRevision">
                <label for="revision-input">输入修改要求</label>
                <textarea
                  id="revision-input"
                  v-model="revisionInput"
                  class="textarea"
                  maxlength="300"
                  rows="2"
                  placeholder="例如 10:30 出发，或把豫园换成附近的室内景点"
                  :disabled="applying"
                  @input="clearRevision()"
                />
                <div class="revision-actions">
                  <span>{{ dateLabel }}</span>
                  <button type="submit" class="btn btn-primary btn-sm revision-submit" :disabled="loading || revisionBusy || applying || !revisionInput.trim()">
                    <span v-if="revisionBusy" class="spinner sm" aria-hidden="true" />
                    <span>预览调整</span>
                  </button>
                </div>
                <p v-if="revisionError" class="revision-error" role="alert">{{ revisionError }}</p>
                <div v-if="revisionPreview" class="revision-result" aria-live="polite">
                  <strong>{{ revisionPreview.change }}</strong>
                  <p>
                    交通耗时 {{ currentPlan.totals.travel_minutes }} → {{ revisionPreview.analysis.baseline.totals.travel_minutes }} 分钟
                    <template v-for="booking in revisionPreview.analysis.baseline.reservations" :key="booking.stop_id">
                      · {{ booking.stop_name }} {{ booking.status === 'ok' ? `余量 ${booking.slack_minutes} 分钟` : booking.status === 'late' ? `迟到 ${booking.late_minutes} 分钟` : '—' }}
                    </template>
                  </p>
                  <ol class="revision-stops">
                    <li v-for="stop in revisionPreview.analysis.baseline.stops" :key="stop.id">
                      <span class="num">{{ stop.arrive || '—' }}</span> {{ stop.name }}
                    </li>
                  </ol>
                  <p v-for="issue in revisionPreview.blockers" :key="issue" class="revision-error">{{ issue }}</p>
                  <p v-for="warning in revisionPreview.warnings" :key="warning" class="revision-warning">{{ warning }}</p>
                  <div class="revision-actions">
                    <button type="button" class="btn btn-secondary btn-sm" :disabled="applying" @click="clearRevision()">取消预览</button>
                    <button type="button" class="btn btn-primary btn-sm revision-apply-btn" :disabled="!revisionPreview.can_apply || applying" @click="applyRevision">
                      <span v-if="applying" class="spinner sm" aria-hidden="true" />
                      <span>{{ applying ? '正在应用…' : '应用调整' }}</span>
                    </button>
                  </div>
                  <div v-if="applying" class="revision-result-mask" role="status" aria-label="正在应用调整">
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
              </form>
              <div class="revision-below">
                <template v-if="!revisionPreview">
                  <div v-if="applied?.kind === 'request'" class="revision-card">
                    <strong>已应用 · {{ applied.change }}</strong>
                    <div class="revision-actions">
                      <button type="button" class="btn btn-secondary btn-sm" @click="restorePlan()">恢复初始行程</button>
                      <button type="button" class="btn btn-secondary btn-sm" @click="switchTab('itinerary')">查看当前行程</button>
                    </div>
                  </div>
                  <AdjustPane
                    v-if="analysis"
                    :analysis="analysis"
                    :suggestions-analysis="adjustAnalysis"
                    :suggestions-loading="suggestionsLoading"
                    :applying="applying"
                    :selected-option-id="selectedOptionId"
                    :applied="appliedView"
                    :applied-kind="appliedViewKind"
                    :applied-auto="applied?.auto ?? false"
                    :applied-stop-id="applied?.affectedStopId ?? null"
                    :applied-plan="applied?.plan ?? null"
                    :applied-candidate="applied?.candidate ?? null"
                    :radius-meters="800"
                    :target-stop-id="adjustTargetId"
                    @select-option="selectedOptionId = $event"
                    @select-target="selectAdjustTarget"
                    @apply="handleApply"
                    @restore="restorePlan(false)"
                    @keep="keepOriginal"
                    @view-route="viewAppliedRoute"
                    @go-back-home="goBack"
                  />
                </template>
                <div
                  v-if="revisionBusy || (applying && !revisionPreview)"
                  class="revision-loading-mask"
                  role="status"
                  aria-label="正在核算调整预览"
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
            </template>

            <SummaryPane
              v-else-if="activeTab === 'summary' && currentAnalysis && currentDay"
              :day="currentDay"
              :trip="currentTrip ?? undefined"
              :analysis="currentAnalysis"
              :threshold="threshold"
              @update:threshold="updateThreshold"
            />

            <div v-else-if="activeTab === 'summary'" class="fallback-card">
              <div class="fallback-title">摘要数据暂不可用</div>
              <div class="fallback-text">核算未成功，预算与天气暂不可用。</div>
            </div>

            <TripSummaryPane
              v-else-if="activeTab === 'trip' && currentTrip"
              :trip="currentTrip"
              :analysis="currentAnalysis"
              :has-adjustments="Object.keys(confirmedByDate).length > 0"
            />
          </template>
        </div>
          <div v-if="showRefreshMask" class="panel-refresh-mask" role="status" aria-label="正在核算当日路线">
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

        <div
          v-if="day && !(loading && !analysis)"
          class="panel-footer"
          role="button"
          tabindex="0"
          @click="switchTab('summary')"
          @keydown.enter.prevent="switchTab('summary')"
        >
          <span class="pf-left"><AppIcon name="receipt" :size="14" />摘要</span>
          <span class="pf-right">
            {{ footerSummary }}
            <AppIcon name="chevron-down" :size="13" />
          </span>
        </div>
      </aside>

      <button
        v-if="!panelOpen"
        type="button"
        class="panel-reopen no-print"
        aria-label="展开行程侧栏"
        @click="reopenPanel"
      >
        <AppIcon name="layers" :size="16" />
        <span>行程</span>
      </button>

      <section class="map-pane" aria-label="当日路线地图">
        <ResultMap
          :plan="showSolid ? mapPlan : null"
          :old-plan="mapOldVisible ? mapComparisonPlan : null"
          :show-old="mapOldVisible"
          :selected-stop-id="selectedStopId"
          :focus-target="mapFocusTarget"
          :selected-leg-key="selectedLegKey"
          :leg-colors="mapLegColors"
          :show-labels="showLabels"
          :panel-open="panelOpen"
          :detail-open="!!(selectedStopDetail || selectedLegDetail || showTripPopup)"
          @select-stop="selectStop"
          @select-leg="selectLeg"
        />

        <div v-if="showMapLoading" class="map-loading">
          <div class="map-loading-card"><span class="spinner" />正在核算路线与天气…</div>
        </div>

        <div class="map-chips no-print" role="group" aria-label="地图图层">
          <button type="button" class="map-chip" :class="{ on: showSolid }" :aria-pressed="showSolid" @click="showSolid = !showSolid">
            <span class="sw solid" />{{ solidChipLabel }}
          </button>
          <button
            type="button"
            class="map-chip"
            :class="{ on: mapOldVisible, disabled: !mapOldAvailable || activeTab !== 'itinerary' }"
            :disabled="!mapOldAvailable || activeTab !== 'itinerary'"
            :aria-pressed="mapOldVisible"
            :title="mapOldAvailable ? '叠加显示原计划路线' : '应用调整后可叠加显示原计划'"
            @click="toggleOldLayer"
          >
            <span class="sw dash" />原计划
          </button>
          <button type="button" class="map-chip" :class="{ on: showLabels }" :aria-pressed="showLabels" @click="showLabels = !showLabels">
            <span class="sw dot" />站点名
          </button>
        </div>

        <div
          v-if="analysis"
          class="map-weather"
          :class="{ 'with-popup': !!selectedStopDetail || !!selectedLegDetail || showTripPopup }"
        >
          <AppIcon name="cloud" :size="14" />
          <span>{{ currentAnalysis?.weather.status === 'ok' ? `Open-Meteo · ${currentAnalysis.weather.updated_at || '--:--'} 更新` : 'Open-Meteo · 暂无天气数据' }}</span>
        </div>

        <div class="map-legend" aria-label="图例">
          <span v-if="showSolid" class="lg"><span class="l-solid" />{{ solidChipLabel }}</span>
          <span v-if="mapOldVisible" class="lg"><span class="l-dash" />原计划</span>
          <span v-if="showSolid" class="lg"><span class="l-dot blue" />{{ activeTab === 'adjust' && !applied ? '候选点' : '下一站' }}</span>
          <span v-if="showSolid && mapPlan?.stops.some((s) => s.kind === 'hotel')" class="lg"><span class="l-dot green" />住宿</span>
          <span v-if="mapOldVisible" class="lg"><span class="l-dot faint" />被替换站点</span>
          <span v-if="showRainLegend" class="lg"><span class="l-dot amber" />降雨影响</span>
        </div>

        <transition name="pop">
        <div
          v-if="selectedStopDetail && !selectedLegDetail"
          class="stop-popup no-print"
          role="dialog"
          aria-label="景点详情"
        >
          <div v-if="selectedStopDetail.photo?.photo_url && !failedPhotos[stopPhotoKey(selectedStopDetail.stop)]" class="sp-photo">
            <img
              :src="selectedStopDetail.photo.photo_url"
              :alt="`${selectedStopDetail.stop.name} 实景照片`"
              @error="markPhotoFailed(stopPhotoKey(selectedStopDetail.stop))"
            />
            <span class="sp-credit">{{ selectedStopDetail.photo.credit }}</span>
          </div>
          <div v-else-if="loadingPhotos.has(stopPhotoKey(selectedStopDetail.stop))" class="refresh-bar" role="status">
            <span class="spinner sm" />正在读取景点图片…
          </div>
          <div class="sp-head">
            <div class="sp-head-main">
              <div class="sp-title">{{ selectedStopDetail.stop.name }}</div>
              <div class="sp-sub">
                <template v-if="selectedStopDetail.hotelInfo">
                  住宿<span class="sep">·</span>{{ selectedStopDetail.hotelInfo.type || selectedStopDetail.stop.category }}
                  <template v-if="selectedStopDetail.stop.kind === 'hotel'"><span class="sep">·</span>当日酒店</template>
                  <template v-else><span class="sep">·</span>{{ selectedStopDetail.stop.is_start && selectedStopDetail.isLaterDay ? '前一晚酒店' : '出发酒店' }}</template>
                </template>
                <template v-else>
                  {{ selectedStopDetail.stop.category }}
                  <span class="sep">·</span>{{ indoorLabel(selectedStopDetail.stop) }}
                  <template v-if="!selectedStopDetail.stop.is_start">
                    <span class="sep">·</span>停留 {{ selectedStopDetail.stop.stay_minutes }} 分钟
                  </template>
                </template>
              </div>
            </div>
            <button type="button" class="icon-btn sp-close" aria-label="关闭景点详情" @click="selectedStopId = null">
              <AppIcon name="x" :size="16" />
            </button>
          </div>
          <div class="sp-body scroll-thin">
            <div class="sp-timerow num">
              <div class="sp-time-item">
                <span>{{ selectedStopDetail.stop.kind === 'hotel' ? '计划到店' : selectedStopDetail.stop.is_start ? '计划出发' : '到达' }}</span>
                <b>{{ selectedStopDetail.stop.arrive || '—' }}</b>
              </div>
              <div v-if="!selectedStopDetail.stop.is_start" class="sp-time-item">
                <span>{{ selectedStopDetail.stop.kind === 'hotel' ? '次日出发' : '离开' }}</span>
                <b>{{ selectedStopDetail.stop.kind === 'hotel' ? (nextHotelDeparture || '—') : (selectedStopDetail.stop.depart || '—') }}</b>
              </div>
              <div class="sp-time-item">
                <span>{{ selectedStopDetail.hotelInfo ? '住宿' : '停留' }}</span>
                <b>{{ selectedStopDetail.hotelInfo ? '1 晚' : selectedStopDetail.stop.is_start ? '出发' : `${selectedStopDetail.stop.stay_minutes} 分钟` }}</b>
              </div>
            </div>

            <div
              v-if="selectedStopDetail.stop.reservation"
              class="sp-note-line"
              :class="selectedStopDetail.stop.reservation_status === 'ok' ? 'ok' : selectedStopDetail.stop.reservation_status === 'late' ? 'bad' : 'warn'"
            >
              <AppIcon name="lock" :size="13" />
              <span v-if="selectedStopDetail.stop.reservation_status === 'ok'">
                预约 {{ selectedStopDetail.stop.reservation.time }}，最迟 {{ selectedStopDetail.stop.reservation.latest_arrival }} 到达，余量 +{{ selectedStopDetail.stop.slack_minutes }} 分钟
              </span>
              <span v-else-if="selectedStopDetail.stop.reservation_status === 'late'">
                预约 {{ selectedStopDetail.stop.reservation.time }}，最迟 {{ selectedStopDetail.stop.reservation.latest_arrival }} 到达，预计迟到 {{ selectedStopDetail.stop.late_minutes }} 分钟
              </span>
              <span v-else>预约 {{ selectedStopDetail.stop.reservation.time }}，可达性—</span>
            </div>

            <div v-if="selectedStopDetail.stop.rain_hit" class="sp-note-line warn">
              <AppIcon name="rain" :size="13" />
              <span>{{ selectedStopDetail.stop.rain_window }} 降雨概率 {{ selectedStopDetail.stop.rain_probability }}%，{{ selectedStopDetail.stop.name }}为户外项目</span>
            </div>

            <div v-if="selectedStopDetail.hotelInfo" class="sp-hotel">
              <div class="sp-hotel-row"><span>类型</span><b>{{ selectedStopDetail.hotelInfo.type || '住宿' }}</b></div>
              <div class="sp-hotel-row"><span>价格范围</span><b>{{ selectedStopDetail.hotelInfo.price_range || '未提供' }}</b></div>
              <div class="sp-hotel-row"><span>评分</span><b>{{ selectedStopDetail.hotelInfo.rating || '未提供' }}</b></div>
              <div class="sp-hotel-row"><span>预估费用</span><b>{{ selectedStopDetail.hotelInfo.estimated_cost ? `¥${selectedStopDetail.hotelInfo.estimated_cost}/晚` : '未提供' }}</b></div>
              <div v-if="selectedStopDetail.hotelInfo.address" class="sp-hotel-row"><span>地址</span><b>{{ selectedStopDetail.hotelInfo.address }}</b></div>
            </div>
            <p v-if="selectedStopDetail.stop.address && !selectedStopDetail.hotelInfo" class="sp-address">
              <AppIcon name="pin" :size="13" />
              <span>{{ selectedStopDetail.stop.address }}</span>
            </p>
            <p v-if="selectedStopDetail.stop.description" class="sp-desc">{{ selectedStopDetail.stop.description }}</p>
            <p v-if="selectedStopDetail.stop.indoor === null" class="sp-desc muted">室内外属性未标注，未自动计入降雨提醒。</p>

            <div class="sp-actions">
              <button
                v-if="selectedStopDetail.incomingLeg"
                type="button"
                class="text-link"
                @click="selectLeg(selectedStopDetail.incomingLeg.index)"
              >
                查看上一路段<AppIcon name="arrow-right" :size="13" />
              </button>
              <button
                v-if="!selectedStopDetail.stop.is_start && selectedStopDetail.stop.kind === 'attraction' && !selectedStopDetail.stop.reservation"
                type="button"
                class="text-link"
                @click="selectAdjustTarget(selectedStopDetail.stop.id)"
              >
                {{ selectedStopDetail.stop.rain_hit ? '查看室内备选' : '查看替换建议' }}<AppIcon name="arrow-right" :size="13" />
              </button>
              <button
                v-if="selectedStopDetail.stop.reservation"
                type="button"
                class="text-link"
                @click="selectAdjustTarget(selectedStopDetail.stop.id)"
              >
                预约选项（可放弃）<AppIcon name="arrow-right" :size="13" />
              </button>
            </div>
          </div>
        </div>
        </transition>

        <transition name="pop">
        <div v-if="selectedLegDetail" class="leg-popup no-print" role="dialog" aria-label="路段详情">
          <div class="pop-head">
            <div class="pop-route">
              <span class="pop-leg-dot" :style="{ background: selectedLegDetail.color }" />
              <span class="pop-stop">{{ selectedLegDetail.leg.from_name }}</span>
              <AppIcon name="arrow-right" :size="14" />
              <span class="pop-stop">{{ selectedLegDetail.leg.to_name }}</span>
            </div>
            <button type="button" class="icon-btn pop-close" aria-label="关闭路段详情" @click="selectedLegKey = null">
              <AppIcon name="x" :size="16" />
            </button>
          </div>
          <div class="pop-body">
            <div class="pop-line">
              <span class="badge" :class="legStatusBadge(selectedLegDetail.leg.status).cls">
                <span class="dot" />{{ legStatusBadge(selectedLegDetail.leg.status).text }}
              </span>
              <span class="pop-mode">
                <AppIcon :name="selectedLegDetail.leg.mode === 'walk' ? 'walk' : selectedLegDetail.leg.mode === 'drive' ? 'car' : selectedLegDetail.leg.mode === 'bicycle' ? 'bike' : 'bus'" :size="15" />
                {{ legSummary(selectedLegDetail.leg) }}
              </span>
            </div>
            <div class="pop-meta num">
              <template v-if="selectedLegDetail.leg.duration_seconds != null">
                约 {{ selectedLegDetail.leg.duration_minutes }} 分钟
              </template>
              <template v-else>耗时—</template>
              <template v-if="selectedLegDetail.leg.distance_meters != null">
                · {{ formatDistance(selectedLegDetail.leg.distance_meters) }}
              </template>
              <template v-if="selectedLegDetail.leg.mode === 'transit'">
                · 换乘 {{ selectedLegDetail.leg.transfers ?? 0 }} 次 · 步行 {{ selectedLegDetail.leg.walking_distance_meters ?? 0 }} 米
              </template>
            </div>
            <div v-if="selectedLegDetail.leg.status_reason" class="pop-reason">{{ selectedLegDetail.leg.status_reason }}</div>
            <div class="pop-source">
              起点 {{ selectedLegDetail.leg.from_name }} · 终点 {{ selectedLegDetail.leg.to_name }}<br />
              查询时间 {{ selectedLegDetail.leg.query_time || '--:--' }} · 来源 高德路径规划 2.0
            </div>
            <a
              v-if="selectedLegDetail.leg.amap_uri"
              class="btn btn-primary btn-sm pop-link"
              :href="selectedLegDetail.leg.amap_uri"
              target="_blank"
              rel="noopener noreferrer"
            >
              在高德网页查看路线<AppIcon name="external" :size="13" />
            </a>
          </div>
        </div>
        </transition>

        <transition name="pop">
          <div v-if="showTripPopup" class="trip-popup no-print" role="dialog" aria-label="个性化提示">
            <PersonalTipsCard :trip="tripPlan!" closable @close="tripCardOpen = false" />
          </div>
        </transition>
      </section>
    </div>
    <article v-if="tripPlan" class="print-itinerary">{{ buildTextItinerary() }}</article>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import AppIcon from '@/components/AppIcon.vue'
import ItineraryPane from '@/components/ItineraryPane.vue'
import AdjustPane from '@/components/AdjustPane.vue'
import SummaryPane from '@/components/SummaryPane.vue'
import TripSummaryPane from '@/components/TripSummaryPane.vue'
import PersonalTipsCard from '@/components/PersonalTipsCard.vue'
import ResultMap from '@/components/ResultMap.vue'
import { legColorMap } from '@/utils/routeColors'
import { analyzeTrip, fetchAttractionPhoto, stopPhotoKey, previewTripRevision, type AnalyzeRequest, type RevisionPreview } from '@/services/api'
import type { PhotoInfo } from '@/services/api'
import { buildDayRequest, showRainAtThreshold, stopsFromPlan, unverifiedDay } from '@/services/dayItinerary'
import type {
  AnalyzeResponse,
  CandidateItem,
  PlanLeg,
  PlanResult,
  PlanStop,
  TripPlan,
  TripPrefs
} from '@/types'

const router = useRouter()
const route = useRoute()


type TabKey = 'itinerary' | 'adjust' | 'summary' | 'trip'
type AppliedKind = 'candidate' | 'skip' | 'drop' | 'request'

interface AppliedState {
  kind: AppliedKind
  candidate: CandidateItem | null
  plan: PlanResult
  affectedStopId: string
  affectedStopName: string
  auto: boolean
  change?: string
  input?: AnalyzeRequest
  analysis?: AnalyzeResponse
}

const tabs: Array<{ key: TabKey; label: string }> = [
  { key: 'itinerary', label: '行程' },
  { key: 'adjust', label: '调整' },
  { key: 'summary', label: '摘要' },
  { key: 'trip', label: '全程' }
]

const tripPlan = ref<TripPlan | null>(null)
const prefs = reactive<TripPrefs>({
  transport: 'transit',
  current_place: '',
  depart_time: '09:00',
  reservations: [],
  threshold: 40
})

const dayIndex = ref(0)
const analysis = ref<AnalyzeResponse | null>(null)
const loading = ref(true)
const errorMsg = ref('')
const activeTab = ref<TabKey>('itinerary')
const selectedStopId = ref<string | null>(null)
const selectedLegKey = ref<number | null>(null)
// 调整页当前选择的景点（随时可切换为当天任意景点）
const adjustTargetId = ref<string | null>(null)
// 右侧提示默认收起，通过顶栏「提示」或未满足条件入口按需打开，避免遮挡地图
const tripCardOpen = ref(false)

// 同一会话内按天缓存核算结果，短时间切回或刷新不重复请求
interface CachedAnalysis {
  key: string
  at: number
  res: AnalyzeResponse
}
const analysisCache = new Map<number, CachedAnalysis>()
const ANALYSIS_CACHE_TTL = 120000
interface CachedSuggestions {
  key: string
  at: number
  res: AnalyzeResponse
}
const suggestionCache = new Map<string, CachedSuggestions>()
const SUGGESTION_CACHE_TTL = 120000
const selectedOptionId = ref<string | null>(null)
const confirmedByDate = ref<Record<string, AppliedState>>({})
const applied = computed({
  get: () => confirmedByDate.value[day.value?.date || ''] ?? null,
  set: (value: AppliedState | null) => {
    const date = day.value?.date
    if (!date) return
    if (value) confirmedByDate.value[date] = value
    else delete confirmedByDate.value[date]
    try {
      sessionStorage.setItem('tripAdjustments', JSON.stringify(confirmedByDate.value))
    } catch {
      // 当前页面仍保留已确认的调整。
    }
  }
})
const suggestions = ref<AnalyzeResponse | null>(null)
const suggestionsLoading = ref(false)
let suggestionsController: AbortController | undefined
let suggestionsSeq = 0
const revisionInput = ref('')
const revisionPreview = ref<RevisionPreview | null>(null)
const revisionError = ref('')
const revisionBusy = ref(false)
const applying = ref(false)
let applyController: AbortController | undefined
let revisionController: AbortController | undefined
let analysisController: AbortController | undefined
const REFRESH_ANIMATION_MS = 1650
const threshold = ref(40)
const compact = ref(false)
const showSolid = ref(true)
const showOldRoute = ref(false)
const showLabels = ref(true)
const panelOpen = ref(true)
const photos = reactive<Record<string, PhotoInfo>>({})
const failedPhotos = reactive<Record<string, boolean>>({})
const panelBody = ref<HTMLDivElement | null>(null)

let requestSeq = 0
let thresholdTimer: number | undefined
let mounted = true

const day = computed(() => tripPlan.value?.days[dayIndex.value] ?? null)

function formatDateLabel(dateStr: string | undefined): string {
  if (!dateStr) return ''
  const dt = new Date(`${dateStr}T00:00:00`)
  if (Number.isNaN(dt.getTime())) return dateStr
  const week = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][dt.getDay()]
  return `${dt.getMonth() + 1}月${dt.getDate()}日 ${week}`
}

function shortDate(dateStr: string | undefined): string {
  if (!dateStr) return ''
  const dt = new Date(`${dateStr}T00:00:00`)
  if (Number.isNaN(dt.getTime())) return dateStr
  return `${dt.getMonth() + 1}/${dt.getDate()}`
}

const dateLabel = computed(() => formatDateLabel(day.value?.date))
const headerTitle = computed(() => {
  if (!tripPlan.value) return '行程'
  const count = tripPlan.value.days.length
  return `${tripPlan.value.city} · ${count > 1 ? `${count}日行程` : '单日行程'}`
})

// ===== 降级行程（核算未完成或失败时） =====
const fallbackPlan = computed(() => unverifiedDay(buildAnalyzePayload(threshold.value)))

const baselinePlan = computed<PlanResult>(() => analysis.value?.baseline ?? fallbackPlan.value)
const currentPlan = computed<PlanResult>(() => {
  const saved = applied.value
  if (!saved) return baselinePlan.value
  if (!saved.analysis || saved.analysis.threshold === threshold.value) return saved.plan
  return showRainAtThreshold(saved.plan, saved.analysis.weather.hours, threshold.value)
})
// 已应用调整时展示原生调整页状态卡与对照，请求型调整保留独立摘要卡
const appliedView = computed(() => !!applied.value && applied.value.kind !== 'request')
const appliedViewKind = computed<'candidate' | 'skip' | 'drop' | null>(() => {
  const kind = applied.value?.kind
  return kind === 'candidate' || kind === 'skip' || kind === 'drop' ? kind : null
})
// 调整页建议区：未应用时用初始核算，应用后使用基于当前行程重新核算的建议
const adjustAnalysis = computed<AnalyzeResponse | null>(() => suggestions.value)
const currentAnalysis = computed<AnalyzeResponse | null>(() => {
  const result = applied.value?.analysis ?? analysis.value
  if (!result) return null
  const alerts = result.alerts.filter(alert => alert.type !== 'rain' && alert.type !== 'reservation')
  for (const stop of currentPlan.value.stops) {
    if (stop.rain_hit) alerts.push({
      type: 'rain', level: 'warn', stop_id: stop.id, stop_name: stop.name, locked: !!stop.reservation,
      title: '降雨影响', detail: `${stop.name}预计游览时段与降雨窗口重叠`,
      window: stop.rain_window ?? undefined, probability: stop.rain_probability ?? undefined
    })
    if (stop.reservation && (stop.reservation_status === 'late' || stop.reservation_status === 'pending')) {
      const late = stop.reservation_status === 'late'
      alerts.push({
        type: 'reservation', level: late ? 'danger' : 'warn', stop_id: stop.id, stop_name: stop.name,
        title: late ? '预约冲突' : '预约时间—',
        detail: late ? `预计晚于最迟到达时间 ${stop.late_minutes} 分钟` : '预约到达时间—'
      })
    }
  }
  return { ...result, threshold: threshold.value, baseline: currentPlan.value, alerts }
})
const currentTrip = computed<TripPlan | null>(() => {
  const trip = tripPlan.value
  if (!trip) return null
  return {
    ...trip,
    days: trip.days.map(original => {
      const change = confirmedByDate.value[original.date]
      if (!change) return original
      const attractions = change.plan.stops.filter(stop => !stop.is_start && stop.kind !== 'hotel').map(stop => {
        const existing = original.attractions.find(attraction => attraction.stop_id
          ? attraction.stop_id === stop.id : attraction.name === stop.name)
        return existing ?? {
          name: stop.name, address: stop.address, description: stop.description, category: stop.category,
          visit_duration: stop.visit_duration, stop_id: stop.id, poi_id: stop.poi_id, location: { longitude: stop.longitude, latitude: stop.latitude }
        }
      })
      return { ...original, attractions, description: '' }
    })
  }
})
const currentDay = computed(() => currentTrip.value?.days[dayIndex.value] ?? null)
const nextHotelDeparture = computed(() => {
  const next = tripPlan.value?.days[dayIndex.value + 1]
  if (!next || !day.value?.hotel_night_id || next.departure?.hotel_night_id !== day.value.hotel_night_id) return ''
  return confirmedByDate.value[next.date]?.input?.start_time || next.depart_time || '09:00'
})

const hasActionableAlerts = computed(() =>
  (currentAnalysis.value?.alerts ?? []).some((a) => (a.type === 'rain' && !a.locked) || a.type === 'reservation' || a.type === 'schedule')
)
const showAdjustDot = computed(() => hasActionableAlerts.value)
const itineraryActionLabel = computed(() => {
  if (!analysis.value) return '查看调整建议'
  const candidates = analysis.value.candidates.length
  if (candidates > 0) return `查看 ${candidates} 个室内备选`
  if (analysis.value.reservation_skip) return '查看预约选项'
  return '查看调整建议'
})

const appliedNextLabel = computed(() => {
  if (!applied.value) return ''
  if (applied.value.kind === 'request') return applied.value.change || '已按要求调整'
  if (applied.value.kind === 'drop') return '已重排 · 移除预约站 1 处'
  if (applied.value.kind === 'skip') {
    return applied.value.auto ? '已按天气调整 · 跳过 1 处' : '已重排 · 跳过 1 处'
  }
  return applied.value.auto ? '已按天气调整 · 替换 1 处' : '已重排 · 替换 1 处'
})
const appliedReplacedName = computed(() => applied.value?.affectedStopName || '')

const statusBadge = computed(() => {
  if (!tripPlan.value) return { text: '无数据', cls: 'badge-neutral' }
  if (loading.value && !analysis.value) return { text: '查询中', cls: 'badge-neutral' }
  if (errorMsg.value && !analysis.value) return { text: '核算失败', cls: 'badge-warn' }
  if (!currentAnalysis.value || errorMsg.value) return { text: '未核算', cls: 'badge-warn' }
  if (currentPlan.value.issues?.length) return { text: '日程待调整', cls: 'badge-warn' }
  if (hasActionableAlerts.value) return { text: '待调整', cls: 'badge-warn' }
  const weather = currentAnalysis.value.weather
  if (weather.status !== 'ok' || !weather.hours.some(hour => hour.probability != null) ||
      currentPlan.value.legs.some(leg => leg.status !== 'verified') ||
      currentPlan.value.stops.some(stop => stop.rain_missing || stop.indoor_confidence === 'pending')) {
    return { text: '部分未核算', cls: 'badge-warn' }
  }
  if (applied.value) return { text: '调整已应用', cls: 'badge-ok' }
  return { text: '已核验', cls: 'badge-ok' }
})

const showErrorBanner = computed(() => !!errorMsg.value && !loading.value)
// 首次核算与日期切换直接展示骨架；其他真实刷新用同一套骨架与地图加载动画覆盖，保留原布局和滚动位置
const inlineSkeleton = computed(() =>
  loading.value && !analysis.value && activeTab.value !== 'trip' && !applied.value
)
const showRefreshMask = computed(() => {
  if (inlineSkeleton.value || activeTab.value === 'trip') return false
  return loading.value
})
const showMapLoading = computed(() => loading.value)
const errorBannerText = computed(() =>
  analysis.value
    ? `路线或天气更新失败：${errorMsg.value}。当前显示上次已确认的核算结果。`
    : `实时核算失败：${errorMsg.value}。以下显示原始行程。`
)

const footerSummary = computed(() => {
  const plan = tripPlan.value
  if (!plan) return ''
  const rainCount = (currentAnalysis.value?.alerts ?? []).filter((a) => a.type === 'rain').length
  const weather = currentAnalysis.value?.weather
  const rainText = weather?.status !== 'ok' || !weather.hours.some(hour => hour.probability != null) ? '降雨影响未核算' : rainCount ? `当日 ${rainCount} 处降雨影响` : '当日无降雨影响'
  const budgetText = plan.budget ? `${Object.keys(confirmedByDate.value).length ? '原全程预算' : '全程预算'} ¥${plan.budget.total}` : '全程预算未提供'
  return `${rainText} · ${budgetText}`
})

// ===== 地图数据 =====
const mapPlan = computed<PlanResult | null>(() => {
  if (!tripPlan.value) return null
  if (activeTab.value === 'adjust' && revisionPreview.value) return revisionPreview.value.analysis.baseline
  if (activeTab.value === 'adjust' && adjustAnalysis.value) {
    const current = adjustAnalysis.value
    if (selectedOptionId.value === 'skip' && current.skip) return current.skip.plan
    if (selectedOptionId.value === 'drop-reservation' && current.reservation_skip) {
      return current.reservation_skip.plan
    }
    const cand = current.candidates.find((c) => c.id === selectedOptionId.value)
    if (cand) return cand.plan
    return current.baseline
  }
  return currentPlan.value
})

const mapComparisonPlan = computed(() => activeTab.value === 'adjust' ? currentPlan.value : baselinePlan.value)
const mapOldAvailable = computed(() => {
  if (activeTab.value === 'adjust' && revisionPreview.value) return true
  if (!tripPlan.value || !analysis.value) return false
  if (activeTab.value === 'adjust') return !!selectedOptionId.value || !!applied.value
  if (activeTab.value === 'itinerary') return !!applied.value
  return false
})

const mapOldVisible = computed(() => {
  if (!mapOldAvailable.value) return false
  if (activeTab.value === 'adjust') return true
  return !!applied.value && showOldRoute.value
})

const solidChipLabel = computed(() => {
  if (activeTab.value === 'adjust' && revisionPreview.value) return '调整预览'
  if (activeTab.value === 'adjust' && !applied.value) return '候选方案'
  return applied.value ? '新方案' : '当前方案'
})

const unmetRequirementNotes = computed(() =>
  (tripPlan.value?.requirement_notes ?? []).filter((n) => n.status === 'unmet')
)

const showRainLegend = computed(() => {
  const planShown = showSolid.value ? mapPlan.value : null
  return !!planShown?.stops.some((s) => s.rain_hit) || hasActionableAlerts.value
})

const mapLegColors = computed(() => legColorMap(mapPlan.value))
const currentLegColors = computed(() => legColorMap(currentPlan.value))

const selectedLegDetail = computed(() => {
  if (selectedLegKey.value == null || !mapPlan.value) return null
  const leg = mapPlan.value.legs.find((l) => l.index === selectedLegKey.value)
  return leg ? { leg, color: mapLegColors.value[leg.index] || 'var(--wl-blue)' } : null
})

const hasPersonalTips = computed(() => {
  const plan = tripPlan.value
  if (!plan) return false
  return !!(plan.overall_suggestions || (plan.requirement_notes ?? []).length)
})

const showTripPopup = computed(
  () =>
    tripCardOpen.value &&
    hasPersonalTips.value &&
    !selectedStopDetail.value &&
    !selectedLegDetail.value
)

// 地图相机聚焦的景点：行程页取选中站点，调整页取当前调整目标（用基线坐标，候选替换后仍对准原景点）
const mapFocusTarget = computed<{ id: string; longitude: number; latitude: number } | null>(() => {
  if (activeTab.value === 'adjust' && !applied.value && !revisionPreview.value) {
    const id = adjustTargetId.value
    if (!id) return null
    const stop = (suggestions.value?.baseline ?? analysis.value?.baseline)?.stops.find(item => item.id === id)
      ?? currentPlan.value.stops.find(item => item.id === id)
    return stop ? { id: stop.id, longitude: stop.longitude, latitude: stop.latitude } : null
  }
  if (activeTab.value === 'itinerary' && selectedStopId.value) {
    const stop = currentPlan.value.stops.find(item => item.id === selectedStopId.value)
      ?? baselinePlan.value?.stops.find(item => item.id === selectedStopId.value)
    return stop ? { id: stop.id, longitude: stop.longitude, latitude: stop.latitude } : null
  }
  return null
})

const selectedStopDetail = computed(() => {
  if (!selectedStopId.value) return null
  const mapStops = mapPlan.value?.stops ?? []
  const useMapPlan = mapStops.some((s) => s.id === selectedStopId.value)
  const plan = useMapPlan ? mapPlan.value! : currentPlan.value
  const idx = plan.stops.findIndex((s) => s.id === selectedStopId.value)
  if (idx < 0) return null
  const stop = plan.stops[idx]
  const incomingLeg = idx > 0 ? plan.legs[idx - 1] ?? null : null
  const failed = failedPhotos[stopPhotoKey(stop)] === true
  const photo = photos[stopPhotoKey(stop)] ?? null
  let hotelInfo = null
  if (stop.kind === 'hotel') {
    hotelInfo = day.value?.hotel ?? null
  } else if (stop.is_start) {
    if (dayIndex.value > 0) {
      const prevHotel = tripPlan.value?.days[dayIndex.value - 1]?.hotel
      if (prevHotel && prevHotel.name === stop.name) hotelInfo = prevHotel
    } else if (day.value?.hotel && day.value.hotel.name === stop.name) {
      hotelInfo = day.value.hotel
    }
  }
  return { stop, incomingLeg, photo: failed ? null : photo, hotelInfo, isLaterDay: dayIndex.value > 0 }
})

function indoorLabel(stop: PlanStop): string {
  if (stop.is_start) return '计划出发地'
  if (stop.indoor === true) return '室内'
  if (stop.indoor === false) return '户外'
  return '室内外属性未标注'
}

function markPhotoFailed(name: string) {
  failedPhotos[name] = true
}

function reopenPanel() {
  panelOpen.value = true
  selectedStopId.value = null
}

// ===== 交互 =====
function openTripOverview() {
  selectedStopId.value = null
  selectedLegKey.value = null
  tripCardOpen.value = true
}

function toggleTripTips() {
  if (showTripPopup.value) {
    tripCardOpen.value = false
    return
  }
  openTripOverview()
}

function selectStop(id: string) {
  selectedStopId.value = id
  selectedLegKey.value = null
  tripCardOpen.value = false
  if (typeof window !== 'undefined' && window.innerWidth <= 960) {
    panelOpen.value = false
  }
  nextTick(() => {
    const el = document.querySelector('.tl-item.selected') as HTMLElement | null
    el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  })
}

function focusLegCard(index: number) {
  const body = panelBody.value
  if (!body) return
  const card = body.querySelector<HTMLElement>(`.leg-card[data-leg-index="${index}"]`)
  if (!card) return
  const bodyRect = body.getBoundingClientRect()
  const cardRect = card.getBoundingClientRect()
  const visible = cardRect.top >= bodyRect.top + 8 && cardRect.bottom <= bodyRect.bottom - 8
  if (visible) return
  const delta = cardRect.top - bodyRect.top - (bodyRect.height - cardRect.height) / 2
  body.scrollTo({ top: body.scrollTop + delta, behavior: 'smooth' })
}

function selectLeg(index: number) {
  selectedStopId.value = null
  tripCardOpen.value = false
  const next = selectedLegKey.value === index ? null : index
  selectedLegKey.value = next
  if (next == null) return
  if (activeTab.value !== 'itinerary') {
    if (activeTab.value === 'adjust') clearRevision()
    activeTab.value = 'itinerary'
    selectedStopId.value = null
  }
  void nextTick(() => focusLegCard(index))
}

function selectAdjustTarget(stopId: string) {
  if (applying.value) return
  const wasAdjust = activeTab.value === 'adjust'
  const keepScroll = wasAdjust ? panelBody.value?.scrollTop ?? 0 : 0
  clearRevision()
  activeTab.value = 'adjust'
  selectedStopId.value = null
  selectedLegKey.value = null
  tripCardOpen.value = false
  if (stopId === adjustTargetId.value && suggestions.value) return
  adjustTargetId.value = stopId
  void refreshSuggestions(false, keepScroll)
}

function firstAdjustableStopId(): string | null {
  const stop = currentPlan.value.stops.find(
    item => item.kind !== 'hotel' && !item.is_start && item.kind !== 'start'
  )
  return stop?.id ?? null
}

// 降雨告警与降雨带入口带上受影响站点，直接打开该站点的替换建议
function goAdjust(stopId?: string) {
  const stop = stopId ? currentPlan.value.stops.find(item => item.id === stopId) : null
  if (stop && stop.kind !== 'hotel' && stop.kind !== 'start' && !stop.is_start) {
    selectAdjustTarget(stop.id)
    return
  }
  switchTab('adjust')
}

function switchTab(tab: TabKey) {
  const from = activeTab.value
  tripCardOpen.value = false
  if (from === 'adjust' && tab !== 'adjust') clearRevision()
  if (tab === 'adjust' && from !== 'adjust') {
    adjustTargetId.value = firstAdjustableStopId()
    selectedOptionId.value = null
    activeTab.value = tab
    selectedLegKey.value = null
    selectedStopId.value = null
    nextTick(() => {
      if (panelBody.value) panelBody.value.scrollTop = 0
    })
    void refreshSuggestions(false, 0)
    return
  }
  activeTab.value = tab
  if (tab === 'adjust' && !suggestions.value && !suggestionsLoading.value) void refreshSuggestions(false, 0)
  selectedLegKey.value = null
  if (tab !== 'itinerary') selectedStopId.value = null
  nextTick(() => {
    if (panelBody.value) panelBody.value.scrollTop = 0
  })
}

function toggleOldLayer() {
  if (activeTab.value !== 'itinerary' || !applied.value) return
  showOldRoute.value = !showOldRoute.value
}

function goBack() {
  router.push('/')
}

function legSummary(leg: PlanLeg): string {
  if (leg.mode === 'walk') return '步行'
  if (leg.mode === 'bicycle') return '骑行'
  if (leg.mode === 'drive') return leg.line_summary || '驾车'
  return leg.line_summary || '公共交通'
}

function legStatusBadge(status: string): { text: string; cls: string } {
  if (status === 'verified') return { text: '已核验', cls: 'badge-ok' }
  if (status === 'estimated') return { text: '仅可估时', cls: 'badge-neutral' }
  return { text: '未核算', cls: 'badge-warn' }
}

function formatDistance(meters: number): string {
  if (meters >= 1000) return `${(meters / 1000).toFixed(1)} 公里`
  return `${Math.round(meters)} 米`
}

// ===== 数据构建与核算 =====
function buildAnalyzePayload(th: number): AnalyzeRequest | null {
  return tripPlan.value && day.value ? buildDayRequest(tripPlan.value, dayIndex.value, prefs, th) : null
}

function preloadPhoto(url: string): Promise<boolean> {
  return new Promise((resolve) => {
    if (typeof Image === 'undefined' || !url) {
      resolve(false)
      return
    }
    const img = new Image()
    let settled = false
    const finish = (ok: boolean) => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      resolve(ok)
    }
    const timer = window.setTimeout(() => finish(false), 3000)
    img.onload = () => finish(true)
    img.onerror = () => finish(false)
    img.src = url
  })
}

const loadingPhotos = reactive(new Set<string>())

async function loadPhotos(stops: PlanStop[]) {
  const city = tripPlan.value?.city
  if (!city) return
  const pending = new Map(stops.filter(stop => !stop.is_start && stop.kind !== 'hotel' && !photos[stopPhotoKey(stop)] && !loadingPhotos.has(stopPhotoKey(stop)))
    .map(stop => [stopPhotoKey(stop), stop]))
  await Promise.all([...pending].map(async ([key, stop]) => {
    loadingPhotos.add(key)
    try {
      const photo = await fetchAttractionPhoto(stop.name, city, stop.poi_id)
      if (photo?.photo_url && await preloadPhoto(photo.photo_url)) {
        if (mounted) photos[key] = photo
        return
      }
      if (!stop.poi_id || !photo || photo.source === 'amap') return
      const alternate = await fetchAttractionPhoto(stop.name, city, stop.poi_id, true)
      if (alternate?.photo_url && await preloadPhoto(alternate.photo_url) && mounted) photos[key] = alternate
    } finally {
      loadingPhotos.delete(key)
    }
  }))
}

function confirmedPayload(base: AnalyzeRequest, state: AppliedState | null): AnalyzeRequest {
  if (state?.input) return { ...state.input, threshold: base.threshold }
  return state ? { ...base, stops: stopsFromPlan(state.plan) } : base
}

function pickDefaultOption(res: AnalyzeResponse) {
  const previous = selectedOptionId.value
  const options = [...res.candidates, res.skip, res.reservation_skip].filter(option => option != null)
  if (!options.some(option => option.id === previous)) {
    selectedOptionId.value = options.find(option => option.status === 'ok' && option.id !== 'drop-reservation'
        && !('releases_reservation' in option && option.releases_reservation))?.id
      ?? options.find(option => option.id !== 'drop-reservation'
        && !('releases_reservation' in option && option.releases_reservation))?.id ?? null
  }
}

async function refreshSuggestions(force = false, preserveScroll?: number) {
  const base = buildAnalyzePayload(threshold.value)
  if (!base || !analysis.value) return
  errorMsg.value = ''
  const state = applied.value
  const input = confirmedPayload(base, state)
  const target = input.stops.find(stop => stop.id === adjustTargetId.value)
  const request: AnalyzeRequest = {
    ...input, include_alternatives: true, target_stop_id: target?.id
  }
  const cacheKey = JSON.stringify(request)
  const cached = !force ? suggestionCache.get(cacheKey) : undefined
  const cacheHit = !!cached && Date.now() - cached.at < SUGGESTION_CACHE_TTL
  const seq = ++suggestionsSeq
  suggestionsController?.abort()
  const controller = new AbortController()
  suggestionsController = controller
  selectedOptionId.value = null
  suggestionsLoading.value = true
  const started = performance.now()
  try {
    // 缓存只省去重复请求，所有景点切换都保留统一的 2 秒局部加载。
    const res = cacheHit ? cached.res : await analyzeTrip(request, controller.signal, force)
    await waitForMinDuration(started, controller.signal)
    if (seq !== suggestionsSeq || state !== applied.value || !mounted) return
    if (!res.success) throw new Error(res.message || '建议调整核算失败')
    if (!cacheHit) {
      suggestionCache.set(cacheKey, { key: cacheKey, at: Date.now(), res })
      if (suggestionCache.size > 40) {
        const oldest = suggestionCache.keys().next().value
        if (oldest) suggestionCache.delete(oldest)
      }
    }
    suggestions.value = res
    pickDefaultOption(res)
    if (preserveScroll !== undefined) {
      await nextTick()
      if (panelBody.value) panelBody.value.scrollTop = preserveScroll
    }
  } catch (error: any) {
    await waitForMinDuration(started, controller.signal)
    if (seq === suggestionsSeq && !controller.signal.aborted) {
      suggestions.value = null
      errorMsg.value = error?.message || '建议调整核算失败'
    }
  } finally {
    if (seq === suggestionsSeq) suggestionsLoading.value = false
  }
}

async function runAnalyze(force = false) {
  const seq = ++requestSeq
  analysisController?.abort()
  suggestionsController?.abort()
  suggestionsSeq++
  suggestions.value = null
  suggestionsLoading.value = false
  const payload = buildAnalyzePayload(threshold.value)
  if (!payload || !payload.stops.some(stop => stop.kind === 'attraction')) {
    errorMsg.value = '当日没有核对通过的景点'
    loading.value = false
    return
  }
  if (dayIndex.value > 0 && payload.start_location.longitude == null) {
    errorMsg.value = '前一晚住宿未安排，无法核算次日起点'
    loading.value = false
    return
  }
  const dayKey = dayIndex.value
  const payloadKey = JSON.stringify(payload)
  const cached = analysisCache.get(dayKey)
  const canReuse = !force && cached?.key === payloadKey && Date.now() - cached.at < ANALYSIS_CACHE_TTL
  errorMsg.value = ''
  if (canReuse && cached) {
    // 短时间切回已访问日期：直接使用缓存，不进入加载态。
    loading.value = false
    analysis.value = cached.res
    void loadPhotos(currentPlan.value.stops)
    if (activeTab.value === 'adjust') void refreshSuggestions(force)
    return
  }
  const controller = new AbortController()
  analysisController = controller
  loading.value = true
  const started = performance.now()
  try {
    const res = await analyzeTrip(payload, controller.signal, force)
    await waitForMinDuration(started, controller.signal)
    if (seq !== requestSeq) return
    if (!res.success) throw new Error(res.message || '行程核算失败')
    analysisCache.set(dayKey, { key: payloadKey, at: Date.now(), res })
    analysis.value = res
    void loadPhotos(currentPlan.value.stops)
    if (activeTab.value === 'adjust') void refreshSuggestions(force)
  } catch (error: any) {
    await waitForMinDuration(started, controller.signal)
    if (seq === requestSeq && !controller.signal.aborted) errorMsg.value = error?.message || '行程核算失败'
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

function clearRevision(clearInput = false) {
  revisionController?.abort()
  revisionController = undefined
  revisionBusy.value = false
  revisionPreview.value = null
  revisionError.value = ''
  if (clearInput) revisionInput.value = ''
}

function waitForMinDuration(startedAt: number, signal: AbortSignal, duration = REFRESH_ANIMATION_MS): Promise<void> {
  const remaining = duration - (performance.now() - startedAt)
  if (remaining <= 0 || signal.aborted) return Promise.resolve()

  return new Promise(resolve => {
    const finish = () => {
      window.clearTimeout(timer)
      signal.removeEventListener('abort', finish)
      resolve()
    }
    const timer = window.setTimeout(finish, remaining)
    signal.addEventListener('abort', finish, { once: true })
  })
}

async function requestRevision() {
  const instruction = revisionInput.value.trim()
  const payload = buildAnalyzePayload(threshold.value)
  if (!payload || !instruction || loading.value || revisionBusy.value || applying.value) return
  clearRevision()
  const controller = new AbortController()
  revisionController = controller
  revisionBusy.value = true
  const deadline = waitForMinDuration(performance.now(), controller.signal)
  try {
    const input = confirmedPayload(payload, applied.value)
    const preview = await previewTripRevision(input, instruction, controller.signal)
    await deadline
    if (!controller.signal.aborted) {
      revisionPreview.value = preview
      selectedLegKey.value = null
      selectedStopId.value = null
    }
  } catch (error: any) {
    await deadline
    if (!controller.signal.aborted) revisionError.value = error?.message || '生成调整预览失败'
  } finally {
    if (!controller.signal.aborted) revisionBusy.value = false
  }
}

function applyRevision() {
  const preview = revisionPreview.value
  if (!preview?.can_apply || preview.payload.date !== day.value?.date) return
  void applyPlan({
    kind: 'request', candidate: null, plan: preview.analysis.baseline, auto: false,
    affectedStopId: '', affectedStopName: '', change: preview.change, input: preview.payload,
    analysis: preview.analysis
  }, '已应用调整')
}

function retryAnalyze() {
  runAnalyze(true)
}

function updateThreshold(value: number) {
  applyController?.abort()
  clearRevision()
  threshold.value = value
  prefs.threshold = value
  try {
    const saved = sessionStorage.getItem('savedTrip')
    if (saved) sessionStorage.setItem('savedTrip', JSON.stringify({ ...JSON.parse(saved), prefs: { ...prefs } }))
    else sessionStorage.setItem('tripPrefs', JSON.stringify({ ...prefs }))
  } catch {
    // 忽略存储失败
  }
  window.clearTimeout(thresholdTimer)
  thresholdTimer = window.setTimeout(() => {
    runAnalyze()
  }, 150)
}

function switchDay(idx: number) {
  if (idx === dayIndex.value) return
  applyController?.abort()
  clearRevision(true)
  window.clearTimeout(thresholdTimer)
  dayIndex.value = idx
  void router.replace({ query: { ...route.query, day: String(idx + 1) } })
  suggestions.value = null
  suggestionsLoading.value = false
  suggestionsSeq++
  suggestionsController?.abort()
  // 立即清空上一天数据并进入加载态，避免旧日内容短暂停留
  analysis.value = null
  selectedOptionId.value = null
  selectedStopId.value = null
  selectedLegKey.value = null
  adjustTargetId.value = null
  errorMsg.value = ''
  tripCardOpen.value = false
  activeTab.value = 'itinerary'
  showOldRoute.value = false
  loading.value = true
  if (panelBody.value) panelBody.value.scrollTop = 0
  runAnalyze()
}

function findAppliedLegIndex(affectedStopId: string): number {
  const base = baselinePlan.value
  const idx = base.stops.findIndex((s) => s.id === affectedStopId)
  return Math.max(0, idx - 1)
}

function handleApply(optionId: string | null) {
  const source = suggestions.value
  const input = buildAnalyzePayload(threshold.value)
  if (!source || !input || !optionId || loading.value || suggestionsLoading.value || revisionPreview.value || revisionBusy.value || applying.value) return
  const candidate = source.candidates.find(item => item.id === optionId) ?? null
  const option = optionId === 'skip' ? source.skip : optionId === 'drop-reservation' ? source.reservation_skip : candidate
  if (!option || option.status !== 'ok') return
  void applyPlan({
    kind: candidate ? 'candidate' : optionId === 'skip' ? 'skip' : 'drop',
    candidate, plan: option.plan, affectedStopId: option.replaced_stop_id,
    affectedStopName: option.replaced_stop_name, auto: false,
    input: { ...confirmedPayload(input, applied.value), stops: stopsFromPlan(option.plan), target_stop_id: undefined },
    analysis: { ...source, baseline: option.plan, alerts: [], candidates: [], skip: null, reservation_skip: null }
  }, candidate ? `已换入${candidate.name}` : `已从行程移除${option.replaced_stop_name}`)
}

async function applyPlan(state: AppliedState, notice: string) {
  if (!state.input || applying.value) return
  const controller = new AbortController()
  applyController = controller
  applying.value = true
  errorMsg.value = ''
  const started = performance.now()
  try {
    const input = { ...state.input, include_alternatives: false, target_stop_id: undefined }
    const checked = await analyzeTrip(input, controller.signal)
    await waitForMinDuration(started, controller.signal)
    if (controller.signal.aborted) return
    const issue = checked.baseline?.issues?.[0]
    const delayed = checked.baseline?.stops.find(stop => ['late', 'pending'].includes(stop.reservation_status))
    if (!checked.success || issue || delayed || checked.baseline?.totals.pending_legs) {
      throw new Error(checked.message || issue?.message || (delayed
        ? `${delayed.name}的预约到达时间待核对` : '部分路段待核对，原行程已保留'))
    }
    commitPlan({ ...state, plan: checked.baseline, input, analysis: checked }, notice)
  } catch (error: any) {
    await waitForMinDuration(started, controller.signal)
    if (!controller.signal.aborted) errorMsg.value = error?.message || '应用调整失败，请重试'
  } finally {
    if (applyController === controller) {
      applying.value = false
      applyController = undefined
    }
  }
}

function commitPlan(state: AppliedState, notice: string) {
  suggestionsSeq++
  suggestionsController?.abort()
  suggestionsLoading.value = false
  applied.value = state
  suggestions.value = null
  adjustTargetId.value = null
  selectedOptionId.value = null
  selectedStopId.value = null
  showOldRoute.value = false
  clearRevision(true)
  switchTab('itinerary')
  void loadPhotos(state.plan.stops)
  message.success(notice)
}

function keepOriginal() {
  switchTab('itinerary')
  selectedLegKey.value = null
  selectedStopId.value = null
  nextTick(() => {
    if (panelBody.value) panelBody.value.scrollTop = 0
  })
  message.info('已保留当前行程')
}

function restorePlan(notify = true) {
  if (!applied.value) return
  applyController?.abort()
  clearRevision()
  suggestionsSeq++
  suggestionsController?.abort()
  suggestions.value = null
  suggestionsLoading.value = false
  applied.value = null
  showOldRoute.value = false
  selectedLegKey.value = null
  selectedStopId.value = null
  activeTab.value = 'itinerary'
  if (analysis.value) void loadPhotos(analysis.value.baseline.stops)
  if (notify) message.info('已恢复原计划')
}

function viewAppliedRoute() {
  const app = applied.value
  if (!app) return
  activeTab.value = 'itinerary'
  selectedStopId.value = null
  selectedLegKey.value = findAppliedLegIndex(app.affectedStopId)
  showOldRoute.value = false
}

// ===== 导出 =====
function buildTextItinerary(): string {
  const plan = currentTrip.value
  if (!plan) return ''
  const lines: string[] = []
  lines.push(`行程手册 · ${plan.city}${plan.days.length > 1 ? `${plan.days.length}日行程` : '单日行程'}`)
  lines.push(`${plan.start_date} 至 ${plan.end_date}`)
  lines.push('')

  plan.days.forEach((shownDay, index) => {
    const state = confirmedByDate.value[shownDay.date] ?? null
    const input = confirmedPayload(buildDayRequest(tripPlan.value!, index, prefs, threshold.value), state)
    const shownPlan = state?.plan ?? analysisCache.get(index)?.res.baseline ?? unverifiedDay(input)
    lines.push(`Day ${index + 1} · ${shownDay.date}`)
    const mode = input.transport
    const modeNames: Record<string, string> = { transit: '公共交通', walk: '步行', taxi: '打车', drive: '自驾', bicycle: '骑行' }
    lines.push(`出发 ${input.start_time} · ${modeNames[mode] || mode}`)
    shownPlan.stops.forEach(stop => {
      const time = stop.arrive || '—'
      const parts = [`${time}  ${stop.name}`]
      if (stop.kind === 'hotel') parts.push('当晚住宿')
      else if (!stop.is_start) parts.push(`停留 ${stop.stay_minutes} 分钟`)
      if (stop.reservation) {
        parts.push(`预约 ${stop.reservation.time}（最迟 ${stop.reservation.latest_arrival}）`)
      }
      if (stop.rain_hit) parts.push(`降雨 ${stop.rain_probability}% ${stop.rain_window}`)
      lines.push('  ' + parts.join(' · '))
      for (const meal of shownPlan.meal_breaks?.filter(item => item.after_stop_id === stop.id) ?? []) {
        lines.push(`      ${meal.start}–${meal.end} ${meal.label}`)
      }
      const leg = shownPlan.legs.find(item => item.from_id === stop.id)
      if (leg) {
        const legText =
          leg.status === 'verified'
            ? `${legSummary(leg)} ${leg.duration_minutes} 分钟${leg.distance_meters != null ? `，${formatDistance(leg.distance_meters)}` : ''}`
            : '路线—'
        lines.push(`      ↓ ${leg.from_name} → ${leg.to_name}：${legText}`)
      }
    })
    if (shownDay.meals?.length) {
      lines.push('')
      lines.push(
        '餐饮：' +
          shownDay.meals
            .map((m) => `${m.name}${m.description ? `（${m.description}）` : ''}`)
            .join('；')
      )
    }
    if (shownDay.hotel) {
      lines.push('')
      lines.push(`住宿：${shownDay.hotel.name}（${shownDay.hotel.type || shownDay.accommodation}）`)
    }
    if (state?.change) lines.push(state.change)
    lines.push('')
  })

  if (plan.requirement_notes?.length) {
    lines.push('')
    lines.push('生成时的补充要求核对：')
    plan.requirement_notes.forEach((n) => {
      const statusText =
        n.status === 'met' ? '已满足' : n.status === 'partial' ? '部分满足' : n.status === 'unmet' ? '未满足' : n.status
      lines.push(`  - [${statusText}] ${n.requirement}：${n.note}`)
    })
  }
  if (plan.budget) {
    lines.push('')
    lines.push(`${Object.keys(confirmedByDate.value).length ? '原计划预算估算' : '预算估算'}：门票 ¥${plan.budget.total_attractions} · 住宿 ¥${plan.budget.total_hotels} · 餐饮 ¥${plan.budget.total_meals} · 交通 ¥${plan.budget.total_transportation} · 合计 ¥${plan.budget.total}`)
  }
  lines.push('')
  lines.push(`总体建议：${plan.overall_suggestions}`)
  const notes: string[] = []
  if (currentAnalysis.value) {
    notes.push('路线耗时为高德路径规划估计值，到达时刻按出发时间核算。')
    notes.push('降雨概率来自 Open-Meteo 逐小时预报，仅对户外项目提示。')
  } else {
    notes.push('实时路线与天气尚未核算，时刻与降雨影响按原始行程显示。')
  }
  lines.push('')
  lines.push(...notes)
  return lines.join('\n')
}

function handleExport({ key }: { key: string | number }) {
  if (key === 'tips') {
    toggleTripTips()
    return
  }
  if (key === 'print') {
    window.print()
    return
  }
  if (key === 'txt') {
    const content = buildTextItinerary()
    if (!content) return
    const blob = new Blob([`\ufeff${content}`], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `行程_${tripPlan.value?.city || '旅行'}_${day.value?.date || ''}.txt`
    link.click()
    URL.revokeObjectURL(url)
    message.success('已导出文本行程')
  }
}

// 选中站点时同步滚动时间轴
watch(selectedStopId, (id) => {
  if (!id || activeTab.value !== 'itinerary') return
  nextTick(() => {
    const el = document.querySelector('.tl-item.selected') as HTMLElement | null
    el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  })
})

onMounted(() => {
  try {
    const saved = JSON.parse(sessionStorage.getItem('savedTrip') || 'null')
    const plan = saved?.plan
    if (!plan || !Array.isArray(plan.days) || !plan.days.length) {
      tripPlan.value = null
      loading.value = false
      return
    }
    tripPlan.value = plan
    const requestedDay = Number(route.query.day)
    if (Number.isInteger(requestedDay) && requestedDay >= 1 && requestedDay <= (tripPlan.value?.days.length ?? 0)) {
      dayIndex.value = requestedDay - 1
    }
    confirmedByDate.value = JSON.parse(sessionStorage.getItem('tripAdjustments') || '{}')
    const parsed = saved?.prefs ?? JSON.parse(sessionStorage.getItem('tripPrefs') || 'null')
    if (parsed) {
      const t = parsed.transport
      const normTransport =
        t === 'walk' || t === 'taxi' || t === 'drive' || t === 'bicycle' ? t : 'transit'
      const rawReservations = Array.isArray(parsed.reservations)
        ? parsed.reservations
        : parsed.reservation_name
          ? [
              {
                name: parsed.reservation_name,
                date: parsed.reservation_date || tripPlan.value?.start_date || '',
                time: parsed.reservation_time || '',
                advance: parsed.reservation_advance ?? 10
              }
            ]
          : []
      const reservations = rawReservations
        .filter((item: any) => item && item.name && item.time)
        .map((item: any) => ({
          name: item.name,
          date: item.date || tripPlan.value?.start_date || '',
          time: item.time,
          advance: Number(item.advance ?? item.advance_minutes ?? 10) || 10
        }))
      Object.assign(prefs, {
        transport: normTransport,
        current_place: parsed.current_place ?? '',
        depart_time: parsed.depart_time || '09:00',
        reservations,
        threshold: parsed.threshold ?? 40
      })
      threshold.value = prefs.threshold || 40
    }
  } catch {
    tripPlan.value = null
  }

  if (tripPlan.value) {
    if (!tripPlan.value.days?.length) {
      errorMsg.value = '行程数据为空'
      loading.value = false
      return
    }
    runAnalyze()
  } else {
    loading.value = false
  }
})

onBeforeUnmount(() => {
  mounted = false
  applyController?.abort()
  requestSeq++
  suggestionsSeq++
  analysisController?.abort()
  suggestionsController?.abort()
  clearRevision()
  window.clearTimeout(thresholdTimer)
})
</script>

<style scoped>
.result-page {
  position: relative;
  height: 100dvh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: #F5F5F7;
}

/* ===== 顶栏 ===== */
.topbar {
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  height: 54px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 16px;
  background: transparent;
  z-index: 30;
}

/* 苹果风格顶栏：毛玻璃向下淡出，不设硬边分隔线 */
.topbar::before {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  bottom: -30px;
  z-index: 0;
  pointer-events: none;
  background: linear-gradient(
    180deg,
    rgba(255, 255, 255, .62) 0%,
    rgba(255, 255, 255, .46) 42%,
    rgba(255, 255, 255, .18) 74%,
    rgba(255, 255, 255, 0) 100%
  );
  backdrop-filter: blur(28px) saturate(195%) brightness(1.04);
  -webkit-backdrop-filter: blur(28px) saturate(195%) brightness(1.04);
  -webkit-mask-image: linear-gradient(to bottom, #000 0%, rgba(0, 0, 0, .88) 38%, rgba(0, 0, 0, .38) 72%, transparent 100%);
  mask-image: linear-gradient(to bottom, #000 0%, rgba(0, 0, 0, .88) 38%, rgba(0, 0, 0, .38) 72%, transparent 100%);
}

.topbar > * {
  position: relative;
  z-index: 1;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.trip-title {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: -.01em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.trip-date {
  padding-left: 10px;
  margin-left: 2px;
  border-left: 1px solid var(--wl-line);
  font-size: 13px;
  color: var(--wl-muted);
  white-space: nowrap;
}

.saved {
  font-size: 12px;
  color: var(--wl-muted);
  white-space: nowrap;
  margin-left: 2px;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}

.btn-export,
.trip-btn {
  height: 34px;
  padding: 0 14px;
  gap: 7px;
  font-size: 13px;
}

.topbar-right .badge {
  height: 34px;
  padding: 0 14px;
  gap: 7px;
  font-size: 13px;
}

.topbar-right .badge .dot {
  width: 7px;
  height: 7px;
}

/* ===== 工作区 ===== */
.workspace {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  background: #F5F5F7;
  --panel-w: 440px;
}

.panel {
  position: absolute;
  left: 14px;
  top: 68px;
  bottom: 28px;
  width: var(--panel-w);
  max-width: calc(100% - 28px);
  z-index: 10;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  background: var(--wl-glass-bg);
  backdrop-filter: var(--wl-glass-blur);
  -webkit-backdrop-filter: var(--wl-glass-blur);
  border: 1px solid var(--wl-glass-border);
  border-radius: 22px;
  box-shadow: var(--wl-glass-shadow);
}

.sheet-handle { display: none; }

.panel-collapse {
  margin-left: auto;
  width: 28px;
  height: 28px;
  align-self: center;
  flex: none;
}

.panel-reopen {
  position: absolute;
  left: 16px;
  top: 70px;
  z-index: 12;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 38px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid var(--wl-line);
  background: #fff;
  box-shadow: var(--wl-shadow-2);
  color: var(--wl-ink);
  font-size: 13px;
  font-weight: 600;
  transition: box-shadow .15s var(--wl-ease), background .15s var(--wl-ease);
}

.panel-reopen:hover {
  background: var(--wl-surface-softer);
}

.req-alert {
  flex: none;
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 14px 8px;
  padding: 10px 11px;
  border-radius: 14px;
  border: 1px solid var(--wl-danger-line);
  background: var(--wl-danger-soft);
  color: var(--wl-danger);
  text-align: left;
  transition: background var(--wl-dur-fast) var(--wl-ease), box-shadow var(--wl-dur-fast) var(--wl-ease);
}

.req-alert:hover { background: #FFE3E0; }
.req-alert:active { transform: scale(.995); }

.req-alert-ic {
  flex: none;
  display: inline-flex;
  margin-top: 1px;
}

.req-alert-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.req-alert-title {
  font-size: 12.5px;
  font-weight: 700;
  line-height: 1.4;
}

.req-alert-text {
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--wl-text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.req-alert-arrow {
  flex: none;
  margin-top: 2px;
  color: var(--wl-danger);
}

.tabs {
  height: 46px;
  flex: none;
  display: flex;
  align-items: stretch;
  gap: 24px;
  padding: 0 14px;
  background: transparent;
}

.tab {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 0 1px;
  border: none;
  background: none;
  color: var(--wl-muted);
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
  transition: color .15s var(--wl-ease);
}

.tab:hover { color: var(--wl-ink); }

.tab.active { color: var(--wl-ink); }

.tab.active::after {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: 6px;
  height: 3px;
  border-radius: 3px;
  background: var(--wl-indigo);
}

.tab-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--wl-warn);
}

.day-switch {
  flex: none;
  display: flex;
  gap: 6px;
  padding: 8px 14px 4px;
  overflow-x: auto;
}

.day-chip {
  height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid var(--wl-line);
  background: #fff;
  color: var(--wl-text);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.day-chip span {
  font-weight: 400;
  color: var(--wl-muted);
}

.day-chip.on {
  background: var(--wl-blue-strong);
  border-color: var(--wl-blue-strong);
  color: #fff;
  box-shadow: 0 2px 8px rgba(0, 113, 227, .24);
}

.day-chip.on span { color: rgba(255, 255, 255, .78); }

.panel-body-wrap {
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.panel-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.panel-refresh-mask {
  position: absolute;
  inset: 0;
  z-index: 6;
  overflow: hidden;
  background: rgba(249, 249, 251, .97);
}

.panel-footer {
  flex: none;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0 14px;
  background: rgba(250, 250, 252, .95);
  font-size: 12px;
  cursor: pointer;
  transition: background .15s var(--wl-ease);
}

.panel-footer:hover { background: var(--wl-surface-soft); }

.pf-left {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-weight: 600;
  color: var(--wl-ink);
  white-space: nowrap;
}

.pf-right {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  min-width: 0;
  color: var(--wl-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pf-right > svg { flex: none; }

/* ===== 骨架与提示条 ===== */
.skeleton-pane {
  padding: 14px;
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

.refresh-bar {
  margin: 10px 14px 0;
  padding: 7px 10px;
  display: flex;
  align-items: center;
  gap: 6px;
  border-radius: 8px;
  background: var(--wl-indigo-soft);
  border: 1px solid var(--wl-indigo-line);
  color: var(--wl-indigo);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
}

.refresh-bar.error {
  background: var(--wl-danger-soft);
  border-color: var(--wl-danger-line);
  color: var(--wl-danger);
}

.bar-text { flex: 1; min-width: 0; }
.bar-action { color: inherit; flex: none; }

.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--wl-coral-line);
  border-top-color: var(--wl-coral);
  border-radius: 50%;
  display: inline-block;
  animation: spin .7s linear infinite;
  flex: none;
}

.spinner.sm { width: 12px; height: 12px; }

@keyframes spin {
  to { transform: rotate(360deg); }
}

.fallback-card {
  margin: 12px 14px;
  padding: 14px;
  border-radius: 12px;
  border: 1px solid var(--wl-line);
  background: var(--wl-surface-softer);
}

.fallback-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--wl-ink);
}

.fallback-text {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--wl-muted);
}

/* ===== 地图区域 ===== */
.map-pane {
  position: absolute;
  inset: 0;
  min-width: 0;
  height: 100%;
  overflow: hidden;
  background: #EDEDF0;
}

.map-loading {
  position: absolute;
  inset: 0;
  z-index: 3;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(241, 243, 245, .72);
}

.map-loading-card {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 9px 14px;
  border-radius: 999px;
  background: #fff;
  border: 1px solid var(--wl-line);
  box-shadow: var(--wl-shadow-1);
  font-size: 12px;
  font-weight: 600;
  color: var(--wl-muted);
}

.map-chips {
  position: absolute;
  top: 70px;
  left: calc(var(--panel-w) + 30px);
  z-index: 4;
  display: flex;
  gap: 2px;
  padding: 4px;
  background: linear-gradient(180deg, rgba(255, 255, 255, .76), rgba(255, 255, 255, .6));
  backdrop-filter: var(--wl-glass-blur);
  -webkit-backdrop-filter: var(--wl-glass-blur);
  border: 1px solid var(--wl-glass-border);
  border-radius: 999px;
  box-shadow: var(--wl-glass-shadow);
  transition: left .22s var(--wl-ease);
}

.workspace.panel-closed .map-chips {
  left: 120px;
}

.map-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid transparent;
  background: var(--wl-surface-soft);
  color: var(--wl-muted);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  transition: background .15s var(--wl-ease), border-color .15s var(--wl-ease), color .15s var(--wl-ease);
}

.map-chip.on {
  background: #fff;
  border-color: rgba(0, 0, 0, .08);
  color: var(--wl-ink);
  box-shadow: 0 1px 4px rgba(0, 0, 0, .1);
}

.map-chip.disabled,
.map-chip:disabled {
  opacity: .45;
  cursor: default;
}

.sw {
  display: inline-block;
  flex: none;
}

.sw.solid {
  width: 14px;
  height: 3px;
  border-radius: 2px;
  background: var(--wl-indigo);
}

.sw.dash {
  width: 14px;
  height: 0;
  border-top: 2px dashed var(--wl-faint);
}

.sw.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--wl-indigo);
}

.map-weather {
  position: absolute;
  top: 68px;
  right: 14px;
  z-index: 4;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 46%;
  height: 30px;
  padding: 0 12px;
  border-radius: 999px;
  background: linear-gradient(180deg, rgba(255, 255, 255, .76), rgba(255, 255, 255, .6));
  backdrop-filter: var(--wl-glass-blur);
  -webkit-backdrop-filter: var(--wl-glass-blur);
  border: 1px solid var(--wl-glass-border);
  box-shadow: var(--wl-glass-shadow);
  color: var(--wl-muted);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.map-weather.with-popup {
  top: auto;
  right: 60px;
  bottom: 28px;
}

.map-legend {
  position: absolute;
  left: calc(var(--panel-w) + 30px);
  bottom: 28px;
  z-index: 4;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 7px 12px;
  border-radius: 999px;
  background: linear-gradient(180deg, rgba(255, 255, 255, .76), rgba(255, 255, 255, .6));
  backdrop-filter: var(--wl-glass-blur);
  -webkit-backdrop-filter: var(--wl-glass-blur);
  border: 1px solid var(--wl-glass-border);
  box-shadow: var(--wl-glass-shadow);
  font-size: 12px;
  color: var(--wl-text);
  max-width: calc(100% - var(--panel-w) - 120px);
  transition: left .2s var(--wl-ease);
}

.workspace.panel-closed .map-legend {
  left: 16px;
  max-width: calc(100% - 90px);
}

.lg {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.l-solid {
  width: 18px;
  height: 3px;
  border-radius: 2px;
  background: var(--wl-indigo);
}

.l-dash {
  width: 18px;
  height: 0;
  border-top: 2px dashed var(--wl-faint);
}

.l-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  display: inline-block;
}

.l-dot.blue { background: var(--wl-blue); }
.l-dot.amber { background: var(--wl-warn); }
.l-dot.green { background: var(--wl-ok); }
.l-dot.faint { background: var(--wl-faint); }

/* ===== 全程概览：右侧详情位默认卡片 ===== */
.trip-btn.active {
  background: var(--wl-blue-soft);
  border-color: var(--wl-blue-line);
  color: var(--wl-blue-strong);
}

.trip-popup {
  position: absolute;
  right: 16px;
  top: 70px;
  z-index: 8;
  width: 380px;
  max-width: calc(100% - 32px);
  max-height: calc(72% - 12px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 20px;
  border: 1px solid var(--wl-glass-border);
  background: linear-gradient(180deg, rgba(255, 255, 255, .9), rgba(255, 255, 255, .78));
  backdrop-filter: blur(32px) saturate(190%);
  -webkit-backdrop-filter: blur(32px) saturate(190%);
  box-shadow: var(--wl-glass-shadow);
}

.pop-enter-active,
.pop-leave-active {
  transition: opacity .22s var(--wl-ease), transform .22s var(--wl-ease);
}

.pop-enter-from,
.pop-leave-to {
  opacity: 0;
  transform: translateY(-8px) scale(.97);
}

.panel-refresh-mask,
.map-loading {
  animation: fade-in .2s var(--wl-ease) both;
}

.map-chips,
.map-legend,
.map-weather {
  animation: fade-up .3s var(--wl-ease-out) both;
}

.fallback-card {
  animation: fade-up .3s var(--wl-ease-out) both;
}

/* ===== 景点详情气泡（固定右上沿，可占地图 1/2–2/3） ===== */
.stop-popup {
  position: absolute;
  right: 16px;
  top: 70px;
  z-index: 7;
  width: 380px;
  max-width: calc(100% - 32px);
  max-height: calc(66% - 12px);
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, rgba(255, 255, 255, .86), rgba(255, 255, 255, .74));
  backdrop-filter: blur(34px) saturate(190%);
  -webkit-backdrop-filter: blur(34px) saturate(190%);
  border: 1px solid var(--wl-glass-border);
  border-radius: 20px;
  box-shadow: var(--wl-glass-shadow);
  overflow: hidden;
}

.sp-photo {
  position: relative;
  flex: none;
  height: 152px;
  background: var(--wl-surface-soft);
}

.sp-photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.sp-credit {
  position: absolute;
  left: 8px;
  bottom: 6px;
  max-width: calc(100% - 16px);
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(33, 37, 41, .62);
  color: #fff;
  font-size: 10px;
  line-height: 1.5;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sp-head {
  flex: none;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 14px 12px 8px 14px;
}

.sp-head-main { min-width: 0; }

.sp-title {
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -.015em;
  line-height: 1.3;
  color: var(--wl-ink);
}

.sp-sub {
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--wl-muted);
}

.sp-sub .sep {
  margin: 0 3px;
  color: var(--wl-faint);
}

.sp-close {
  width: 28px;
  height: 28px;
  flex: none;
}

.sp-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 12px 14px 14px;
}

.sp-timerow {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(0, 0, 0, .035);
}

.sp-time-item {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.sp-time-item span {
  font-size: 11px;
  color: var(--wl-muted);
}

.sp-time-item b {
  font-size: 13px;
  font-weight: 700;
  color: var(--wl-ink);
  white-space: nowrap;
}

.sp-note-line {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin-top: 8px;
  padding: 7px 9px;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.45;
}

.sp-note-line > svg { flex: none; margin-top: 2px; }
.sp-note-line.ok { background: var(--wl-ok-soft); color: var(--wl-ok); border: 1px solid var(--wl-ok-line); }
.sp-note-line.bad { background: var(--wl-danger-soft); color: var(--wl-danger); border: 1px solid var(--wl-danger-line); }
.sp-note-line.warn { background: var(--wl-warn-soft); color: var(--wl-warn); border: 1px solid var(--wl-warn-line); }

.sp-hotel {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(0, 0, 0, .035);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.sp-hotel-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  font-size: 12px;
  line-height: 1.45;
}

.sp-hotel-row span {
  flex: none;
  color: var(--wl-muted);
}

.sp-hotel-row b {
  text-align: right;
  font-weight: 600;
  color: var(--wl-ink);
  font-size: 12px;
}

.sp-address {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--wl-text);
}

.sp-address > svg {
  flex: none;
  margin-top: 2px;
  color: var(--wl-muted);
}

.sp-desc {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--wl-text);
}

.sp-desc.muted { color: var(--wl-muted); }

.sp-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 12px;
}

/* ===== 路段气泡 ===== */
.leg-popup {
  position: absolute;
  right: 16px;
  top: 70px;
  z-index: 7;
  width: 380px;
  max-width: calc(100% - 32px);
  max-height: calc(66% - 12px);
  overflow-y: auto;
  background: linear-gradient(180deg, rgba(255, 255, 255, .86), rgba(255, 255, 255, .74));
  backdrop-filter: blur(34px) saturate(190%);
  -webkit-backdrop-filter: blur(34px) saturate(190%);
  border: 1px solid var(--wl-glass-border);
  border-radius: 20px;
  box-shadow: var(--wl-glass-shadow);
}

.pop-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 12px 10px 4px 14px;
}

.pop-leg-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex: none;
  box-shadow: 0 0 0 2px rgba(255, 255, 255, .9), 0 1px 3px rgba(0, 0, 0, .18);
}

.pop-route {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--wl-ink);
}

.pop-route > svg { flex: none; color: var(--wl-muted); }

.pop-stop {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 108px;
}

.pop-close {
  width: 28px;
  height: 28px;
  flex: none;
}

.pop-body {
  padding: 10px 12px 12px;
}

.pop-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.pop-mode {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--wl-ink);
}

.pop-meta {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--wl-text);
}

.pop-reason {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--wl-warn);
}

.pop-source {
  margin-top: 5px;
  font-size: 11px;
  line-height: 1.55;
  color: var(--wl-muted);
}

.pop-link {
  margin-top: 10px;
  height: 30px;
  padding: 0 12px;
  font-size: 12px;
  text-decoration: none;
}

.pop-link:hover { text-decoration: none; }

/* ===== 无数据 ===== */
.missing-state {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: var(--wl-surface-soft);
}

.missing-card {
  width: min(420px, 100%);
  padding: 24px;
  background: #fff;
  border: 1px solid var(--wl-line);
  border-radius: 16px;
  box-shadow: var(--wl-shadow-2);
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
}

.missing-title { font-size: 18px; font-weight: 700; }
.missing-text { font-size: 13px; line-height: 1.6; color: var(--wl-muted); }

/* ===== 响应式 ===== */
@media (max-width: 1180px) and (min-width: 961px) {
  .workspace { --panel-w: 400px; }
  .stop-popup,
  .leg-popup,
  .trip-popup { width: 320px; }
  .sp-photo { height: 136px; }
  .map-weather.with-popup { right: 16px; bottom: 28px; }
}

@media (max-width: 960px) {
  .topbar {
    padding: 0 12px;
  }

  .workspace {
    --panel-w: 0px;
  }

  .panel {
    left: 10px;
    right: 10px;
    top: auto;
    bottom: 10px;
    width: auto;
    max-width: none;
    max-height: min(64dvh, 600px);
    border-radius: 18px;
    box-shadow: var(--wl-shadow-3);
  }

  .sheet-handle {
    display: flex;
    flex: none;
    height: 20px;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    background: #fff;
  }

  .sheet-handle::before {
    content: "";
    width: 38px;
    height: 4px;
    border-radius: 2px;
    background: var(--wl-line-strong);
  }

  .tabs {
    height: 42px;
    padding: 0 14px;
  }

  .panel-collapse {
    display: none;
  }

  .panel-body {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    overscroll-behavior: contain;
  }

  .panel-footer {
    position: static;
    flex: none;
  }

  .map-chips {
    top: 62px;
    left: 12px;
  }

  .workspace.panel-closed .map-chips {
    left: 12px;
  }

  .map-legend {
    top: 102px;
    bottom: auto;
    left: 12px;
    max-width: calc(100% - 24px);
  }

  .workspace.panel-closed .map-legend {
    left: 12px;
  }

  .panel-reopen {
    left: 50%;
    top: auto;
    bottom: 20px;
    transform: translateX(-50%);
  }

  .leg-popup,
  .stop-popup,
  .trip-popup {
    left: auto;
    right: 10px;
    top: 62px;
    width: min(320px, calc(100% - 20px));
    max-width: none;
    max-height: calc(66% - 12px);
  }
  .map-weather.with-popup {
    right: 12px;
    bottom: 126px;
  }
}

@media (max-width: 640px) {
  .topbar { padding: 0 10px; }
  .saved { display: none; }
  .trip-date { font-size: 12px; padding-left: 8px; }
  .export-label { display: none; }
  .btn-export { padding: 0 11px; }
  .map-weather { display: none; }
  .map-chip { height: 26px; padding: 0 8px; font-size: 11px; }
  .map-chips { padding: 4px; gap: 2px; }
  .map-legend { top: 98px; padding: 5px 8px; font-size: 11px; gap: 8px; }
  .trip-title { font-size: 15px; }
  .panel { max-height: 66dvh; }
}

:global(.mobile-menu-item.ant-dropdown-menu-item) { display: none; }
.print-itinerary { display: none; }
.workspace:not(.panel-closed) .map-pane {
  --fallback-padding: 70px 0 60px calc(var(--panel-w) + 24px);
  --fallback-note-left: calc(var(--panel-w) + 32px);
  --fallback-note-bottom: 66px;
}
.revision-card {
  margin: 12px 14px 6px;
  display: grid;
  gap: 10px;
  padding: 14px 14px 13px;
  border: 1px solid var(--wl-line);
  border-radius: 16px;
  background: var(--wl-surface);
}
.revision-card label { font-weight: 700; }
.revision-card textarea { width: 100%; resize: vertical; }
.revision-actions { display: flex; gap: 8px; align-items: center; justify-content: space-between; }
.revision-actions > span { color: var(--wl-muted); font-size: 12px; }
.revision-submit { min-width: 104px; }
.revision-apply-btn { min-width: 106px; }
.revision-result {
  position: relative;
  padding-top: 12px;
  border-top: 1px solid var(--wl-line);
  animation: fade-up .26s var(--wl-ease-out) both;
}
.revision-below {
  position: relative;
}
.revision-loading-mask,
.revision-result-mask {
  position: absolute;
  inset: 0;
  z-index: 2;
  overflow: hidden;
  background: rgba(249, 249, 251, .97);
  animation: fade-in .18s var(--wl-ease) both;
}
.revision-loading-mask {
  padding: 12px 14px 18px;
}
.revision-result-mask {
  border-radius: 12px;
}
.revision-result p { margin: 6px 0; }
.revision-stops { margin: 6px 0 10px; padding-inline-start: 22px; }
.revision-stops .num { color: var(--wl-muted); }
.revision-error { color: var(--wl-danger, #a31623); margin: 0; }
.revision-warning { color: #80500e; }

@media (max-width: 960px) {
  .desktop-tips, .trip-date { display: none; }
  :global(.mobile-menu-item.ant-dropdown-menu-item) { display: flex; }
  .topbar-left { flex: 1; }
  .topbar-left .icon-btn { flex: none; }
  .panel { max-height: min(52dvh, 540px); }
  .workspace:not(.panel-closed) .map-pane {
    --fallback-padding: 130px 0 min(52dvh, 540px);
    --fallback-note-left: 12px;
    --fallback-note-bottom: calc(min(52dvh, 540px) + 16px);
  }
  .workspace:not(.panel-closed) :deep(.map-ctl) {
    bottom: calc(min(52dvh, 540px) + 18px);
  }
  .sheet-handle { border: 0; padding: 0; width: 100%; }
  .detail-open .panel, .detail-open .panel-reopen { visibility: hidden; }
  .leg-popup, .stop-popup, .trip-popup {
    z-index: 12;
    left: 10px;
    right: 10px;
    top: auto;
    bottom: 10px;
    width: auto;
    max-height: 65dvh;
  }
}

@media print {
  .result-page { display: block; height: auto; overflow: visible; background: white; color: black; }
  .result-page > :not(.print-itinerary) { display: none !important; }
  .print-itinerary { display: block; white-space: pre-wrap; font-size: 11pt; line-height: 1.55; padding: 0 8mm; }
}
</style>
