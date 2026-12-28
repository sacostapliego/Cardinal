import type { WishlistItem } from '../types/types'

/**
 * What the item page needs to draw an item straight away.
 *
 * The wishlist page has already fetched every item on the list, so opening one
 * should not wait on the network again. The item page draws from here at once,
 * then fetches as before and replaces it - stale for a moment at most, and only
 * ever with data the server already gave this same viewer.
 */
export interface CachedItemView {
  item: WishlistItem
  wishlistColor: string
  wishlistInfo: { name: string; ownerName: string } | null
  isOwner: boolean
}

const MAX_ENTRIES = 500
const cache = new Map<string, CachedItemView>()

/**
 * Keyed by viewer too: the same item can look different to its owner (a blind
 * list hides claims) than to a friend, so one viewer's copy is never shown to
 * another after switching accounts in the same tab.
 */
const key = (viewerId: string | null | undefined, wishlistId: string, itemId: string) =>
  `${viewerId ?? 'guest'}|${wishlistId}|${itemId}`

export function readCachedItem(
  viewerId: string | null | undefined,
  wishlistId: string,
  itemId: string
): CachedItemView | undefined {
  return cache.get(key(viewerId, wishlistId, itemId))
}

export function writeCachedItem(
  viewerId: string | null | undefined,
  wishlistId: string,
  view: CachedItemView
): void {
  const k = key(viewerId, wishlistId, view.item.id)
  cache.delete(k) // re-insert so it counts as the newest
  cache.set(k, view)
  while (cache.size > MAX_ENTRIES) {
    const oldest = cache.keys().next().value
    if (oldest === undefined) break
    cache.delete(oldest)
  }
}

/** Store every item on a list the viewer has just loaded. */
export function primeItems(
  viewerId: string | null | undefined,
  wishlistId: string,
  items: WishlistItem[],
  context: Omit<CachedItemView, 'item'>
): void {
  for (const item of items) {
    writeCachedItem(viewerId, wishlistId, { ...context, item })
  }
}
