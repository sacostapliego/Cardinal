import { Box, Image, SimpleGrid, Text } from '@chakra-ui/react'
import { COLORS, PHONE } from '../../styles/common'
import { resolveWishlistThumbnail } from '../../utils/wishlistIcons'
import { formatDueShort, formatItemCount, getDueUrgency } from '../../utils/wishlistUtils'

export interface PreviewWishlist {
  id: string
  name: string
  /** Set on friends' lists, where the title alone does not say whose it is. */
  ownerName?: string
  image?: string
  color?: string
  thumbnail_type?: 'icon' | 'image'
  thumbnail_icon?: string | null
  thumbnail_image?: string | null
  /** Loads the cover of a private list; see utils/imageUrls.ts. */
  thumbnail_token?: string | null
  due_date?: string | null
  created_at?: string
  itemCount?: number
}

interface WishlistPreviewCardProps {
  wishlist: PreviewWishlist
  onClick: () => void
}

/**
 * Phone cover card for a wishlist: a square cover with its details beneath, on
 * no surface of its own. Covers are cropped to a square when they are uploaded,
 * so filling the square loses nothing; see-through ones sit on the list's colour.
 */
export function WishlistPreviewCard({ wishlist, onClick }: WishlistPreviewCardProps) {
  const thumbnail = resolveWishlistThumbnail(wishlist)
  const due = formatDueShort(wishlist.due_date)

  return (
    <Box
      as="button"
      onClick={onClick}
      w="100%"
      minW={0}
      display="flex"
      flexDirection="column"
      justifyContent="flex-start"
      textAlign="left"
      cursor="pointer"
      transition="transform 0.15s ease-out"
      _active={{ transform: 'scale(0.97)' }}
      _motionReduce={{ transition: 'none', _active: { transform: 'none', opacity: 0.8 } }}
      css={{ WebkitTapHighlightColor: 'transparent' }}
    >
      <Box
        w="100%"
        aspectRatio={1}
        borderRadius="md"
        overflow="hidden"
        display="flex"
        alignItems="center"
        justifyContent="center"
        bg={wishlist.color || PHONE.surface}
      >
        {thumbnail.type === 'image' ? (
          <Image src={thumbnail.url} alt="" w="100%" h="100%" objectFit="cover" draggable={false} />
        ) : (
          <Box as={thumbnail.icon} boxSize="38%" color="white" />
        )}
      </Box>
      <Text color={COLORS.white} fontSize="1rem" fontWeight="medium" lineHeight="1.3" lineClamp={2} mt={2.5}>
        {wishlist.name}
      </Text>
      {wishlist.ownerName && (
        <Text color={PHONE.textSecondary} fontSize="0.875rem" mt={0.5} lineClamp={1}>
          {wishlist.ownerName}
        </Text>
      )}
      <Text color={PHONE.textSecondary} fontSize="0.8125rem" mt={0.5}>
        {wishlist.itemCount !== undefined && formatItemCount(wishlist.itemCount)}
        {wishlist.itemCount !== undefined && due && ' • '}
        {due && (
          <Text as="span" color={getDueUrgency(wishlist.due_date) === 'soon' ? PHONE.urgent : undefined}>
            {due}
          </Text>
        )}
      </Text>
    </Box>
  )
}

/** Two covers to a row, for pages of lists. */
export function WishlistPreviewGrid({
  wishlists,
  onOpen,
}: {
  wishlists: PreviewWishlist[]
  onOpen: (id: string) => void
}) {
  return (
    <SimpleGrid columns={2} columnGap={4} rowGap={6}>
      {wishlists.map((wishlist) => (
        <WishlistPreviewCard key={wishlist.id} wishlist={wishlist} onClick={() => onOpen(wishlist.id)} />
      ))}
    </SimpleGrid>
  )
}

export default WishlistPreviewCard
