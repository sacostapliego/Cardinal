import storage from './storage'

/** Survives the page load that follows an expired login, so the next page can explain it. */
const EXPIRED_KEY = 'session_expired'

/** Pages that work signed out, so losing a login there should not send anyone away. */
function worksSignedOut(pathname: string): boolean {
  return /^\/(wishlist|profile)\/./.test(pathname) || pathname.startsWith('/auth')
}

export function signInUrl(): string {
  const { pathname, search } = window.location
  return `/auth/login?next=${encodeURIComponent(pathname + search)}`
}

/**
 * Forgets a login the server has refused and leaves for a page that fits: sign-in
 * for a private page, or the same page as a guest where that works.
 *
 * Always a full page load. The middleware and the home page read the login cookie on
 * the server, and the views keep the signed-in state they started with.
 *
 * @returns false if `refusedToken` is no longer the stored one, which means this
 *   was a late answer to an old request and the current login is fine.
 */
export async function endExpiredSession(refusedToken: string): Promise<boolean> {
  if ((await storage.getItem('auth_token')) !== refusedToken) return false

  await storage.removeItem('auth_token')
  await storage.removeItem('user_data')
  sessionStorage.setItem(EXPIRED_KEY, '1')

  if (worksSignedOut(window.location.pathname)) window.location.reload()
  else window.location.replace(signInUrl())
  return true
}

/** True once after a login expired, for showing the message a single time. */
export function takeExpiredNotice(): boolean {
  const expired = sessionStorage.getItem(EXPIRED_KEY) !== null
  sessionStorage.removeItem(EXPIRED_KEY)
  return expired
}
