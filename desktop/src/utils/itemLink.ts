/**
 * The address an item's link should open.
 *
 * People type 'amazon.com/thing' by hand and it is stored as typed. Without a
 * scheme the browser treats that as a page on this site, so add one. Anything
 * that is not already http(s) gets the prefix, which also keeps the likes of
 * javascript: from ever being a usable href.
 */
export function itemLinkHref(url: string): string {
  const trimmed = url.trim()
  return /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed.replace(/^\/+/, '')}`
}
