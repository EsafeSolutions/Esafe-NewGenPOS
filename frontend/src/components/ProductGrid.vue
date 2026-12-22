<!-- Copyright (c) 2026 Esafe (PVT) LTD
     SPDX-License-Identifier: AGPL-3.0-only
     "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md. -->
<template>
  <div ref="gridWrap" class="grid-wrap" @scroll.passive="loadNearEnd">
    <div v-if="catalog.loading && !catalog.items.length" class="grid skeleton-grid" role="status" :aria-label="t('Loading products')">
      <div v-for="n in 12" :key="n" class="skeleton-tile"><span /><i /><i /></div>
    </div>
    <div v-if="!session.settings.enable_speed_add && !visibleItems.length && !catalog.hasMore" class="grid-empty">
      {{ catalog.loading ? t('') : catalog.items.length ? t('No products in stock') : t('No products found') }}
    </div>
    <div v-else-if="!session.settings.enable_speed_add && !visibleItems.length" class="grid-empty">
      {{ catalog.loading ? t('') : t('No items to show on this page. Load more items to continue.') }}
    </div>
    <div v-else class="grid" :class="mode">
      <button v-if="session.settings.enable_speed_add" type="button" class="tile card btn btn-outline" :disabled="session.offline" @click="$emit('speed-add')"><Icon name="plus" /><strong>Speed add item</strong><small>Create and sell now</small></button>
      <article v-for="item in visibleItems.slice(0, rendered)" :key="item.item_code" class="tile card" :class="{ 'content-handoff': handoff }" @click="inspectCard($event, item)">
        <FavoriteHeart class="tile-favorite" :active="favorites.has(item.item_code)" :disabled="!favorites.ready" :label="t(favorites.has(item.item_code) ? 'Remove store favorite' : 'Add store favorite') + ': ' + item.item_name" @change="favorites.edit(item.item_code, $event, item)" />
        <button type="button" class="tile-main"
          @click="$emit('inspect', item)">
          <div v-if="mode !== 'list'" class="tile-img">
            <DisplayProductIcon :item="item" />
          </div>
          <div class="tile-copy">
            <strong>{{ item.item_name }}</strong>
            <small>{{ item.item_code }}<template v-if="item.stock_uom"> · {{ item.stock_uom }}</template></small>
            <p v-if="mode === 'detail' && item.description">{{ plainText(item.description) }}</p>
          </div>
        </button>
        <div class="tile-foot">
          <div><strong class="tile-price">{{ money(item.price) }}</strong>
            <small v-if="item.is_stock_item" class="tile-stock" :class="{ 'tile-stock--empty': displayedStock(item, session) <= 0 }"
              :title="showsTotalStock(item, session) ? t('{qty} at this register', { qty: item.actual_qty }) : undefined">
              {{ t(showsTotalStock(item, session) ? '{qty} total in stock' : '{qty} in stock', { qty: displayedStock(item, session) }) }}
            </small>
          </div>
          <button type="button" class="btn btn-icon tile-add" :title="t('Add {item} to cart', { item: item.item_name })"
            :aria-label="t('Add {item} to cart', { item: item.item_name })" @click.stop="$emit('select', item)">
            <Icon name="plus" />
          </button>
        </div>
      </article>
    </div>
    <button v-if="rendered < visibleItems.length || (!favoritesOnly && catalog.hasMore)" class="btn btn-outline load-more" :disabled="catalog.loading" @click="loadMore">
      {{ catalog.loading ? t('') : t('Load more items') }}
    </button>
  </div>
</template>

<script setup>
import ProcessingProgress from '../components/ProcessingProgress.vue'
import { computed, ref, watch } from 'vue'
import Icon from './Icon.vue'
import FavoriteHeart from './FavoriteHeart.vue'
import DisplayProductIcon from './DisplayProductIcon.vue'
import { useFavoritesStore } from '../stores/favorites'
import { useCatalogStore } from '../stores/catalog'
import { useSessionStore } from '../stores/session'
import { money, plainText } from '../format'
import { t } from '../i18n'
import { displayedStock, showsTotalStock } from '../itemStock'

const props = defineProps({ mode: { type: String, default: 'image' }, favoritesOnly: Boolean })
const emit = defineEmits(['select', 'inspect', 'speed-add'])
function inspectCard(event, item) {
  if (!event.target.closest('button,a,input,select,textarea')) emit('inspect', item)
}
const catalog = useCatalogStore()
const session = useSessionStore()
const favorites = useFavoritesStore()

const handoff = ref(false)
watch(() => catalog.loading, (loading, wasLoading) => { if (wasLoading && !loading) handoff.value = true })
const batch = computed(() => props.mode === 'detail' ? 12 : 60)
const rendered = ref(batch.value)
const gridWrap = ref(null)
watch(() => session.settings.enable_item_stock_totals, () => { catalog.signalChange() })
watch(() => [props.mode, props.favoritesOnly, catalog.search, catalog.brand, catalog.itemGroup, session.posProfile], () => {
  rendered.value = batch.value
  if (gridWrap.value) gridWrap.value.scrollTop = 0
})

const visibleItems = computed(() => {
  const items = props.favoritesOnly
    ? Object.values(favorites.data.items || {}).filter(item => favorites.has(item.item_code)).map(item => catalog.items.find(row => row.item_code === item.item_code) || item)
      .filter(item => !catalog.search || [item.item_code, item.item_name].some(value => String(value).toLowerCase().includes(catalog.search.toLowerCase())))
      .filter(item => !catalog.brand || item.brand === catalog.brand)
      .filter(item => !catalog.itemGroup || (session.itemGroupMembers?.[catalog.itemGroup] || [catalog.itemGroup]).includes(item.item_group))
    : catalog.items
  return session.settings?.show_out_of_stock ? items : items.filter(item => !item.is_stock_item || item.actual_qty > 0)
})

function loadMore() {
  if (rendered.value < visibleItems.value.length) rendered.value += batch.value
  else if (!props.favoritesOnly && catalog.hasMore && !catalog.loading) {
    catalog.fetch(true).catch((error) => session.notify(error.message, true))
  }
}
function loadNearEnd(event) {
  const { scrollHeight, clientHeight, scrollTop } = event.currentTarget
  if (scrollHeight - clientHeight - scrollTop < 180) loadMore()
}
</script>

<style scoped>
.grid-wrap { flex: 1; overflow-y: auto; margin-top: 6px; padding: 3px 4px 12px; }
.grid { display: grid; gap: 10px; grid-template-columns: repeat(auto-fill, minmax(min(150px, 100%), 1fr)); }
.grid.list, .grid.detail { grid-template-columns: minmax(0, 1fr); }
.tile { position: relative; display: flex; flex-direction: column; min-width: 0; overflow: hidden; }
.tile-favorite { position: absolute; top: 8px; inset-inline-end: 8px; z-index: 2; }
.list .tile-favorite,.detail .tile-favorite { position: static; align-self: center; margin-inline-start: 8px; flex: none; }
@media (hover: hover) and (pointer: fine) {
  .tile:hover { border-color: var(--brand-soft); }
}
.tile-main { display: flex; flex-direction: column; flex: 1; width: 100%; min-width: 0; padding: 0; text-align: start; background: transparent; color: inherit; border: 0; }
.tile-main:hover strong { color: var(--brand-dark); }
.tile-main:focus-visible { outline: 2px solid var(--brand); outline-offset: -2px; }
.tile-img { display: grid; place-items: center; height: 84px; width: 100%; background: var(--surface-2); color: var(--text-muted); }
.tile-img img { width: 100%; height: 100%; object-fit: cover; }
.tile-copy { display: grid; gap: 3px; padding: 9px 10px; overflow-wrap: anywhere; }
.tile-copy small { display: block; color: var(--text-muted); }
.tile-main--photo { position: relative; min-height: 140px; }
.tile-main--photo .tile-img { position: absolute; inset: 0; height: auto; }
.tile-main--photo .tile-img img { position: absolute; inset: 0; }
.tile-main--photo .tile-copy {
  position: relative;
  align-self: stretch;
  margin-top: auto;
  background: var(--card-bg);
  background: color-mix(in srgb, var(--card-bg) 84%, transparent);
}
.tile-main--photo .tile-copy small { color: var(--text); }
.tile-copy p { margin: 4px 0 0; white-space: pre-wrap; line-height: 1.5; }
.tile-foot { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 6px 8px; }
.tile-price { color: var(--catalog-price); }
.tile-stock { display: block; color: var(--catalog-stock); }
.tile-stock--empty { color: var(--catalog-stock-empty); }
.tile-add {
  color: var(--card-bg);
  background: var(--brand-dark);
  box-shadow: var(--shadow-brand);
}
.tile-add:hover { background: color-mix(in srgb, var(--brand-dark) 90%, black); }
.tile-add:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
.list .tile, .detail .tile { flex-direction: row; }
.list .tile-foot, .detail .tile-foot { gap: 12px; }
.detail .tile-main { display: grid; grid-template-columns: minmax(60px, 23%) minmax(0, 1fr); align-items: start; }
.detail .tile-img { height: 100%; min-height: 90px; }
.detail .tile-img img { height: 90px; object-fit: contain; }
.grid-empty { padding: 60px 12px; text-align: center; color: var(--text-muted); }
.load-more { display: block; margin: 12px auto 20px; }
@media (max-width: 560px) {
  .grid.image { grid-template-columns: repeat(auto-fill, minmax(min(144px, 100%), 1fr)); }
  .detail .tile { flex-direction: column; }
  .detail .tile-foot { border-top: 1px solid var(--border); }
}
</style>
