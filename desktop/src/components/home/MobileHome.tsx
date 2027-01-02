import { useState, type ReactNode } from 'react'
import { Box, Text, VStack } from '@chakra-ui/react'
import { LuGift } from 'react-icons/lu'
import { COLORS, PHONE } from '../../styles/common'
import { itemSmallImageUrl } from '../../utils/imageUrls'
import { formatDueShort, formatItemCount } from '../../utils/wishlistUtils'
import { EmptyState } from '../common/EmptyState'
import { ItemImage } from '../common/ItemImage'
import { PlainRow } from '../common/PlainRow'
import { SectionHeader } from '../common/SectionHeader'
import { SnapCarouselRow } from '../common/SnapCarouselRow'
import { WishlistPreviewCard, type PreviewWishlist } from '../common/WishlistPreviewCard'
import type { ClaimedItem } from '../items/ClaimedItemCard'
import { CreateWishlistModal } from '../wishlists/CreateWishlistModal'
import { MobileUpNext } from './MobileUpNext'
import type { UpNextHeroProps } from './UpNextHero'

/** Claimed gifts shown before the rest are left to "Show all". */
const MAX_CLAIMED = 3

interface MobileHomeProps {
  upNext: UpNextHeroProps['group'] | null
  ownListTitles: string[]
  /** Claimed gifts to show: due soon, nearest first, then those with no date. */
  claimedSoon: ClaimedItem[]
  /** Every claimed gift still ahead, including the ones too far off to show. */
  claimedTotal: number
  ownLists: PreviewWishlist[]
  /** Said in place of the row when all of your lists are inactive. Left out when you have none. */
  ownListsMessage?: string
  friendsLists: PreviewWishlist[]
  onNavigate: (href: string) => void
}

function Note({ children }: { children: ReactNode }) {
  return <Text color={PHONE.textSecondary} fontSize="0.9375rem">{children}</Text>
}

function CoverRow({ lists, onOpen }: { lists: PreviewWishlist[]; onOpen: (id: string) => void }) {
  return (
    <SnapCarouselRow inset={{ base: '1rem', md: '1rem' }} gap={{ base: 4, md: 4 }} hideArrows contentKey={lists.length}>
      {lists.map((list) => (
        <Box key={list.id} w="10rem" flexShrink={0}>
          <WishlistPreviewCard wishlist={list} onClick={() => onOpen(list.id)} />
        </Box>
      ))}
    </SnapCarouselRow>
  )
}

function ClaimedRow({ item, onOpen }: { item: ClaimedItem; onOpen: () => void }) {
  const imageUrl = itemSmallImageUrl(item)
  return (
    <PlainRow
      leading={
        <Box
          boxSize="3.5rem"
          flexShrink={0}
          borderRadius="md"
          overflow="hidden"
          display="flex"
          alignItems="center"
          justifyContent="center"
          bg={item.color || COLORS.itemTileGray}
        >
          {imageUrl
            ? <ItemImage src={imageUrl} alt="" fit={item.image_fit} p={1} />
            : <Box as={LuGift} boxSize="1.5rem" color="white" />}
        </Box>
      }
      title={item.name}
      subtitle={[`For ${item.owner_name}`, formatDueShort(item.wishlist_due_date)].filter(Boolean).join(' • ')}
      onClick={onOpen}
    />
  )
}

/**
 * Phone home page, below the greeting. Whatever needs doing comes first; the
 * claimed section drops to the bottom when nothing in it is due soon.
 * See design/design.md, section 4.
 */
export function MobileHome({
  upNext,
  ownListTitles,
  claimedSoon,
  claimedTotal,
  ownLists,
  ownListsMessage,
  friendsLists,
  onNavigate,
}: MobileHomeProps) {
  const [isCreateOpen, setIsCreateOpen] = useState(false)
  const openList = (id: string) => onNavigate(`/wishlist/${id}`)
  const shown = claimedSoon.slice(0, MAX_CLAIMED)
  const unshown = claimedTotal - shown.length
  // Sorted dated first, so the first one says whether anything is due soon
  const isClaimedDue = Boolean(shown[0]?.wishlist_due_date)

  const claimed = (
    <Box px={4}>
      <SectionHeader title="Items Claimed" onShowAll={() => onNavigate('/items/claimed')} />
      {shown.length > 0 ? (
        <>
          <Box>
            {shown.map((item) => (
              <ClaimedRow
                key={item.id}
                item={item}
                onOpen={() => onNavigate(`/wishlist/${item.wishlist_id}/${item.id}`)}
              />
            ))}
          </Box>
          {unshown > 0 && <Note>+{unshown} more claimed</Note>}
        </>
      ) : (
        <Note>
          {claimedTotal > 0
            ? `Nothing due soon. ${formatItemCount(claimedTotal)} claimed for later dates.`
            : 'Gifts you claim from friends’ lists show up here.'}
        </Note>
      )}
    </Box>
  )

  return (
    <VStack display={{ base: 'flex', md: 'none' }} align="stretch" gap={8} pt={3} pb={6}>
      {upNext && <MobileUpNext group={upNext} ownListTitles={ownListTitles} onOpenList={openList} />}

      {isClaimedDue && claimed}

      <Box>
        <Box px={4}>
          <SectionHeader title="Your Lists" onShowAll={() => onNavigate('/wishlists/mine')} />
        </Box>
        {ownLists.length > 0 ? (
          <CoverRow lists={ownLists} onOpen={openList} />
        ) : ownListsMessage ? (
          <Box px={4}><Note>{ownListsMessage}</Note></Box>
        ) : (
          <EmptyState
            title="No wishlists yet"
            message="Make one for a birthday, a holiday, or things you just want."
            action={{ label: 'Create wishlist', onClick: () => setIsCreateOpen(true) }}
          />
        )}
      </Box>

      {friendsLists.length > 0 && (
        <Box>
          <Box px={4}>
            <SectionHeader title="Friends' Lists" onShowAll={() => onNavigate('/wishlists/friends')} />
          </Box>
          <CoverRow lists={friendsLists} onOpen={openList} />
        </Box>
      )}

      {!isClaimedDue && claimed}

      <CreateWishlistModal isOpen={isCreateOpen} onClose={() => setIsCreateOpen(false)} />
    </VStack>
  )
}

export default MobileHome
