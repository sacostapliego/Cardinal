import { API_URL } from '../services/api'

/**
 * The API serves a private list's images only with the token it sent alongside
 * them, because an <img> tag cannot send the login header. Shared lists' images
 * load without it, so a missing token is fine there.
 */
const withToken = (url: string, token?: string | null) =>
  token ? `${url}?t=${encodeURIComponent(token)}` : url

type ItemWithImage = {
  id?: string
  image?: string | null
  image_token?: string | null
}

/** The full photo, for the item page and the edit form. */
export const itemImageUrl = (item: ItemWithImage): string =>
  item.id && item.image ? withToken(`${API_URL}wishlist/${item.id}/image`, item.image_token) : ''

/**
 * A small copy (512px at most), for rows, grids and cards. Photos uploaded
 * before small copies existed get the full photo from the same URL until one is
 * made, so this is always safe to use.
 */
export const itemSmallImageUrl = (item: ItemWithImage): string => {
  const url = itemImageUrl(item)
  return url ? `${url}${url.includes('?') ? '&' : '?'}size=small` : ''
}

export const wishlistThumbnailUrl = (wishlist: {
  id?: string
  thumbnail_token?: string | null
}): string =>
  wishlist.id ? withToken(`${API_URL}wishlists/${wishlist.id}/thumbnail`, wishlist.thumbnail_token) : ''
