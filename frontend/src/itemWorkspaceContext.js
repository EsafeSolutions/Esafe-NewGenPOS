// Shared item tools can run without bootstrapping a till or its offline queue.
import { inject } from 'vue'
import { useSessionStore as posSession } from './stores/session'
import { useCatalogStore as posCatalog } from './stores/catalog'
import { useCartStore as posCart } from './stores/cart'
export const ITEM_WORKSPACE = Symbol('item-workspace')
export const useSessionStore = () => inject(ITEM_WORKSPACE, null)?.session || posSession()
export const useCatalogStore = () => inject(ITEM_WORKSPACE, null)?.catalog || posCatalog()
export const useCartStore = () => inject(ITEM_WORKSPACE, null)?.cart || posCart()
