import { Avatar, Box, Button, HStack, Text, VStack } from '@chakra-ui/react'
import { LuChevronRight } from 'react-icons/lu'
import { COLORS, PHONE } from '../../styles/common'
import { profileImageUrl } from '../../utils/imageUrls'
import type { FriendInfo, FriendRequestInfo } from '../../services/friends'
import { EmptyState } from '../common/EmptyState'
import { PlainRow } from '../common/PlainRow'
import { SectionHeader } from '../common/SectionHeader'

interface MobileFriendsListProps {
  friends: FriendInfo[]
  requests: FriendRequestInfo[]
  onOpenFriend: (friendId: string) => void
  onAccept: (requestId: string) => void
  onDecline: (requestId: string) => void
  onAddFriend: () => void
}

function PersonAvatar({ userId, name }: { userId: string; name: string }) {
  return (
    <Avatar.Root boxSize="3.5rem" flexShrink={0}>
      <Avatar.Fallback name={name} />
      <Avatar.Image src={profileImageUrl(userId)} />
    </Avatar.Root>
  )
}

/**
 * Phone version of the friends page: one list instead of tabs. Requests sit on
 * top while there are any and take up no room the rest of the time.
 */
export function MobileFriendsList({ friends, requests, onOpenFriend, onAccept, onDecline, onAddFriend }: MobileFriendsListProps) {
  return (
    <Box display={{ base: 'block', md: 'none' }}>
      {requests.length > 0 && (
        <Box mb={8}>
          <SectionHeader title="Requests" />
          {/* The one surface on the page: these are waiting on an answer */}
          <VStack align="stretch" gap={3}>
            {requests.map((request) => {
              const name = request.name || request.username
              return (
                <Box key={request.id} bg={PHONE.surface} borderRadius="2xl" p={4}>
                  <HStack gap={4}>
                    <PersonAvatar userId={request.user_id} name={name} />
                    <Box minW={0}>
                      <Text color={COLORS.white} fontSize="1rem" fontWeight="medium" lineClamp={2}>{name}</Text>
                      <Text color={PHONE.textSecondary} fontSize="0.875rem" lineClamp={1}>@{request.username}</Text>
                    </Box>
                  </HStack>
                  <HStack gap={3} mt={4}>
                    <Button
                      flex="1"
                      h="2.75rem"
                      borderRadius="xl"
                      bg={PHONE.surfacePressed}
                      color={COLORS.white}
                      aria-label={`Decline ${name}`}
                      onClick={() => onDecline(request.id)}
                    >
                      Decline
                    </Button>
                    <Button
                      flex="1"
                      h="2.75rem"
                      borderRadius="xl"
                      bg={COLORS.white}
                      color={COLORS.background}
                      fontWeight="semibold"
                      aria-label={`Accept ${name}`}
                      onClick={() => onAccept(request.id)}
                    >
                      Accept
                    </Button>
                  </HStack>
                </Box>
              )
            })}
          </VStack>
        </Box>
      )}

      {/* The page is already titled Friends, so this only needs saying below requests */}
      {requests.length > 0 && friends.length > 0 && (
        <SectionHeader title="Your friends" />
      )}

      {friends.length > 0 ? (
        <Box>
          {friends.map((friend) => {
            const name = friend.name || friend.username
            return (
              <PlainRow
                key={friend.id}
                leading={<PersonAvatar userId={friend.id} name={name} />}
                title={name}
                subtitle={`@${friend.username}`}
                trailing={<Box as={LuChevronRight} boxSize="18px" color={PHONE.textSecondary} flexShrink={0} />}
                onClick={() => onOpenFriend(friend.id)}
              />
            )
          })}
        </Box>
      ) : (
        <EmptyState
          title="No friends yet"
          message="Find people by username to see their wishlists."
          action={{ label: 'Add Friend', onClick: onAddFriend }}
        />
      )}
    </Box>
  )
}

export default MobileFriendsList
