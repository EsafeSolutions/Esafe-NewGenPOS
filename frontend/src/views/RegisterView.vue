<!-- Copyright (c) 2026 Esafe (PVT) LTD
     SPDX-License-Identifier: AGPL-3.0-only
     "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md. -->
<template>
  <div class="register" :class="{ 'register-wide': registerTab === 'all' }">
    <nav class="register-tabs" :aria-label="t('Register workspace')"><button class="btn btn-outline" :aria-pressed="registerTab === 'current'" @click="registerTab = 'current'" :disabled="hubBusy">{{ t('This register') }}</button><button class="btn btn-outline" :aria-pressed="registerTab === 'all'" @click="registerTab = 'all'" :disabled="hubBusy"><Icon name="store" /> {{ t('All registers') }}</button></nav>
    <AllRegisters v-if="registerTab === 'all'" @busy="hubBusy = $event" @changed="refreshAfterHub" @switched="hubSwitched" />
    <template v-else>
    <ProcessingProgress v-if="closing || preparing || uploading || retrying" :label="uploading ? t('Uploading saved sales…') : preparing ? t('Preparing shift closing…') : t('Processing shift closing…')" :detail="t('Please keep this screen open and wait for the result.')" />
    <div v-if="pending && !closedResult" class="card panel">
      <div class="panel-head">{{ t('Previous shift') }} · {{ pending.session }}</div>
      <div class="panel-body">
        <PendingShiftNotice :state="pending" :session-name="pending.session" :manager="session.permissions.is_manager" @released="refreshAfterHub" />
        <PeriodHint v-if="pending.closing_hint && session.permissions.is_manager" :hint="pending.closing_hint" />
        <button
          v-if="session.permissions.close_register !== false && session.permissions.is_manager"
          class="btn btn-primary"
          :disabled="!!retrying || session.offline"
          @click="retryClosing(pending.session)"
        >
          <Icon name="refresh" /> {{ retrying === pending.session ? t('Checking…') : t('Check and retry closing') }}
        </button>
        <p class="muted small" style="margin-top: 8px">
          {{ t('Retries keep the saved counts and skip sales already posted.') }}
        </p>
        <p v-if="pending.new_shift_blocked" class="shift-note">
          {{ t('A manager must allow the next shift before this register can reopen.') }}
        </p>
        <p v-if="!canClose" class="muted small">{{ t('Ask a manager to check and retry this closing.') }}</p>
        <div
          v-if="!pending.new_shift_blocked && canOpen"
          class="force-new-block"
        >
          <div class="or-sep"><span>{{ t('Start your next shift') }}</span></div>
          <label class="field-label">{{ t('Opening float for the new shift') }}</label>
          <input
            type="text"
            inputmode="decimal"
            v-model="openFloat"
            style="width: 200px"
            :disabled="opening"
          />
          <div style="margin-top: 10px">
            <button class="btn btn-outline" :disabled="opening || session.offline || !!retrying" @click="openRegister()">
              <Icon name="play" /> {{ opening ? t('Opening…') : t('Open a new shift') }}
            </button>
          </div>
          <p class="muted small" style="margin-top: 8px">
            {{ t('The previous shift keeps its own sales and closing count. A manager can finish posting it separately.') }}
          </p>
        </div>
      </div>
    </div>

    <div v-if="closedResult" class="card panel">
      <div class="panel-head">
        <span v-if="closeState.status === 'Closed'">{{ t('Register closed ✓') }}</span>
        <span v-else-if="closeState.closing_status === 'Failed'">{{ t('Shift saved — posting pending') }}</span>
        <span v-else>{{ t('Closing…') }}</span>
      </div>
      <div class="panel-body">
        <p>
          {{ t('Session') }} <b>{{ closedResult.name }}</b>
          <template v-if="closeState.status === 'Closed'">&nbsp;{{ t('closed.') }}
            <template v-if="closeState.pos_closing_entry">
              {{ t('POS Closing Entry') }}
              <a :href="`/app/pos-closing-entry/${closeState.pos_closing_entry}`" target="_blank" class="entry-link">
                {{ closeState.pos_closing_entry }}
              </a>
              {{ t('consolidated its invoices.') }}
            </template>
          </template>
          <template v-else-if="closeState.closing_status === 'Failed'">&nbsp;<span>{{ t('is saved. Previous sales still need posting.') }}</span>
            {{ t('No more sales can be added, but its invoices still need to post. Retry below.') }}
          </template>
          <template v-else>
            <span class="muted"><Icon name="hourglass" /> {{ t('Consolidating invoices in the background… this usually takes a few seconds.') }}</span>
          </template>
        </p>
        <PendingShiftNotice v-if="closeState.status !== 'Closed'" :state="closeState" :session-name="closedResult.name" :manager="session.permissions.is_manager" @released="prepareNextShift" />
        <button v-if="closeState.status !== 'Closed' && !closeState.new_shift_blocked && canOpen" class="btn btn-primary" :disabled="session.offline" @click="prepareNextShift">{{ t('Open next shift') }}</button>
        <PeriodHint v-if="closeState.closing_hint && session.permissions.is_manager" :hint="closeState.closing_hint" />
        <div v-if="closedResult.expected_pending" class="summary-error">
          {{ t("The expected takings could not be worked out at the close. They are filled in from the shift's POS Closing Entry when it consolidates.") }}
        </div>
        <button
          v-if="closeState.closing_status === 'Failed' && session.permissions.close_register !== false && session.permissions.is_manager"
          class="btn btn-primary"
          :disabled="!!retrying || session.offline"
          @click="retryClosing(closedResult.name)"
        >
          <Icon name="refresh" /> {{ retrying === closedResult.name ? t('Checking…') : t('Check and retry closing') }}
        </button>
        <div class="count-wrap">
        <table class="count-table stack">
          <thead>
            <tr><th>{{ t('Payment') }}</th><th class="right">{{ t('Expected') }}</th><th class="right">{{ t('Counted') }}</th><th class="right">{{ t('Difference') }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in closedResult.counts" :key="row.mode_of_payment">
              <td>{{ row.mode_of_payment }}</td>
              <td class="right" :data-label="t('Expected')">{{ closedResult.expected_pending ? '-' : money(row.expected_amount, row.currency) }}</td>
              <td class="right" :data-label="t('Counted')">{{ money(row.counted_amount, row.currency) }}</td>
              <td v-if="closedResult.expected_pending" class="right" :data-label="t('Difference')">-</td>
              <td v-else class="right" :class="row.difference < -0.005 ? 'neg' : row.difference > 0.005 ? 'pos' : ''" :data-label="t('Difference')">
                {{ money(row.difference, row.currency) }}
              </td>
            </tr>
          </tbody>
        </table>
        </div>
        <p v-if="closedResult.variance_reason" class="muted small vr-line">
          {{ t('Reason for the difference') }}: <b>{{ t(closedResult.variance_reason) }}</b>
          <template v-if="closedResult.variance_action"> · {{ t('Action taken') }}: {{ closedResult.variance_action }}</template>
        </p>
        <button class="btn btn-outline" style="margin-top: 12px" @click="dismissClosed">{{ t('Done') }}</button>
      </div>
    </div>

    <div v-if="!session.registerOpen && !closedResult && !pending" class="card panel" data-tour="register-open">
      <div class="panel-head">{{ t('Open register') }}</div>
      <div class="panel-body">
        <p class="muted">{{ session.posProfile }}. {{ t('Count the cash already in the drawer, then enter that amount to start your shift.') }}</p>
        <p class="muted small">{{ t('Opening float is the change you start with. Enter 0 only if the drawer is empty.') }}</p>
        <label class="field-label">{{ t('Opening float') }}</label>
        <input type="text" inputmode="decimal" v-model="openFloat" style="width: 200px" :disabled="!canOpen" @keydown.enter="openRegister()" />
        <div style="margin-top: 14px">
          <button class="btn btn-primary btn-lg" :disabled="opening || !canOpen || session.offline" @click="openRegister()">
            {{ opening ? t('Opening…') : t('Open Register') }}
          </button>
          <p v-if="!canOpen" class="muted small">{{ t("You don't have permission to open a register.") }}</p>
        </div>
      </div>
    </div>

    <!-- An opening created in ERPNext itself has no ESafe session, yet ERPNext
         16 still treats it as this outlet's one live shift. Do not silently
         reuse it: show its owner and offer recovery only when the server has
         proved it contains no untracked POS invoices. -->
    <div v-if="externalOpenings.length && !session.registerOpen && !closedResult && !pending" class="card panel external-openings">
      <div class="panel-head">
        {{ t('ERPNext opening needs attention') }}
        <button class="btn btn-outline" :disabled="externalBusy" @click="loadExternalOpenings"><Icon name="refresh" /></button>
      </div>
      <div class="panel-body">
        <p class="muted small" style="margin: 0 0 10px">
          {{ t('ERPNext 16 permits one open shift per outlet. These openings were not created by ESAFE POS, so they must be handled before a new register can sell.') }}
        </p>
        <div v-for="opening in externalOpenings" :key="opening.opening_entry" class="external-row">
          <div class="external-info">
            <b>{{ opening.opened_by_name || opening.opened_by || t('Unknown') }}</b>
            <span class="muted small">{{ opening.opening_entry }} · {{ shortTime(opening.opened_at) }}</span>
            <a :href="`/app/pos-opening-entry/${encodeURIComponent(opening.opening_entry)}`" target="_blank" class="entry-link">
              {{ t('View in ERPNext') }}
            </a>
          </div>
          <p v-if="opening.untracked_invoice_count == null" class="muted small external-note">
            {{ t('This site cannot safely confirm whether this opening has sales. Close it from ERPNext.') }}
          </p>
          <p v-else-if="opening.untracked_invoice_count" class="muted small external-note">
            {{ t('{n} untracked POS invoice(s) are attached to this opening. Close it from ERPNext so the existing payments are reconciled correctly.', { n: opening.untracked_invoice_count }) }}
          </p>
          <p v-else-if="!opening.opened_today" class="muted small external-note">
            {{ t('This empty opening is from an earlier day. End it, then open a new register for today.') }}
          </p>
          <div v-else class="muted small external-note">
            {{ t('No untracked sales were found. You can take over this empty opening and continue selling.') }}
          </div>
          <div class="external-actions">
            <button
              v-if="opening.can_take_over"
              class="btn btn-primary"
              :disabled="externalBusy"
              @click="takeOverExternal(opening)"
            >
              {{ externalBusy === opening.opening_entry ? t('Working…') : t('Take over and continue') }}
            </button>
            <button
              v-if="opening.can_end"
              class="btn btn-danger"
              :disabled="externalBusy"
              @click="endExternal(opening)"
            >
              {{ externalBusy === opening.opening_entry ? t('Working…') : t('End unused opening') }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <template v-if="session.registerOpen">
      <div class="card panel" data-tour="register-summary">
        <div class="panel-head">{{ t('Session') }} {{ session.registerSession.name }}</div>
        <div class="panel-body">
          <CashDrawerButton />
          <p v-if="session.shiftComputerBlocked" class="summary-error">{{ t('This shift is assigned to another computer. Ask a manager to move it from the Register page.') }}</p>
          <button v-if="session.settings.shift_multiple_computers === 0 && session.permissions.is_manager" class="btn btn-outline" :disabled="movingComputer || session.offline" @click="moveComputer">{{ movingComputer ? t('Moving…') : t('Use this computer for this shift') }}</button>
        </div>
        <div class="panel-body" v-if="summary">
          <RegisterSummary :summary="summary" />
          <!-- Who sold what on this shift (esafepos.api.salespeople.shift_rows). -->
          <div v-if="summary.salespeople?.length" class="sp-block">
            <div class="days-title">{{ t('By salesperson') }}</div>
            <SalespeopleTable :rows="summary.salespeople" :currency="local" />
          </div>
          <!-- ERPNext 16 takes sales only on a POS Opening Entry opened the
               same day: the shift closed ERPNext's day at the first sale after
               midnight and sells on (register.roll_day). -->
          <div v-if="summary.erpnext_days?.length" class="days-block">
            <div class="days-title">{{ t('ERPNext days closed during this shift') }}</div>
            <p class="muted small">{{ t('ERPNext 16 takes sales only on a shift opened the same day, so at the first sale after midnight EsafePOS closed the day in ERPNext and opened the next one. Count the drawer once, when you close the shift.') }}</p>
            <div v-for="d in summary.erpnext_days" :key="d.pos_closing_entry" class="day-row">
              <span>{{ t('Until {time}', { time: shortTime(d.ended_at) }) }} · {{ t('Sales') }}: {{ d.sales_count }}</span>
              <a :href="`/app/pos-closing-entry/${d.pos_closing_entry}`" target="_blank" class="entry-link">{{ d.pos_closing_entry }}</a>
              <span v-if="d.closing_status === 'Submitted'" class="day-ok">{{ t('Posted') }}</span>
              <span v-else-if="d.closing_status === 'Failed'" class="neg">{{ t('Not posted yet') }}</span>
              <span v-else class="muted">{{ t('Posting…') }}</span>
            </div>
            <template v-if="failedDay">
              <ShiftClosingHelp :state="failedDay" :session-name="session.registerSession.name" :manager="session.permissions.is_manager" />
              <PeriodHint v-if="failedDay.closing_hint" :hint="failedDay.closing_hint" />
              <button v-if="canClose" class="btn btn-outline" :disabled="retryingDays" @click="retryDays">
                <Icon name="refresh" /> {{ t('Try again') }}
              </button>
            </template>
          </div>
        </div>
      </div>

      <div v-if="session.permissions.can_move_cash !== false" class="card panel" data-tour="register-cash">
        <div class="panel-head">{{ t('Cash in / out') }}</div>
        <div class="panel-body">
          <div class="cash-form" :class="{ 'with-drawer': foreignDrawers.length }">
            <!-- Two permissions since 0.61.0: only what this person may do. -->
            <select v-model="movement.movement_type">
              <option v-if="canCashIn" value="Cash In">{{ t('Cash In') }}</option>
              <option v-if="canCashOut" value="Cash Out">{{ t('Cash Out') }}</option>
            </select>
            <!-- A drawer in another currency keeps its own cash in and out. -->
            <select v-if="foreignDrawers.length" v-model="movement.mode_of_payment">
              <option :value="null">{{ t('Main drawer ({currency})', { currency: local }) }}</option>
              <option v-for="d in foreignDrawers" :key="d.mode_of_payment" :value="d.mode_of_payment">
                {{ d.mode_of_payment }} ({{ d.account_currency }})
              </option>
            </select>
            <input type="text" inputmode="decimal" v-model="movement.amount" :placeholder="t('Amount')" />
            <input v-model="movement.reason" :placeholder="reasonNeeded ? t('Reason (required)') : t('Reason')" />
            <button class="btn btn-outline" :disabled="!movement.amount || (reasonNeeded && !movement.reason.trim()) || movementBusy" @click="addMovement">{{ t('Add') }}</button>
          </div>
          <p v-if="cashOutHint" class="muted small cash-hint">{{ cashOutHint }}</p>
          <div v-for="(m, i) in summary?.cash_movements || []" :key="i" class="movement-row">
            <span :class="m.movement_type === 'Cash In' ? 'in' : 'out'">{{ t(m.movement_type) }}</span>
            <span class="muted">{{ m.reason }}<template v-if="m.currency && m.currency !== local"> · {{ m.mode_of_payment }}</template><template v-if="m.approved_by"> · {{ t('approved by {name}', { name: isolate(m.approved_by) }) }}</template></span>
            <span class="right">{{ money(m.amount, m.currency || local) }}</span>
          </div>
        </div>
      </div>

      <div class="card panel" v-if="!combinedDrawer">
        <div class="panel-head">
          {{ t('Close register') }}
          <button class="btn btn-outline" :disabled="preparing || closing || session.offline || loadingSummary" @click="prepareClose"><Icon name="refresh" /> {{ preparing ? t('Checking…') : t('Check and prepare') }}</button>
        </div>
        <div class="panel-body" v-if="loadingSummary">
          <ProcessingProgress :label="t('Loading session summary…')" />
        </div>
        <div class="panel-body" v-else>
          <ol class="closing-guide" :aria-label="t('Closing checklist')">
            <li><b>{{ t('Upload sales') }}</b><span>{{ t('Check and prepare uploads waiting sales and refreshes your totals.') }}</span></li>
            <li><b>{{ t('Count each payment') }}</b><span>{{ t('Cash: count everything in the drawer, including the opening float. Card: use the terminal total.') }}</span></li>
            <li><b>{{ t('Review and close') }}</b><span>{{ t('Check any difference and add a reason. Close once; posting finishes automatically.') }}</span></li>
          </ol>
          <p v-if="session.offline" class="summary-error">{{ t('Connect to the internet before preparing or closing this shift.') }}</p>
          <!-- Queued offline sales belong to THIS shift's drawer. Closing before
               they upload would push them onto the next shift and leave both
               counts wrong, so block the close until they're in. -->
          <div v-if="waitingCount > 0" class="queued-block">
            <div>
              <b>{{ t('{n} offline sales are still waiting to upload.', { n: waitingCount }) }}</b>
              <div class="muted small">{{ t('They belong to this shift. Upload them before closing, or they land on the next shift.') }}</div>
            </div>
            <button class="btn btn-primary" :disabled="uploading" @click="uploadQueued">
              <Icon name="upload" /> {{ uploading ? t('Uploading…') : t('Upload now') }}
            </button>
          </div>
          <!-- Sales the server refused never hold the close: one that can never
               go through on this shift kept it open for good (a shop's shift
               that ran past midnight on ERPNext 16, 2026-09-30). -->
          <div v-else-if="session.refusedCount > 0" class="queued-block refused">
            <div>
              <b>{{ t('{n} offline sales were refused by the server.', { n: session.refusedCount }) }}</b>
              <div v-if="session.refusedReason" class="muted small">{{ session.refusedReason }}</div>
              <div class="muted small">{{ t('You can still close. Take their cash out of the drawer before you count, and put it back once the next shift is open: they are sent again then.') }}</div>
            </div>
            <button class="btn btn-outline" :disabled="uploading" @click="uploadQueued">
              <Icon name="upload" /> {{ uploading ? t('Uploading…') : t('Try again') }}
            </button>
          </div>
          <div v-if="loadError" class="summary-error">
            {{ t('⚠ Couldn\'t load the expected takings') }} ({{ loadError }}). {{ t('You can still close the register. Enter the counted amounts below.') }}
          </div>
          <p class="muted small" style="margin: 0 0 10px">
            {{ t('Need to fix a wrong payment method? Do the return + corrected sale') }}
            <b>{{ t('before') }}</b> {{ t("closing, they're picked up automatically. Once you close, the shift can't be sold on again.") }}
          </p>
          <div class="count-wrap">
          <table class="count-table stack" data-tour="register-count">
            <thead>
              <tr><th>{{ t('Payment') }}</th><th class="right">{{ t('Expected') }}</th><th class="right">{{ t('Counted') }}</th><th class="right">{{ t('Difference') }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in countRows" :key="row.mode_of_payment">
                <td>
                  {{ row.mode_of_payment }}
                  <span v-if="row.currency && row.currency !== local" class="ccy-tag">{{ row.currency }}</span>
                </td>
                <td class="right" :data-label="t('Expected')">{{ row.expected_amount != null ? money(row.expected_amount, row.currency || local) : '-' }}</td>
                <td class="right" :data-label="t('Counted')">
                  <input
                    type="text"
                    inputmode="decimal"
                    class="count-input"
                    v-model="counted[row.mode_of_payment]"
                    :aria-label="`${t('Counted')} ${row.mode_of_payment}`"
                    :placeholder="t('Enter amount')"
                    :disabled="closing || preparing"
                    :aria-invalid="counted[row.mode_of_payment] != null && invalidCountModes([row], counted).length > 0"
                    @input="delete denominations[row.mode_of_payment]"
                  />
                </td>
                <td class="right" :class="diffClass(row)" :data-label="t('Difference')">{{ parseMoney(counted[row.mode_of_payment]) == null || row.expected_amount == null ? '—' : money(diff(row), row.currency || local) }}</td>
              </tr>
              <tr v-if="!countRows.length">
                <td colspan="4" class="muted" style="text-align: center; padding: 14px">
                  {{ t('No takings recorded this session.') }}
                </td>
              </tr>
            </tbody>
          </table>
          </div>
          <p class="muted small count-progress" role="status">{{ t('{done} of {total} payment totals entered. Enter 0 only when that payment has no money to count.', { done: countRows.length - missingCounts.length, total: countRows.length }) }}</p>
          <CashDenominationCounter v-for="row in countRows.filter(r => r.is_cash)" :key="`${session.registerSession.name}-${row.mode_of_payment}`" :currency="row.currency || local" v-model="denominations[row.mode_of_payment]" :disabled="closing" @count="counted[row.mode_of_payment] = $event" />
          <!-- A short or over: why, and what was done (esafepos.variance). -->
          <VarianceReason
            v-if="ownAsk.show"
            v-model:reason="varianceReason"
            v-model:action="varianceAction"
            :reasons="vrReasons"
            :required="ownAsk.required"
            :known="ownAsk.known"
            :missing="ownAsk.missing"
          />
          <input v-model="closingNote" :placeholder="t('Closing note (optional)')" style="width: 100%; margin-top: 12px" />
          <button class="btn btn-danger btn-lg" data-tour="register-close" style="width: 100%; margin-top: 14px" :disabled="closing || preparing || uploading || session.offline || missingCounts.length > 0 || !canClose || ownAsk.missing || invalidDenominations(denominations)" @click="close">
            {{ closing ? t('Closing…') : t('Close Register') }}
          </button>
          <p v-if="!canClose" class="muted small">{{ t("You don't have permission to close the register.") }}</p>
        </div>
      </div>
      <SharedDrawerPanel :key="session.registerSession.name" :session-name="session.registerSession.name" @changed="combinedDrawer = $event" @closed="sharedClosed" />
    </template>

    <!-- A manager closes a shift someone else left open at this outlet (each
         cashier's own in "Per cashier" scope): one whose cashier went home,
         may not close a register, or is held back elsewhere by "One open
         shift per person". -->
    <div v-if="otherShifts.length" class="card panel">
      <div class="panel-head">
        {{ t('Other open shifts here') }}
        <button class="btn btn-outline" :disabled="otherBusy" @click="loadOtherShifts"><Icon name="refresh" /></button>
      </div>
      <div class="panel-body">
        <p class="muted small" style="margin: 0 0 10px">
          {{ t('Shifts other people still have open at this outlet. Close one for a cashier who has gone home, who may not close a register, or whose shift will not close.') }}
        </p>
        <div v-for="r in otherShifts" :key="r.session" class="other-row">
          <div class="other-info">
            <b>{{ r.opened_by_name || r.opened_by }}</b>
            <span class="muted small">{{ r.session }} · {{ shortTime(r.opened_at) }}</span>
          </div>
          <button
            v-if="canClose && otherTarget?.session !== r.session"
            class="btn btn-outline"
            :disabled="otherBusy"
            @click="pickOther(r)"
          >
            {{ t('Close this shift') }}
          </button>
        </div>
        <div v-if="otherTarget" class="other-close">
          <div class="other-close-head">
            {{ t('Count the drawers of {name}, then close the shift.', { name: otherTarget.opened_by_name || otherTarget.opened_by }) }}
          </div>
          <ProcessingProgress v-if="otherLoading" class="muted" :label="t('Loading session summary…')" />
          <SharedDrawerPanel v-if="!otherLoading" :key="otherTarget.session" :session-name="otherTarget.session" @changed="otherCombinedDrawer = $event" @closed="sharedClosed" />
          <RegisterSummary v-if="!otherLoading && otherSummary" :summary="otherSummary" />
          <template v-if="!otherLoading && !otherCombinedDrawer">
            <div v-if="otherError" class="summary-error">
              {{ t('⚠ Couldn\'t load the expected takings') }} ({{ otherError }}). {{ t('You can still close the register. Enter the counted amounts below.') }}
            </div>
            <div class="count-wrap">
            <table class="count-table stack">
              <thead>
                <tr><th>{{ t('Payment') }}</th><th class="right">{{ t('Expected') }}</th><th class="right">{{ t('Counted') }}</th><th class="right">{{ t('Difference') }}</th></tr>
              </thead>
              <tbody>
                <tr v-for="row in otherRows" :key="row.mode_of_payment">
                  <td>
                    {{ row.mode_of_payment }}
                    <span v-if="row.currency && row.currency !== otherLocal" class="ccy-tag">{{ row.currency }}</span>
                  </td>
                  <td class="right" :data-label="t('Expected')">{{ row.expected_amount != null ? money(row.expected_amount, row.currency || otherLocal) : '-' }}</td>
                  <td class="right" :data-label="t('Counted')">
                    <input type="text" inputmode="decimal" class="count-input" v-model="otherCounted[row.mode_of_payment]" :placeholder="t('Enter amount')" :aria-label="`${t('Counted')} ${row.mode_of_payment}`" @input="delete otherDenominations[row.mode_of_payment]" />
                  </td>
                  <td class="right" :class="otherDiffClass(row)" :data-label="t('Difference')">{{ money(otherDiff(row), row.currency || otherLocal) }}</td>
                </tr>
                <tr v-if="!otherRows.length">
                  <td colspan="4" class="muted" style="text-align: center; padding: 14px">
                    {{ t('No takings recorded this session.') }}
                  </td>
                </tr>
              </tbody>
            </table>
            </div>
            <CashDenominationCounter v-for="row in otherRows.filter(r => r.is_cash)" :key="`${otherTarget.session}-${row.mode_of_payment}`" :currency="row.currency || otherLocal" v-model="otherDenominations[row.mode_of_payment]" :disabled="otherBusy" @count="otherCounted[row.mode_of_payment] = $event" />
            <VarianceReason
              v-if="otherAsk.show"
              v-model:reason="otherVarianceReason"
              v-model:action="otherVarianceAction"
              :reasons="vrReasons"
              :required="otherAsk.required"
              :known="otherAsk.known"
              :missing="otherAsk.missing"
            />
            <input v-model="otherNote" :placeholder="t('Closing note (optional)')" style="width: 100%; margin-top: 12px" />
            <div class="other-actions">
              <button class="btn btn-outline" :disabled="otherBusy" @click="otherTarget = null">{{ t('Cancel') }}</button>
              <button class="btn btn-danger" :disabled="otherBusy || session.offline || invalidCountModes(otherRows, otherCounted).length > 0 || otherAsk.missing || invalidDenominations(otherDenominations)" @click="closeOther">
                {{ otherBusy ? t('Closing…') : t('Close this shift') }}
              </button>
            </div>
          </template>
        </div>
      </div>
    </div>

    <!-- Previous sessions (Z-report history, linked to ERPNext entries) -->
    <div class="card panel" v-if="!session.offline">
      <div class="panel-head">
        {{ t('Previous sessions') }}
        <button class="btn btn-outline" @click="loadHistory"><Icon name="refresh" /></button>
      </div>
      <div v-if="!history.length" class="muted empty-sm">{{ t('No closed sessions yet') }}</div>
      <div v-for="past in history" :key="past.name" class="session-row">
        <div class="session-info">
          <div class="session-title">
            {{ past.name }}
            <span class="muted small">· {{ shortTime(past.opened_at) }} → {{ shortTime(past.closed_at) }} · {{ past.opened_by }}</span>
            <span v-if="past.status === 'Closing'" class="pill-warn">
              {{ past.closing_status === 'Failed' ? t('needs attention') : t('finalising') }}
            </span>
          </div>
          <div class="muted small">
            {{ past.sales_count }} {{ t('sales') }} · {{ t('takings') }} {{ money(past.total_sales, local) }} ·
            {{ t('discounts') }} {{ money(past.total_discounts, local) }} ·
            <span v-if="past.expected_pending" class="muted">{{ t('difference pending') }}</span>
            <span v-else :class="past.total_difference < -0.005 ? 'neg' : past.total_difference > 0.005 ? 'pos' : ''">
              {{ t('difference') }} {{ money(past.total_difference, local) }}
            </span>
          </div>
          <div v-if="past.variance_reason" class="muted small vr-line">
            {{ t('Reason for the difference') }}: <b>{{ t(past.variance_reason) }}</b>
            <template v-if="past.variance_action"> · {{ t('Action taken') }}: {{ past.variance_action }}</template>
          </div>
          <div v-if="past.combined_drawer" class="muted small">
            {{ t('Combined cash drawer') }}: {{ past.combined_drawer }} · {{ t('Allocated count') }}
            <a :href="`/app/pos-register-session/${encodeURIComponent(past.name)}`" target="_blank" class="entry-link">{{ t('View physical count and allocation') }}</a>
          </div>
          <div class="muted small">
            <!-- The ERPNext days closed while the shift sold on past midnight. -->
            <template v-for="d in past.erpnext_days || []" :key="d.pos_closing_entry">
              <a :href="`/app/pos-closing-entry/${d.pos_closing_entry}`" target="_blank" class="entry-link">{{ d.pos_closing_entry }}</a>&nbsp;·
            </template>
            <a v-if="past.pos_opening_entry" :href="`/app/pos-opening-entry/${past.pos_opening_entry}`" target="_blank" class="entry-link">
              {{ past.pos_opening_entry }}
            </a>
            <template v-if="past.pos_closing_entry && past.status === 'Closed'">
              →
              <a :href="`/app/pos-closing-entry/${past.pos_closing_entry}`" target="_blank" class="entry-link">
                {{ past.pos_closing_entry }}
              </a>
            </template>
            <button
              v-else-if="past.status === 'Closing' && session.permissions.close_register !== false"
              class="btn btn-outline retry-closing"
              :disabled="!!retrying || session.offline"
              @click="retryClosing(past.name)"
            >
              <Icon name="refresh" /> {{ retrying === past.name ? t('Checking…') : t('Check and retry closing') }}
            </button>
          </div>
          <details v-if="past.status === 'Closing' && past.closing_status === 'Failed' && past.name !== pending?.session" class="history-help">
            <summary>{{ t('Help with this closing') }}</summary>
            <ShiftClosingHelp :state="past" :session-name="past.name" :manager="session.permissions.is_manager" />
          </details>
          <details class="history-help" @toggle="loadPastSummary(past, $event)">
            <summary><Icon name="report" /> {{ t('Full session summary and payment counts') }}</summary>
            <ProcessingProgress v-if="past.summaryLoading" class="muted small" :label="t('Loading…')" />
            <p v-if="past.summaryError" class="neg small" role="alert">{{ past.summaryError }} <button class="btn btn-outline" @click="loadPastSummary(past)">{{ t('Retry') }}</button></p>
            <RegisterSummary v-if="past.fullSummary" :summary="past.fullSummary" />
            <div v-for="row in past.counts || []" :key="row.mode_of_payment" class="past-count small"><b>{{ row.mode_of_payment }}</b><span>{{ t('Counted') }} {{ money(row.counted_amount, row.currency || local) }}</span><span>{{ t('Difference') }} {{ past.expected_pending ? '—' : money(row.difference, row.currency || local) }}</span></div>
          </details>
        </div>
      </div>
    </div>
    </template>
    <CashOutApproval
      v-if="approving"
      :amount="approving.amount"
      :currency="approving.currency"
      :drawer="approving.mode_of_payment"
      :reason="approving.reason"
      @close="approving = null"
      @approved="onCashOutApproved"
    />
  </div>
</template>

<script setup>
import CashDrawerButton from '../components/printing/CashDrawerButton.vue'
import CashDenominationCounter from '../components/CashDenominationCounter.vue'
import SharedDrawerPanel from '../components/SharedDrawerPanel.vue'
import Icon from '../components/Icon.vue'
import AllRegisters from '../components/AllRegisters.vue'
import RegisterSummary from '../components/RegisterSummary.vue'
import SalespeopleTable from '../components/SalespeopleTable.vue'
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { call } from '../api'
import { useSessionStore } from '../stores/session'
import { money, shortTime, parseMoney, isolate } from '../format'
import PeriodHint from '../components/PeriodHint.vue'
import ShiftClosingHelp from '../components/ShiftClosingHelp.vue'
import PendingShiftNotice from '../components/PendingShiftNotice.vue'
import ProcessingProgress from '../components/ProcessingProgress.vue'
import { createClosingMonitor, invalidCountModes } from '../shiftHelp'
import VarianceReason from '../components/VarianceReason.vue'
import CashOutApproval from '../components/CashOutApproval.vue'
import { t } from '../i18n'

const session = useSessionStore()
const registerTab = ref('current')
const hubBusy = ref(false)
async function refreshAfterHub() { pending.value = session.pendingClosing; await Promise.all([load(), loadHistory(), loadOtherShifts()]) }
async function prepareNextShift() { await session.bootstrap(session.posProfile); closedResult.value = null; await refreshAfterHub() }
async function hubSwitched() { summary.value = null; counted.value = {}; denominations.value = {}; pending.value = session.pendingClosing; closedResult.value = null; registerTab.value = 'current'; await refreshAfterHub() }
const summary = ref(null)
const counted = ref({})
const denominations = ref({})
const combinedDrawer = ref(null)
function invalidDenominations(breakdown) {
  return Object.values(breakdown).some(entry => entry.rows.some(r => !Number.isInteger(Number(r.quantity)) || Number(r.quantity) < 0 || Number(r.quantity) > 10000000))
}
const closingNote = ref('')
const closing = ref(false)
const uploading = ref(false)
const preparing = ref(false)
const movingComputer = ref(false)
async function moveComputer() {
  if (!confirm(t('Move this shift to this POS browser? Other computers will no longer be able to sell on it while computer sharing is off.'))) return
  movingComputer.value = true
  try {
    await call('esafepos.api.register.move_shift_to_this_computer', { session: session.registerSession.name })
    await session.bootstrap(session.posProfile)
    session.notify(t('Shift moved to this computer'))
  } catch (e) { session.notify(e.message, true) }
  finally { movingComputer.value = false }
}
// Cash in and cash out are two permissions since 0.61.0 (an older server
// sends neither key: both allowed, as can_move_cash already said).
const canCashIn = computed(() => session.permissions.can_cash_in !== false)
const canCashOut = computed(() => session.permissions.can_cash_out !== false)
const freshMovement = () => ({ movement_type: canCashIn.value ? 'Cash In' : 'Cash Out', amount: null, reason: '', mode_of_payment: null })
const movement = ref(freshMovement())
const movementBusy = ref(false)
// A cash out waiting for a manager's approval (CashOutApproval.vue).
const approving = ref(null)
const reasonNeeded = computed(() => movement.value.movement_type === 'Cash Out' && Boolean(session.settings?.cash_out_reason_required))
const cashOutHint = computed(() => {
  if (movement.value.movement_type !== 'Cash Out' || session.permissions?.is_manager) return ''
  const mode = session.settings?.cash_out_approval || 'Off'
  if (mode === 'Always') return t('A manager approves every cash out.')
  if (mode === 'Above an amount') {
    return t('A manager approves a cash out above {amount}.', { amount: money(session.settings?.cash_out_approval_amount || 0, local.value) })
  }
  return ''
})

// Shift figures are in the company currency; each drawer in another currency
// ("Cash USD") keeps its own float, movements and count (esafepos.currency).
const local = computed(() => summary.value?.company_currency || session.localCurrency)
const foreignDrawers = computed(() =>
  (session.paymentModes || []).filter(
    (m) => m.type === 'Cash' && m.account_currency && m.account_currency !== session.localCurrency
  )
)
function drawerCurrency(drawer) {
  const row = (summary.value?.expected || []).find((r) => r.mode_of_payment === drawer)
  const mode = (session.paymentModes || []).find((m) => m.mode_of_payment === drawer)
  return row?.currency || mode?.account_currency || local.value
}
const history = ref([])
const closedResult = ref(null)
const closeState = ref({ status: 'Closing', closing_status: 'Pending', pos_closing_entry: null, closing_error: null })
const retrying = ref(null)
const pending = ref(session.pendingClosing)

const canOpen = computed(() => session.permissions.open_register !== false)
const canClose = computed(() => session.permissions.close_register !== false)
const externalOpenings = computed(() => session.externalOpenings || [])
const externalBusy = ref(null)

async function loadExternalOpenings() {
  if (session.offline || !session.posProfile) return
  session.externalOpenings = await call('esafepos.api.register.list_external_openings', {
    pos_profile: session.posProfile,
  }).catch(() => [])
}

async function takeOverExternal(opening) {
  const name = opening.opened_by_name || opening.opened_by || t('the original cashier')
  if (!confirm(t('Take over the empty opening of {name}? You become responsible for the register and its cash drawer.', { name }))) return
  externalBusy.value = opening.opening_entry
  try {
    await call('esafepos.api.register.take_over_external_opening', { opening_entry: opening.opening_entry })
    await session.bootstrap(session.posProfile)
    pending.value = session.pendingClosing
    session.notify(t('Opening taken over. You can continue selling.'))
    load()
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    externalBusy.value = null
  }
}

async function endExternal(opening) {
  const name = opening.opened_by_name || opening.opened_by || t('the original cashier')
  if (!confirm(t('End the unused opening of {name}? This cancels its empty ERPNext POS Opening Entry.', { name }))) return
  externalBusy.value = opening.opening_entry
  try {
    await call('esafepos.api.register.end_external_opening', { opening_entry: opening.opening_entry })
    await session.bootstrap(session.posProfile)
    pending.value = session.pendingClosing
    session.notify(t('Unused ERPNext opening ended. You can open a new register now.'))
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    externalBusy.value = null
  }
}

// --- open register from this page (closed state) ---
const openFloat = ref(0)
const opening = ref(false)

async function openRegister() {
  if (opening.value || session.offline || !canOpen.value) return
  // Read the float from the RAW text, never from a number input (which reports
  // empty for anything it can't parse in the browser's locale, e.g. "1,500").
  const float = parseMoney(openFloat.value)
  if (float === null || float < 0) {
    session.notify(t('Enter the opening float as a number, e.g. 1500 or 1500.50'), true)
    return
  }
  // A genuine zero must be deliberate, this is the "opened with cash in the
  // drawer, recorded 0.00" case.
  if (float === 0 && !confirm(t('Open with an opening float of 0.00? Confirm the drawer is empty.'))) {
    return
  }
  opening.value = true
  try {
    // Always a fresh shift, no resume / force-new branches.
    await session.openRegister(float)
    pending.value = null
    session.notify(t('Register opened'))
    load()
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    opening.value = false
  }
}

async function retryClosing(sessionName) {
  if (retrying.value || session.offline || !canClose.value) return
  retrying.value = sessionName
  try {
    const result = await call('esafepos.api.register.retry_closing', { session: sessionName })
    if (pending.value?.session === sessionName) pending.value = { ...pending.value, closing_status: result.closing_status || 'Queued' }
    if (closedResult.value?.name === sessionName) closeState.value = { ...closeState.value, closing_status: result.closing_status || 'Queued' }
    session.notify(t('Finalising the shift…'))
    pollCloseState(sessionName)
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    retrying.value = null
  }
}

onMounted(() => {
  load()
  loadHistory()
  loadOtherShifts()
  if (pending.value) pollCloseState(pending.value.session)
})

// --- a manager closes a shift someone else left open at this outlet ---
const otherShifts = ref([])
const otherTarget = ref(null)
const otherSummary = ref(null)
const otherCounted = ref({})
const otherDenominations = ref({})
const otherCombinedDrawer = ref(null)
const otherNote = ref('')
const otherError = ref('')
const otherLoading = ref(false)
const otherBusy = ref(false)
const otherLocal = computed(() => otherSummary.value?.company_currency || session.localCurrency)

async function loadOtherShifts() {
  if (session.offline || !session.permissions.is_manager) {
    otherShifts.value = []
    return
  }
  otherShifts.value = await call('esafepos.api.register.list_open_shifts', {
    pos_profile: session.posProfile,
  }).catch(() => [])
  if (otherTarget.value && !otherShifts.value.some((r) => r.session === otherTarget.value.session)) {
    otherTarget.value = null
  }
}

async function pickOther(row) {
  otherTarget.value = row
  otherSummary.value = null
  otherCounted.value = {}
  otherDenominations.value = {}
  otherCombinedDrawer.value = null
  otherNote.value = ''
  otherVarianceReason.value = ''
  otherVarianceAction.value = ''
  otherError.value = ''
  otherLoading.value = true
  try {
    otherSummary.value = await call('esafepos.api.register.get_session_summary', { session: row.session })
    otherCombinedDrawer.value = otherSummary.value.combined_drawer
    for (const r of otherSummary.value.expected) otherCounted.value[r.mode_of_payment] = null
  } catch (e) {
    // The drawers can still be counted: the close goes through and the
    // expected figures come from ERPNext's closing entry at consolidation.
    otherError.value = e.message || t('request failed')
    for (const m of session.paymentModes) otherCounted.value[m.mode_of_payment] = null
  } finally {
    otherLoading.value = false
  }
}

const otherRows = computed(() => {
  if (otherSummary.value) return otherSummary.value.expected
  if (!otherError.value) return []
  return (session.paymentModes || []).map((m) => ({ mode_of_payment: m.mode_of_payment, expected_amount: null, is_cash: m.type === 'Cash', currency: m.account_currency }))
})

function otherDiff(row) {
  const value = parseMoney(otherCounted.value[row.mode_of_payment])
  if (value == null || row.expected_amount == null) return 0
  return value - row.expected_amount
}

function otherDiffClass(row) {
  const d = otherDiff(row)
  return d < -0.005 ? 'neg' : d > 0.005 ? 'pos' : ''
}

async function closeOther() {
  const target = otherTarget.value
  if (!target || otherBusy.value || session.offline) return
  if (invalidCountModes(otherRows.value, otherCounted.value).length) {
    session.notify(t('Enter every counted amount. Use 0 for an empty payment total; cash cannot be negative.'), true)
    return
  }
  const name = target.opened_by_name || target.opened_by
  if (!confirm(t('Close the shift of {name}? Nothing more can be sold on it.', { name }))) return
  otherBusy.value = true
  try {
    const countedClean = {}
    for (const [mode, value] of Object.entries(otherCounted.value)) {
      countedClean[mode] = parseMoney(value) || 0
    }
    await call('esafepos.api.register.close_register', {
      session: target.session,
      counted: countedClean,
      denomination_counts: otherDenominations.value,
      closing_note: otherNote.value || null,
      // Stale-closing-screen guard, as for this page's own close.
      expected_invoice_count: otherSummary.value ? otherSummary.value.sales_count : null,
      expected_payment_count: otherSummary.value?.customer_payments ? otherSummary.value.customer_payments.length : null,
      variance_reason: otherAsk.value.show ? otherVarianceReason.value || null : null,
      variance_action: otherAsk.value.show ? otherVarianceAction.value || null : null,
    })
    session.notify(t('Shift {session} is closing. Its sales are consolidated in the background.', { session: target.session }))
    otherTarget.value = null
    await loadOtherShifts()
    loadHistory()
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    otherBusy.value = false
  }
}

async function loadHistory() {
  if (session.offline) return
  history.value = await call('esafepos.api.register.list_sessions', {
    pos_profile: session.posProfile,
  }).catch(() => [])
}

async function loadPastSummary(past, event) {
  if (event && !event.target.open || past.fullSummary || past.summaryLoading) return
  past.summaryLoading = true
  past.summaryError = ''
  try { past.fullSummary = await call('esafepos.api.register.get_session_summary', { session: past.name }) }
  catch (e) { past.summaryError = e.message }
  finally { past.summaryLoading = false }
}

async function sharedClosed() {
  await session.bootstrap(session.posProfile)
  otherTarget.value = null
  combinedDrawer.value = null
  counted.value = {}
  denominations.value = {}
  await Promise.all([load(), loadHistory(), loadOtherShifts()])
}

// Keep checking failed shifts too: the scheduler or manager may resolve one
// while this cashier is looking at the screen. No repeat failure toasts.
const closingMonitor = createClosingMonitor(
  name => session.offline ? Promise.reject() : call('esafepos.api.register.closing_entry_status', { session: name }),
  async (res, name) => {
    if (closedResult.value?.name === name) closeState.value = res
    if (pending.value?.session === name) {
      pending.value = { ...pending.value, ...res }
      session.pendingClosing = pending.value
    }
    history.value = history.value.map(row => row.name === name ? { ...row, ...res } : row)
    if (res.status === 'Closed' || res.closing_status === 'Failed') retrying.value = null
    if (res.status !== 'Closed') return
    if (pending.value?.session === name) {
      pending.value = null
      session.pendingClosing = null
      await session.bootstrap(session.posProfile)
      pending.value = session.pendingClosing
      await load()
    }
    await loadHistory()
    const refreshed = history.value.find(row => row.name === name)
    if (refreshed && closedResult.value?.name === name) closedResult.value = { ...closedResult.value, ...refreshed }
    session.notify(t('Shift closed and consolidated'))
    if (pending.value) pollCloseState(pending.value.session)
  }
)
function pollCloseState(name) { closingMonitor.start(name) }
onBeforeUnmount(() => closingMonitor.stop())

const loadError = ref('')
const loadingSummary = ref(true)

const countRows = computed(() => {
  const rows = []
  const seen = new Set()
  for (const row of summary.value?.expected || []) {
    rows.push(row)
    seen.add(row.mode_of_payment)
  }
  if (loadError.value) {
    for (const mode of session.paymentModes) {
      if (!seen.has(mode.mode_of_payment)) {
        rows.push({ mode_of_payment: mode.mode_of_payment, expected_amount: null, is_cash: mode.type === 'Cash', currency: mode.account_currency })
        seen.add(mode.mode_of_payment)
      }
    }
  }
  return rows
})
const missingCounts = computed(() => invalidCountModes(countRows.value, counted.value))

// A reason for a short or over at the close (esafepos.variance, 0.59.0). The
// threshold is in the company currency, a drawer in another one valued at its
// shift rate, as the server does it.
const vrMode = computed(() => session.settings?.variance_reason_mode || 'Optional')
const vrReasons = computed(() => session.settings?.variance_reasons || [])
const vrThreshold = computed(() => Number(session.settings?.variance_reason_threshold) || 0)
const varianceReason = ref('')
const varianceAction = ref('')
const otherVarianceReason = ref('')
const otherVarianceAction = ref('')

function askFor(rows, diffOf, figures, failed, reason) {
  const none = { show: false, required: false, known: true, missing: false }
  if (vrMode.value === 'Off') return none
  // Without the expected figures the till sees no difference, but the server
  // may work them out at the close: offer the reason, never insist on it.
  if (!figures) return failed ? { ...none, show: true, known: false } : none
  const differs = rows.filter((r) => r.expected_amount != null && Math.abs(diffOf(r)) > 0.005)
  if (!differs.length) return none
  const company = figures.company_currency
  const rate = (r) => (r.currency && r.currency !== company ? Number((figures.rates || {})[r.currency]) || 1 : 1)
  const required = vrMode.value === 'Required' && differs.some((r) => Math.abs(diffOf(r) * rate(r)) > vrThreshold.value + 0.005)
  const missing = required && !String(reason || '').trim()
  return { show: true, required, known: true, missing }
}
const ownAsk = computed(() =>
  askFor(countRows.value, diff, summary.value, loadError.value, varianceReason.value)
)
const otherAsk = computed(() =>
  askFor(otherRows.value, otherDiff, otherSummary.value, otherError.value, otherVarianceReason.value)
)

async function load() {
  if (!session.registerOpen) return
  loadError.value = ''
  loadingSummary.value = true
  try {
    summary.value = await call('esafepos.api.register.get_session_summary', {
      session: session.registerSession.name,
    })
    combinedDrawer.value = summary.value.combined_drawer
    for (const row of summary.value.expected) {
      if (!(row.mode_of_payment in counted.value)) counted.value[row.mode_of_payment] = null
    }
  } catch (e) {
    loadError.value = e.message || t('request failed')
    summary.value = null
  } finally {
    loadingSummary.value = false
  }
}

function diff(row) {
  const value = parseMoney(counted.value[row.mode_of_payment])
  if (value == null || row.expected_amount == null) return 0
  return value - row.expected_amount
}

function diffClass(row) {
  const d = diff(row)
  return d < -0.005 ? 'neg' : d > 0.005 ? 'pos' : ''
}

async function addMovement() {
  const amount = parseMoney(movement.value.amount)
  if (amount === null || amount <= 0) {
    session.notify(t('Enter the amount as a number, e.g. 250 or 250.50'), true)
    return
  }
  const m = movement.value
  if (m.movement_type === 'Cash Out') {
    if (reasonNeeded.value && !m.reason.trim()) {
      session.notify(t('Write why the money is taken out.'), true)
      return
    }
    // The server says whether a manager must approve it (esafepos.cash_out).
    try {
      const check = await call('esafepos.api.register.cash_out_check', {
        session: session.registerSession.name,
        amount,
        mode_of_payment: m.mode_of_payment || null,
      })
      if (check.needed) {
        const drawer = foreignDrawers.value.find((d) => d.mode_of_payment === m.mode_of_payment)
        approving.value = { amount, currency: drawer ? drawer.account_currency : local.value, mode_of_payment: m.mode_of_payment || null, reason: m.reason }
        return
      }
    } catch (e) {
      session.notify(e.message, true)
      return
    }
  }
  await postMovement(amount, {})
}

async function postMovement(amount, approval) {
  movementBusy.value = true
  try {
    await call('esafepos.api.register.add_cash_movement', {
      session: session.registerSession.name,
      movement_type: movement.value.movement_type,
      amount,
      reason: movement.value.reason,
      mode_of_payment: movement.value.mode_of_payment || null,
      approval_passcode: approval.passcode || null,
      approval_request: approval.request || null,
    })
    movement.value = freshMovement()
    await load()
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    movementBusy.value = false
  }
}

async function onCashOutApproved(approval) {
  const amount = approving.value.amount
  approving.value = null
  await postMovement(amount, approval)
}

function dismissClosed() {
  closedResult.value = null
  pending.value = session.pendingClosing
}

// Queued offline sales still to upload: the ones the server refused are
// apart, they never hold the close.
const waitingCount = computed(() => Math.max((session.queuedCount || 0) - (session.refusedCount || 0), 0))

// A closed ERPNext day that did not reach the books (register.roll_day).
const failedDay = computed(() => (summary.value?.erpnext_days || []).find((d) => d.closing_status === 'Failed'))
const retryingDays = ref(false)

async function retryDays() {
  retryingDays.value = true
  try {
    await call('esafepos.api.register.retry_days', { session: session.registerSession.name })
    // It runs in the background: read the shift again in a moment.
    setTimeout(() => {
      retryingDays.value = false
      load()
    }, 5000)
  } catch (e) {
    retryingDays.value = false
    session.notify(e.message, true)
  }
}

async function prepareClose() {
  if (preparing.value || session.offline || closing.value) return
  preparing.value = true
  try {
    await session.refreshQueueCount()
    if (waitingCount.value > 0) await session.flushQueue()
    await session.refreshQueueCount()
    await load()
    if (failedDay.value && canClose.value) await retryDays()
    session.notify(waitingCount.value > 0
      ? t('Some sales still need to upload. Check the upload message before closing.')
      : t('Checks complete. Review the refreshed totals and your counted amounts.'), waitingCount.value > 0)
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    preparing.value = false
  }
}

async function uploadQueued() {
  uploading.value = true
  try {
    await session.flushQueue()
    await session.refreshQueueCount()
    await load()
    if (session.queuedCount === 0) session.notify(t('All offline sales uploaded'))
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    uploading.value = false
  }
}

async function close() {
  if (closing.value || preparing.value || session.offline || !canClose.value) return
  if (missingCounts.value.length) {
    session.notify(t('Enter every counted amount. Use 0 for an empty payment total; cash cannot be negative.'), true)
    return
  }
  // Queued offline sales belong to THIS shift's drawer. Closing before they
  // upload would push them onto the NEXT shift and leave both counts wrong.
  // Sales the server refused are the exception: they may never go through on
  // this shift, and must not keep it open for good.
  await session.refreshQueueCount()
  if (waitingCount.value > 0) {
    session.notify(
      t('{n} offline sales still need to upload. Press Upload now before closing.', {
        n: waitingCount.value,
      }),
      true
    )
    return
  }
  const question = session.refusedCount > 0
    ? t('{n} offline sales were refused and are not in this count. Take their cash out of the drawer before you count. Close the register?', {
        n: session.refusedCount,
      })
    : t('Close the register? This ends the current session. Make any corrections first.')
  if (!confirm(question)) return
  closing.value = true
  try {
    const countedClean = {}
    for (const [mode, value] of Object.entries(counted.value)) {
      countedClean[mode] = parseMoney(value) || 0
    }
    const closedSession = session.registerSession.name
    closedResult.value = await call('esafepos.api.register.close_register', {
      session: closedSession,
      counted: countedClean,
      denomination_counts: denominations.value,
      closing_note: closingNote.value || null,
      // Stale-closing-screen guard: the server rejects the close if more sales
      // landed after this screen loaded (see close_register).
      expected_invoice_count: summary.value ? summary.value.sales_count : null,
      // ...or a customer's payment was taken into a drawer (0.60.0).
      expected_payment_count: summary.value?.customer_payments ? summary.value.customer_payments.length : null,
      variance_reason: ownAsk.value.show ? varianceReason.value || null : null,
      variance_action: ownAsk.value.show ? varianceAction.value || null : null,
    })
    varianceReason.value = ''
    varianceAction.value = ''
    closeState.value = {
      status: closedResult.value.status || 'Closing',
      closing_status: 'Pending',
      pos_closing_entry: null,
      closing_error: null,
    }
    session.registerSession = null
    session.notify(t('Register closing…'))
    if (closedResult.value.closing_entry_queued) pollCloseState(closedSession)
    else closeState.value.status = 'Closed'
    loadHistory()
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    closing.value = false
  }
}
</script>

<style scoped>
.register.register-wide { max-width: 1220px; }
.register-tabs { display: flex; gap: 8px; padding: 4px 0; }
.register-tabs [aria-pressed=true] { background: var(--surface-2); border-color: var(--brand); color: var(--brand-dark); }
.register-tabs .btn { transition: background .16s ease, transform .16s ease; }
.register-tabs .btn:hover:not(:disabled) { transform: translateY(-1px); }
@media (prefers-reduced-motion: reduce) { .register-tabs .btn { transition: none; transform: none !important; } }

.closing-guide { list-style: none; counter-reset: closing-step; margin: 0 0 18px; padding: 0; display: grid; gap: 12px; }
.closing-guide li { counter-increment: closing-step; display: grid; grid-template-columns: 28px 1fr; column-gap: 10px; line-height: 1.5; }
.closing-guide li::before { content: counter(closing-step); grid-row: span 2; background: var(--surface-2); color: var(--brand-dark); border-radius: 50%; width: 28px; height: 28px; display: grid; place-items: center; font-weight: 700; }
.closing-guide span { grid-column: 2; color: var(--text-muted); font-size: 12px; }
.count-progress, .shift-note { line-height: 1.6; }
.shift-note { border-inline-start: 3px solid var(--amber); padding-inline-start: 12px; }
.history-help { margin-top: 12px; }
.past-count { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid var(--border-subtle); }
.history-help > summary { cursor: pointer; color: var(--brand-dark); margin-bottom: 10px; font-weight: 600; }
.queued-block {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  background: rgba(226, 48, 48, 0.10);
  border: 1px solid rgba(226, 48, 48, 0.28);
  border-radius: var(--radius);
  padding: 12px 14px;
  margin-bottom: 12px;
}
.queued-block > div { flex: 1; min-width: 220px; }
.queued-block.refused {
  background: rgba(214, 140, 16, 0.10);
  border-color: rgba(214, 140, 16, 0.32);
}
.days-block {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
}
.days-title { font-weight: 600; margin-bottom: 4px; }
.sp-block { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border-subtle); }
.days-block .muted.small { margin: 0 0 8px; }
.day-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 4px 0;
  font-size: 13px;
}
.day-ok { color: var(--brand); font-weight: 600; }
.ccy-tag {
  display: inline-block;
  font-size: 11px;
  font-weight: 800;
  color: var(--brand-dark);
  background: rgba(19, 167, 149, 0.1);
  border-radius: 999px;
  padding: 1px 8px;
  margin-inline-start: 6px;
}
.register {
  flex: 1;
  padding: 16px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 860px;
  margin: 0 auto;
  width: 100%;
}
.panel-head {
  padding: 14px 18px;
  font-weight: 700;
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.panel-head .btn { font-weight: 600; }
.panel-body { padding: 16px 18px; }
.stat-row { display: flex; gap: 28px; flex-wrap: wrap; }
.stat-label {
  font-size: 11.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
}
.stat-value { font-size: 22px; font-weight: 800; margin-top: 2px; }
.cash-form {
  display: grid;
  /* The type picker grows to its longest option ("Entrée d'espèces"). */
  grid-template-columns: minmax(130px, max-content) 130px 1fr auto;
  gap: 8px;
  margin-bottom: 12px;
}
/* With a drawer in another currency the form gains a drawer picker. */
.cash-form.with-drawer { grid-template-columns: minmax(120px, max-content) minmax(150px, auto) 110px 1fr auto; }
.movement-row {
  display: grid;
  grid-template-columns: 90px 1fr auto;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid var(--border);
}
.movement-row .in { color: var(--brand-dark); font-weight: 700; }
.movement-row .out { color: var(--red); font-weight: 700; }
.cash-hint { margin: 6px 0 0; }
.count-table { width: 100%; border-collapse: collapse; }
.count-table th {
  text-align: left;
  font-size: 11.5px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
  padding: 6px 8px;
}
.count-table th.right { text-align: right; }
.count-table td {
  padding: 8px;
  border-top: 1px solid var(--border);
  font-weight: 600;
}
.count-input { width: 110px; text-align: right; padding: 7px 9px; }
/* A long amount scrolls inside its table, never the whole page (0.59.0). */
.count-wrap { overflow-x: auto; }
/* A phone: the cash form stacks and the count table tightens (0.59.0). */
@media (max-width: 640px) {
  .register { padding: 10px; }
  .panel-body { padding: 12px; }
  .cash-form,
  .cash-form.with-drawer { grid-template-columns: 1fr 1fr; }
  .cash-form > * { min-width: 0; }
  .cash-form > input:not([inputmode]),
  .cash-form > .btn,
  .cash-form.with-drawer > input { grid-column: 1 / -1; }
  .count-table th,
  .count-table td { padding: 6px 3px; }
  .count-table td { font-size: 13px; }
  .count-input { width: 70px; }
}
/* A narrow phone: each payment becomes a small block of its own, so the
   difference is always in sight (0.59.0). */
@media (max-width: 480px) {
  .count-table.stack thead { display: none; }
  .count-table.stack,
  .count-table.stack tbody,
  .count-table.stack tr { display: block; width: 100%; }
  .count-table.stack tr { border-top: 1px solid var(--border); padding: 6px 0; }
  .count-table.stack td { display: block; border-top: none; padding: 3px 0; font-size: 14px; }
  .count-table.stack td[data-label] { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
  .count-table.stack td[data-label]::before { content: attr(data-label); color: var(--text-muted); font-size: 12px; font-weight: 600; }
  .count-table.stack .count-input { width: 130px; }
}
.neg { color: var(--red); }
.pos { color: var(--amber); }
.empty { padding: 60px; text-align: center; }
.empty-sm { padding: 24px; text-align: center; }
.session-row {
  padding: 12px 18px;
  border-bottom: 1px solid var(--border);
}
.session-row:last-child { border-bottom: none; }
.session-title { font-weight: 700; }
.small { font-size: 12px; }
.entry-link {
  color: var(--brand);
  font-weight: 600;
  text-decoration: none;
}
.entry-link:hover { text-decoration: underline; }
.summary-error {
  background: rgba(245, 166, 35, 0.14);
  color: #9a6a0a;
  border-radius: var(--radius);
  padding: 10px 14px;
  margin-bottom: 12px;
  font-weight: 600;
  font-size: 13px;
}
.retry-closing { padding: 3px 10px; font-size: 11.5px; color: var(--amber); margin-left: 4px; }
/* The cashier's reason for a short or over, with what was done (0.59.0). */
.vr-line { margin: 4px 0 0; overflow-wrap: anywhere; }
.field-label { display: block; font-size: 12px; font-weight: 700; color: var(--text-muted); margin: 10px 0 6px; }
.open-choice { margin-top: 14px; display: flex; flex-direction: column; gap: 8px; align-items: flex-start; }
.pill-warn {
  font-size: 10.5px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--red);
  background: rgba(226, 48, 48, 0.12);
  border-radius: 999px;
  padding: 2px 8px;
  margin-left: 6px;
}
.err-detail {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 8px 10px;
  font-size: 11.5px;
  color: var(--red);
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 120px;
  overflow-y: auto;
  margin: 8px 0;
}
.force-new-block { margin-top: 10px; }
.other-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border);
}
.other-info { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.other-close { margin-top: 14px; padding-top: 12px; border-top: 2px solid var(--border); }
.other-close-head { font-weight: 700; margin-bottom: 10px; }
.other-actions { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.external-openings { border-color: rgba(214, 140, 16, 0.32); }
.external-row {
  padding: 12px 0;
  border-bottom: 1px solid var(--border);
}
.external-row:last-child { border-bottom: none; }
.external-info { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; }
.external-info .entry-link { font-size: 12px; }
.external-note { margin: 7px 0 0; }
.external-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.or-sep {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 16px 0 8px;
  color: var(--text-muted);
  font-size: 11.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.or-sep::before,
.or-sep::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--border);
}
</style>
