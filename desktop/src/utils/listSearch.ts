import { daysUntil } from './wishlistUtils'

export type ListSort = 'soonest' | 'newest' | 'name'

interface SearchableList {
  name: string
  ownerName?: string
  due_date?: string | null
  created_at?: string
}

/** Lower case without accents, so "jose" finds "José". */
function plain(text: string): string {
  return text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()
}

/** Lists whose name or owner contains every word typed, in any order. */
export function searchLists<T extends SearchableList>(lists: T[], query: string): T[] {
  const words = plain(query).split(/\s+/).filter(Boolean)
  if (words.length === 0) return lists
  return lists.filter((list) => {
    const text = plain(`${list.name} ${list.ownerName ?? ''}`)
    return words.every((word) => text.includes(word))
  })
}

/**
 * A sorted copy, or the lists as they came when there is no sort. "Soonest" is
 * the date nearest today, so past lists run most recent first; undated go last.
 */
export function sortLists<T extends SearchableList>(lists: T[], sort: ListSort | null): T[] {
  if (!sort) return lists
  const distance = (list: T) => {
    const days = daysUntil(list.due_date)
    return days === null ? Number.MAX_SAFE_INTEGER : Math.abs(days)
  }
  return [...lists].sort((a, b) => {
    if (sort === 'name') return a.name.localeCompare(b.name, undefined, { sensitivity: 'base', numeric: true })
    if (sort === 'newest') return Date.parse(b.created_at ?? '1970-01-01') - Date.parse(a.created_at ?? '1970-01-01')
    return distance(a) - distance(b)
  })
}
