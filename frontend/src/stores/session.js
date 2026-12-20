// Copyright (c) 2026 Esafe (PVT) LTD
// SPDX-License-Identifier: AGPL-3.0-only
// "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md.
import { defineStore } from 'pinia'
import { call, OfflineError, serverRetryDelay, serverConnection } from '../api'
import { setCurrency, skewFrom, siteNowFrom } from '../format'
import {
  kvSet,
  kvGet,
  listQueue,
  removeQueued,
  queueCount,
  queueBreakdown,
  getPendingCustomer,
  listPendingCustomers,
  removePendingCustomer,
  patchSaleLog,
  pruneSaleLog,
  entryKind,
  withUploadLock,
  requestBackgroundUpload,
  listShiftSales,
  putShiftSale,
  patchShiftSale,
  pruneShiftSales,
} from '../offline'
import { fromReceipt } from '../refund'
import { syncFromErp } from '../theme'
import { initializeDeviceSettings, restoreDeviceSettings } from '../deviceSettings'
import { selectDisplayProfile } from '../customerDisplay'
import { setOffered, t } from '../i18n'
import { useCatalogStore } from './catalog'
import { cachePrintImage } from '../printing/assets.js'

let reconnectTask

export const useSessionStore = defineStore('session', {
  state: () => ({
    loaded: false,
    error: null,
    user: null,
    userFullname: '',
    posProfile: null,
    invoiceMode: 'POS Invoice',
    availableProfiles: [],
    profileCompanies: {}, // register -> its company
    // The outlet each register stands in (esafepos.outlets, 0.64.0): registers
    // that sell from one warehouse, or carry one Outlet name, are one outlet.
    // [{outlet, name, company, registers, size}], registers = the ones this
    // person may use, size = how many the outlet has in all.
    outlets: [],
    // The reports alone, no till (EsafePOS Reports role, 0.65.0): no register,
    // shift or products, the Insights reports of every outlet of these companies.
    reportsOnly: false,
    companyList: [],
    otherOpenRegisters: [],
    // Native ERPNext openings that have no ESAFE POS register session
    // yet. The Register screen offers a guarded recovery flow for them.
    externalOpenings: [],
    company: null,
    currency: 'USD',
    priceList: null,
    defaultCustomer: null,
    defaultCustomerName: null,
    paymentModes: [],
    itemGroups: [],
    itemBrands: [],
    itemGroupMembers: {},
    taxes: [],
    promotions: [],
    registerSession: null,
    // The site's wall clock less this device's, in ms on the scale of
    // format.siteMs (0.61.1). null until a live bootstrap measured it.
    serverSkewMs: null,
    printerConfigured: false,
    printFormat: null,
    storeCreditMode: 'Store Credit',
    cashbackMode: 'Cashback',
    giftCardMode: 'Gift Card',
    // EsafePOS's tender for a sale on account (esafepos.credit_sales, 0.60.0).
    creditMode: 'Credit Sale',
    salesPersons: [],
    allowNegativeStock: false,
    // Other currencies (EsafePOS Settings, General): which ones this till sells
    // in, each with its walk-in customer, cash drawer and the rate the shift
    // sells at. {enabled, company_currency, outlet_currency, outlet_rate,
    // currencies: [{currency, symbol, walk_in_customer, walk_in_name,
    // walk_in_group, cash_mode, show_equivalent, rate}]}
    multiCurrency: { enabled: 0, currencies: [] },
    // Help for staff (esafepos.api.help): the shop's three switches and what
    // this person has seen. A bootstrap without it (an older cache) is off.
    help: { in_till: 0, offer_tour: 0, whats_new: 0, seen_version: '', tours_done: [] },
    settings: {
      delivery_apps: [],
      discount_limit_percent: 0,
      discount_approval_mode: 'Passcode only',
      can_approve_requests: false,
      enable_regular_invoices: 1,
      enable_buying: 1,
      enable_item_stock_totals: 0,
      enable_customer_balances: 1,
      enable_customer_payments: 1,
      enable_cheque_tracking: 0,
      enable_quotations: 1,
      enable_sales_orders: 0,
      enable_delivery_notes: 0,
      enable_hr_integration: 0,
      enable_attendance: 0,
      enable_expense_claims: 0,
      enable_day_salary: 0,
      enable_sales_commissions: 1,
      enable_commission_payroll: 0,
      enable_sales_rep_mode: 0,
      enable_erp_pricing_rules: 0,
      enable_customer_sales_progress: 0,
      restrict_returns_to_window: 0,
      return_window_days: 0,
      serial_scan_only: 0,
      enable_order_discount: 1,
      enable_service_charge: 0,
      service_charge_percent: 0,
      enable_price_checker: 1,
      enable_scale_barcodes: 1,
      scale_barcode_prefixes: '20,21,22,23,24,25,26,27,28,29,02',
      scale_barcode_plu_len: 5,
      scale_barcode_weight_decimals: 3,
      enable_xreport: 1,
      enable_email_receipt: 0,
      enable_customer_display: 0,
      enable_till_lock: 0,
      auto_lock_minutes: 0,
      enable_quick_keys: 0,
      receipt_template: 'Retail',
      receipt_paper_width: '80mm',
      receipt_logo: '',
      receipt_header: '',
      receipt_shop_phone: '',
      receipt_footer: '',
      receipt_branding_mode: 'Logo and name',
      receipt_company_alignment: 'Center',
      receipt_company_size: '16',
      receipt_company_bold: 1,
      receipt_show_discount: 1,
      receipt_show_saved: 1,
      receipt_show_item_code: 0,
      receipt_show_barcode: 0,
      receipt_show_serial: 1,
      receipt_show_unit_price: 1,
      receipt_show_payments: 1,
      receipt_show_note: 1,
      receipt_show_discount: 1,
      receipt_show_saved: 1,
      receipt_show_cashier: 1,
      receipt_show_terminal: 1,
      receipt_show_invoice_barcode: 1,
      receipt_show_tax_id: 0,
      receipt_tax_id: '',
      receipt_show_address: 0,
      receipt_address: '',
      receipt_show_terms: 0,
      receipt_terms: '',
    },
    locked: false,
    pinSet: true,
    bundles: [],
    permissions: {},
    _reportAccessRequest: 0,
    pendingClosing: null,
    // An ERPNext accounting period that locks Sales Invoices today at this
    // outlet's company (esafepos.accounting_periods): {period, from, to, ended}.
    periodLock: null,
    offline: false,
    _internetReminderShown: false,
    queuedCount: 0,
    // Of those, sales the server refused (offline.queueBreakdown): they never
    // hold the close, and the first one's reason is shown.
    refusedCount: 0,
    refusedReason: '',
    // {currency: {item_code: price}}: each currency walk-in's own prices, kept
    // for selling in that currency without a connection (catalog store).
    offlinePrices: {},
    syncing: false,
    _heartbeat: null,
    _heartbeatGeneration: 0,
    toast: null,
  }),

  getters: {
    registerOpen: (s) => Boolean(s.registerSession),
    // The companies this user's outlets belong to; more than one means the
    // screens name the company next to outlets, sales and figures.
    companies: (s) => [...new Set(Object.values(s.profileCompanies || {}))].sort(),
    multiCompany() {
      return this.companies.length > 1
    },
    // A register as the till names it: "Outlet · Register" where its outlet
    // has several registers, then its company where the site has several.
    outletLabel: (s) => (name) => {
      const outlet = (s.outlets || []).find((o) => o.registers.includes(name))
      const base = outlet && outlet.size > 1 && outlet.name !== name ? `${outlet.name} · ${name}` : name
      return new Set(Object.values(s.profileCompanies || {})).size > 1 && s.profileCompanies?.[name]
        ? `${base} · ${s.profileCompanies[name]}`
        : base
    },
    // The outlet this till's register stands in, or null.
    myOutlet: (s) => (s.outlets || []).find((o) => o.registers.includes(s.posProfile)) || null,
    // What a report takes for a scope: "register" (this one), "outlet" (all of
    // its outlet's registers this person may use) or "company".
    // What a person with the reports alone may pick: each company whole, then
    // each of its outlets. {value, label, args} with args as a report takes them.
    reportChoices: (s) => {
      if (!s.reportsOnly) return []
      const companies = s.companyList?.length ? s.companyList : [s.company]
      const many = companies.length > 1
      const out = []
      for (const company of companies) {
        out.push({
          value: `company:${company}`,
          label: t('Every outlet of {company}', { company }),
          args: { pos_profile: null, company, outlet: null },
        })
        for (const o of (s.outlets || []).filter((x) => x.company === company)) {
          out.push({
            value: `outlet:${o.outlet}`,
            label: many ? `${o.name} · ${company}` : o.name,
            args: { pos_profile: null, company, outlet: o.outlet },
          })
        }
      }
      return out
    },
    reportScope: (s) => (scope) => {
      if (s.reportsOnly) {
        const choices = s.reportChoices || []
        return (choices.find((c) => c.value === scope) || choices[0] || { args: { pos_profile: null, company: s.company, outlet: null } }).args
      }
      const outlet = (s.outlets || []).find((o) => o.registers.includes(s.posProfile))
      if (scope === 'company') return { pos_profile: null, company: s.company, outlet: null }
      if (scope === 'outlet' && outlet && outlet.size > 1) return { pos_profile: null, company: s.company, outlet: outlet.outlet }
      return { pos_profile: s.posProfile, company: null, outlet: null }
    },
    // A payment method as the till names it: the tender EsafePOS made for
    // sales on account reads "On account" in every language, as on the
    // payment screen. Takes one name or a comma-joined list of them.
    // The site's own now on the scale of format.siteMs: the device's time
    // moved by the measured skew, or (none measured yet) the device's own
    // wall clock, which is what the shift clock read before 0.61.1.
    siteNow: (s) => (deviceNow = Date.now()) => siteNowFrom(deviceNow, s.serverSkewMs),
    modeLabel: (s) => (modes) =>
      String(modes || '')
        .split(', ')
        .map((mode) => (mode && mode === s.creditMode ? t('On account') : mode))
        .join(', '),
    // The money the main drawer holds, and that change is given in: the
    // company currency (esafepos.currency).
    localCurrency: (s) => s.multiCurrency?.company_currency || s.currency,
    // The currencies a sale can be switched to, besides the outlet's own.
    saleCurrencies: (s) =>
      s.multiCurrency?.enabled ? (s.multiCurrency.currencies || []).filter((c) => c.rate > 0) : [],
    // "Per cashier" scope: the takings land in the drawer of whoever OPENED the
    // shift, so only they may ring one up (no manager bypass, handover is
    // close + reopen). Empty when the shift is the outlet's.
    sellBlockedBy: (s) => {
      if ((s.settings?.shift_scope || 'Per cashier') !== 'Per cashier') return ''
      const owner = s.registerSession?.opened_by
      return owner && owner !== s.user ? owner : ''
    },
    shiftComputerBlocked: (s) => s.registerSession?.workstation_allowed === false,
    // Cashier-facing return reasons (configured in Settings → Return Reasons).
    returnReasons: (s) => s.settings?.return_reasons || [],
    // Over-limit discount approval flow (Settings → Discount Approval).
    discountApprovalMode: (s) => s.settings?.discount_approval_mode || 'Passcode only',
    // This user may approve requests AND at least one request type is in use,
    // so the Approvals tray is worth showing. The server says so for the whole
    // site (approval_requests.in_use, 0.63.0: refunds and restricted products
    // too); a server from before falls back on the settings the till knows.
    canApprove: (s) =>
      Boolean(s.settings?.can_approve_requests) &&
      (s.settings?.approval_requests_in_use != null
        ? Boolean(s.settings.approval_requests_in_use)
        : (s.settings?.discount_approval_mode || 'Passcode only') !== 'Passcode only' ||
          Boolean(s.settings?.restrict_returns_to_window) ||
          (s.settings?.cash_out_approval || 'Off') !== 'Off' ||
          (s.settings?.refund_approval || 'Off') !== 'Off'),
    // The Settings gear is worth showing only if the user can manage at least
    // one back-office area.
    canManageAny: (s) => {
      const p = s.permissions || {}
      return Boolean(
        p.is_manager ||
          p.settings ||
          p.promotions?.read ||
          p.bundles?.read ||
          p.price_books?.read ||
          p.loyalty ||
          p.gift_cards
      )
    },
  },

  actions: {
    async refreshForSync() {
      const profile = this.posProfile, user = this.user, asked = Date.now()
      const data = await call('esafepos.api.session.get_bootstrap', { pos_profile: profile })
      if (this.posProfile !== profile || this.user !== user || data.pos_profile !== profile || data.user !== user) {
        throw new Error('The user or outlet changed. Run Send & sync again.')
      }
      this._applyBootstrap(data)
      this._setSiteClock(data.server_now, (asked + Date.now()) / 2)
      this.offline = false
      await kvSet('bootstrap', data)
    },
    async refreshReportAccess() {
      if (this.offline || !this.user) return false
      const user = this.user, request = ++this._reportAccessRequest
      const access = await call('esafepos.api.reports.access')
      if (request !== this._reportAccessRequest || user !== this.user || !access?.insights_reports) return false
      this.permissions = { ...this.permissions, ...access }
      return true
    },

    async bootstrap(posProfile = null) {
      this.error = null
      if (!this.loaded || this.offline) await initializeDeviceSettings()
      // Multi-outlet users can switch outlets; remember the choice so a reload
      // keeps the same one. A stale/forbidden remembered outlet is cleared and
      // we fall back to the user's default.
      let target = posProfile
      if (!target) {
        try {
          target = localStorage.getItem('esafepos_profile') || null
        } catch {
          target = null
        }
      }
      const saved = await kvGet('bootstrap').catch(() => null)
      try {
        const asked = Date.now()
        const data = await call('esafepos.api.session.get_bootstrap', {
          pos_profile: target,
        }, { timeout: saved ? 2500 : 12000 })
        this._applyBootstrap(data)
        this._setSiteClock(data.server_now, (asked + Date.now()) / 2)
        const display = await restoreDeviceSettings(this.posProfile)
        if (display) selectDisplayProfile(this.posProfile)
        // Only a live answer says what the site's clock reads (the cached
        // copy's server_now is as old as the copy): read at the middle of
        // the round trip, and kept for a start without a connection.
        this.offline = false
        cachePrintImage(this.settings?.receipt_logo)
        await kvSet('bootstrap', data)
      } catch (e) {
        if (e instanceof OfflineError) {
          const cached = saved
          if (cached && (!target || cached.pos_profile === target) && (!this.user || cached.user === this.user)) {
            this._applyBootstrap(cached)
            const skew = await kvGet('server_skew').catch(() => null)
            if (Number.isFinite(skew)) this.serverSkewMs = skew
            this.offline = true
            this.startHeartbeat()
            this.remindInternet()
          } else {
            this.error =
              'No connection and no cached data yet. Connect once so the POS can cache its catalog.'
          }
        } else if (!posProfile && target) {
          // The remembered outlet is stale / no longer permitted, forget it and
          // boot the user's default outlet instead.
          try {
            localStorage.removeItem('esafepos_profile')
          } catch {
            /* ignore */
          }
          return this.bootstrap(null)
        } else {
          this.error = e.message
        }
      }
      this.queuedCount = await queueCount().catch(() => 0)
      await this.refreshRefused()
      this.offlinePrices = (await kvGet('currency_prices').catch(() => null)) || {}
      // This device keeps its own sales of the OPEN shift only (returns
      // without a connection).
      if (this.registerSession?.name) pruneShiftSales(this.registerSession.name).catch(() => {})
      // Something still waits to go: ask the browser to send it the moment
      // it has a network, even if this tab is closed by then.
      if (this.queuedCount && this.offline && this.settings?.background_upload) requestBackgroundUpload()
      this.loaded = true
    },

    // Switch the active outlet (POS Profile) and reload everything for it. The
    // other outlet's shift stays open, this only changes what this screen shows.
    async switchProfile(name) {
      if (!name || name === this.posProfile) return
      if (this.offline || navigator.onLine === false) {
        this.notify('Reconnect before switching outlets. Continue selling in the saved outlet.', true)
        return
      }
      try {
        localStorage.setItem('esafepos_profile', name)
      } catch {
        /* ignore */
      }
      await this.bootstrap(name)
    },

    _setSiteClock(serverNow, at) {
      const skew = skewFrom(serverNow, at)
      if (skew == null) return // a server older than 0.61.1 sends none
      this.serverSkewMs = skew
      kvSet('server_skew', this.serverSkewMs).catch(() => {})
    },

    _applyBootstrap(data) {
      this.user = data.user
      this.userFullname = data.user_fullname
      this.posProfile = data.pos_profile
      this.invoiceMode = data.invoice_mode || 'POS Invoice'
      this.availableProfiles = data.available_profiles || []
      this.profileCompanies = data.profile_companies || {}
      this.outlets = data.outlets || []
      this.reportsOnly = Boolean(data.reports_only)
      this.companyList = data.companies || []
      this.company = data.company
      this.currency = data.currency
      this.priceList = data.price_list
      this.defaultCustomer = data.default_customer
      this.defaultCustomerName = data.default_customer_name
      this.paymentModes = data.payment_modes || []
      this.itemGroups = data.item_groups || []
      this.itemBrands = data.item_brands || []
      this.itemGroupMembers = data.item_group_members || {}
      this.taxes = data.taxes || []
      this.promotions = data.promotions || []
      this.registerSession = data.register_session
      this.otherOpenRegisters = data.other_open_registers || []
      this.externalOpenings = data.external_openings || []
      this.printerConfigured = data.printer_configured || false
      this.printFormat = data.print_format || null
      this.storeCreditMode = data.store_credit_mode || 'Store Credit'
      this.cashbackMode = data.cashback_mode || 'Cashback'
      this.giftCardMode = data.gift_card_mode || 'Gift Card'
      this.creditMode = data.settings?.credit_mode || 'Credit Sale'
      this.salesPersons = data.sales_persons || []
      this.allowNegativeStock = Boolean(data.allow_negative_stock)
      this.multiCurrency = data.multi_currency || { enabled: 0, currencies: [] }
      this.help = data.help || { in_till: 0, offer_tour: 0, whats_new: 0, seen_version: '', tours_done: [] }
      this.settings = data.settings || { delivery_apps: [], discount_limit_percent: 0 }
      setOffered(this.settings.till_languages)
      this.bundles = data.bundles || []
      this.permissions = data.permissions || {}
      this.pendingClosing = data.pending_closing || null
      this.periodLock = data.period_lock || null
      this.pinSet = data.pin_set !== false
      syncFromErp(data.desk_theme) // follow ERPNext theme unless overridden in EsafePOS
      setCurrency(data.currency)
    },

    watchConnection() {
      window.addEventListener('online', () => { this._internetReminderShown = false; this.reconnect() })
      window.addEventListener('offline', () => {
        this.markOffline()
      })
      // Promotions edited on another terminal/tab show up when this till
      // regains focus, no reload needed.
      window.addEventListener('focus', () => {
        if (this.offline) this.reconnect()
        this.refreshPromotions().catch(() => {})
      })
      document.addEventListener('visibilitychange', () => {
        if (!document.hidden && this.offline) this.reconnect()
      })
      // The service worker sent the queue in the background (sw.js): take its
      // stock figures and counts, and say so, as for the till's own upload.
      try {
        navigator.serviceWorker?.addEventListener('message', (event) => {
          const data = event.data || {}
          if (data.type !== 'esafepos-queue') return
          useCatalogStore().applyStock(data.stock)
          this.refreshQueueCount()
          if (data.synced && this.permissions.settings) this.notify(t('Sent {n} sales made without a connection', { n: data.synced }))
          if (data.failed) this.notify(t('{n} saved sales still need attention. See the saved sales log', { n: data.failed }), true)
        })
      } catch {
        /* no service worker here */
      }
      // navigator.onLine misses some failure modes; a failed API call also
      // flips `offline` via markOffline().
    },

    remindInternet() {
      if (this.permissions.settings && navigator.onLine === false && !this._internetReminderShown) {
        this._internetReminderShown = true
        this.notify(t('Please check your internet connection. You can continue using this till.'))
      }
    },

    markOffline() {
      if (!this.offline) {
        this.offline = true
      }
      this.remindInternet()
      this.startHeartbeat()
    },

    // Quick initial recovery, then back off. One probe at a time, respecting 429.
    startHeartbeat() {
      if (this._heartbeat) return
      const generation = ++this._heartbeatGeneration
      let attempt = 0
      const schedule = () => {
        if (!this.offline || generation !== this._heartbeatGeneration) return
        this._heartbeat = setTimeout(probe, Math.max([2000, 5000, 10000, 30000, 60000][Math.min(attempt++, 4)], serverRetryDelay()))
      }
      const probe = async () => {
        try { await this.reconnect() }
        finally {
          if (generation === this._heartbeatGeneration) { this._heartbeat = null; schedule() }
        }
      }
      schedule()
    },

    stopHeartbeat() {
      this._heartbeatGeneration++
      if (this._heartbeat) clearTimeout(this._heartbeat)
      this._heartbeat = null
    },

    async reconnect() {
      if (reconnectTask) return reconnectTask
      if (navigator.onLine === false || serverRetryDelay()) return
      reconnectTask = (async () => {
        try {
          const result = await call('esafepos.api.session.ping', {}, { timeout: 4000, progress: false })
          if (!result?.ok || !result.user || result.user === 'Guest' || (this.user && result.user !== this.user)) return
          await this.bootstrap(this.posProfile)
          if (!this.offline) {
            this.stopHeartbeat()
            if (this.permissions.settings) this.notify('Back online')
            await this.flushQueue()
            this.refreshStockAfterOutage()
          }
        } catch { /* The heartbeat retries without replaying an uncertain sale. */ }
      })().finally(() => { reconnectTask = null })
      return reconnectTask
    },

    // Every till takes a fresh copy of the whole catalogue as soon as it is
    // back, so the stock it shows includes what the OTHER tills sold while the
    // connection was down. Once now, and once more a minute later: another
    // till may still be uploading its own queued sales when this one returns.
    refreshStockAfterOutage() {
      const catalog = useCatalogStore()
      catalog.fetch()
      catalog.cacheFullCatalog()
      clearTimeout(this._stockRefreshTimer)
      this._stockRefreshTimer = setTimeout(() => {
        if (!this.offline) catalog.cacheFullCatalog()
      }, 60000)
    },

    // One upload at a time on this device: the till's own, another tab's, and
    // the service worker's background upload take turns (offline.UPLOAD_LOCK).
    async flushQueue() {
      if (this.syncing) return
      this.syncing = true
      try {
        await withUploadLock(() => this._sendQueue())
      } finally {
        this.syncing = false
      }
    },

    async _sendQueue() {
      const localMap = {} // offline temp customer id -> resolved real name
      const queue = await listQueue()
      let synced = 0
      let failed = 0
      for (const entry of queue) {
        const key = entry.payload?.idempotency_key
        try {
          if (entryKind(entry) === 'return') {
            // A return made without a connection: its payload is already
            // create_return's arguments, the sale it takes back named by
            // invoice or, when that sale was queued too, by its own key.
            const receipt = await call('esafepos.api.sales.create_return', entry.payload, { lang: entry.lang })
            if (!receipt?.name) throw new OfflineError()
            useCatalogStore().applyStock(receipt?.stock_after)
            await removeQueued(entry.local_id)
            await patchSaleLog(key, {
              status: 'synced',
              receipt: (receipt && receipt.name) || null,
              synced_at: new Date().toISOString(),
              error: null,
              gap: receipt?.offline_gap || 0,
            }).catch(() => {})
            synced++
            continue
          }
          let payload = entry.payload
          // Reconcile an offline-created customer: resolve its temp id to a
          // real one (match existing by mobile, else create) and remap the
          // sale. resolve_pending_customer is idempotent, so a retry is safe.
          const cust = payload.customer
          if (typeof cust === 'string' && cust.startsWith('__local__')) {
            if (!localMap[cust]) {
              const pending = await getPendingCustomer(cust)
              if (!pending) throw new Error('offline customer record is missing')
              const res = await call('esafepos.api.catalog.resolve_pending_customer', {
                payload: pending.payload,
              })
              if (!res?.name) throw new OfflineError()
              localMap[cust] = res.name
            }
            payload = { ...payload, customer: localMap[cust] }
          }
          const receipt = await call('esafepos.api.sales.submit_sale', { payload }, { lang: entry.lang })
          if (!receipt?.name) throw new OfflineError()
          // The server's figure replaces the estimate the till made offline.
          useCatalogStore().applyStock(receipt?.stock_after)
          // ...and its lines, rates and taxes replace the till's in the sale
          // kept for a return without a connection.
          await patchShiftSale(key, fromReceipt(receipt)).catch(() => {})
          await removeQueued(entry.local_id)
          // Log it as uploaded, with the real server invoice number so the
          // cashier can see exactly where the offline sale landed.
          await patchSaleLog(key, {
            status: 'synced',
            receipt: (receipt && receipt.name) || null,
            synced_at: new Date().toISOString(),
            error: null,
          }).catch(() => {})
          synced++
        } catch (e) {
          if (e instanceof OfflineError) break // still down; keep the rest
          // Server REJECTED this sale (e.g. item deleted, price changed). Keep
          // it queued and record WHY, but move on so one bad sale can't block
          // every good sale behind it. It retries on the next flush.
          await patchSaleLog(key, {
            status: 'failed',
            error: e.message,
            error_at: new Date().toISOString(),
          }).catch(() => {})
          this.notify(`A queued sale was rejected: ${e.message}`, true)
          failed++
          continue
        }
      }
      // Prune pending customers no remaining queued sale references (kept ones
      // re-resolve safely on the next flush, resolution is idempotent).
      try {
        const remaining = await listQueue()
        const stillRef = new Set(remaining.map((e) => e.payload?.customer).filter(Boolean))
        for (const p of await listPendingCustomers()) {
          if (!stillRef.has(p.temp_id)) await removePendingCustomer(p.temp_id).catch(() => {})
        }
      } catch {
        /* best-effort cleanup */
      }
      this.queuedCount = await queueCount()
      await this.refreshRefused()
      pruneSaleLog().catch(() => {})
      if (synced && this.permissions.settings) this.notify(`Synced ${synced} saved sale${synced > 1 ? 's' : ''}`)
      if (failed)
        this.notify(
          `${failed} offline sale${failed > 1 ? 's' : ''} still need attention. See the saved sales log`,
          true
        )
    },

    // This device's sales of the open shift, newest first, for a return
    // without a connection. A sale the service worker sent in the background
    // carries its receipt as it came back (sw.js cannot run refund.js):
    // folded in here, once.
    async loadShiftSales() {
      const session = this.registerSession?.name
      const out = []
      for (const record of await listShiftSales().catch(() => [])) {
        if (record.session !== session) continue
        if (record.posted_receipt) {
          const merged = { ...record, ...fromReceipt(record.posted_receipt) }
          delete merged.posted_receipt
          await putShiftSale(merged).catch(() => {})
          out.push(merged)
        } else {
          out.push(record)
        }
      }
      return out
    },

    async refreshPromotions() {
      if (!this.posProfile || this.offline) return
      this.promotions = await call('esafepos.api.session.get_promotions', {
        pos_profile: this.posProfile,
      })
    },

    async openRegister(openingFloat, extra = {}) {
      const result = await call('esafepos.api.register.open_register', {
        pos_profile: this.posProfile,
        opening_float: openingFloat,
        ...extra,
      })
      // Opening is always a fresh shift now, the server never returns a
      // resume/retry control object, so the result IS the live session.
      this.registerSession = result
      // The shift fixed its exchange rates as it opened: read them (and keep
      // them for a reload without a connection), then send what is still
      // queued (a sale refused on the shift just closed, say) onto this one
      // at once, instead of waiting for the next reconnect.
      this.bootstrap(this.posProfile)
        .catch(() => {})
        .then(() => (this.queuedCount && !this.offline ? this.flushQueue() : null))
        .catch(() => {})
      return result
    },

    // Re-read the offline queue depth from IndexedDB. Called before closing a
    // register: queued sales belong to THIS shift's drawer, and closing before
    // they upload pushes them onto the next shift.
    async refreshQueueCount() {
      this.queuedCount = await queueCount().catch(() => this.queuedCount)
      await this.refreshRefused()
      return this.queuedCount
    },

    async refreshRefused() {
      try {
        const counts = await queueBreakdown()
        this.refusedCount = counts.refused
        this.refusedReason = counts.reason
      } catch {
        /* keep the last reading */
      }
    },

    lockTill() {
      if (this.settings?.enable_till_lock) this.locked = true
    },

    notify(message, isError = false) {
      this.toast = { message, isError }
      clearTimeout(this._toastTimer)
      this._toastTimer = setTimeout(() => (this.toast = null), 3200)
    },
  },
})
