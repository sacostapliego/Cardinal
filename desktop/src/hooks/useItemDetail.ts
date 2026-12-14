import { useState, useEffect, useCallback, useRef } from 'react'
import { readCachedItem, writeCachedItem } from '../utils/itemCache'
import { wishlistAPI } from '../services/wishlist'
import { COLORS } from '../styles/common'
import type { WishlistItem, ApiError } from '../types/types'

interface WishlistInfo {
  name: string
  ownerName: string
}

export const useItemDetail = (
  itemId: string | undefined,
  wishlistId: string | undefined,
  /** The signed-in user's id, so a cached copy is only ever shown to whoever fetched it. */
  viewerId?: string | null
) => {
  const [item, setItem] = useState<WishlistItem | null>(null)
  const [wishlistColor, setWishlistColor] = useState<string>('')
  const [wishlistInfo, setWishlistInfo] = useState<WishlistInfo | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [isOwner, setIsOwner] = useState(false)
  /** The id of the item currently on screen, so a refetch can keep it there. */
  const shownItemId = useRef<string | null>(null)

  const fetchData = useCallback(async () => {
    if (!itemId || !wishlistId) {
      setError('Item ID or Wishlist ID is missing.')
      setIsLoading(false)
      setItem(null)
      setWishlistColor('')
      setWishlistInfo(null)
      return
    }

    setError(null)

    // Draw straight away from what the list page (or an earlier visit) already
    // fetched, then refresh below without blanking the page. A refetch of the
    // item already on screen - after a claim, say - keeps it there too.
    const cached = readCachedItem(viewerId, wishlistId, itemId)
    if (cached) {
      setItem(cached.item)
      setWishlistColor(cached.wishlistColor)
      setWishlistInfo(cached.wishlistInfo)
      setIsOwner(cached.isOwner)
      setIsLoading(false)
    } else if (shownItemId.current !== itemId) {
      setIsLoading(true)
      setItem(null)
      setWishlistColor('')
      setWishlistInfo(null)
    }

    // One request, signed in or not: the server works out whether this viewer
    // owns the list and answers with the item and the little the page shows of
    // its list. See design/backend/improving-performance.md.
    try {
      const view = await wishlistAPI.getItemView(itemId, wishlistId)
      setItem(view.item)
      setIsOwner(view.is_owner)
      setWishlistColor(view.wishlist_color ?? COLORS.cardGray)
      // The owner's own page does not label the list or its owner
      setWishlistInfo(
        view.is_owner ? null : { name: view.wishlist_title || 'Wishlist', ownerName: view.owner_name || 'Unknown' }
      )
    } catch (err) {
      console.error('Failed to fetch item details:', err)
      const error = err as unknown as ApiError
      // A private list answers exactly like a missing item, so a stranger cannot
      // tell the two apart; the message covers both.
      setError(
        error?.response?.status === 404
          ? 'This item was not found, or its list is private.'
          : 'Failed to load item details.'
      )
    } finally {
      setIsLoading(false)
    }
  }, [itemId, wishlistId, viewerId])

  useEffect(() => {
    fetchData()
  }, [fetchData])

  // Remember what was fetched, for the next visit and for a quiet refetch
  useEffect(() => {
    shownItemId.current = item?.id ?? null
    if (!item || isLoading || !wishlistId || !wishlistColor) return
    writeCachedItem(viewerId, wishlistId, { item, wishlistColor, wishlistInfo, isOwner })
  }, [item, isLoading, wishlistId, wishlistColor, wishlistInfo, isOwner, viewerId])

  return { 
    item, 
    wishlistColor, 
    wishlistInfo, 
    isLoading, 
    error, 
    isOwner, 
    refetchItemData: fetchData
  }
}