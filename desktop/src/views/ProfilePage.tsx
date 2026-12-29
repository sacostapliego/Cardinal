'use client'

import { Avatar, Box, VStack, Heading, Text, IconButton, HStack, Button } from '@chakra-ui/react'
import { useRouter } from 'next/navigation'
import { LuSettings } from 'react-icons/lu'
import { BackButton } from '../components/common/BackButton'
import { useEffect, useState } from 'react'
import { COLORS } from '../styles/common'
import { useAuth } from '../context/AuthContext'
import { profileImageUrl } from '../utils/imageUrls'
import { SizeCards } from '../components/profile/SizeCards'
import userAPI, { type PublicUserDetailsResponse } from '../services/user'
import { friendsAPI, type FriendWishlistResponse } from '../services/friends'
import { ProfileSkeleton } from '../components/profile/ProfileSkeleton'
import { WishlistCarousel } from '../components/home/WishlistCarousel'
import { SectionHeader } from '../components/common/SectionHeader'
import { WishlistPreviewGrid } from '../components/common/WishlistPreviewCard'
import { EditSizesModal } from '../components/modals/EditSizesModal'

interface WishlistDisplayItem {
  id: string
  name: string
  image?: string
  color?: string
  thumbnail_type?: 'icon' | 'image'
  thumbnail_icon?: string | null
  thumbnail_image?: string | null
  due_date?: string | null
  itemCount?: number
}

interface ProfilePageProps {
  userId?: string
}

function ProfilePage({ userId }: ProfilePageProps) {
  const router = useRouter()
  const { user, refreshUser, isLoggedIn } = useAuth()
  const [publicUser, setPublicUser] = useState<PublicUserDetailsResponse | null>(null)
  const [friendWishlists, setFriendWishlists] = useState<WishlistDisplayItem[]>([])
  const [loading, setLoading] = useState(false)
  const [isEditSizesOpen, setIsEditSizesOpen] = useState(false)
  const [notFound, setNotFound] = useState(false)
  
  const isSelf = isLoggedIn && (!userId || userId === user?.id)
  // A guest who opened a profile link has no friends list to return to
  const backFallback = isLoggedIn ? '/friends' : null
  
  useEffect(() => {
    if (isSelf) {
      refreshUser()
    } else if (userId) {
      loadPublicUser(userId)
      if (isLoggedIn) {
        loadFriendWishlists(userId)
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId, isSelf, isLoggedIn])
  
  useEffect(() => {
    if (!loading && !isLoggedIn && !userId) {
      router.replace('/auth/login')
    }
  }, [loading, isLoggedIn, userId, router])

  const loadFriendWishlists = async (ownerId: string) => {
    try {
      const allWishlists = await friendsAPI.getFriendsWishlists()
      
      const ownerWishlists = allWishlists.filter((w: FriendWishlistResponse) => 
        w.owner_id === ownerId
      )
      
      const transformed: WishlistDisplayItem[] = ownerWishlists.map((w: FriendWishlistResponse) => ({
        id: w.id,
        name: w.title,
        image: w.image,
        color: w.color,
        thumbnail_type: w.thumbnail_type,
        thumbnail_icon: w.thumbnail_icon,
        thumbnail_image: w.thumbnail_image,
        due_date: w.due_date,
        itemCount: w.item_count,
      }))
      
      setFriendWishlists(transformed)
    } catch (error) {
      console.error('Error loading friend wishlists:', error)
    }
  }

  const loadPublicUser = async (id: string) => {
    try {
      setLoading(true)
      setNotFound(false)
      const userData = await userAPI.getPublicUserDetails(id)
      setPublicUser(userData)
    } catch (error) {
      console.error('Error loading user profile:', error)
      // Stay put and say so: stepping back from inside a fetch can leave the
      // site when the profile was opened from a link.
      setNotFound(true)
    } finally {
      setLoading(false)
    }
  }

  const handleSizesUpdated = async () => {
    await refreshUser()
  }

  if (!isLoggedIn && !userId) {
    return null
  }

  if (!isSelf && notFound) {
    return (
      <Box h={{ base: '60vh', md: 'calc(100vh - 32px)' }} w="100%" display="flex" flexDirection="column">
        <Box px={{ base: 4, md: 8 }} py={4}>
          <BackButton fallback={backFallback} />
        </Box>
        <Box flex="1" display="flex" alignItems="center" justifyContent="center">
          <Text color={COLORS.text.secondary}>This profile could not be found.</Text>
        </Box>
      </Box>
    )
  }

  if (loading || (!isSelf && !publicUser)) {
    return (
      <>
        <ProfileSkeleton />
        <Box h="calc(100vh - 32px)" w="100%" display={{ base: 'none', md: 'flex' }} alignItems="center" justifyContent="center">
          <Text color="white">Loading...</Text>
        </Box>
      </>
    )
  }

  const target = isSelf ? user : publicUser
  
  if (!target) {
    return (
      <Box h="calc(100vh - 32px)" w="100%" display="flex" alignItems="center" justifyContent="center">
        <Text color="white">Loading...</Text>
      </Box>
    )
  }

  const displayName = target.name || target.username

  const sizeValues = {
    shoe_size: target.shoe_size ?? undefined,
    shirt_size: target.shirt_size ?? undefined,
    pants_size: target.pants_size ?? undefined,
    hat_size: target.hat_size ?? undefined,
    ring_size: target.ring_size ?? undefined,
    dress_size: target.dress_size ?? undefined,
    jacket_size: target.jacket_size ?? undefined,
  }

  const hasSizes = Object.values(sizeValues).some(value => value)

  return (
    <Box
      /*
        Desktop only: a fixed-height pane that scrolls inside the layout.
        On a phone this has to be auto — ResponsiveLayout is already a scroll
        container, and a second one nested inside it traps the scroll and hides
        content behind the bottom nav. Letting the page grow lets the layout's
        own bottom margin clear the nav.
      */
      h={{ base: "auto", md: "calc(100vh - 32px)" }}
      w="100%"
      overflowY={{ base: "visible", md: "auto" }}
      bg={COLORS.background}
    >
      {/* Header - scrolls away on a phone, as on the wishlist page */}
      <Box
        bg={COLORS.background}
        px={{ base: 4, md: 8 }}
        pt={{ base: 1, md: 4 }}
        pb={{ base: 0, md: 4 }}
        position={{ base: 'static', md: 'sticky' }}
        top={0}
        zIndex={10}
      >
        <HStack>
          {/* Your own profile is the "You" tab on a phone; a friend's is a step from Friends */}
          {isSelf ? <BackButton fallback="/" isMobileTab /> : <BackButton fallback={backFallback} />}
          {/* Spacer, so the right-hand button stays right when there is no back arrow */}
          <Box flex="1" />

          {isSelf && (
            <IconButton
              aria-label="Settings"
              variant="ghost"
              onClick={() => router.push('/settings')}
              color="white"
              size="lg"
            >
              <LuSettings />
            </IconButton>
          )}
        </HStack>
      </Box>

      {/* Profile Content */}
      <VStack gap={6} align="stretch">
        <Box gap={6} px={{ base: 4, md: 8 }} pt={{ base: 2, md: 8 }} pb={{ base: 5, md: 8 }}>
          {/* Profile Image and User Info */}
          <VStack gap={4}>
            {/* Falls back to initials: the photo address answers 404 for people without one */}
            <Avatar.Root
              boxSize={{ base: '10rem', md: '120px' }}
              bg={COLORS.cardGray}
              flexShrink={0}
            >
              <Avatar.Fallback name={displayName} fontSize="3rem" color={COLORS.text.secondary} />
              <Avatar.Image src={profileImageUrl(target.id)} alt={displayName} />
            </Avatar.Root>

            <VStack gap={1}>
              <Heading size={{ base: '3xl', md: 'xl' }} color="white" textAlign="center" wordBreak="break-word">
                {displayName}
              </Heading>
              <Text color={COLORS.text.secondary} fontSize={{ base: 'md', md: 'lg' }}>
                @{target.username}
              </Text>
            </VStack>
          </VStack>

          {/* Sizes Section */}
          {(hasSizes || isSelf) && (
            <Box mt={{ base: 8, md: 6 }}>
              <HStack justify="space-between" align="center" mb={3}>
                <Text fontSize={{ base: 'xl', md: 'lg' }} fontWeight="semibold" color="white">
                  Sizes
                </Text>
                {isSelf && (
                  <Button
                    size="sm"
                    variant="ghost"
                    h={{ base: '2.75rem', md: '9' }}
                    color="white"
                    mr={{ base: -3, md: 0 }}
                    aria-label="Edit sizes"
                    onClick={() => setIsEditSizesOpen(true)}
                  >
                    Edit
                  </Button>
                )}
              </HStack>
              {hasSizes ? (
                <SizeCards values={sizeValues} />
              ) : (
                <Text color={COLORS.text.secondary} fontSize="sm">
                  No sizes added yet. Add yours so friends know what fits.
                </Text>
              )}
            </Box>
          )}
        </Box>

        {!isSelf && friendWishlists.length > 0 && (
          <Box px={4} pb={6} display={{ base: 'block', md: 'none' }}>
            <SectionHeader title="Saved Lists" />
            <WishlistPreviewGrid wishlists={friendWishlists} onOpen={(id) => router.push(`/wishlist/${id}`)} />
          </Box>
        )}

        {!isSelf && friendWishlists.length > 0 && (
          <Box display={{ base: 'none', md: 'block' }}>
            <WishlistCarousel 
              title="Saved Lists"
              hideShowAll
              wishlists={friendWishlists}
              onWishlistClick={(id) => router.push(`/wishlist/${id}`)}
            />
          </Box>
        )}
      </VStack>

      {isSelf && user && (
        <EditSizesModal
          isOpen={isEditSizesOpen}
          onClose={() => setIsEditSizesOpen(false)}
          userId={user.id}
          initialValues={sizeValues}
          onSuccess={handleSizesUpdated}
        />
      )}
    </Box>
  )
}

export default ProfilePage
