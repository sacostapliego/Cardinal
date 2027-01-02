import { useState } from 'react'
import { Box, Button, Heading, HStack, SimpleGrid } from '@chakra-ui/react'
import { LuPlus } from 'react-icons/lu'
import { COLORS, PHONE } from '../../styles/common'
import { useBackNavigation } from '../../hooks/useBackNavigation'
import { EmptyState } from '../common/EmptyState'
import { SectionHeader } from '../common/SectionHeader'
import { WishlistPreviewGrid, type PreviewWishlist } from '../common/WishlistPreviewCard'
import { Sk } from '../home/HomeSkeleton'
import { searchLists, sortLists, type ListSort } from '../../utils/listSearch'
import { ListSearch } from './ListSearch'
import { CreateWishlistModal } from './CreateWishlistModal'

type ListsType = 'friends' | 'mine'

/**
 * The Lists tab covers both pages, so it gets a switch between them. Swapping
 * replaces rather than pushes — flipping back and forth should not pile up
 * entries for the back button to wade through.
 */
function ListSwitch({ type }: { type: ListsType }) {
  const { replace } = useBackNavigation(null)

  const options = [
    { value: 'mine', label: 'Mine', href: '/wishlists/mine' },
    { value: 'friends', label: "Friends'", href: '/wishlists/friends' },
  ] as const

  return (
    <HStack gap={0} p={1} mt={4} bg={PHONE.surface} borderRadius="md">
      {options.map((option) => {
        const isSelected = option.value === type
        return (
          <Button
            key={option.value}
            flex="1"
            h="2.5rem"
            borderRadius="sm"
            bg={isSelected ? PHONE.surfacePressed : 'transparent'}
            color={isSelected ? COLORS.white : PHONE.textSecondary}
            fontWeight={isSelected ? 'semibold' : 'medium'}
            aria-pressed={isSelected}
            onClick={() => !isSelected && replace(option.href)}
          >
            {option.label}
          </Button>
        )
      })}
    </HStack>
  )
}

interface MobileListsPageProps {
  type: ListsType
  loading: boolean
  active: PreviewWishlist[]
  inactive: PreviewWishlist[]
  onOpenList: (id: string) => void
}

/**
 * Phone version of the lists pages. The title and switch stay put while a page
 * loads, so moving between Mine and Friends' only changes the covers.
 */
export function MobileListsPage({ type, loading, active, inactive, onOpenList }: MobileListsPageProps) {
  const [isCreateOpen, setIsCreateOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<ListSort | null>(null)

  const isEmpty = !loading && active.length + inactive.length === 0
  const shownActive = sortLists(searchLists(active, query), sort)
  const shownInactive = sortLists(searchLists(inactive, query), sort)

  return (
    <Box display={{ base: 'block', md: 'none' }} p={4} pb={6}>
      {/* As tall as the button on both pages, so the switch does not move between them */}
      <HStack justify="space-between" minH="2.75rem">
        <Heading size="3xl" color={COLORS.white}>Wishlists</Heading>
        {type === 'mine' && (
          // The negative margin lines the label up with the covers' right edge
          <Button
            bg="transparent"
            color={COLORS.white}
            size="sm"
            h="2.75rem"
            mr={-3}
            onClick={() => setIsCreateOpen(true)}
          >
            <LuPlus />
            New List
          </Button>
        )}
      </HStack>
      <ListSwitch type={type} />

      {/* Kept while loading, so the covers do not jump down when they arrive */}
      {!isEmpty && (
        <Box mt={3}>
          <ListSearch
            query={query}
            onQueryChange={setQuery}
            placeholder={type === 'mine' ? 'Search lists' : 'Search lists or friends'}
            sort={sort}
            onSortChange={setSort}
          />
        </Box>
      )}

      <Box mt={3}>
        {loading ? (
          <SimpleGrid columns={2} columnGap={4} rowGap={6} aria-busy="true" aria-label="Loading wishlists">
            {[0, 1, 2, 3].map((n) => (
              <Box key={n}>
                <Box aspectRatio={1}><Sk w="100%" h="100%" rounded="md" /></Box>
                <Box mt={3}><Sk w="75%" h="1rem" /></Box>
                <Box mt={2}><Sk w="45%" h="0.75rem" /></Box>
              </Box>
            ))}
          </SimpleGrid>
        ) : isEmpty ? (
          type === 'mine' ? (
            <EmptyState
              title="No wishlists yet"
              message="Make one for a birthday, a holiday, or things you just want."
              action={{ label: 'Create wishlist', onClick: () => setIsCreateOpen(true) }}
            />
          ) : (
            <EmptyState
              title="No friends' lists yet"
              message="Open a list a friend shares with you and save it to keep it here."
            />
          )
        ) : shownActive.length + shownInactive.length === 0 ? (
          <EmptyState
            title="No lists found"
            message={`Nothing matches “${query.trim()}”.`}
            action={{ label: 'Clear search', onClick: () => setQuery('') }}
          />
        ) : (
          <>
            <WishlistPreviewGrid wishlists={shownActive} onOpen={onOpenList} />
            {shownInactive.length > 0 && (
              <Box mt={shownActive.length > 0 ? 8 : 0}>
                <SectionHeader title="Inactive" />
                <WishlistPreviewGrid wishlists={shownInactive} onOpen={onOpenList} />
              </Box>
            )}
          </>
        )}
      </Box>

      <CreateWishlistModal isOpen={isCreateOpen} onClose={() => setIsCreateOpen(false)} />
    </Box>
  )
}

export default MobileListsPage
