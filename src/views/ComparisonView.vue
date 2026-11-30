<template>
  <div :class="['admin-container', { light: isLightMode }]" ref="pageScroller" @scroll.passive="updateBackToTop">
    <div class="admin-header-row">
      <h1 class="page-title" style="color: #17a2b8; display: flex; align-items: center; gap: 10px;">
        <span class="mdi mdi-table-eye"></span>
        Disposition Module
      </h1>
      <div class="launcher-actions">
        <button
          type="button"
          class="btn btn-launcher btn-theme-toggle"
          :aria-pressed="isLightMode"
          :title="isLightMode ? 'Switch to dark mode' : 'Switch to light mode'"
          @click="toggleLightMode"
        >
          <span :class="['mdi', isLightMode ? 'mdi-weather-night' : 'mdi-weather-sunny']"></span>
          {{ isLightMode ? 'Dark' : 'Light' }}
        </button>
        <router-link to="/admin" class="btn btn-launcher btn-admin-launcher">
          <span class="mdi mdi-arrow-left"></span> Back to Dashboard
        </router-link>
      </div>
    </div>

    <div class="reconcile-summary-row">
      <div class="system-status-badges">
        <div class="db-badge">
          <span class="db-dot animate-pulse-slow"></span> AUDITOR ACTIVE
        </div>
        <div :class="['connection-badge', isSocketConnected ? 'online' : 'offline']">
          <span class="pulse-ping" v-if="isSocketConnected"></span>
          <span class="db-dot" v-else></span>
          {{ wsPort }}: {{ isSocketConnected ? 'ONLINE' : 'OFFLINE' }}
        </div>
        <div :class="['connection-badge', isHcpConnected ? 'online' : 'offline']">
          <span class="pulse-ping" v-if="isHcpConnected"></span>
          <span class="db-dot" v-else></span>
          {{ apiPort }}: {{ isHcpConnected ? 'ONLINE' : 'OFFLINE' }}
        </div>
      </div>
      <!-- Labels show as a popup on hover/focus (data-tip) to keep the KPI row compact -->
      <div class="summary-stats-cards">
        <div
          v-for="kpi in kpiCards"
          :key="kpi.key"
          :class="['stat-card', kpi.cls, { 'stat-clickable': kpi.onClick, 'stat-active': kpi.active }]"
          :data-tip="kpi.tip"
          :aria-label="`${kpi.tip}: ${kpi.value}`"
          :role="kpi.onClick ? 'button' : undefined"
          :aria-pressed="kpi.onClick ? String(!!kpi.active) : undefined"
          tabindex="0"
          @click="kpi.onClick?.()"
          @keydown.enter.prevent="kpi.onClick?.()"
          @keydown.space.prevent="kpi.onClick?.()"
        >
          <span :class="['mdi', kpi.icon, 'icon']"></span>
          <div class="stat-details">
            <span class="stat-value">{{ kpi.value }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Per-gate breakdown, opened from the By Gate card. Clicking a gate filters the table to it. -->
    <div v-if="showGateBreakdown" class="gate-breakdown-card">
      <div class="gate-breakdown-header">
        <span class="mdi mdi-boom-gate-outline"></span> By Gate
        <span class="gate-breakdown-hint">{{ selectedGate === 'ALL' ? 'Click a gate to filter the table' : 'Click the highlighted gate to show all gates' }}</span>
      </div>
      <div class="gate-breakdown-scroll">
        <table class="gate-breakdown-table">
          <thead>
            <tr>
              <th>Gate</th>
              <th>Direction</th>
              <th class="num">Rows</th>
              <th class="num">Cars / Motor</th>
              <th class="num">Ticket %</th>
              <th>Top Ticket Reason</th>
              <th class="num">Median Barrier</th>
              <th class="num">Slowest 10%</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="gateBreakdown.length === 0">
              <td colspan="8" class="text-muted">No rows</td>
            </tr>
            <tr
              v-for="g in gateBreakdown"
              :key="g.key"
              :class="{ 'gate-row-clickable': g.filterValue, 'gate-row-active': g.filterValue && selectedGate === g.filterValue }"
              :tabindex="g.filterValue ? 0 : undefined"
              :title="g.filterValue ? '' : 'This gate is not in the Terminals & Cameras setup, so it cannot be filtered'"
              @click="toggleGateFilter(g)"
              @keydown.enter.prevent="toggleGateFilter(g)"
            >
              <td class="text-bold">{{ g.label }}</td>
              <td class="text-muted" style="text-transform: capitalize;">{{ g.direction }}</td>
              <td class="num">{{ g.total }}</td>
              <td class="num">{{ g.cars }} / {{ g.motorcycles }}</td>
              <td class="num">{{ getPercentage(g.tickets, g.total) }} <span class="text-muted">({{ g.tickets }})</span></td>
              <td class="text-muted">{{ g.topReason || '—' }}</td>
              <td class="num">{{ g.barrier.n ? formatSeconds(g.barrier.median) : '—' }}</td>
              <td class="num">{{ g.barrier.n ? `≥ ${formatSeconds(g.barrier.p90)}` : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="live-actions-card">
      <div class="card-header-with-status">
        <h2>
          <span class="mdi mdi-matrix" style="color: #ff9800;"></span>
          Detected Vehicles
        </h2>
        <button @click="toggleFilters" :class="['btn-filter-toggle', { open: showFilters }]">
          <span class="mdi mdi-filter-variant"></span>
          {{ showFilters ? 'Hide Filters' : 'Show Filters' }}
          <span v-if="activeFilterCount" class="filter-count-badge">{{ activeFilterCount }} active</span>
          <span :class="['mdi', showFilters ? 'mdi-chevron-up' : 'mdi-chevron-down']"></span>
        </button>
      </div>

      <div v-show="showFilters" class="filter-controls-row">
        <!-- Left Section: Dropdowns -->
        <div class="filter-left-section">
          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-calendar"></span> Date:</span>
            <select v-model="selectedDate" @change="fetchHistory" class="select-premium">
              <option value="today">Today</option>
              <option value="all">All Dates</option>
              <option v-for="d in availableDates" :key="d" :value="d">{{ d }}</option>
            </select>
          </div>

          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-filter-variant"></span> Status:</span>
            <select v-model="selectedResult" class="select-premium">
              <option value="ALL">All Results</option>
              <option value="MATCHED">Matched</option>
              <option value="RESOLVED">Resolved</option>
              <option value="MISMATCH">Mismatch</option>
              <option value="PARTIAL">Partial</option>
            </select>
          </div>

          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-swap-vertical"></span> Direction:</span>
            <select v-model="selectedDirection" class="select-premium">
              <option value="ALL">Entry &amp; Exit</option>
              <option value="entry">Entry Only</option>
              <option value="exit">Exit Only</option>
            </select>
          </div>

          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-boom-gate-outline"></span> Terminal:</span>
            <select v-model="selectedGate" class="select-premium">
              <option value="ALL">All Terminals</option>
              <optgroup v-for="t in terminals" :key="t.id" :label="t.name">
                <option :value="`T${t.id}`">All of {{ t.name }}</option>
                <option v-for="g in t.gates" :key="g.id" :value="`G${g.id}`">Gate {{ g.number ?? g.id }} · {{ g.direction === 'exit' ? 'Exit' : 'Entry' }}</option>
              </optgroup>
            </select>
          </div>

          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-eye-off-outline"></span> Missing:</span>
            <select v-model="selectedMissing" class="select-premium">
              <option value="ALL">Any</option>
              <option value="FRONT">No Front Camera</option>
              <option value="BACK">No Back Camera</option>
              <!-- <option value="HCP">No HikCentral</option> -->
              <!-- <option value="ADMIN">No Admin Read</option> -->
              <option value="SERVER">No Server Read</option>
              <option value="COMPLETE">All Sources Present</option>
            </select>
          </div>

          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-car"></span> Type:</span>
            <select v-model="selectedVehicleType" class="select-premium">
              <option value="ALL">All Types</option>
              <option value="CAR">Car</option>
              <option value="MOTORCYCLE">Motorcycle</option>
            </select>
          </div>

          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-percent"></span> Confidence:</span>
            <select v-model="selectedConfidence" class="select-premium">
              <option value="ALL">Any Confidence</option>
              <option value="90">≥ 90%</option>
              <option value="80">≥ 80%</option>
              <option value="50">≥ 50%</option>
              <option value="LOW">&lt; 50%</option>
            </select>
          </div>

          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-signpost-direction"></span> Process:</span>
            <select v-model="selectedRouting" class="select-premium">
              <option value="ALL">All Processes</option>
              <option value="SYSTEM">Camera</option>
              <option value="TICKET">Ticket</option>
              <option value="IGNORED">Ignored</option>
            </select>
          </div>

          <div class="filter-group">
            <span class="filter-label"><span class="mdi mdi-sort"></span> Sort By:</span>
            <select v-model="sortKey" @change="sortDir = SORT_COLUMNS[sortKey].defaultDir" class="select-premium" aria-label="Sort by">
              <optgroup v-for="group in SORT_GROUPS" :key="group.label" :label="group.label">
                <option v-for="opt in group.options" :key="opt.key" :value="opt.key">{{ opt.label }}</option>
              </optgroup>
            </select>
            <select v-model="sortDir" class="select-premium" aria-label="Sort direction">
              <option value="DESC">{{ SORT_DIR_LABELS[SORT_COLUMNS[sortKey].kind].DESC }}</option>
              <option value="ASC">{{ SORT_DIR_LABELS[SORT_COLUMNS[sortKey].kind].ASC }}</option>
            </select>
          </div>

          <div class="filter-group select-premium-checkbox" style="display: flex; align-items: center; gap: 8px; cursor: pointer; user-select: none; align-self: center; margin-left: 5px; height: 38px;">
            <input type="checkbox" id="excludeUnknownCheckbox" v-model="excludeUnknown" style="cursor: pointer; width: 16px; height: 16px;" />
            <label for="excludeUnknownCheckbox" class="exclude-unknown-label" style="cursor: pointer; font-size: 0.85rem; font-weight: 500; color: #cbd5e1; margin-bottom: 0;">Exclude UNKNOWN</label>
          </div>
        </div>

        <!-- Right Section: Search & Export Actions -->
        <div class="filter-right-section">
          <select v-model="searchMode" class="select-premium search-mode-select" aria-label="Search mode" title="Plate: text in the plate. Format: X = letter, N = number">
            <option value="plate">Plate</option>
            <option value="format">Format</option>
          </select>
          <div class="search-box-wrapper">
            <span :class="['mdi', searchMode === 'format' ? 'mdi-form-textbox' : 'mdi-magnify', 'search-icon']"></span>
            <input
              type="text"
              v-model="searchQuery"
              :placeholder="searchMode === 'format' ? 'Format, e.g. XXX NNNN' : 'Search Target Plate...'"
              :list="searchMode === 'format' ? 'plate-format-list' : undefined"
              :title="searchMode === 'format' ? 'X = letter, N = number, ? = any one character, * = any characters. Other characters must match exactly.' : ''"
              :aria-label="searchMode === 'format' ? 'Plate format' : 'Search plate'"
              class="search-input"
            />
            <button v-if="searchQuery" @click="searchQuery = ''" class="clear-search-btn" aria-label="Clear search">&times;</button>
            <datalist id="plate-format-list">
              <option v-for="f in PLATE_FORMAT_PRESETS" :key="f.format" :value="f.format">{{ f.label }}</option>
            </datalist>
          </div>

          <button @click="exportToExcel" class="btn-export">
            <span class="mdi mdi-microsoft-excel text-green"></span>
            Export Excel
          </button>
        </div>
      </div>

      <div class="table-responsive">
        <table class="comparison-table">
          <thead>
            <tr>
              <th><span class="mdi mdi-clock-outline"></span> Timestamp</th>
              <th><span class="mdi mdi-key-variant"></span> {{ splitExitLayout ? 'Entry Plate Key' : 'Target Plate Key' }}</th>
              <th class="col-header-front"><span class="mdi mdi-camera"></span> Front Camera</th>
              <th class="col-header-back"><span class="mdi mdi-camera-rear"></span> Back Camera</th>
              <!-- HikCentral column, hidden for now
              <th class="col-header-hik"><span class="mdi mdi-server-network"></span> HikCentral Data</th>
              -->
              <!-- Admin Read column replaced by Server Read (/plate-no lookup)
              <th class="col-header-ops"><span class="mdi mdi-account-shield"></span> Admin Read</th>
              -->
              <th><span class="mdi mdi-gavel"></span> Disposition</th>
              <!-- Server Read column, hidden for now
              <th class="col-header-ops"><span class="mdi mdi-server"></span> Server Read</th>
              -->
              <th class="col-header-decision"><span class="mdi mdi-swap-horizontal-bold"></span> Process</th>
              <!-- Hidden for now: Validation column
              <th style="text-align: center;"><span class="mdi mdi-list-status"></span> Validation</th>
              -->
              <th v-if="splitExitLayout" class="col-header-exit" :style="{ textAlign: exitRowsRightAligned ? 'right' : 'left' }"><span class="mdi mdi-key-variant"></span> Exit Plate Key</th>
            </tr>
          </thead>
          <!-- Rows slide in, and glide into place when new ones are inserted or filters change -->
          <TransitionGroup tag="tbody" name="row">
            <tr v-if="visibleComparisonList.length === 0" key="__empty__">
              <td :colspan="splitExitLayout ? 7 : 6" class="no-data-row">
                <span v-if="searchQuery" class="mdi mdi-database-search" style="margin-right: 6px;"></span>
                <span v-else class="mdi mdi-loading mdi-spin" style="margin-right: 6px;"></span>
                {{ searchQuery ? 'No records match search filter' : 'Awaiting vehicle streaming payloads...' }}
              </td>
            </tr>
            <tr 
              v-for="(row, index) in visibleComparisonList" 
              :key="row.plate_key || index" 
              :class="['clickable-row', getRowClass(row), { 'row-align-right': splitExitLayout && exitRowsRightAligned && getRowDirection(row) === 'exit' }]"
              @click="openDetailModal(row)"
            >
              <td class="text-muted">{{ formatTime(row.first_seen) }}</td>
              
              <td class="text-bold text-highlight">
                <template v-if="!splitExitLayout || getRowDirection(row) !== 'exit'">
                <div class="plate-code-display" style="font-size: 1.05rem;">
                  {{ getRowPlate(row) }}
                  <span v-if="row.server_saved" class="mdi mdi-check-circle server-saved-check" :title="`Found on server (${getServerSource(row)})`"></span>
                  <span v-else-if="awaitingServerCheck.has(row.plate_key)" class="mdi mdi-loading mdi-spin server-check-pending" :title="`Waiting to check server (${getServerSource(row)})`"></span>
                </div>
                <div style="margin-top: 5px; display: flex; gap: 4px; flex-wrap: wrap;">
                  <span v-if="getRowLocationLabel(row)" class="badge-sm badge-gate" style="background: rgba(255,255,255,0.06); color: #cbd5e1; padding: 2px 6px; border-radius: 4px; font-size: 0.7rem; font-weight: 700; text-transform: uppercase;">
                    {{ getRowLocationLabel(row) }}
                  </span>
                  <span :class="['badge-sm', (row.direction || 'entry') === 'entry' ? 'badge-dir-entry' : 'badge-dir-exit']" :style="{
                    background: (row.direction || 'entry') === 'entry' ? 'rgba(40,167,69,0.15)' : 'rgba(23,162,184,0.15)',
                    color: (row.direction || 'entry') === 'entry' ? '#2ebd4e' : '#00bcd4',
                    padding: '2px 6px',
                    borderRadius: '4px',
                    fontSize: '0.7rem',
                    fontWeight: '700',
                    textTransform: 'uppercase'
                  }">
                    {{ row.direction || 'entry' }}
                  </span>
                </div>
                <div v-if="row.barrier?.barrier_open_at" class="barrier-open-time" :title="getBarrierTitle(row)">
                  <span class="mdi mdi-boom-gate-up"></span> {{ getBarrierLabel(row) }}
                </div>
                </template>
              </td>

              <td class="col-cell-front">
                <Transition name="cell-fade" mode="out-in">
                <div v-if="row.front_camera" class="source-cell-block">
                  <div :class="['plate-badge', 'badge-front', { 'badge-chosen': getChosenCamera(row) === 'front' }]">{{ row.front_camera.plate || displayPlate(row.plate_key) }}</div>
                  <div class="nested-type-row">
                    <span class="type-text">{{ row.front_camera.vehicle_type }}</span>
                    <span :class="['conf-text', getConfidenceClass(row.front_camera.confidence)]">({{ row.front_camera.confidence }}%)</span>
                  </div>
                  <div class="cell-timestamp text-muted">
                    <span class="mdi mdi-clock-outline"></span> {{ formatTime(row.front_camera.timestamp) }}
                  </div>
                </div>
                <span v-else class="text-muted">— Missing —</span>
                </Transition>
              </td>
              
              <td class="col-cell-back">
                <Transition name="cell-fade" mode="out-in">
                <div v-if="row.back_camera" class="source-cell-block">
                  <div :class="['plate-badge', 'badge-back', { 'badge-chosen': getChosenCamera(row) === 'back' }]">{{ row.back_camera.plate || displayPlate(row.plate_key) }}</div>
                  <div class="nested-type-row">
                    <span class="type-text">{{ row.back_camera.vehicle_type }}</span>
                    <span :class="['conf-text', getConfidenceClass(row.back_camera.confidence)]">({{ row.back_camera.confidence }}%)</span>
                  </div>
                  <div class="cell-timestamp text-muted">
                    <span class="mdi mdi-clock-outline"></span> {{ formatTime(row.back_camera.timestamp) }}
                  </div>
                </div>
                <span v-else class="text-muted">— Missing —</span>
                </Transition>
              </td>
              
              <!-- HikCentral cell, hidden for now
              <td class="col-cell-hik">
                <Transition name="cell-fade" mode="out-in">
                <div v-if="row.hikcentral" class="source-cell-block">
                  <div class="plate-badge badge-hik">{{ row.hikcentral.plate || 'EMPTY' }}</div>
                  <div class="nested-type-row">
                    <span class="type-text text-orange">{{ row.hikcentral.vehicleType }}</span>
                  </div>
                  <div class="cell-timestamp text-muted">
                    <span class="mdi mdi-clock-outline"></span> {{ formatTime(row.hikcentral.timestamp) }}
                  </div>
                </div>
                <span v-else class="text-muted">— Missing —</span>
                </Transition>
              </td>
              -->

              <!-- Admin Read cell, replaced by Server Read below
              <td class="col-cell-ops">
                <Transition name="cell-fade" mode="out-in">
                <div v-if="row.core_event" class="source-cell-block">
                  <div class="plate-badge badge-admin">{{ row.core_event.plate_no || displayPlate(row.plate_key) }}</div>
                  <div class="nested-type-row">
                    <span class="type-text text-purple">{{ row.core_event.vehicle_type_code }}</span>
                  </div>
                  <div class="cell-timestamp text-muted">
                    <span class="mdi mdi-clock-outline"></span> {{ formatTime(row.core_event.timestamp) }}
                  </div>
                </div>
                <span v-else class="text-muted">— Pending —</span>
                </Transition>
              </td>
              -->

              <td class="col-cell-disposition" :title="row.decision_reason">
                <Transition name="cell-fade" mode="out-in">
                <div v-if="getChosenRead(row)" :key="`${row.chosen_camera}-${row.chosen_plate}-${getTicketingDecision(row)}-${getTicketShortReason(row)}`" class="source-cell-block">
                  <div :class="['plate-badge', row.chosen_camera === 'front' ? 'badge-front' : 'badge-back']">{{ row.chosen_plate }}</div>
                  <div class="nested-type-row">
                    <span class="type-text">{{ getChosenRead(row).vehicle_type }}</span>
                  </div>
                  <div class="cell-timestamp text-muted">
                    <span :class="['mdi', row.chosen_camera === 'front' ? 'mdi-camera' : 'mdi-camera-rear']"></span> {{ getExportChosenCamera(row) }} Camera
                  </div>
                  <div v-if="getTicketingDecision(row) === 'TICKET'" class="decision-cell">
                    <span class="decision-tag ticket">Ticket</span>
                    <span class="decision-reason">{{ getTicketShortReason(row) }}</span>
                  </div>
                </div>
                <!-- A manual Ticket can be set on a row with no camera read -->
                <div v-else-if="getTicketingDecision(row) === 'TICKET'" key="ticket" class="decision-cell">
                  <span class="decision-tag ticket">Ticket</span>
                  <span class="decision-reason">{{ getTicketShortReason(row) }}</span>
                </div>
                <span v-else key="none" class="text-muted">—</span>
                </Transition>
              </td>

              <!-- Server Read cell, hidden for now
              <td class="col-cell-ops">
                <Transition name="cell-fade" mode="out-in">
                <div v-if="hasNormalServerRecord(row)" class="source-cell-block">
                  <div class="plate-badge badge-admin">{{ row.server_record.plate_no || displayPlate(row.plate_key) }}</div>
                  <div class="nested-type-row">
                    <span class="type-text text-purple">{{ row.server_record.vehicle_type }}</span>
                  </div>
                  <div v-if="getRowDirection(row) === 'exit'" class="cell-timestamp text-muted">
                    <span class="mdi mdi-clock-outline"></span> Exit {{ formatTime(row.server_record.time_out) }}
                  </div>
                  <div v-else-if="isServerEntryStale(row)" class="cell-timestamp server-entry-stale" title="Server entry is more than 24 hours before this detection">
                    <span class="mdi mdi-alert"></span> Entry {{ formatServerEntry(row) }}
                  </div>
                  <div v-else class="cell-timestamp text-muted">
                    <span class="mdi mdi-clock-outline"></span> Entry {{ formatServerEntry(row) }}
                  </div>
                </div>
                <span v-else-if="awaitingServerCheck.has(row.plate_key)" class="text-muted"><span class="mdi mdi-loading mdi-spin"></span> Checking…</span>
                <span v-else-if="row.server_saved === false" class="text-muted">— Not Found —</span>
                <span v-else-if="row.server_record" class="text-muted" title="Server replied with a message instead of entry details (see row details)">— No Details —</span>
                <span v-else class="text-muted">— Not Checked —</span>
                </Transition>
              </td>
              -->

              <td class="col-cell-decision" style="vertical-align: middle;">
                <Transition name="cell-fade" mode="out-in">
                <div v-if="getTicketingDecision(row) === 'TICKET'" :key="getTicketShortReason(row)" class="decision-cell" :title="row.decision_reason">
                  <span class="decision-tag ticket">Ticket</span>
                  <span class="decision-reason">{{ getTicketShortReason(row) }}</span>
                </div>
                <div v-else-if="getTicketingDecision(row) === 'IGNORED'" key="ignored" class="decision-cell" :title="row.decision_reason">
                  <span class="decision-tag ignored">Ignored</span>
                  <span class="decision-reason">{{ row.decision_reason_short }}</span>
                </div>
                <span v-else key="none" class="text-muted">—</span>
                </Transition>
              </td>

              <td v-if="splitExitLayout" class="col-cell-exit text-bold text-highlight">
                <template v-if="getRowDirection(row) === 'exit'">
                  <div class="plate-code-display" style="font-size: 1.05rem;">
                    {{ getRowPlate(row) }}
                    <span v-if="row.server_saved" class="mdi mdi-check-circle server-saved-check" :title="`Found on server (${getServerSource(row)})`"></span>
                    <span v-else-if="awaitingServerCheck.has(row.plate_key)" class="mdi mdi-loading mdi-spin server-check-pending" :title="`Waiting to check server (${getServerSource(row)})`"></span>
                  </div>
                  <div style="margin-top: 5px; display: flex; gap: 4px; flex-wrap: wrap;">
                    <span v-if="getRowLocationLabel(row)" class="badge-sm badge-gate" style="background: rgba(255,255,255,0.06); color: #cbd5e1; padding: 2px 6px; border-radius: 4px; font-size: 0.7rem; font-weight: 700; text-transform: uppercase;">
                      {{ getRowLocationLabel(row) }}
                    </span>
                    <span class="badge-sm badge-dir-exit" style="background: rgba(23,162,184,0.15); color: #00bcd4; padding: 2px 6px; border-radius: 4px; font-size: 0.7rem; font-weight: 700; text-transform: uppercase;">
                      exit
                    </span>
                  </div>
                  <div v-if="row.barrier?.barrier_open_at" class="barrier-open-time" :title="getBarrierTitle(row)">
                    <span class="mdi mdi-boom-gate-up"></span> {{ getBarrierLabel(row) }}
                  </div>
                </template>
              </td>

              <!-- Hidden for now: Validation column (v-if instead of a comment, since the cell already contains one) -->
              <template v-if="false">
              <td style="text-align: center; vertical-align: middle;">
                <div class="validation-container">
                  <span :class="['status-tag', getValidationInfo(row).status]">
                    <span v-if="getValidationInfo(row).status === 'matched'" class="mdi mdi-check-circle animate-check"></span>
                    <span v-else-if="getValidationInfo(row).status === 'corrected'" class="mdi mdi-alert-decagram animate-pulse-slow"></span>
                    <span v-else-if="getValidationInfo(row).status === 'mismatch'" class="mdi mdi-alert-circle animate-shake"></span>
                    <span v-else class="mdi mdi-help-circle"></span>
                    {{ getValidationInfo(row).text }}
                  </span>
                  <div v-if="getValidationInfo(row).status === 'corrected'" class="correction-details">
                    <span class="mdi mdi-arrow-right-bold"></span>
                    <span class="plate-mini">{{ getValidationInfo(row).correctData.plate }}</span>
                    <span class="source-mini">({{ getValidationInfo(row).correctSource }})</span>
                  </div>
                  <!-- <div v-else class="validation-details-text">
                    {{ getValidationInfo(row).details }}
                  </div> -->
                </div>
              </td>
              </template>
            </tr>
          </TransitionGroup>
        </table>
        <div v-if="filteredComparisonList.length > displayLimit" class="load-more-container">
          <button @click="displayLimit += 200" class="btn-load-more">
            <span class="mdi mdi-loading mdi-spin text-orange"></span>
            Loading More Records (Showing {{ displayLimit }} of {{ filteredComparisonList.length }})
          </button>
        </div>
        <!-- Inside the scrolling table box so infinite scroll follows the table's own scroll -->
        <div ref="loadMoreTrigger" style="height: 10px; margin-top: 10px;"></div>
      </div>
    </div>

    <Transition name="back-to-top">
      <button v-if="showBackToTop" class="btn-back-to-top" @click="scrollToTop" aria-label="Back to top" title="Back to top">
        <span class="mdi mdi-arrow-up"></span>
      </button>
    </Transition>

    <Transition name="modal">
      <div class="modal-overlay" v-if="selectedVehicle" @click.self="closeModal">
        <div class="modal-card">
          <div class="modal-header">
            <div class="modal-title-block">
              <span class="modal-eyebrow"><span class="mdi mdi-image-multiple"></span> Deep Audit Profile Explorer</span>
              <div class="modal-title-row">
                <span class="modal-plate-title">{{ getRowPlate(selectedVehicle) }}</span>
                <span v-if="selectedVehicle.server_saved" class="mdi mdi-check-circle server-saved-check" :title="`Found on server (${getServerSource(selectedVehicle)})`"></span>
                <span v-else-if="awaitingServerCheck.has(selectedVehicle.plate_key)" class="mdi mdi-loading mdi-spin server-check-pending" :title="`Waiting to check server (${getServerSource(selectedVehicle)})`"></span>
                <span v-if="getRowLocationLabel(selectedVehicle)" class="modal-chip">{{ getRowLocationLabel(selectedVehicle) }}</span>
                <span :class="['modal-chip', getRowDirection(selectedVehicle) === 'exit' ? 'chip-exit' : 'chip-entry']">{{ selectedVehicle.direction || 'entry' }}</span>
                <span class="modal-first-seen"><span class="mdi mdi-clock-outline"></span> {{ formatTime(selectedVehicle.first_seen) }}</span>
                <span v-if="selectedVehicle.barrier?.barrier_open_at" class="modal-first-seen" :title="getBarrierTitle(selectedVehicle)"><span class="mdi mdi-boom-gate-up"></span> {{ getBarrierLabel(selectedVehicle) }}</span>
              </div>
            </div>
            <button class="close-btn" @click="closeModal">&times;</button>
          </div>

          <div class="meta-summary-grid">
            <div class="meta-cell">
              <span class="meta-label">Evaluation Match Integrity Status</span>
              <span :class="['status-tag', getValidationInfo(selectedVehicle).status]">
                {{ getValidationInfo(selectedVehicle).text }}
              </span>
            </div>
            <div class="meta-cell" v-if="getValidationInfo(selectedVehicle).status === 'corrected'">
              <span class="meta-label">Resolution</span>
              <span class="meta-value text-highlight">Use {{ getValidationInfo(selectedVehicle).correctSource }} ({{ getValidationInfo(selectedVehicle).correctData.plate }} - {{ getValidationInfo(selectedVehicle).correctData.vehicleType }})</span>
            </div>
            <div class="meta-cell">
              <span class="meta-label">Calculated Automated System Disposition</span>
              <span class="meta-value text-warn">{{ selectedVehicle.disposition || 'NA' }}</span>
            </div>
            <div class="meta-cell">
              <span class="meta-label">Process Mode</span>
              <span>
                <span :class="['decision-tag', getTicketingDecision(selectedVehicle).toLowerCase()]">
                  {{ getDecisionLabel(selectedVehicle) }}
                </span>
              </span>
              <span class="meta-note" v-if="selectedVehicle.decision_reason">
                {{ selectedVehicle.decision_reason }}
              </span>
            </div>
          </div>

          <div class="modal-body">
            <div class="source-card-grid">

              <section class="source-card source-front">
                <header class="source-card-header">
                  <h4><span class="mdi mdi-camera"></span> Front Camera Read</h4>
                  <span v-if="getCameraIp(selectedVehicle, 'front')" class="source-card-sub">{{ getCameraIp(selectedVehicle, 'front') }}</span>
                  <span v-if="selectedVehicle.front_camera" class="source-card-time"><span class="mdi mdi-clock-outline"></span> {{ formatTime(selectedVehicle.front_camera.timestamp) }}</span>
                </header>
                <dl v-if="selectedVehicle.front_camera" class="source-fields">
                  <div class="field-plate"><dt>Plate</dt><dd class="plate-value">{{ selectedVehicle.front_camera.plate }}</dd></div>
                  <div><dt>Normalized Category</dt><dd>{{ selectedVehicle.front_camera.vehicle_type }}</dd></div>
                  <div><dt>Raw String Type</dt><dd class="text-orange">{{ selectedVehicle.front_camera.raw_type_received }}</dd></div>
                  <div><dt>OCR Confidence</dt><dd>{{ selectedVehicle.front_camera.confidence }}%</dd></div>
                </dl>
                <div v-else class="no-data-msg">No entry stream received.</div>
                <div class="media-row" v-if="!mediaLoading">
                  <figure class="media-frame">
                    <figcaption>Plate Text Crop</figcaption>
                    <img v-if="loadedMedia.front_plate_image" :src="loadedMedia.front_plate_image" />
                    <div v-else class="no-img-box">No Frame Buffer</div>
                  </figure>
                  <figure class="media-frame">
                    <figcaption>Context Scene Capture (detectionPicture.jpg)</figcaption>
                    <img v-if="loadedMedia.front_vehicle_image" :src="loadedMedia.front_vehicle_image" />
                    <div v-else class="no-img-box">No Scene Frame Buffer</div>
                  </figure>
                </div>
                <div v-else class="media-loader-box"><span class="mdi mdi-loading mdi-spin"></span> Lazy loading base64 images from disk...</div>
              </section>

              <section class="source-card source-back">
                <header class="source-card-header">
                  <h4><span class="mdi mdi-camera-rear"></span> Back Camera Read</h4>
                  <span v-if="getCameraIp(selectedVehicle, 'back')" class="source-card-sub">{{ getCameraIp(selectedVehicle, 'back') }}</span>
                  <span v-if="selectedVehicle.back_camera" class="source-card-time"><span class="mdi mdi-clock-outline"></span> {{ formatTime(selectedVehicle.back_camera.timestamp) }}</span>
                </header>
                <dl v-if="selectedVehicle.back_camera" class="source-fields">
                  <div class="field-plate"><dt>Plate</dt><dd class="plate-value">{{ selectedVehicle.back_camera.plate }}</dd></div>
                  <div><dt>Normalized Category</dt><dd>{{ selectedVehicle.back_camera.vehicle_type }}</dd></div>
                  <div><dt>Raw String Type</dt><dd class="text-orange">{{ selectedVehicle.back_camera.raw_type_received }}</dd></div>
                  <div><dt>OCR Confidence</dt><dd>{{ selectedVehicle.back_camera.confidence }}%</dd></div>
                </dl>
                <div v-else class="no-data-msg">No entry stream received.</div>
                <div class="media-row" v-if="!mediaLoading">
                  <figure class="media-frame">
                    <figcaption>Plate Text Crop</figcaption>
                    <img v-if="loadedMedia.back_plate_image" :src="loadedMedia.back_plate_image" />
                    <div v-else class="no-img-box">No Frame Buffer</div>
                  </figure>
                  <figure class="media-frame">
                    <figcaption>Context Scene Capture (detectionPicture.jpg)</figcaption>
                    <img v-if="loadedMedia.back_vehicle_image" :src="loadedMedia.back_vehicle_image" />
                    <div v-else class="no-img-box">No Scene Frame Buffer</div>
                  </figure>
                </div>
                <div v-else class="media-loader-box"><span class="mdi mdi-loading mdi-spin"></span> Lazy loading base64 images from disk...</div>
              </section>

              <section class="source-card source-hik">
                <header class="source-card-header">
                  <h4><span class="mdi mdi-server-network"></span> HikCentral Server</h4>
                  <span v-if="selectedVehicle.hikcentral" class="source-card-time"><span class="mdi mdi-clock-outline"></span> {{ selectedVehicle.hikcentral.timestamp }}</span>
                </header>
                <dl v-if="selectedVehicle.hikcentral" class="source-fields">
                  <div class="field-plate"><dt>Plate</dt><dd class="plate-value">{{ selectedVehicle.hikcentral.plate }}</dd></div>
                  <div><dt>Normalized Category</dt><dd>{{ selectedVehicle.hikcentral.vehicleType }}</dd></div>
                  <div><dt>Raw String Type</dt><dd class="text-orange">{{ selectedVehicle.hikcentral.raw_type_received }}</dd></div>
                  <div><dt>Lane Node Name</dt><dd>{{ selectedVehicle.hikcentral.gateName }}</dd></div>
                </dl>
                <div v-else class="no-data-msg">No entry stream received.</div>
              </section>

              <section class="source-card source-admin">
                <header class="source-card-header">
                  <h4><span class="mdi mdi-account-shield"></span> Admin Read (Core Display)</h4>
                  <span v-if="selectedVehicle.core_event" class="source-card-time"><span class="mdi mdi-clock-outline"></span> {{ selectedVehicle.core_event.timestamp }}</span>
                </header>
                <dl v-if="selectedVehicle.core_event" class="source-fields">
                  <div class="field-plate"><dt>Plate</dt><dd class="plate-value">{{ selectedVehicle.core_event.plate_no }}</dd></div>
                  <div><dt>Normalized Category</dt><dd>{{ selectedVehicle.core_event.vehicle_type_code }}</dd></div>
                  <div><dt>Raw Code Received</dt><dd class="text-orange">{{ selectedVehicle.core_event.raw_type_received }}</dd></div>
                  <div><dt>Gate ID Node</dt><dd>Gate {{ selectedVehicle.core_event.gate_id }}</dd></div>
                  <div><dt>Percentage Factor</dt><dd>{{ selectedVehicle.core_event.percentage ? selectedVehicle.core_event.percentage + '%' : 'N/A' }}</dd></div>
                </dl>
                <div v-else class="no-data-msg">No entries logged.</div>
                <div class="server-record">
                  <div class="server-record-header">
                    <span v-if="selectedVehicle.server_saved" class="mdi mdi-check-circle server-saved-check"></span>
                    <span v-else-if="awaitingServerCheck.has(selectedVehicle.plate_key)" class="mdi mdi-loading mdi-spin server-check-pending"></span>
                    <span v-else-if="selectedVehicle.server_saved === false" class="mdi mdi-close-circle server-not-found"></span>
                    Server Record ({{ getServerSource(selectedVehicle) }})
                    <span v-if="selectedVehicle.server_record && selectedVehicle.server_record.time_out" class="source-card-time"><span class="mdi mdi-clock-outline"></span> Exit {{ formatTime(selectedVehicle.server_record.time_out) }}</span>
                    <span v-if="selectedVehicle.server_record && selectedVehicle.server_record.entry" :class="['source-card-time', { 'server-entry-stale': isServerEntryStale(selectedVehicle) }]" :title="isServerEntryStale(selectedVehicle) ? 'Server entry is more than 24 hours before this detection' : ''"><span :class="['mdi', isServerEntryStale(selectedVehicle) ? 'mdi-alert' : 'mdi-clock-outline']"></span> Entry {{ formatServerEntry(selectedVehicle) }}</span>
                  </div>
                  <dl v-if="selectedVehicle.server_record" class="source-fields">
                    <div v-for="field in selectedServerRecordFields" :key="field.key" :class="{ 'field-plate': field.key === 'plate_no' }">
                      <dt>{{ field.label }}</dt>
                      <dd :class="{ 'plate-value': field.key === 'plate_no' }">{{ field.value }}</dd>
                    </div>
                  </dl>
                  <div v-else-if="awaitingServerCheck.has(selectedVehicle.plate_key)" class="no-data-msg">Checking the server 45s after detection...</div>
                  <div v-else-if="selectedVehicle.server_saved === false" class="no-data-msg">Not found on server.</div>
                  <div v-else class="no-data-msg">Not checked.</div>
                </div>
                <figure v-if="selectedVehicle.core_event && selectedVehicle.core_event.image_url" class="media-frame">
                  <figcaption><span class="mdi mdi-web"></span> Core System Static HTTP Image Source · HCP Back Image Target Endpoint Link</figcaption>
                  <img :src="selectedVehicle.core_event.image_url" alt="Admin Socket Target HTTP View" />
                  <div class="http-link-label">{{ selectedVehicle.core_event.image_url }}</div>
                </figure>
              </section>

            </div>
          </div>
        </div>
      </div>
    </Transition>

    <TokenPrompt :socket="socket" />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { io } from 'socket.io-client'
import TokenPrompt from '@/components/TokenPrompt.vue'
import { useTheme } from '@/composables/useTheme'

const displayPlate = (key) => {
  if (!key) return ''
  return key.split('_')[0]
}

const getRowPlate = (row) => row.chosen_plate || displayPlate(row.plate_key)

const socket = io(import.meta.env.DEV ? `http://${window.location.hostname}:${import.meta.env.VITE_WS_PORT || '5015'}` : window.location.origin)

// Server addresses come from the backend config (servers section, editable on the admin dashboard)
const servers = ref({})
const wsPort = computed(() => servers.value.app_port || import.meta.env.VITE_WS_PORT || '5015')
const apiPort = computed(() => {
  try {
    const parsed = new URL(servers.value.api_base_url)
    return parsed.port || (parsed.protocol === 'https:' ? '443' : '80')
  } catch {
    return '—'
  }
})
const comparisonList = ref([])
const allTimeStats = ref({ matched: 0, corrected: 0, mismatch: 0, partial: 0, total: 0 })
const searchQuery = ref('')
const displayLimit = ref(200)
const loadMoreTrigger = ref(null)
const pageScroller = ref(null)

// Back-to-top shows once the page is scrolled well down
const BACK_TO_TOP_THRESHOLD = 400
const showBackToTop = ref(false)
const updateBackToTop = () => {
  showBackToTop.value = (pageScroller.value?.scrollTop || 0) > BACK_TO_TOP_THRESHOLD
}
const scrollToTop = () => {
  const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
  pageScroller.value?.scrollTo({ top: 0, behavior })
}
let observer = null

// System status states
const isSocketConnected = ref(false)
const isHcpConnected = ref(false)
const isCameraOnline = ref(true)
const lastCameraActivity = ref(Date.now())
let cameraTimer = null

const selectedDate = ref('today')
const selectedResult = ref('ALL')
const selectedVehicleType = ref('ALL')
const selectedConfidence = ref('ALL')
const selectedRouting = ref('ALL')
const excludeUnknown = ref(false)
const selectedDirection = ref('ALL')
const selectedGate = ref('ALL')
const selectedMissing = ref('ALL')
const availableDates = ref([])

// Filter bar is collapsed by default; remember the viewer's choice
const FILTERS_OPEN_KEY = 'comparison_filters_open'
const readFiltersOpen = () => {
  try { return localStorage.getItem(FILTERS_OPEN_KEY) === '1' } catch { return false }
}
const showFilters = ref(readFiltersOpen())
const toggleFilters = () => {
  showFilters.value = !showFilters.value
  try { localStorage.setItem(FILTERS_OPEN_KEY, showFilters.value ? '1' : '0') } catch { /* storage unavailable */ }
}

// Dashboard settings, both on by default:
// split_exit_layout = separate Exit plate column; exit_rows_right_aligned = exit rows read from the right (split only)
const splitExitLayout = ref(true)
const exitRowsRightAligned = ref(true)

// Configured terminals -> gates (from the dashboard's Terminals & Cameras card); the Terminal filter lists only these
const terminals = ref([])

// Color scheme shared with the admin dashboard: light by default, remembered per browser
const { isLight: isLightMode, toggleTheme: toggleLightMode } = useTheme()

// Non-default filters, shown on the toggle so collapsed filters never silently hide rows
const activeFilterCount = computed(() => [
  selectedDate.value !== 'today',
  selectedResult.value !== 'ALL',
  selectedDirection.value !== 'ALL',
  selectedGate.value !== 'ALL',
  selectedMissing.value !== 'ALL',
  selectedVehicleType.value !== 'ALL',
  selectedConfidence.value !== 'ALL',
  selectedRouting.value !== 'ALL',
  excludeUnknown.value,
  !!searchQuery.value.trim()
].filter(Boolean).length)

const fetchHistory = () => {
  socket.emit('request_reconciliation_history', { date: selectedDate.value })
}

const loadSheetJS = () => {
  return new Promise((resolve, reject) => {
    if (window.XLSX) {
      resolve(window.XLSX)
      return
    }
    const script = document.createElement('script')
    // Use xlsx-js-style library bundle for style formatting support
    script.src = 'https://cdn.jsdelivr.net/npm/xlsx-js-style@1.2.0/dist/xlsx.bundle.js'
    script.onload = () => resolve(window.XLSX)
    script.onerror = reject
    document.head.appendChild(script)
  })
}

const formatExportDateTime = (row) => row.first_seen ? `${String(row.first_seen).slice(0, 10)} ${formatTime(row.first_seen)}` : ''

// Confidence is exported as a number so it can be sorted and filtered in Excel
const getExportConfidence = (camera) => {
  const confidence = parseFloat(camera?.confidence)
  return Number.isNaN(confidence) ? '' : confidence
}

const getExportTicketReason = (row) => {
  if (getTicketingDecision(row) !== 'TICKET') return ''
  return row.routing_decision === 'TICKET' ? row.decision_reason : 'Manual'
}

const getExportServerFound = (row) => {
  if (row.server_saved == null) return ''
  return row.server_saved ? 'Yes' : 'No'
}

const getExportChosenCamera = (row) => {
  const camera = getChosenCamera(row)
  if (!camera) return ''
  return camera === 'front' ? 'Front' : 'Back'
}

// One entry per report column, left to right. Images are left out to keep the file small.
const EXPORT_COLUMNS = [
  { header: "Date & Time", width: 24, value: formatExportDateTime },
  { header: "Plate Key", width: 22, value: (row) => row.plate_key },
  { header: "Chosen Plate", width: 15, value: (row) => row.chosen_plate },
  { header: "Location", width: 22, value: (row) => getRowLocationLabel(row) },
  { header: "Direction", width: 11, value: (row) => row.direction },
  { header: "Barrier Open", width: 21, value: (row) => row.barrier?.barrier_open_at },
  { header: "Barrier Gap (s)", width: 15, value: (row) => getBarrierGapSeconds(row) ?? '' },
  { header: "Front Cam Plate", width: 18, value: (row) => row.front_camera?.plate },
  { header: "Front Cam Vehicle Type", width: 22, value: (row) => row.front_camera?.vehicle_type },
  { header: "Front Cam Raw Type", width: 20, value: (row) => row.front_camera?.raw_type_received },
  { header: "Front Cam Confidence", width: 20, value: (row) => getExportConfidence(row.front_camera) },
  { header: "Back Cam Plate", width: 18, value: (row) => row.back_camera?.plate },
  { header: "Back Cam Vehicle Type", width: 22, value: (row) => row.back_camera?.vehicle_type },
  { header: "Back Cam Raw Type", width: 20, value: (row) => row.back_camera?.raw_type_received },
  { header: "Back Cam Confidence", width: 20, value: (row) => getExportConfidence(row.back_camera) },
  { header: "Chosen Vehicle Type", width: 20, value: (row) => getChosenRead(row)?.vehicle_type },
  { header: "Chosen Camera", width: 15, value: getExportChosenCamera },
  { header: "HCP Plate", width: 15, value: (row) => row.hikcentral?.plate },
  { header: "HCP Vehicle Type", width: 18, value: (row) => row.hikcentral?.vehicleType },
  { header: "HCP Raw Type", width: 18, value: (row) => row.hikcentral?.raw_type_received },
  { header: "HCP Lane", width: 24, value: (row) => row.hikcentral?.gateName },
  { header: "Admin Plate", width: 15, value: (row) => row.core_event?.plate_no },
  { header: "Admin Vehicle Type", width: 20, value: (row) => row.core_event?.vehicle_type_code },
  { header: "Admin Raw Code", width: 16, value: (row) => row.core_event?.raw_type_received },
  { header: "Admin Gate", width: 12, value: (row) => row.core_event?.gate_id },
  { header: "Disposition Result", width: 20, value: (row) => row.disposition || "NA" },
  { header: "Process Mode", width: 18, value: (row) => getTicketingDecision(row) },
  { header: "Decision Source", width: 16, value: (row) => row.ticketing_decision ? 'Manual' : 'Auto' },
  { header: "Ticket Reason", width: 40, value: getExportTicketReason },
  { header: "Verification Result", width: 20, value: (row) => getValidationInfo(row).text || "PARTIAL", isStatus: true },
  { header: "Verification Details", width: 34, value: (row) => getValidationInfo(row).details },
  { header: "Server Found", width: 14, value: getExportServerFound },
  { header: "Server Plate", width: 15, value: (row) => row.server_record?.plate_no },
  { header: "Server Vehicle Type", width: 20, value: (row) => row.server_record?.vehicle_type },
  { header: "Server Entry", width: 21, value: (row) => row.server_record?.entry || row.server_record?.time_in },
  { header: "Server Exit", width: 21, value: (row) => row.server_record?.time_out },
  { header: "Server Ticket No", width: 18, value: (row) => row.server_record?.ticket_no },
  { header: "Server Reference No", width: 20, value: (row) => row.server_record?.reference_no },
  { header: "Server Reason", width: 30, value: (row) => row.server_record?.reason || row.server_record?.message }
]

const exportToExcel = async () => {
  try {
    const XLSX = await loadSheetJS()

    const ws = {}
    
    // Header Style (Premium Dark Header)
    const headerStyle = {
      fill: {
        patternType: "solid",
        fgColor: { rgb: "1F1F1F" }
      },
      font: {
        name: "Segoe UI",
        sz: 11,
        bold: true,
        color: { rgb: "FFFFFF" }
      },
      alignment: {
        horizontal: "center",
        vertical: "center"
      },
      border: {
        bottom: { style: "medium", color: { rgb: "444444" } }
      }
    }

    // Default cell styling
    const defaultStyle = {
      font: { name: "Segoe UI", sz: 10 },
      alignment: { vertical: "center" }
    }
    
    // Set headers
    EXPORT_COLUMNS.forEach((column, colIdx) => {
      const cellRef = XLSX.utils.encode_cell({ r: 0, c: colIdx })
      ws[cellRef] = { v: column.header, t: 's', s: headerStyle }
    })
    
    // Status colors cell styling helper
    const getStatusStyle = (statusText) => {
      const baseStyle = {
        font: { name: "Segoe UI", sz: 10, bold: true },
        alignment: { horizontal: "center", vertical: "center" },
        fill: { patternType: "solid" }
      }
      
      const cleanText = (statusText || "").toUpperCase()
      if (cleanText === "MATCHED") {
        baseStyle.fill.fgColor = { rgb: "D4EDDA" } // soft green
        baseStyle.font.color = { rgb: "155724" }   // dark green
      } else if (cleanText === "RESOLVED" || cleanText === "CORRECTED") {
        baseStyle.fill.fgColor = { rgb: "D1ECF1" } // soft cyan
        baseStyle.font.color = { rgb: "0C5460" }   // dark cyan
      } else if (cleanText === "MISMATCH") {
        baseStyle.fill.fgColor = { rgb: "F8D7DA" } // soft red
        baseStyle.font.color = { rgb: "721C24" }   // dark red
      } else { // PARTIAL
        baseStyle.fill.fgColor = { rgb: "FFF3CD" } // soft yellow
        baseStyle.font.color = { rgb: "856404" }   // dark yellow
      }
      return baseStyle
    }

    // Add rows
    filteredComparisonList.value.forEach((row, rowIdx) => {
      EXPORT_COLUMNS.forEach((column, colIdx) => {
        const cellRef = XLSX.utils.encode_cell({ r: rowIdx + 1, c: colIdx })
        const value = column.value(row) ?? ""
        ws[cellRef] = typeof value === 'number'
          ? { v: value, t: 'n', s: defaultStyle }
          : { v: String(value), t: 's', s: column.isStatus ? getStatusStyle(value) : defaultStyle }
      })
    })
    
    // Set ref
    const maxRow = filteredComparisonList.value.length
    ws['!ref'] = XLSX.utils.encode_range({
      s: { r: 0, c: 0 },
      e: { r: maxRow, c: EXPORT_COLUMNS.length - 1 }
    })

    // Column widths
    ws['!cols'] = EXPORT_COLUMNS.map(column => ({ wch: column.width }))

    const wb = XLSX.utils.book_new()
    XLSX.utils.book_append_sheet(wb, ws, "Reconciliation Report")
    
    const dateStr = selectedDate.value === 'today' ? new Date().toISOString().split('T')[0] : selectedDate.value
    XLSX.writeFile(wb, `Reconciliation_Report_${dateStr}.xlsx`)
  } catch (err) {
    console.error("Failed to export Excel report:", err)
    alert("Failed to load Excel library. Please check your internet connection.")
  }
}

// The decision comes from the backend (scripts/disposition.py); a manual override wins
const getTicketingDecision = (row) => row.ticketing_decision || row.routing_decision || 'NA'

const DECISION_LABELS = { TICKET: 'Ticket', SYSTEM: 'Camera', IGNORED: 'Ignored', NA: 'NA' }
const getDecisionLabel = (row) => DECISION_LABELS[getTicketingDecision(row)] || getTicketingDecision(row)

// Short label shown under the Ticket tag in the table; manual overrides have no auto reason
const getTicketShortReason = (row) => row.routing_decision === 'TICKET' ? row.decision_reason_short : 'Manual'

const updateTicketingDecision = (row, decision) => {
  row.ticketing_decision = decision
  socket.emit('update_ticketing_decision', {
    plate_key: row.plate_key,
    date: row.first_seen,
    decision: decision
  })
}

const getRowDirection = (row) => (row.direction || 'entry').toLowerCase()

// Where the backend looks the row up: entries in /plate-no, exits in the payment report
const getServerSource = (row) => getRowDirection(row) === 'exit' ? '/reports/payment' : '/plate-no'

// The camera read the disposition picked (scripts/disposition.py); no camera read means none
const getChosenRead = (row) => row.chosen_camera ? row[`${row.chosen_camera}_camera`] : null

// Server Read only shows a normal /plate-no reply; message-only replies (already paid, etc.) stay in the details modal
// Records saved before the backend sent normal_response: a reply with an entry time and no message/reason was normal
const hasNormalServerRecord = (row) => {
  const record = row.server_record
  if (!record) return false
  if (record.normal_response !== undefined) return !!record.normal_response
  return !!record.entry && !record.message && !record.reason
}

// Server timestamps come as "YYYY-MM-DD HH:MM:SS" (local time)
const parseServerTime = (value) => new Date(typeof value === 'string' && !value.includes('T') ? value.replace(' ', 'T') : value).getTime()

// Seconds from the first camera read to the barrier opening. barrier_open_at only has whole seconds, so this does too.
const getBarrierGapSeconds = (row) => {
  if (!row.barrier?.barrier_open_at || !row.first_camera_at) return null
  return Math.round((parseServerTime(row.barrier.barrier_open_at) - parseServerTime(row.first_camera_at)) / 1000)
}
const getBarrierLabel = (row) => {
  const gap = getBarrierGapSeconds(row)
  const time = `Barrier ${formatTime(row.barrier.barrier_open_at)}`
  return gap === null ? time : `${time} (${gap >= 0 ? '+' : ''}${gap}s)`
}
const getBarrierTitle = (row) => {
  const gap = getBarrierGapSeconds(row)
  const opened = `Gate barrier opened at ${row.barrier.barrier_open_at}`
  return gap === null ? opened : `${opened}, ${gap}s after the first camera read`
}

// An entry this much older than our own detection means the server matched a stale open transaction
const SERVER_ENTRY_STALE_MS = 24 * 60 * 60 * 1000
const isServerEntryStale = (row) => {
  const entry = row.server_record?.entry
  if (!entry || !row.first_seen) return false
  return parseServerTime(row.first_seen) - parseServerTime(entry) > SERVER_ENTRY_STALE_MS
}
// Time only, unless stale; then the date matters too
const formatServerEntry = (row) => {
  const entry = row.server_record?.entry
  if (!isServerEntryStale(row)) return formatTime(entry)
  const date = new Date(parseServerTime(entry))
  return `${date.toLocaleDateString([], { month: 'short', day: 'numeric' })}, ${formatTime(entry)}`
}

// Fields the backend keeps on the record (server_record), in display order; entry/exit time sits in the section header
const SERVER_RECORD_FIELDS = [
  { key: 'plate_no', label: 'Plate' },
  { key: 'reference_no', label: 'Reference No' },
  { key: 'invoice_no', label: 'Invoice No' },
  { key: 'ticket_no', label: 'Ticket No' },
  { key: 'transaction_id', label: 'Transaction ID' },
  { key: 'vehicle_type', label: 'Vehicle Type' },
  { key: 'customer_type', label: 'Customer Type' },
  { key: 'gate_id', label: 'Gate', format: (v) => `Gate ${v}` },
  { key: 'entry_point', label: 'Entry Point' },
  { key: 'exit_point', label: 'Exit Point' },
  { key: 'time_in', label: 'Time In' },
  { key: 'time_paid', label: 'Time Paid' },
  { key: 'parking_duration', label: 'Parking Duration' },
  { key: 'total_amount', label: 'Total Amount' },
  { key: 'amount_paid', label: 'Amount Paid' },
  { key: 'payment_method', label: 'Payment Method' },
  { key: 'payment_channel', label: 'Payment Channel' },
  { key: 'reason', label: 'Reason' },
  { key: 'message', label: 'Message' },
  { key: 'queried_plate', label: 'Queried As' },
]
const selectedServerRecordFields = computed(() => {
  const record = selectedVehicle.value?.server_record
  if (!record) return []
  return SERVER_RECORD_FIELDS
    .filter(field => record[field.key] != null && record[field.key] !== '')
    .map(field => ({ ...field, value: field.format ? field.format(record[field.key]) : record[field.key] }))
})

// The backend asks the server about each row 45s after first detection; spin until server_saved lands.
// Capped so a check lost to a backend restart doesn't spin forever.
const SERVER_CHECK_WINDOW_MS = 60000
const awaitingServerCheck = ref(new Set())
const refreshAwaitingServerCheck = () => {
  const now = Date.now()
  const keys = comparisonList.value
    .filter(row => row.server_saved == null && now - new Date(row.first_seen).getTime() < SERVER_CHECK_WINDOW_MS)
    .map(row => row.plate_key)
  // Only swap the Set when membership changes, so the table isn't re-rendered every tick
  const current = awaitingServerCheck.value
  if (keys.length !== current.size || keys.some(key => !current.has(key))) {
    awaitingServerCheck.value = new Set(keys)
  }
}
// The configured gate a row came from. "gate" is only its label (gates can share a number);
// rows saved before gates had separate labels have no gate_id, and their label was the id.
const getRowGateId = (row) => {
  if (row.gate_id != null) return row.gate_id
  const id = parseInt(String(row.gate || '').replace(/\D/g, ''), 10)
  return Number.isNaN(id) ? null : id
}

// IP of the camera behind a row's front or back read. Rows saved before reads kept their camera's IP
// fall back to the camera currently configured on that gate.
const getCameraIp = (row, role) => {
  const read = role === 'front' ? row.front_camera : row.back_camera
  if (read?.ip) return read.ip
  const gateId = getRowGateId(row)
  if (gateId == null) return ''
  for (const t of terminals.value) {
    const gate = (t.gates || []).find(g => g.id === gateId)
    if (gate) return gate.cameras?.[role] || ''
  }
  return ''
}

// e.g. "Terminal 1 · GATE 2"; rows saved before terminals existed only have their old gate, rows without either show nothing
const getRowLocationLabel = (row) => {
  if (row.terminal_name) return row.gate ? `${row.terminal_name} · ${row.gate}` : row.terminal_name
  return row.gate || ''
}

// Drop a Terminal filter whose terminal or gate was removed from the config
watch(terminals, (list) => {
  if (selectedGate.value === 'ALL') return
  const id = Number(selectedGate.value.slice(1))
  const exists = selectedGate.value.startsWith('T')
    ? list.some(t => t.id === id)
    : list.some(t => (t.gates || []).some(g => g.id === id))
  if (!exists) selectedGate.value = 'ALL'
})

// Sort options for the filter bar. Columns hold several values (plate, type, confidence, time),
// so each value is its own option. kind picks the direction labels; defaultDir applies when the option is picked.
const parseConfidence = (camera) => {
  const confidence = parseFloat(camera?.confidence)
  return Number.isNaN(confidence) ? null : confidence
}
const parseOptionalTime = (value) => value ? parseServerTime(value) : null
const getCameraConfidences = (row) => [parseConfidence(row.front_camera), parseConfidence(row.back_camera)].filter(v => v !== null)
const getBestConfidence = (row) => {
  const values = getCameraConfidences(row)
  return values.length ? Math.max(...values) : null
}
// Lowest score of the camera reads; a row with one read uses that read
const getWorstConfidence = (row) => {
  const values = getCameraConfidences(row)
  return values.length ? Math.min(...values) : null
}

// Car or motorcycle per row: the chosen camera's read decides, else the front read, then the back read
const getRowVehicleType = (row) => {
  const type = String(getChosenRead(row)?.vehicle_type || row.front_camera?.vehicle_type || row.back_camera?.vehicle_type || '').toUpperCase()
  if (type.includes('MOTOR')) return 'motorcycle'
  if (type.includes('CAR')) return 'car'
  return null
}

// Plate format search: X = letter, N = number, ? = any one character, * = any characters.
// Spaces and hyphens are ignored on both sides; other characters must match exactly (e.g. SXX NNNN).
const searchMode = ref('plate')
const cleanPlateText = (value) => String(value || '').toUpperCase().replace(/[\s-]+/g, '')
const plateFormatRegex = computed(() => {
  if (searchMode.value !== 'format') return null
  const format = cleanPlateText(searchQuery.value)
  if (!format) return null
  const body = [...format].map(ch => {
    if (ch === 'X') return '[A-Z]'
    if (ch === 'N') return '\\d'
    if (ch === '?') return '[A-Z0-9]'
    if (ch === '*') return '[A-Z0-9]*'
    return ch.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  }).join('')
  return new RegExp(`^${body}$`)
})
// Suggestions shown while typing a format
const PLATE_FORMAT_PRESETS = [
  { format: 'XXX NNNN', label: 'Car, current (ABC 1234)' },
  { format: 'XXX NNN', label: 'Car, 1981 series / vanity (ABC 123)' },
  { format: 'XXX NN', label: 'Car, vanity (ABC 12)' },
  { format: 'XX NNNN', label: 'Car conduction 2003-2017 / Motorcycle 1981 (AB 1234)' },
  { format: 'XX NNN', label: 'Car conduction 2026+ (AB 123)' },
  { format: 'XX NNN X', label: 'Car conduction 2023-2026 / Motorcycle (AB 123 C)' },
  { format: 'XN XNNN', label: 'Car conduction 2017-2023 / Motorcycle (A1 B234)' },
  { format: 'NNN XXX', label: 'Motorcycle (123 ABC)' },
  { format: 'XX NNNNN', label: 'Motorcycle 2014-2016 (AB 12345)' },
  { format: 'X NNN XX', label: 'Motorcycle (A 123 BC)' },
  { format: 'X NNNN X', label: 'Motorcycle (A 1234 C)' },
  { format: 'X NN X NN', label: 'Motorcycle (A 12 C 34)' },
  { format: 'N XXX NN', label: 'Motorcycle (1 ABC 23)' },
  { format: 'N XX NNN', label: 'Tricycle, yellow 2025 (1 NA 234)' },
  { format: 'NNN NNNN', label: 'Diplomatic (003 0045)' },
  { format: 'NN', label: 'Protocol, 2 digits' },
]

// Barrier gap summary: median, slowest-10% cutoff (nearest rank) and average
const getGapStats = (values) => {
  const gaps = values.slice().sort((a, b) => a - b)
  const n = gaps.length
  if (!n) return { n: 0, median: null, p90: null, average: null }
  return {
    n,
    median: n % 2 ? gaps[(n - 1) / 2] : (gaps[n / 2 - 1] + gaps[n / 2]) / 2,
    p90: gaps[Math.ceil(n * 0.9) - 1],
    average: gaps.reduce((sum, gap) => sum + gap, 0) / n,
  }
}
const formatSeconds = (value) => `${Number.isInteger(value) ? value : value.toFixed(1)}s`
// Ticket rows saved before short reasons existed fall back to the full reason
const getTicketReasonLabel = (row) => getTicketShortReason(row) || row.decision_reason || 'Other'

const SORT_GROUPS = [
  { label: 'Time', options: [
    { key: 'time', label: 'Detection Time', kind: 'time', defaultDir: 'DESC', value: (row) => new Date(row.first_seen || 0).getTime() },
    { key: 'frontTime', label: 'Front Camera Time', kind: 'time', defaultDir: 'DESC', value: (row) => parseOptionalTime(row.front_camera?.timestamp) },
    { key: 'backTime', label: 'Back Camera Time', kind: 'time', defaultDir: 'DESC', value: (row) => parseOptionalTime(row.back_camera?.timestamp) },
    { key: 'barrierOpen', label: 'Barrier Open Time', kind: 'time', defaultDir: 'DESC', value: (row) => parseOptionalTime(row.barrier?.barrier_open_at) },
    { key: 'barrier', label: 'Barrier Time (gap)', kind: 'number', defaultDir: 'DESC', value: (row) => getBarrierGapSeconds(row) },
  ] },
  { label: 'Plate', options: [
    { key: 'plate', label: 'Plate Key', kind: 'text', defaultDir: 'ASC', value: (row) => getRowPlate(row) },
    { key: 'frontPlate', label: 'Front Camera Plate', kind: 'text', defaultDir: 'ASC', value: (row) => row.front_camera?.plate },
    { key: 'backPlate', label: 'Back Camera Plate', kind: 'text', defaultDir: 'ASC', value: (row) => row.back_camera?.plate },
  ] },
  { label: 'Confidence', options: [
    { key: 'bestConf', label: 'Best Confidence', kind: 'number', defaultDir: 'DESC', value: getBestConfidence },
    { key: 'worstConf', label: 'Worst Confidence', kind: 'number', defaultDir: 'ASC', value: getWorstConfidence },
    { key: 'frontConf', label: 'Front Camera Confidence', kind: 'number', defaultDir: 'DESC', value: (row) => parseConfidence(row.front_camera) },
    { key: 'backConf', label: 'Back Camera Confidence', kind: 'number', defaultDir: 'DESC', value: (row) => parseConfidence(row.back_camera) },
  ] },
  { label: 'Vehicle Type', options: [
    { key: 'frontType', label: 'Front Camera Type', kind: 'text', defaultDir: 'ASC', value: (row) => row.front_camera?.vehicle_type },
    { key: 'backType', label: 'Back Camera Type', kind: 'text', defaultDir: 'ASC', value: (row) => row.back_camera?.vehicle_type },
  ] },
  { label: 'Result', options: [
    { key: 'disposition', label: 'Disposition', kind: 'text', defaultDir: 'ASC', value: (row) => row.disposition },
    { key: 'chosenCamera', label: 'Chosen Camera', kind: 'text', defaultDir: 'ASC', value: (row) => row.chosen_camera },
    { key: 'process', label: 'Process', kind: 'text', defaultDir: 'ASC', value: (row) => getTicketingDecision(row) },
    { key: 'ticketReason', label: 'Ticket Reason', kind: 'text', defaultDir: 'ASC', value: (row) => getTicketingDecision(row) === 'TICKET' ? getTicketReasonLabel(row) : null },
  ] },
  { label: 'Location', options: [
    { key: 'location', label: 'Terminal / Gate', kind: 'text', defaultDir: 'ASC', value: (row) => getRowLocationLabel(row) },
    { key: 'direction', label: 'Direction', kind: 'text', defaultDir: 'ASC', value: (row) => getRowDirection(row) },
  ] },
]
const SORT_COLUMNS = Object.fromEntries(SORT_GROUPS.flatMap(group => group.options).map(opt => [opt.key, opt]))
const SORT_DIR_LABELS = {
  time: { DESC: 'Newest First', ASC: 'Oldest First' },
  number: { DESC: 'Highest First', ASC: 'Lowest First' },
  text: { ASC: 'A → Z', DESC: 'Z → A' },
}
const isMissingSortValue = (value) => value == null || value === '' || Number.isNaN(value)
const compareSortValues = (a, b) => (typeof a === 'number' && typeof b === 'number')
  ? a - b
  : String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: 'base' })

// Remember the viewer's sort per browser
const SORT_STORAGE_KEY = 'comparison_sort'
const readSavedSort = () => {
  try {
    const saved = JSON.parse(localStorage.getItem(SORT_STORAGE_KEY) || 'null')
    if (saved && SORT_COLUMNS[saved.key] && ['ASC', 'DESC'].includes(saved.dir)) return saved
  } catch { /* storage unavailable or bad value */ }
  return { key: 'time', dir: 'DESC' }
}
const savedSort = readSavedSort()
const sortKey = ref(savedSort.key)
const sortDir = ref(savedSort.dir)
watch([sortKey, sortDir], ([key, dir]) => {
  try { localStorage.setItem(SORT_STORAGE_KEY, JSON.stringify({ key, dir })) } catch { /* storage unavailable */ }
})

// Every filter except Process. The KPIs read this list, so clicking the Ticket card (which sets Process)
// filters the table without turning Ticket % into 100%.
const baseFilteredList = computed(() => {
  let list = comparisonList.value

  // 0. Filter out UNKNOWN plates if excludeUnknown is active
  if (excludeUnknown.value) {
    // A real read paired with the other camera's UNKNOWN read is still a usable row
    list = list.filter(row => {
      const plate = getRowPlate(row).toUpperCase()
      return plate && !plate.includes('UNKNOWN')
    })
  }

  // 0b. Filter by Direction / Terminal (rows without a direction count as entry; rows without a terminal only show under All)
  if (selectedDirection.value !== 'ALL') {
    list = list.filter(row => getRowDirection(row) === selectedDirection.value)
  }
  if (selectedGate.value !== 'ALL') {
    const id = Number(selectedGate.value.slice(1))
    const byTerminal = selectedGate.value.startsWith('T')
    list = list.filter(row => row.terminal_id != null && (byTerminal ? row.terminal_id === id : getRowGateId(row) === id))
  }

  // 0c. Filter by missing source
  if (selectedMissing.value !== 'ALL') {
    list = list.filter(row => {
      switch (selectedMissing.value) {
        case 'FRONT': return !row.front_camera
        case 'BACK': return !row.back_camera
        case 'HCP': return !row.hikcentral
        case 'ADMIN': return !row.core_event
        case 'SERVER': return !hasNormalServerRecord(row)
        // case 'COMPLETE': return row.front_camera && row.back_camera && row.hikcentral && row.core_event
        // case 'COMPLETE': return row.front_camera && row.back_camera && row.hikcentral && hasNormalServerRecord(row)
        // HikCentral column hidden, so it no longer counts as a source
        case 'COMPLETE': return row.front_camera && row.back_camera && hasNormalServerRecord(row)
        default: return true
      }
    })
  }

  // 1. Filter by Vehicle Type
  if (selectedVehicleType.value !== 'ALL') {
    list = list.filter(row => {
      const vType = selectedVehicleType.value
      // Check if any of the sources have this vehicle type
      const fType = row.front_camera?.vehicle_type?.toUpperCase() || ''
      const bType = row.back_camera?.vehicle_type?.toUpperCase() || ''
      const cType = row.core_event?.vehicle_type_code?.toUpperCase() || ''
      const hType = row.hikcentral?.vehicleType?.toUpperCase() || ''
      return fType.includes(vType) || bType.includes(vType) || cType.includes(vType) || hType.includes(vType)
    })
  }

  // 2. Filter by Confidence
  if (selectedConfidence.value !== 'ALL') {
    list = list.filter(row => {
      const frontConf = parseFloat(row.front_camera?.confidence) || 0
      const backConf = parseFloat(row.back_camera?.confidence) || 0
      const maxConf = Math.max(frontConf, backConf)
      if (selectedConfidence.value === 'LOW') return maxConf < 50
      return maxConf >= parseInt(selectedConfidence.value)
    })
  }

  // 3. Filter by Search Query: a plate format matches the row's plate as a whole, plain text matches anywhere
  if (plateFormatRegex.value) {
    const format = plateFormatRegex.value
    list = list.filter(row => format.test(cleanPlateText(getRowPlate(row))))
  } else if (searchMode.value === 'plate' && searchQuery.value.trim()) {
    const query = searchQuery.value.trim().toUpperCase()
    list = list.filter(row => {
      const plate = `${row.plate_key || ''} ${row.chosen_plate || ''}`.toUpperCase()
      return plate.includes(query)
    })
  }

  return list
})

// Process filter on top of the base filters
const kpiFilteredList = computed(() => {
  if (selectedRouting.value === 'ALL') return baseFilteredList.value
  return baseFilteredList.value.filter(row => getTicketingDecision(row) === selectedRouting.value)
})

const activeStats = computed(() => {
  const stats = { total: 0, ticketRouted: 0, ticketReasons: {}, cars: 0, motorcycles: 0, checkEligible: 0, checked: 0, exitCheckEligible: 0, exitChecked: 0, barrierGaps: [] }
  baseFilteredList.value.forEach(row => {
    stats.total++
    const vehicleType = getRowVehicleType(row)
    if (vehicleType === 'car') stats.cars++
    else if (vehicleType === 'motorcycle') stats.motorcycles++
    const isTicket = getTicketingDecision(row) === 'TICKET'
    if (isTicket) {
      stats.ticketRouted++
      const reason = getTicketReasonLabel(row)
      stats.ticketReasons[reason] = (stats.ticketReasons[reason] || 0) + 1
    }
    // server_saved stays empty until the check has run, so rows still waiting don't drag the percentage down
    if (!isTicket && row.server_saved != null) {
      if (getRowDirection(row) === 'exit') {
        stats.exitCheckEligible++
        if (row.server_saved) stats.exitChecked++
      } else {
        stats.checkEligible++
        if (row.server_saved) stats.checked++
      }
    }
    const gap = getBarrierGapSeconds(row)
    if (gap !== null) stats.barrierGaps.push(gap)
  })
  return stats
})

// Per-gate breakdown (same filters as the KPIs). Remembered open/closed per browser.
const GATE_BREAKDOWN_OPEN_KEY = 'comparison_gate_breakdown_open'
const showGateBreakdown = ref((() => {
  try { return localStorage.getItem(GATE_BREAKDOWN_OPEN_KEY) === '1' } catch { return false }
})())
const toggleGateBreakdown = () => {
  showGateBreakdown.value = !showGateBreakdown.value
  try { localStorage.setItem(GATE_BREAKDOWN_OPEN_KEY, showGateBreakdown.value ? '1' : '0') } catch { /* storage unavailable */ }
}
// Gates in the Terminals & Cameras setup; only these can be picked in the Terminal filter
const configuredGateIds = computed(() => new Set(terminals.value.flatMap(t => (t.gates || []).map(g => g.id))))
const gateBreakdown = computed(() => {
  const groups = new Map()
  baseFilteredList.value.forEach(row => {
    const gateId = getRowGateId(row)
    const label = getRowLocationLabel(row) || 'Unknown Gate'
    const key = `${row.terminal_id ?? ''}|${gateId ?? ''}|${label}`
    let g = groups.get(key)
    if (!g) {
      // Same rule as the Terminal filter: the row needs a terminal and its gate must be configured
      const filterable = row.terminal_id != null && gateId != null && configuredGateIds.value.has(gateId)
      g = { key, label, direction: getRowDirection(row), filterValue: filterable ? `G${gateId}` : null, total: 0, cars: 0, motorcycles: 0, tickets: 0, reasons: {}, gaps: [] }
      groups.set(key, g)
    }
    g.total++
    const vehicleType = getRowVehicleType(row)
    if (vehicleType === 'car') g.cars++
    else if (vehicleType === 'motorcycle') g.motorcycles++
    if (getTicketingDecision(row) === 'TICKET') {
      g.tickets++
      const reason = getTicketReasonLabel(row)
      g.reasons[reason] = (g.reasons[reason] || 0) + 1
    }
    const gap = getBarrierGapSeconds(row)
    if (gap !== null) g.gaps.push(gap)
  })
  return [...groups.values()]
    .map(g => {
      const top = Object.entries(g.reasons).sort((a, b) => b[1] - a[1])[0]
      return { ...g, topReason: top ? `${top[0]} (${top[1]})` : '', barrier: getGapStats(g.gaps) }
    })
    .sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true }))
})
const toggleGateFilter = (g) => {
  if (!g.filterValue) return
  selectedGate.value = selectedGate.value === g.filterValue ? 'ALL' : g.filterValue
}

const getPercentage = (count, total) => {
  if (!total) return '0.0%'
  return ((count / total) * 100).toFixed(1) + '%'
}

const kpiCards = computed(() => {
  const s = activeStats.value
  const shown = filteredComparisonList.value.length

  // Total: clicking clears the Process filter
  const processFiltered = selectedRouting.value !== 'ALL'
  const totalTip = processFiltered
    ? `Total Rows (showing ${shown})\nClick to show all processes`
    : (shown !== s.total ? `Total Rows (showing ${shown})` : 'Total Rows')

  // Ticket %: popup lists the reasons, most common first; clicking shows only tickets
  const reasons = Object.entries(s.ticketReasons).sort((a, b) => b[1] - a[1])
  const ticketActive = selectedRouting.value === 'TICKET'
  const ticketTip = [
    `Ticket Process (${s.ticketRouted} of ${s.total})`,
    ...reasons.map(([reason, count]) => `${reason}: ${count}`),
    ticketActive ? 'Click to show all processes' : 'Click to show only tickets',
  ].join('\n')

  // Barrier: median, since one stuck gate pulls the average up; clicking sorts slowest first
  const { n, median, p90, average } = getGapStats(s.barrierGaps)
  const barrierActive = sortKey.value === 'barrier'
  const barrierTip = n
    ? [`Median Barrier Time (${n} rows)`, `Slowest 10%: ${formatSeconds(p90)} or more`, `Average: ${average.toFixed(1)}s`,
       barrierActive ? 'Click to sort by detection time' : 'Click to sort slowest first'].join('\n')
    : 'Median Barrier Time (no rows)'

  // Cars / Motorcycles: rows without a camera vehicle type are counted apart
  const noType = s.total - s.cars - s.motorcycles
  const vehicleTip = [
    'Cars / Motorcycles',
    `Cars: ${s.cars} (${getPercentage(s.cars, s.total)})`,
    `Motorcycles: ${s.motorcycles} (${getPercentage(s.motorcycles, s.total)})`,
    ...(noType ? [`No vehicle type: ${noType}`] : []),
  ].join('\n')

  // By Gate: opens the per-gate breakdown
  const gateCount = gateBreakdown.value.length

  return [
    { key: 'total', cls: 'stat-total', icon: 'mdi-format-list-numbered', value: s.total, tip: totalTip,
      onClick: processFiltered ? () => { selectedRouting.value = 'ALL' } : null },
    { key: 'vehicles', cls: 'stat-vehicles', icon: 'mdi-car-multiple', value: `${s.cars} / ${s.motorcycles}`, tip: vehicleTip },
    { key: 'ticketed', cls: 'stat-ticketed', icon: 'mdi-ticket-confirmation-outline', value: getPercentage(s.ticketRouted, s.total), tip: ticketTip,
      active: ticketActive, onClick: () => { selectedRouting.value = ticketActive ? 'ALL' : 'TICKET' } },
    { key: 'barrier', cls: 'stat-barrier', icon: 'mdi-timer-outline', value: n ? formatSeconds(median) : '—', tip: barrierTip,
      active: barrierActive, onClick: n ? () => {
        if (barrierActive) { sortKey.value = 'time'; sortDir.value = 'DESC' } else { sortKey.value = 'barrier'; sortDir.value = 'DESC' }
      } : null },
    { key: 'gates', cls: 'stat-gates', icon: 'mdi-boom-gate-outline', value: gateCount,
      tip: `By Gate (${gateCount} ${gateCount === 1 ? 'gate' : 'gates'})\n${showGateBreakdown.value ? 'Click to hide breakdown' : 'Click to show ticket % and barrier time per gate'}`,
      active: showGateBreakdown.value, onClick: toggleGateBreakdown },
    // Server check KPIs, hidden for now
    // { key: 'checked', cls: 'stat-checked', icon: 'mdi-check-circle-outline', value: s.checkEligible ? getPercentage(s.checked, s.checkEligible) : '—', tip: `Entries With Server Check, Excl. Ticket (${s.checked}/${s.checkEligible})` },
    // { key: 'exitChecked', cls: 'stat-checked', icon: 'mdi-exit-run', value: s.exitCheckEligible ? getPercentage(s.exitChecked, s.exitCheckEligible) : '—', tip: `Exits With Server Check, Excl. Ticket (${s.exitChecked}/${s.exitCheckEligible})` },
  ]
})

const filteredComparisonList = computed(() => {
  let list = kpiFilteredList.value

  // 1. Filter by Status/Result
  if (selectedResult.value !== 'ALL') {
    list = list.filter(row => {
      const info = getValidationInfo(row)
      const statusKey = info.status.toUpperCase()
      if (selectedResult.value === 'RESOLVED') {
        return statusKey === 'CORRECTED'
      }
      return statusKey === selectedResult.value
    })
  }

  // 2. Sort by the chosen column; rows without a value go last, ties fall back to newest first
  const column = SORT_COLUMNS[sortKey.value] || SORT_COLUMNS.time
  const dir = sortDir.value === 'ASC' ? 1 : -1
  const newestFirst = (a, b) => SORT_COLUMNS.time.value(b) - SORT_COLUMNS.time.value(a)
  list = list
    .map(row => ({ row, value: column.value(row) }))
    .sort((a, b) => {
      const aMissing = isMissingSortValue(a.value)
      const bMissing = isMissingSortValue(b.value)
      if (aMissing || bMissing) return aMissing === bMissing ? newestFirst(a.row, b.row) : (aMissing ? 1 : -1)
      return dir * compareSortValues(a.value, b.value) || newestFirst(a.row, b.row)
    })
    .map(entry => entry.row)

  return list
})

const visibleComparisonList = computed((prev) => {
  const next = filteredComparisonList.value.slice(0, displayLimit.value)
  // Keep the same array when no visible row changed (e.g. an excluded UNKNOWN record arrived), so the table
  // doesn't re-render - every TransitionGroup re-render cuts short the row animations already in flight
  if (prev && prev.length === next.length && next.every((row, i) => row === prev[i])) return prev
  return next
})

const selectedVehicle = ref(null)
const mediaLoading = ref(false)

const loadedMedia = ref({
  front_plate_image: "", front_vehicle_image: "",
  back_plate_image: "", back_vehicle_image: ""
})

const formatTime = (isoString) => {
  if (!isoString) return '—'
  let normalized = isoString
  if (typeof isoString === 'string' && isoString.includes(' ') && !isoString.includes('T')) {
    normalized = isoString.replace(' ', 'T')
  }
  const date = new Date(normalized)
  if (isNaN(date.getTime())) return isoString
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

const getChosenCamera = (row) => row.chosen_camera || null

const getConfidenceClass = (confidence) => {
  const conf = parseFloat(confidence) || 0
  if (conf < 85) return 'conf-low'    // red
  if (conf <= 95) return 'conf-mid'   // yellow
  return 'conf-high'                  // green
}

const getValidationInfo = (row) => {
  if (!row) {
    return {
      status: 'partial',
      text: 'PARTIAL',
      details: 'No record available'
    }
  }

  // If we don't have enough data yet
  if (!row.core_event && !row.hikcentral) {
    return {
      status: 'partial',
      text: 'PARTIAL',
      details: 'Awaiting telemetry...'
    }
  }

  // Get chosen camera plate and vehicle type
  let camPlate = null
  let camType = null
  const chosenCam = getChosenCamera(row)
  if (chosenCam === 'front' && row.front_camera) {
    camPlate = row.front_camera.plate
    camType = row.front_camera.vehicle_type
  } else if (chosenCam === 'back' && row.back_camera) {
    camPlate = row.back_camera.plate
    camType = row.back_camera.vehicle_type
  }

  const adminPlate = row.core_event ? row.core_event.plate_no : null
  const adminType = row.core_event ? row.core_event.vehicle_type_code : null

  const hcpPlate = row.hikcentral ? row.hikcentral.plate : null
  const hcpType = row.hikcentral ? row.hikcentral.vehicleType : null

  // Normalize all plates for comparison
  const normCam = camPlate ? camPlate.replace(/\s+/g, '').toUpperCase() : null
  const normAdmin = adminPlate ? adminPlate.replace(/\s+/g, '').toUpperCase() : null
  const normHcp = hcpPlate ? hcpPlate.replace(/\s+/g, '').toUpperCase() : null

  // Gather unique plates present
  const uniquePlates = new Set([normCam, normAdmin, normHcp].filter(Boolean))
  const uniqueTypes = new Set([camType, adminType, hcpType].filter(Boolean))

  // If all three sources are present and all have different plates, it is a mismatch
  if (normCam && normAdmin && normHcp && normCam !== normAdmin && normCam !== normHcp && normAdmin !== normHcp) {
    return {
      status: 'mismatch',
      text: 'MISMATCH',
      details: 'All plate reads are different'
    }
  }

  // If all three sources are present and all have different vehicle types, it is a mismatch
  if (camType && adminType && hcpType && camType !== adminType && camType !== hcpType && adminType !== hcpType) {
    return {
      status: 'mismatch',
      text: 'MISMATCH',
      details: 'All vehicle types are different'
    }
  }

  // Check if everything matches exactly
  const allPlatesMatch = uniquePlates.size <= 1
  const allTypesMatch = uniqueTypes.size <= 1

  if (allPlatesMatch && allTypesMatch) {
    return {
      status: 'matched',
      text: 'MATCHED',
      details: 'All systems align'
    }
  }

  // Auto-Resolution Logic (e.g. Disposition correction)
  // If plates match but vehicle types mismatch, check if the disposition helps resolve it
  const dispo = (row.disposition || '').toLowerCase()
  let dispoTargetType = null
  if (dispo.includes('motor')) {
    dispoTargetType = 'MOTORCYCLE'
  } else if (dispo.includes('car')) {
    dispoTargetType = 'CAR'
  }

  if (allPlatesMatch && dispoTargetType) {
    // If Admin aligns with disposition target type
    if (adminType === dispoTargetType && hcpType !== dispoTargetType) {
      return {
        status: 'corrected',
        text: 'RESOLVED',
        details: `Using Admin Type: ${dispoTargetType}`,
        correctSource: 'Admin Read',
        correctData: { plate: adminPlate, vehicleType: adminType }
      }
    }
    // If HCP aligns with disposition target type
    if (hcpType === dispoTargetType && adminType !== dispoTargetType) {
      return {
        status: 'corrected',
        text: 'RESOLVED',
        details: `Using HCP Type: ${dispoTargetType}`,
        correctSource: 'HikCentral Data',
        correctData: { plate: hcpPlate, vehicleType: hcpType }
      }
    }
  }

  // If plates are slightly mismatched but one camera is chosen
  if (!allPlatesMatch && camPlate) {
    // If chosen camera plate matches Admin plate
    if (normCam === normAdmin) {
      return {
        status: 'corrected',
        text: 'RESOLVED',
        details: `Plate Resolved to Camera/Admin: ${camPlate}`,
        correctSource: 'Camera/Admin Choice',
        correctData: { plate: camPlate, vehicleType: camType || adminType }
      }
    }
    // If chosen camera plate matches HCP plate
    if (normCam === normHcp) {
      return {
        status: 'corrected',
        text: 'RESOLVED',
        details: `Plate Resolved to Camera/HCP: ${camPlate}`,
        correctSource: 'Camera/HCP Choice',
        correctData: { plate: camPlate, vehicleType: camType || hcpType }
      }
    }
  }

  // Otherwise, it's a mismatch
  return {
    status: 'mismatch',
    text: 'MISMATCH',
    details: 'Discrepancy detected'
  }
}

const getRowClass = (row) => {
  const info = getValidationInfo(row)
  return `row-${info.status}` + (getRowDirection(row) === 'exit' ? ' row-exit' : '')
}

const openDetailModal = (row) => {
  selectedVehicle.value = row
  mediaLoading.value = true
  
  // Clean placeholders
  loadedMedia.value = { front_plate_image: "", front_vehicle_image: "", back_plate_image: "", back_vehicle_image: "" }
  
  // Lazy load images on-demand from disk file over websockets
  socket.emit('request_vehicle_media', { 
    plate_key: row.plate_key,
    date: row.first_seen
  })
}

const closeModal = () => {
  selectedVehicle.value = null
}

onMounted(() => {
  // Check connection status
  isSocketConnected.value = socket.connected

  socket.on('connect', () => {
    isSocketConnected.value = true
    socket.emit('register_terminal', { role: 'admin', gate: 0 })
    fetchHistory()
  })

  // If already connected on mount, register and fetch immediately
  if (socket.connected) {
    socket.emit('register_terminal', { role: 'admin', gate: 0 })
    fetchHistory()
  }

  socket.on('disconnect', () => {
    isSocketConnected.value = false
  })

  socket.on('connect_error', () => {
    isSocketConnected.value = false
  })

  socket.on('hcp_status_update', (status) => {
    isHcpConnected.value = status.connected
  })

  socket.on('available_reconciliation_dates_response', (datesList) => {
    availableDates.value = datesList
  })

  socket.on('reconciliation_history_response', (historyList) => {
    comparisonList.value = [...historyList].reverse()
    refreshAwaitingServerCheck()
    
    // Find latest camera activity from history
    let latestTime = 0
    historyList.forEach(row => {
      if (row.front_camera && row.front_camera.timestamp) {
        const t = new Date(row.front_camera.timestamp).getTime()
        if (t > latestTime) latestTime = t
      }
      if (row.back_camera && row.back_camera.timestamp) {
        const t = new Date(row.back_camera.timestamp).getTime()
        if (t > latestTime) latestTime = t
      }
    })
    if (latestTime > 0) {
      lastCameraActivity.value = latestTime
      isCameraOnline.value = (Date.now() - latestTime) < 45000
    }
  })

  // Table layout is a dashboard setting, pushed to every admin page on connect and whenever it changes
  socket.on('config_sync', (cfg) => {
    splitExitLayout.value = cfg.split_exit_layout !== false
    exitRowsRightAligned.value = cfg.exit_rows_right_aligned !== false
    servers.value = cfg.servers || {}
    terminals.value = cfg.terminals || []
  })

  socket.on('all_time_reconciliation_stats_response', (statsData) => {
    allTimeStats.value = statsData
  })

  socket.on('new_reconciled_vehicle', (newVehicle) => {
    if (newVehicle.front_camera || newVehicle.back_camera) {
      lastCameraActivity.value = Date.now()
      isCameraOnline.value = true
    }

    // Only append/update if selectedDate is "all" or "today" or matches the record's date
    let shouldAdd = false
    if (selectedDate.value === 'all' || selectedDate.value === 'today') {
      shouldAdd = true
    } else if (newVehicle.first_seen) {
      const vehicleDate = newVehicle.first_seen.split('T')[0]
      if (vehicleDate === selectedDate.value) {
        shouldAdd = true
      }
    }

    if (shouldAdd) {
      const existingIdx = comparisonList.value.findIndex(item => item.plate_key === newVehicle.plate_key)
      if (existingIdx !== -1) {
        comparisonList.value[existingIdx] = newVehicle
      } else {
        comparisonList.value.unshift(newVehicle)
      }
      refreshAwaitingServerCheck()
    }
  })

  socket.on('reconciled_vehicle_updated', (updatedVehicle) => {
    const existingIdx = comparisonList.value.findIndex(item => item.plate_key === updatedVehicle.plate_key)
    if (existingIdx !== -1) {
      comparisonList.value[existingIdx] = updatedVehicle
    }
    // Keep an open detail modal live (e.g. the server check result arriving)
    if (selectedVehicle.value && selectedVehicle.value.plate_key === updatedVehicle.plate_key) {
      selectedVehicle.value = updatedVehicle
    }
    refreshAwaitingServerCheck()
  })

  // Catch the heavy lazy-loaded images response packet
  socket.on('vehicle_media_response', (mediaData) => {
    if (selectedVehicle.value && selectedVehicle.value.plate_key === mediaData.plate_key) {
      loadedMedia.value = mediaData
      mediaLoading.value = false
    }
  })

  // Start checking camera offline state every 2 seconds
  cameraTimer = setInterval(() => {
    isCameraOnline.value = (Date.now() - lastCameraActivity.value) < 45000
    refreshAwaitingServerCheck()
  }, 2000)

  // Infinite Scroll IntersectionObserver
  observer = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting && filteredComparisonList.value.length > displayLimit.value) {
      displayLimit.value += 200
    }
  }, {
    root: pageScroller.value,
    rootMargin: '200px',
  })
  
  if (loadMoreTrigger.value) {
    observer.observe(loadMoreTrigger.value)
  }
})

onUnmounted(() => {
  if (cameraTimer) clearInterval(cameraTimer)
  if (observer) observer.disconnect()
  socket.off('connect')
  socket.off('disconnect')
  socket.off('connect_error')
  socket.off('hcp_status_update')
  socket.off('available_reconciliation_dates_response')
  socket.off('reconciliation_history_response')
  socket.off('all_time_reconciliation_stats_response')
  socket.off('config_sync')
  socket.off('new_reconciled_vehicle')
  socket.off('reconciled_vehicle_updated')
  socket.off('vehicle_media_response')
})
</script>

<style scoped>
/* Main View Architecture */
/* Page is a full-height column: header, KPIs and filters stay put and the table fills the rest,
   so the table's own scrollbar is the only one (the page only scrolls on very short screens) */
/* No top padding here: sticky table headers stop at the scroll container's padding edge, which left a gap above
   them. The header row's margin-top supplies the same spacing instead. */
.admin-container { flex: 1; display: flex; flex-direction: column; background-color: #111; padding: 0 40px 40px; color: white; overflow-y: auto; height: 100%; box-sizing: border-box; color-scheme: dark; transition: background-color 0.25s ease, color 0.25s ease; }
.admin-header-row { display: flex; justify-content: space-between; align-items: center; margin-top: 40px; margin-bottom: 25px; flex-wrap: wrap; gap: 15px; flex-shrink: 0; }
.launcher-actions { display: flex; gap: 12px; }

.btn-launcher {
  text-decoration: none; font-size: 0.95rem; padding: 10px 18px; border-radius: 6px;
  display: inline-flex; align-items: center; gap: 8px; border: 1px solid #333;
  cursor: pointer; font-weight: bold; background: rgba(255,255,255,0.05); color: #eee;
}
.btn-launcher:hover { background: #fff; color: #111; }
.btn-theme-toggle { font-family: inherit; }

.reconcile-summary-row {
  display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px;
  background: rgba(255, 255, 255, 0.01); padding: 12px 20px; border-radius: 6px; border: 1px solid #222;
  flex-shrink: 0;
}
.stat-counter { font-size: 0.9rem; font-weight: bold; color: #888; }

.db-badge {
  display: inline-flex; align-items: center; gap: 6px; font-size: 0.75rem; font-weight: bold;
  color: #17a2b8; background: rgba(23, 162, 184, 0.1); padding: 4px 10px; border-radius: 20px; border: 1px solid rgba(23, 162, 184, 0.2);
}
.db-dot { width: 6px; height: 6px; border-radius: 50%; background-color: #17a2b8; }

/* min-width: the card grows to the table's width so the whole page scrolls sideways on narrow screens */
.live-actions-card { background: #1a1a1a; border: 1px solid #333; border-radius: 8px; padding: 25px; box-sizing: border-box; flex: 0 0 auto; min-width: fit-content; display: flex; flex-direction: column; }
.card-header-with-status h2 { font-size: 1.2rem; color: #ff9800; margin: 0; display: flex; align-items: center; gap: 8px; }
.card-subtitle { font-size: 0.85rem; color: #888; margin-top: 5px; margin-bottom: 25px; text-align: left; }

/* Grid Table Formatting (8 Clean Columns) */
/* The whole page scrolls, not the table box. overflow: clip rounds the corners without making the box a scroll
   container, so the sticky headers below pin to the top of the page. */
.table-responsive { width: 100%; border: 1px solid #2a2a2a; border-radius: 8px; background: #151515; overflow: visible; overflow: clip; box-sizing: border-box; }
.comparison-table { width: 100%; min-width: 1200px; border-collapse: separate; border-spacing: 0; text-align: left; font-size: 0.88rem; }
.comparison-table th { position: sticky; top: 0; z-index: 10; background-color: #1f1f1f; color: #aaa; font-size: 0.78rem; padding: 16px; border-bottom: 2px solid #2a2a2a; text-transform: uppercase; letter-spacing: 0.5px; box-shadow: inset 0 -2px 0 #2a2a2a; }
.comparison-table td { padding: 14px 16px; border-bottom: 1px solid #222; vertical-align: middle; }

.clickable-row { cursor: pointer; transition: background 0.2s ease; }
.clickable-row:hover { background: rgba(255, 255, 255, 0.04) !important; }

/* Condensed Nested Data blocks formatting rules */
.source-cell-block { display: flex; flex-direction: column; gap: 5px; }
.nested-type-row { display: flex; gap: 6px; align-items: center; font-size: 0.78rem; font-weight: bold; }
.type-text { color: #ccc; text-transform: capitalize; }
.text-orange { color: #ff9800 !important; font-weight: bold; }
.text-purple { color: #a855f7 !important; font-weight: bold; }
.conf-text { color: #555; }
.conf-text.conf-low { color: #ff4a5a !important; font-weight: bold; }
.conf-text.conf-mid { color: #eab308 !important; font-weight: bold; }
.conf-text.conf-high { color: #28a745 !important; font-weight: bold; }
.gate-tag { font-size: 0.72rem; color: #666; display: flex; align-items: center; gap: 4px; margin-top: 2px; }

/* Cell Tinting Shading Blocks */
.col-cell-front { border-left: 1px solid #2d2d2d; background: rgba(23, 162, 184, 0.005); }
.col-cell-back { border-left: 1px solid #2d2d2d; background: rgba(40, 167, 69, 0.005); }
.col-cell-hik { border-left: 1px solid #2d2d2d; background: rgba(255, 152, 0, 0.005); }
.col-cell-ops { border-left: 1px solid #2d2d2d; background: rgba(255, 255, 255, 0.002); }
.col-cell-disposition { border-left: 1px solid #2d2d2d; }
.col-cell-disposition .decision-cell { align-self: flex-start; align-items: flex-start; }
.row-align-right .col-cell-disposition .decision-cell { align-self: flex-end; align-items: flex-end; }

.dispo-tag { display: inline-block; padding: 4px 10px; border-radius: 4px; font-size: 0.75rem; font-weight: bold; text-align: center; border: 1px solid transparent; min-width: 70px; }
.dispo-tag.na { background: rgba(255,255,255,0.05); color: #777; }
.dispo-tag.ticket { background: rgba(244, 63, 94, 0.15); color: #f43f5e; border-color: rgba(244, 63, 94, 0.2); }
.dispo-tag.car_lp { background: rgba(23, 162, 184, 0.15); color: #17a2b8; border-color: rgba(23, 162, 184, 0.2); }
.dispo-tag.motor_lp { background: rgba(234, 179, 8, 0.15); color: #eab308; border-color: rgba(234, 179, 8, 0.2); }

/* Decision Column and Tags Styling */
.col-cell-decision { border-left: 1px solid #2d2d2d; background: rgba(255, 255, 255, 0.002); text-align: center; }
.col-cell-exit { border-left: 1px solid #2d2d2d; }
.decision-tag {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 4px;
  font-size: 0.75rem;
  font-weight: bold;
  text-align: center;
  border: 1px solid transparent;
  min-width: 65px;
}
.decision-tag.system {
  background: rgba(23, 162, 184, 0.05);
  color: #17a2b8;
  border-color: rgba(23, 162, 184, 0.1);
}
.decision-tag.ticket {
  background: rgba(244, 63, 94, 0.15);
  color: #f43f5e;
  border-color: rgba(244, 63, 94, 0.2);
}
.decision-tag.ignored, .decision-tag.na {
  background: rgba(148, 163, 184, 0.1);
  color: #94a3b8;
  border-color: rgba(148, 163, 184, 0.2);
}
.decision-cell { display: inline-flex; flex-direction: column; align-items: center; gap: 3px; }
.decision-reason { font-size: 0.68rem; color: #9ca3af; white-space: nowrap; }

.row-mismatch { background: rgba(244, 63, 94, 0.015); }
.row-partial { background: rgba(234, 179, 8, 0.005); }

/* Exit rows: grey background so they stand apart from entries */
.comparison-table tr.row-exit { background: #1e1e1e; }
.comparison-table tr.row-exit td { border-bottom-color: #2a2a2a; }
.comparison-table tr.row-exit:hover { background: #242424 !important; }

/* Plate Badges Rules */
.plate-badge {
  display: inline-block; align-self: flex-start; background: #222; color: #fff;
  font-family: monospace; font-size: 1rem; font-weight: bold; padding: 3px 8px; border-radius: 4px; border: 1px solid #383838;
}
.badge-front { border-left: 3px solid #17a2b8; }
.badge-back { border-left: 3px solid #28a745; }
.badge-hik { border-left: 3px solid #ff9800; }
.badge-admin { border-left: 3px solid #a855f7; }
.plate-badge.badge-chosen {
  border-color: #28a745 !important;
  box-shadow: 0 0 10px rgba(40, 167, 69, 0.4);
  background: rgba(40, 167, 69, 0.1) !important;
}

.text-bold { font-weight: bold; }
.text-highlight { color: #00e5ff; }
.text-muted { color: #555; }

.status-tag { display: inline-flex; padding: 4px 8px; border-radius: 4px; font-size: 0.72rem; font-weight: bold; min-width: 75px; justify-content: center; }
.status-tag.matched { background: rgba(40, 167, 69, 0.15); color: #28a745; border: 1px solid rgba(40, 167, 69, 0.2); }
.status-tag.mismatch { background: rgba(244, 63, 94, 0.15); color: #f43f5e; border: 1px solid rgba(244, 63, 94, 0.2); }
.status-tag.partial { background: rgba(234, 179, 8, 0.15); color: #eab308; border: 1px solid rgba(234, 179, 8, 0.2); }
.no-data-row { text-align: center; color: #444; padding: 40px 0 !important; }

/* ========================================================= */
/* 📄 DETAIL MODAL: ONE CARD PER SOURCE (IMAGES + FIELDS)    */
/* ========================================================= */
.modal-overlay {
  position: fixed; top: 0; left: 0; width: 100vw; height: 100vh;
  background: rgba(0, 0, 0, 0.9); display: flex; align-items: center; justify-content: center; z-index: 999;
}
.modal-card {
  background: #161616; border: 1px solid #333; width: 1380px; max-width: 95%; max-height: 92vh;
  border-radius: 8px; box-shadow: 0 15px 60px rgba(0,0,0,0.8); overflow: hidden;
  display: flex; flex-direction: column;
}
.modal-header {
  display: flex; justify-content: space-between; align-items: flex-start; gap: 16px;
  padding: 16px 24px; border-bottom: 1px solid #252525; background: #202020;
}
.modal-title-block { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.modal-eyebrow { font-size: 0.72rem; font-weight: 700; color: #888; text-transform: uppercase; letter-spacing: 0.6px; }
.modal-eyebrow .mdi { color: #17a2b8; }
.modal-title-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.modal-plate-title { font-family: monospace; font-size: 1.5rem; font-weight: 700; color: #ffc107; letter-spacing: 1px; }
.modal-title-row .server-saved-check { font-size: 1.1rem; margin-left: 0; }
.modal-chip { padding: 2px 8px; border-radius: 4px; font-size: 0.7rem; font-weight: 700; text-transform: uppercase; background: rgba(255,255,255,0.06); color: #cbd5e1; }
.modal-chip.chip-entry { background: rgba(40,167,69,0.15); color: #2ebd4e; }
.modal-chip.chip-exit { background: rgba(23,162,184,0.15); color: #00bcd4; }
.modal-first-seen { font-size: 0.78rem; color: #888; }
.close-btn { background: none; border: none; color: #888; font-size: 1.5rem; cursor: pointer; line-height: 1; }
.close-btn:hover { color: #fff; }

.meta-summary-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  border-bottom: 1px solid #252525; background: #1b1b1b;
}
.meta-cell { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; padding: 12px 24px; border-right: 1px solid #252525; min-width: 0; }
.meta-cell:last-child { border-right: none; }
.meta-label { font-size: 0.68rem; font-weight: 700; color: #777; text-transform: uppercase; letter-spacing: 0.5px; }
.meta-value { font-size: 0.88rem; }
.meta-note { font-size: 0.75rem; color: #888; }
.text-warn { color: #ffca28; font-weight: bold; }

.modal-body { padding: 20px 24px; overflow-y: auto; flex: 1; }

.source-card-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
@media (max-width: 900px) {
  .source-card-grid { grid-template-columns: 1fr; }
}

.source-card {
  background: #111; border: 1px solid #222; border-top: 3px solid var(--source-accent); border-radius: 6px;
  padding: 14px 16px; display: flex; flex-direction: column; gap: 14px; min-width: 0;
}
.source-front { --source-accent: #17a2b8; }
.source-back { --source-accent: #28a745; }
.source-hik { --source-accent: #ff9800; }
.source-admin { --source-accent: #a855f7; }

.source-card-header { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.source-card-header h4 { margin: 0; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.5px; color: var(--source-accent); }
.source-card-sub { font-family: monospace; font-size: 0.74rem; color: #666; }
.source-card-time { margin-left: auto; font-size: 0.76rem; color: #888; }

.source-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 16px; margin: 0; }
.source-fields > div { min-width: 0; }
.source-fields .field-plate { grid-column: 1 / -1; }
.source-fields dt { font-size: 0.68rem; color: #666; text-transform: uppercase; letter-spacing: 0.4px; margin-bottom: 2px; }
.source-fields dd { margin: 0; font-size: 0.85rem; color: #eee; font-weight: 500; overflow-wrap: anywhere; }
.source-fields .plate-value { font-family: monospace; font-size: 1.25rem; font-weight: 700; color: var(--source-accent); }
.no-data-msg { font-size: 0.8rem; color: #555; font-style: italic; }

.media-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); gap: 12px; }
.media-frame { margin: 0; background: #090909; border: 1px solid #222; border-radius: 4px; padding: 8px; display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.media-frame figcaption { font-size: 0.68rem; color: #666; text-transform: uppercase; overflow-wrap: anywhere; }
.media-frame img { width: 100%; height: 180px; object-fit: contain; border-radius: 2px; background: #030303; }
.no-img-box { height: 180px; display: flex; align-items: center; justify-content: center; color: #444; font-size: 0.78rem; font-family: monospace; border: 1px dashed #1d1d1d; }
.media-loader-box { text-align: center; color: #17a2b8; font-size: 0.85rem; padding: 30px 0; font-weight: bold; font-family: monospace; }

.http-link-label { font-family: monospace; font-size: 0.72rem; color: #a855f7; background: rgba(168, 85, 247, 0.05); padding: 6px; border-radius: 4px; word-break: break-all; text-align: left; }
.dispo-tag.car_lp { background: rgba(23, 162, 184, 0.15); color: #17a2b8; border-color: rgba(23, 162, 184, 0.2); }
.dispo-tag.motor_lp { background: rgba(234, 179, 8, 0.15); color: #eab308; border-color: rgba(234, 179, 8, 0.2); }
/* Custom row status styles */
.row-matched {
  background: rgba(40, 167, 69, 0.015);
}
.row-corrected {
  background: rgba(0, 229, 255, 0.015);
}
.status-tag.corrected {
  background: rgba(0, 229, 255, 0.15);
  color: #00e5ff;
  border: 1px solid rgba(0, 229, 255, 0.25);
  box-shadow: 0 0 10px rgba(0, 229, 255, 0.15);
}

/* Animations & Layout for Validation details */
.validation-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}
.validation-details-text {
  font-size: 0.72rem;
  color: #666;
  white-space: nowrap;
}
.correction-details {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 0.72rem;
  color: #00e5ff;
  font-weight: 600;
  animation: fadeIn 0.3s ease;
}
.plate-mini {
  font-family: monospace;
  background: rgba(0, 229, 255, 0.12);
  padding: 1px 5px;
  border-radius: 3px;
  border: 1px dashed rgba(0, 229, 255, 0.25);
}
.source-mini {
  color: #888;
  font-size: 0.68rem;
}

/* Back-to-top button */
.btn-back-to-top {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 50; /* above sticky headers, below the detail modal (999) */
  width: 40px;
  height: 40px;
  border-radius: 50%;
  border: 1px solid #333;
  background: #1f1f1f;
  color: #17a2b8;
  font-size: 1.25rem;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
  transition: transform 0.2s ease, background 0.2s ease, border-color 0.2s ease;
}
.btn-back-to-top:hover {
  transform: translateY(-2px);
  background: #262626;
  border-color: #17a2b8;
}
.btn-back-to-top:focus-visible {
  outline: 2px solid #17a2b8;
  outline-offset: 2px;
}
.back-to-top-enter-active, .back-to-top-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}
.back-to-top-enter-from, .back-to-top-leave-to {
  opacity: 0;
  transform: translateY(10px);
}

/* Table row transitions (TransitionGroup name="row").
   Enter is a keyframe animation on opacity + `translate` rather than a transition: when another row is inserted
   while this one is still entering, .row-move's `transition` shorthand would replace the fade (leaving the row
   blank, then popping in), and a `transform` here would fight the FLIP transform Vue sets for the move. */
.row-enter-active {
  animation: row-in 0.45s cubic-bezier(0.16, 1, 0.3, 1) both;
}
@keyframes row-in {
  from { opacity: 0; translate: 0 12px; }
}
/* Leaving rows drop out of the layout right away so the remaining rows can glide into place */
.row-leave-active {
  display: none;
}
.row-move {
  transition: transform 0.4s cubic-bezier(0.16, 1, 0.3, 1);
}

/* Source cells fade in when a reading arrives on an existing row */
.cell-fade-enter-active, .cell-fade-leave-active {
  transition: opacity 0.25s ease, transform 0.25s ease;
}
.cell-fade-enter-from {
  opacity: 0;
  transform: translateY(4px);
}
.cell-fade-leave-to {
  opacity: 0;
}

/* Hover accent bar on the first cell */
.clickable-row td:first-child {
  transition: box-shadow 0.2s ease;
}
.clickable-row:hover td:first-child {
  box-shadow: inset 3px 0 0 #17a2b8;
}
.clickable-row:active {
  background: rgba(255, 255, 255, 0.07) !important;
}

/* Split exit layout: exit rows read from the right, next to the Exit Plate Key column */
.row-align-right td { text-align: right; }
.row-align-right .source-cell-block { align-items: flex-end; }
.row-align-right .plate-badge { align-self: flex-end; }
.row-align-right .nested-type-row,
.row-align-right .cell-timestamp,
.row-align-right .col-cell-exit > div { justify-content: flex-end; }
.row-align-right:hover td:first-child { box-shadow: none; }
.row-align-right:hover td:last-child { box-shadow: inset -3px 0 0 #17a2b8; }
.light .row-align-right:hover td:first-child { box-shadow: none; }
.light .row-align-right:hover td:last-child { box-shadow: inset -3px 0 0 #0e7490; }
.row-align-right td:last-child { transition: box-shadow 0.2s ease; }

@media (prefers-reduced-motion: reduce) {
  .row-move, .cell-fade-enter-active, .cell-fade-leave-active,
  .clickable-row td:first-child, .btn-back-to-top, .back-to-top-enter-active, .back-to-top-leave-active {
    transition: none;
  }
  .row-enter-active { animation: none; }
}

@keyframes pulse-slow {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.04); opacity: 0.85; }
}
.animate-pulse-slow {
  animation: pulse-slow 2s infinite ease-in-out;
  display: inline-block;
  margin-right: 4px;
}

@keyframes check-pop {
  0% { transform: scale(0.7); }
  50% { transform: scale(1.25); }
  100% { transform: scale(1); }
}
.animate-check {
  animation: check-pop 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275) both;
  display: inline-block;
  margin-right: 4px;
}

@keyframes shake {
  0%, 100% { transform: translateX(0); }
  20%, 60% { transform: translateX(-3px); }
  40%, 80% { transform: translateX(3px); }
}
.animate-shake {
  animation: shake 0.6s ease-in-out;
  display: inline-block;
  margin-right: 4px;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(2px); }
  to { opacity: 1; transform: translateY(0); }
}

/* Modal Transition styles */
.modal-enter-active, .modal-leave-active {
  transition: opacity 0.3s ease;
}
.modal-enter-from, .modal-leave-to {
  opacity: 0;
}
.modal-enter-active .modal-card, .modal-leave-active .modal-card {
  transition: transform 0.35s cubic-bezier(0.34, 1.56, 0.64, 1);
}
.modal-enter-from .modal-card, .modal-leave-to .modal-card {
  transform: scale(0.92) translateY(20px);
}

/* Summary Dashboard Cards */
.summary-stats-cards {
  display: flex;
  gap: 15px;
  flex-wrap: wrap;
}
.stat-card {
  display: flex;
  align-items: center;
  gap: 10px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid #222;
  padding: 6px 14px;
  border-radius: 6px;
  min-width: 110px;
  transition: all 0.25s ease;
  position: relative;
  cursor: default;
  outline: none;
}
.stat-card:hover, .stat-card:focus-visible {
  transform: translateY(-2px);
  background: rgba(255, 255, 255, 0.04);
  z-index: 30; /* keep the popup above the sticky table headers */
}
/* Label popup (replaces the inline labels) */
.stat-card::after {
  content: attr(data-tip);
  position: absolute;
  top: calc(100% + 8px);
  left: 50%;
  transform: translate(-50%, -4px);
  opacity: 0;
  pointer-events: none;
  background: #1f1f1f;
  color: #ddd;
  border: 1px solid #333;
  border-radius: 6px;
  padding: 6px 10px;
  font-size: 0.72rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.4px;
  white-space: pre; /* multi-line popups use \n in data-tip */
  text-align: left;
  line-height: 1.6;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
  transition: opacity 0.18s ease, transform 0.18s ease;
}
.stat-card:hover::after, .stat-card:focus-visible::after {
  opacity: 1;
  transform: translate(-50%, 0);
}
@media (prefers-reduced-motion: reduce) {
  .stat-card, .stat-card::after { transition: none; }
}
.stat-card .icon {
  font-size: 1.4rem;
}
.stat-details {
  display: flex;
  flex-direction: column;
}
.stat-value {
  font-size: 1.1rem;
  font-weight: bold;
}

/* Color accents for cards */
.stat-checked .icon { color: #28a745; }
.stat-checked { border-color: rgba(40, 167, 69, 0.25); background: rgba(40, 167, 69, 0.02); }
.stat-checked:hover { border-color: rgba(40, 167, 69, 0.5); background: rgba(40, 167, 69, 0.05); }

.stat-total .icon { color: #3b82f6; }
.stat-total { border-color: rgba(59, 130, 246, 0.25); background: rgba(59, 130, 246, 0.02); }
.stat-total:hover { border-color: rgba(59, 130, 246, 0.5); background: rgba(59, 130, 246, 0.05); }
.stat-vehicles .icon { color: #a78bfa; }
.stat-vehicles { border-color: rgba(167, 139, 250, 0.25); background: rgba(167, 139, 250, 0.02); }
.stat-vehicles:hover { border-color: rgba(167, 139, 250, 0.5); background: rgba(167, 139, 250, 0.05); }

.stat-gates .icon { color: #14b8a6; }
.stat-gates { border-color: rgba(20, 184, 166, 0.25); background: rgba(20, 184, 166, 0.02); }
.stat-gates:hover { border-color: rgba(20, 184, 166, 0.5); background: rgba(20, 184, 166, 0.05); }
.stat-gates.stat-active { border-color: #14b8a6; background: rgba(20, 184, 166, 0.12); }

/* Per-gate breakdown panel */
.gate-breakdown-card { background: #1a1a1a; border: 1px solid #333; border-radius: 8px; padding: 14px 20px; margin-bottom: 20px; flex-shrink: 0; }
.gate-breakdown-header { display: flex; align-items: center; gap: 8px; font-weight: 700; color: #14b8a6; margin-bottom: 10px; }
.gate-breakdown-hint { font-weight: 500; font-size: 0.78rem; color: #888; margin-left: 6px; }
.gate-breakdown-scroll { overflow-x: auto; max-height: 260px; overflow-y: auto; }
.gate-breakdown-table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
.gate-breakdown-table th { text-align: left; color: #aaa; font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.5px; padding: 6px 10px; border-bottom: 1px solid #2a2a2a; white-space: nowrap; position: sticky; top: 0; background: #1a1a1a; }
.gate-breakdown-table td { padding: 7px 10px; border-bottom: 1px solid #222; white-space: nowrap; }
.gate-breakdown-table .num { text-align: right; font-variant-numeric: tabular-nums; }
.gate-row-clickable { cursor: pointer; }
.gate-row-clickable:hover td { background: rgba(255, 255, 255, 0.03); }
.gate-row-clickable:focus-visible { outline: 2px solid #ff9800; outline-offset: -2px; }
.gate-row-active td { background: rgba(20, 184, 166, 0.12); }
.gate-row-active td:first-child { box-shadow: inset 3px 0 0 #14b8a6; }

.search-mode-select { min-width: 0; width: auto; }

/* Clickable cards (filter or sort the table); active = that filter/sort is on */
.stat-clickable { cursor: pointer; }
.stat-clickable:focus-visible { outline: 2px solid #ff9800; outline-offset: 2px; }
.stat-ticketed.stat-active { border-color: #f43f5e; background: rgba(244, 63, 94, 0.12); }
.stat-barrier.stat-active { border-color: #eab308; background: rgba(234, 179, 8, 0.12); }

.stat-barrier .icon { color: #eab308; }
.stat-barrier { border-color: rgba(234, 179, 8, 0.25); background: rgba(234, 179, 8, 0.02); }
.stat-barrier:hover { border-color: rgba(234, 179, 8, 0.5); background: rgba(234, 179, 8, 0.05); }

.stat-ticketed .icon { color: #f43f5e; }
.stat-ticketed { border-color: rgba(244, 63, 94, 0.25); background: rgba(244, 63, 94, 0.02); }
.stat-ticketed:hover { border-color: rgba(244, 63, 94, 0.5); background: rgba(244, 63, 94, 0.05); }

/* Search bar & Virtual loading controls styling */
.card-header-with-status {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 15px;
  margin-bottom: 5px;
}
.search-box-wrapper {
  position: relative;
  display: flex;
  align-items: center;
}
.search-icon {
  position: absolute;
  left: 12px;
  color: #666;
  font-size: 1.1rem;
}
.search-input {
  background: #111;
  border: 1px solid #333;
  color: #fff;
  padding: 8px 35px 8px 35px;
  border-radius: 6px;
  font-size: 0.88rem;
  width: 200px;
  transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
}
.search-input:focus {
  outline: none;
  border-color: #ff9800;
  box-shadow: 0 0 10px rgba(255, 152, 0, 0.15);
  width: 280px;
}
.clear-search-btn {
  position: absolute;
  right: 10px;
  background: none;
  border: none;
  color: #888;
  font-size: 1.2rem;
  cursor: pointer;
  line-height: 1;
}
.clear-search-btn:hover {
  color: #fff;
}

.load-more-container {
  display: flex;
  justify-content: center;
  margin-top: 20px;
}
.btn-load-more {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid #2a2a2a;
  color: #ccc;
  padding: 10px 24px;
  border-radius: 6px;
  font-size: 0.88rem;
  font-weight: bold;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 8px;
  transition: all 0.2s ease;
}
.btn-load-more:hover {
  background: #fff;
  color: #111;
  border-color: #fff;
  transform: translateY(-1px);
}
.btn-load-more:active {
  transform: translateY(0);
}

/* System Status Badges container */
.system-status-badges {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
}

.connection-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 0.75rem;
  font-weight: bold;
  padding: 4px 12px;
  border-radius: 20px;
  border: 1px solid transparent;
  transition: all 0.3s ease;
  position: relative;
  overflow: hidden;
}

.connection-badge.online {
  color: #28a745;
  background: rgba(40, 167, 69, 0.1);
  border-color: rgba(40, 167, 69, 0.25);
  box-shadow: 0 0 10px rgba(40, 167, 69, 0.15);
}

.connection-badge.offline {
  color: #f43f5e;
  background: rgba(244, 63, 94, 0.1);
  border-color: rgba(244, 63, 94, 0.25);
  box-shadow: 0 0 10px rgba(244, 63, 94, 0.15);
  animation: connection-offline-pulse 2s infinite ease-in-out;
}

/* Pulsing dot for online status */
.pulse-ping {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  position: relative;
  display: inline-block;
}
.connection-badge.online .pulse-ping {
  background-color: #28a745;
}
.connection-badge.online .pulse-ping::after {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  border-radius: 50%;
  background-color: #28a745;
  animation: ping 1.5s cubic-bezier(0, 0, 0.2, 1) infinite;
}

@keyframes ping {
  75%, 100% {
    transform: scale(2.5);
    opacity: 0;
  }
}

@keyframes connection-offline-pulse {
  0%, 100% {
    border-color: rgba(244, 63, 94, 0.25);
    box-shadow: 0 0 5px rgba(244, 63, 94, 0.05);
  }
  50% {
    border-color: rgba(244, 63, 94, 0.6);
    box-shadow: 0 0 15px rgba(244, 63, 94, 0.3);
  }
}

.btn-filter-toggle {
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: #cbd5e1;
  padding: 6px 12px;
  border-radius: 6px;
  font-size: 0.85rem;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
}
.btn-filter-toggle:hover,
.btn-filter-toggle.open { border-color: rgba(255, 152, 0, 0.4); color: #fff; }
.filter-count-badge {
  background: rgba(255, 152, 0, 0.15);
  color: #ff9800;
  border-radius: 999px;
  padding: 1px 8px;
  font-size: 0.72rem;
  font-weight: 600;
}

/* Premium Filter Controls Layout */
.filter-controls-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 15px;
  margin-bottom: 22px;
  background: rgba(255, 255, 255, 0.02);
  padding: 12px 20px;
  border-radius: 8px;
  border: 1px solid #2a2a2a;
  box-sizing: border-box;
}

.filter-left-section {
  display: flex;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
}

.filter-right-section {
  display: flex;
  align-items: center;
  gap: 15px;
  flex-wrap: wrap;
}

.filter-group {
  display: flex;
  align-items: center;
  gap: 10px;
}

.filter-label {
  font-size: 0.82rem;
  color: #aaa;
  font-weight: bold;
  display: flex;
  align-items: center;
  gap: 6px;
}

.select-premium {
  background: #111;
  border: 1px solid #333;
  color: #fff;
  padding: 8px 14px;
  border-radius: 6px;
  font-size: 0.85rem;
  cursor: pointer;
  transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
  outline: none;
  font-weight: 600;
}

.select-premium:hover {
  border-color: #555;
  background: #151515;
}

.select-premium:focus {
  border-color: #ff9800;
  box-shadow: 0 0 10px rgba(255, 152, 0, 0.2);
}

.btn-export {
  background: rgba(40, 167, 69, 0.1);
  border: 1px solid rgba(40, 167, 69, 0.25);
  color: #28a745;
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 0.85rem;
  font-weight: bold;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 8px;
  transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
  outline: none;
}

.btn-export:hover {
  background: #28a745;
  color: #fff;
  border-color: #28a745;
  box-shadow: 0 0 12px rgba(40, 167, 69, 0.3);
  transform: translateY(-1px);
}

.btn-export:active {
  transform: translateY(0);
}

.text-green {
  color: #28a745;
}

.btn-export:hover .text-green {
  color: #fff;
}

.cell-timestamp {
  font-size: 0.76rem;
  display: flex;
  align-items: center;
  gap: 3px;
  justify-content: start;
}

/* ========================================================= */
/* ☀️ LIGHT MODE (high contrast for bright / outdoor screens)  */
/* Accent colors are darkened so they stay readable on white. */
/* !important is only used where the template sets inline styles. */
/* ========================================================= */
.admin-container.light { background-color: #eef1f4; color: #111827; color-scheme: light; }

/* Header & summary */
.server-saved-check { color: #2ebd4e; font-size: 0.9rem; margin-left: 4px; vertical-align: middle; }
.light .server-saved-check { color: #15803d; }
.barrier-open-time { margin-top: 5px; display: flex; align-items: center; gap: 4px; font-size: 0.72rem; font-weight: 600; color: #fbbf24; white-space: nowrap; }
.light .barrier-open-time { color: #b45309; }
.server-check-pending { color: #888; font-size: 0.9rem; margin-left: 4px; vertical-align: middle; }
.modal-title-row .server-check-pending { font-size: 1.1rem; margin-left: 0; }
.light .server-check-pending { color: #6b7280; }
.server-not-found { color: #f43f5e; font-size: 0.9rem; }
.server-entry-stale { color: #f43f5e !important; font-weight: 700; }
.cell-timestamp.server-entry-stale { background: rgba(244, 63, 94, 0.12); border-radius: 4px; padding: 1px 6px; width: fit-content; }
.light .server-entry-stale { color: #be123c !important; }
.light .cell-timestamp.server-entry-stale { background: rgba(190, 18, 60, 0.1); }
.light .server-not-found { color: #be123c; }
.server-record { border-top: 1px dashed #2a2a2a; padding-top: 12px; display: flex; flex-direction: column; gap: 10px; }
.server-record-header { display: flex; align-items: center; gap: 6px; font-size: 0.75rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.4px; color: #aaa; }
.server-record-header .server-saved-check, .server-record-header .server-check-pending { margin-left: 0; }
.light .server-record { border-top-color: #e2e6ea; }
.light .server-record-header { color: #374151; }
.light .page-title { color: #0e7490 !important; }
.light .btn-launcher { background: #fff; color: #111827; border-color: #cbd2d9; }
.light .btn-launcher:hover { background: #111827; color: #fff; }
.light .reconcile-summary-row { background: #fff; border-color: #d8dde3; }
.light .db-badge { color: #0e7490; background: rgba(14, 116, 144, 0.08); border-color: rgba(14, 116, 144, 0.25); }
.light .db-dot { background-color: #0e7490; }
.light .connection-badge.online { color: #15803d; background: rgba(21, 128, 61, 0.08); }
.light .connection-badge.offline { color: #be123c; background: rgba(190, 18, 60, 0.08); }
.light .connection-badge.online .pulse-ping,
.light .connection-badge.online .pulse-ping::after { background-color: #15803d; }

/* KPI cards */
.light .stat-card { background: #fff; }
.light .stat-card:hover, .light .stat-card:focus-visible { background: #f8fafc; }
.light .stat-card::after { background: #111827; color: #fff; border-color: #111827; box-shadow: 0 8px 24px rgba(15, 23, 42, 0.25); }
.light .stat-checked .icon { color: #15803d; }
.light .stat-barrier .icon { color: #a16207; }
.light .stat-total .icon { color: #1d4ed8; }
.light .stat-ticketed.stat-active { border-color: #be123c; background: #fff1f2; }
.light .stat-barrier.stat-active { border-color: #a16207; background: #fefce8; }
.light .stat-clickable:focus-visible { outline-color: #c2410c; }
.light .stat-vehicles .icon { color: #6d28d9; }
.light .stat-gates .icon { color: #0f766e; }
.light .stat-gates.stat-active { border-color: #0f766e; background: #f0fdfa; }
.light .gate-breakdown-card { background: #fff; border-color: #d8dde3; }
.light .gate-breakdown-header { color: #0f766e; }
.light .gate-breakdown-hint { color: #6b7280; }
.light .gate-breakdown-table th { background: #fff; color: #374151; border-bottom-color: #d8dde3; }
.light .gate-breakdown-table td { border-bottom-color: #eef1f4; }
.light .gate-row-clickable:hover td { background: #f8fafc; }
.light .gate-row-active td { background: #f0fdfa; }
.light .gate-row-active td:first-child { box-shadow: inset 3px 0 0 #0f766e; }
.light .stat-ticketed .icon { color: #be123c; }

/* Card, filters, search */
.light .live-actions-card { background: #fff; border-color: #d8dde3; }
.light .card-header-with-status h2, .light .card-header-with-status h2 .mdi { color: #c2410c !important; }
.light .btn-filter-toggle { background: #fff; border-color: #cbd2d9; color: #374151; }
.light .btn-filter-toggle:hover, .light .btn-filter-toggle.open { border-color: #c2410c; color: #111827; }
.light .filter-count-badge { background: rgba(194, 65, 12, 0.1); color: #c2410c; }
.light .filter-controls-row { background: #f8fafc; border-color: #e2e6ea; }
.light .filter-label { color: #4b5563; }
.light .exclude-unknown-label { color: #374151 !important; }
.light .select-premium, .light .search-input { background: #fff; border-color: #cbd2d9; color: #111827; }
.light .select-premium:hover { background: #f8fafc; border-color: #9ca3af; }
.light .search-icon, .light .clear-search-btn { color: #6b7280; }
.light .clear-search-btn:hover { color: #111827; }
.light .btn-export, .light .text-green { color: #15803d; }
.light .btn-export:hover .text-green { color: #fff; }

/* Table */
.light .table-responsive { background: #fff; border-color: #cbd2d9; }
.light .comparison-table th { background-color: #e5e8ec; color: #374151; border-bottom-color: #cbd2d9; box-shadow: inset 0 -2px 0 #cbd2d9; }
.light .comparison-table td { border-bottom-color: #e5e8ec; }
.light .col-cell-front, .light .col-cell-back, .light .col-cell-hik,
.light .col-cell-disposition, .light .col-cell-ops, .light .col-cell-decision, .light .col-cell-exit { border-left-color: #e5e8ec; }
.light .clickable-row:hover { background: #f1f5f9 !important; }
.light .clickable-row:active { background: #e2e8f0 !important; }
.light .clickable-row:hover td:first-child { box-shadow: inset 3px 0 0 #0e7490; }
.light .comparison-table tr.row-exit { background: #f3f4f6; }
.light .comparison-table tr.row-exit td { border-bottom-color: #e2e6ea; }
.light .comparison-table tr.row-exit:hover { background: #e9edf2 !important; }
.light .row-mismatch { background: rgba(190, 18, 60, 0.04); }
.light .row-partial { background: rgba(161, 98, 7, 0.03); }
.light .row-matched { background: rgba(21, 128, 61, 0.03); }
.light .row-corrected { background: rgba(14, 116, 144, 0.03); }
.light .no-data-row { color: #6b7280; }

.light .text-muted { color: #6b7280; }
.light .decision-reason { color: #6b7280; }
.light .text-highlight { color: #0e7490; }
.light .text-orange { color: #c2410c !important; }
.light .text-purple { color: #7e22ce !important; }
.light .type-text { color: #374151; }
.light .conf-text { color: #6b7280; }
.light .conf-text.conf-low { color: #dc2626 !important; }
.light .conf-text.conf-mid { color: #a16207 !important; }
.light .conf-text.conf-high { color: #15803d !important; }

.light .plate-badge { background: #f3f4f6; color: #111827; border-color: #cbd2d9; }
.light .badge-front { border-left-color: #0e7490; }
.light .badge-back { border-left-color: #15803d; }
.light .badge-hik { border-left-color: #c2410c; }
.light .badge-admin { border-left-color: #7e22ce; }
.light .plate-badge.badge-chosen { border-color: #15803d !important; background: rgba(21, 128, 61, 0.1) !important; box-shadow: 0 0 0 2px rgba(21, 128, 61, 0.15); }

.light .badge-gate { background: #e5e8ec !important; color: #374151 !important; }
.light .badge-dir-entry { background: rgba(21, 128, 61, 0.12) !important; color: #15803d !important; }
.light .badge-dir-exit { background: rgba(14, 116, 144, 0.12) !important; color: #0e7490 !important; }

.light .dispo-tag.na { background: #f3f4f6; color: #4b5563; }
.light .dispo-tag.ticket, .light .decision-tag.ticket { background: rgba(190, 18, 60, 0.1); color: #be123c; border-color: rgba(190, 18, 60, 0.25); }
.light .decision-tag.ignored, .light .decision-tag.na { background: rgba(71, 85, 105, 0.08); color: #475569; border-color: rgba(71, 85, 105, 0.2); }
.light .dispo-tag.car_lp, .light .decision-tag.system { background: rgba(14, 116, 144, 0.1); color: #0e7490; border-color: rgba(14, 116, 144, 0.25); }
.light .dispo-tag.motor_lp { background: rgba(161, 98, 7, 0.1); color: #a16207; border-color: rgba(161, 98, 7, 0.25); }
.light .status-tag.matched { background: rgba(21, 128, 61, 0.1); color: #15803d; }
.light .status-tag.mismatch { background: rgba(190, 18, 60, 0.1); color: #be123c; }
.light .status-tag.partial { background: rgba(161, 98, 7, 0.1); color: #a16207; }
.light .status-tag.corrected { background: rgba(14, 116, 144, 0.1); color: #0e7490; box-shadow: none; }

.light .btn-load-more { background: #fff; border-color: #cbd2d9; color: #374151; }
.light .btn-load-more:hover { background: #111827; border-color: #111827; color: #fff; }
.light .btn-back-to-top { background: #fff; border-color: #cbd2d9; color: #0e7490; box-shadow: 0 8px 24px rgba(15, 23, 42, 0.18); }
.light .btn-back-to-top:hover { background: #f1f5f9; border-color: #0e7490; }

/* Detail modal */
.light .modal-overlay { background: rgba(15, 23, 42, 0.55); }
.light .modal-card { background: #fff; border-color: #cbd2d9; box-shadow: 0 15px 60px rgba(15, 23, 42, 0.3); }
.light .modal-header { background: #f3f4f6; border-bottom-color: #e2e6ea; }
.light .modal-eyebrow { color: #6b7280; }
.light .modal-eyebrow .mdi { color: #0e7490; }
.light .modal-plate-title { color: #b45309 !important; }
.light .modal-chip { background: #e5e8ec; color: #374151; }
.light .modal-chip.chip-entry { background: rgba(21, 128, 61, 0.12); color: #15803d; }
.light .modal-chip.chip-exit { background: rgba(14, 116, 144, 0.12); color: #0e7490; }
.light .modal-first-seen { color: #6b7280; }
.light .close-btn { color: #6b7280; }
.light .close-btn:hover { color: #111827; }
.light .meta-summary-grid { background: #f8fafc; border-bottom-color: #e2e6ea; }
.light .meta-cell { border-right-color: #e2e6ea; }
.light .meta-label { color: #4b5563; }
.light .meta-note { color: #6b7280; }
.light .text-warn { color: #b45309; }
.light .source-card { background: #f8fafc; border-color: #e2e6ea; border-top-color: var(--source-accent); }
.light .source-front { --source-accent: #0e7490; }
.light .source-back { --source-accent: #15803d; }
.light .source-hik { --source-accent: #c2410c; }
.light .source-admin { --source-accent: #7e22ce; }
.light .source-card-sub, .light .source-card-time { color: #6b7280; }
.light .source-fields dt { color: #6b7280; }
.light .source-fields dd { color: #111827; }
.light .media-frame { background: #fff; border-color: #e2e6ea; }
.light .media-frame figcaption { color: #6b7280; }
.light .media-frame img { background: #f3f4f6; }
.light .no-img-box { color: #6b7280; border-color: #cbd2d9; }
.light .media-loader-box { color: #0e7490; }
.light .http-link-label { color: #7e22ce; }
.light .no-data-msg { color: #6b7280; }
.light .correction-details { color: #0e7490; }
.light .source-mini { color: #6b7280; }
</style>
