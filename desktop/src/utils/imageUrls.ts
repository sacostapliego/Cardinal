import { API_URL } from '../services/api'

/**
 * The API serves a private list's images only with the token it sent alongside
 * them, because an <img> tag cannot send the login header. Shared lists' images
 * load without it, so a missing token is fine there.
 */
const withQuery = (url: string, token?: string | null, size?: ImageSize) => {
  const query = new URLSearchParams()
  if (size) query.set('size', size)
  if (token) query.set('t', token)
  const text = query.toString()
  return text ? `${url}?${text}` : url
}

/** 'small' is up to 512px, for grids, rows and avatars. Leave it out for the full picture. */
type ImageSize = 'small'

type ItemWithImage = {
  id?: string
  image?: string | null
  image_token?: string | null
}

const itemPhotoUrl = (item: ItemWithImage, size?: ImageSize): string =>
  item.id && item.image ? withQuery(`${API_URL}wishlist/${item.id}/image`, item.image_token, size) : ''

/** The full photo, for the item page and the edit form. */
export const itemImageUrl = (item: ItemWithImage): string => itemPhotoUrl(item)

/** A small copy, for rows, grids and cards. */
export const itemSmallImageUrl = (item: ItemWithImage): string => itemPhotoUrl(item, 'small')

export const wishlistThumbnailUrl = (wishlist: {
  id?: string
  thumbnail_token?: string | null
}, size?: ImageSize): string =>
  wishlist.id ? withQuery(`${API_URL}wishlists/${wishlist.id}/thumbnail`, wishlist.thumbnail_token, size) : ''

/** Always the small one: nothing shows a profile picture larger than that. */
export const profileImageUrl = (userId: string): string =>
  withQuery(`${API_URL}users/${userId}/profile-image`, null, 'small')
