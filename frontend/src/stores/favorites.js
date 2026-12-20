import { defineStore } from 'pinia'
import { call, OfflineError } from '../api'
import { kvGet, kvUpdate, newId } from '../offline'
import { useSessionStore } from './session'
import { applyStockLevel } from '../itemStock'

const empty = () => ({ states: {}, pending: {}, conflicts: {}, items: {}, failures: {} })
export const useFavoritesStore = defineStore('favorites', {
  state: () => ({ key: '', profile: '', data: empty(), busy: false, error: '', ready: false, catalogEpoch: 0 }),
  getters: {
    has: state => code => state.data.pending[code]?.active ?? !!state.data.states[code]?.active,
    conflicts: state => Object.entries(state.data.conflicts),
    pendingCount: state => Object.keys(state.data.pending).length,
  },
  actions: {
    applyCatalog(action, payload) {
      if (!this.key || !['applyStock', 'applyStockDelta', 'applyLiveUpdate'].includes(action)) return
      this.catalogEpoch++
      const key = this.key
      const update = next => {
        next ||= empty()
        for (const item of Object.values(next.items || {})) {
          if (action === 'applyStock' && item.item_code in (payload || {})) applyStockLevel(item, payload[item.item_code])
          if (action === 'applyStockDelta' && item.is_stock_item) {
            const delta = (payload || []).filter(line => line.item_code === item.item_code).reduce((sum, line) => sum + (Number(line.qty) || 0), 0)
            if (delta) applyStockLevel(item, (Number(item.actual_qty) || 0) - delta)
          }
          if (action === 'applyLiveUpdate') {
            if (payload?.removed?.includes(item.item_code)) delete next.items[item.item_code]
            else { const row = payload?.items?.find(row => row.item_code === item.item_code); if (row) Object.assign(item, row) }
          }
        }
        return next
      }
      update(this.data)
      kvUpdate(key, update).catch(error => { if (this.key === key) this.error = error.message })
    },
    async open() {
      const session = useSessionStore()
      const key = 'outlet-favorites:' + JSON.stringify([location.host, session.user, session.myOutlet?.outlet || session.posProfile])
      if (key !== this.key) {
        this.key = key; this.profile = session.posProfile; this.data = empty(); this.ready = false
      }
      this.profile = session.posProfile
      const saved = await kvGet(key)
      if (this.key !== key) return
      this.data = saved || empty(); this.ready = true
      if (!session.offline) await this.sync()
    },
    async edit(code, active, item = null) {
      const key = this.key
      if (!key || !this.ready) return
      try {
        const data = await kvUpdate(key, previous => {
          const next = previous || empty()
          next.pending[code] = { active: !!active, revision: next.pending[code]?.revision ?? next.states[code]?.revision ?? 0, id: newId() }
          if (item) { next.items ||= {}; next.items[code] = JSON.parse(JSON.stringify(item)) }
          delete next.conflicts[code]
          if (next.failures) delete next.failures[code]
          return next
        })
        if (key !== this.key) return
        this.data = data; this.error = ''
        if (!useSessionStore().offline) await this.sync()
      } catch (error) { this.error = error.message }
    },
    async resolve(code, apply) {
      const key = this.key
      try {
        const data = await kvUpdate(key, previous => {
          const next = previous || empty(), pending = next.pending[code]
          if (!next.conflicts[code]) return next
          if (apply && pending) next.pending[code] = { ...pending, revision: next.states[code]?.revision || 0, id: newId() }
          else delete next.pending[code]
          delete next.conflicts[code]
          return next
        })
        if (this.key !== key) return
        this.data = data
        if (!useSessionStore().offline) await this.sync()
      } catch (error) { this.error = error.message }
    },
    async discard(code) {
      const key = this.key
      try {
        const data = await kvUpdate(key, previous => {
          const next = previous || empty()
          delete next.pending[code]; delete next.conflicts[code]
          if (next.failures) delete next.failures[code]
          return next
        })
        if (this.key === key) this.data = data
      } catch (error) { this.error = error.message }
    },
    async sync() {
      if (this.busy || !this.key || useSessionStore().offline) return
      const key = this.key, profile = this.profile, catalogEpoch = this.catalogEpoch
      this.busy = true
      try {
        const result = await call('esafepos.api.favorites.get_favorites', { pos_profile: profile }, { progress: false })
        if (this.key !== key) return
        this.data = await kvUpdate(key, previous => {
          const next = previous || empty()
          next.states = Object.fromEntries(result.states.map(row => [row.item_code, row]))
          return next
        })
        for (const [code, pending] of Object.entries(this.data.pending)) {
          if (this.key !== key) return
          if (this.data.conflicts[code]) continue
          let response
          try {
            response = await call('esafepos.api.favorites.set_favorite', {
              pos_profile: profile, item_code: code, active: pending.active ? 1 : 0, expected_revision: pending.revision,
            }, { progress: false })
          } catch (error) {
            if (error instanceof OfflineError) throw error
            const data = await kvUpdate(key, previous => {
              const next = previous || empty(); next.failures ||= {}
              if (next.pending[code]?.id === pending.id) next.failures[code] = error.message
              return next
            })
            if (this.key !== key) return
            this.data = data
            continue
          }
          const data = await kvUpdate(key, previous => {
            const next = previous || empty()
            next.states[code] = response.state
            if (next.pending[code]?.id === pending.id) {
              if (response.conflict) next.conflicts[code] = true
              else { delete next.pending[code]; delete next.conflicts[code] }
              if (next.failures) delete next.failures[code]
            } else if (!response.conflict && next.pending[code]) {
              // A second local edit was made while the first request was in flight.
              next.pending[code].revision = response.state.revision
            }
            return next
          })
          if (this.key !== key) return
          this.data = data
        }
        const codes = [...new Set([...Object.keys(this.data.states), ...Object.keys(this.data.pending)])].filter(code => this.has(code))
        const items = {}
        for (let start = 0; start < codes.length; start += 500) {
          const catalog = await call('esafepos.api.favorites.get_favorite_items', { pos_profile: profile, item_codes: codes.slice(start, start + 500) }, { progress: false })
          for (const item of catalog.items) items[item.item_code] = item
        }
        const data = await kvUpdate(key, previous => {
          const next = previous || empty()
          // A sale/return or live update made after this request started wins.
          const merged = { ...(catalogEpoch === this.catalogEpoch ? items : next.items || {}) }
          // An edit made during hydration still needs its cached product offline.
          for (const code of Object.keys(next.pending)) if (!merged[code] && next.items?.[code]) merged[code] = next.items[code]
          return { ...next, items: merged }
        })
        if (this.key !== key) return
        this.data = data
        this.error = ''
      } catch (error) {
        if (key === this.key) this.error = error instanceof OfflineError ? '' : error.message
      } finally { this.busy = false }
    },
  },
})
