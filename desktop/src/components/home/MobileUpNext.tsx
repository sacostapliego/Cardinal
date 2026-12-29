import { Box, Button, HStack, Text } from '@chakra-ui/react'
import { LuChevronRight } from 'react-icons/lu'
import { COLORS, PHONE } from '../../styles/common'
import { formatCountdown, formatDueDate, getDueUrgency } from '../../utils/wishlistUtils'
import { PlainRow } from '../common/PlainRow'
import { SectionHeader } from '../common/SectionHeader'
import { ClaimProgress, MAX_ROWS, OwnListNote, Thumbnail, type UpNextHeroProps, type UpNextList } from './UpNextHero'

function claimLine(list: UpNextList): string {
  return list.claimedByYou === 0
    ? 'Nothing claimed yet'
    : `You claimed ${Math.min(list.claimedByYou, list.itemCount)} of ${list.itemCount}`
}

/**
 * Phone version of UpNextHero: the same rules, drawn straight on the page. No
 * coloured card, since the fade belongs to the wishlist page and the cover
 * already carries the list's colour.
 */
export function MobileUpNext({ group, ownListTitles = [], onOpenList }: UpNextHeroProps) {
  const date = [formatDueDate(group.dueDate), formatCountdown(group.dueDate)].filter(Boolean).join(' • ')
  const dateColor = getDueUrgency(group.dueDate) === 'soon' ? PHONE.urgent : PHONE.textSecondary
  // Least-claimed first: the list nobody has shopped for is the one that needs attention
  const lists = [...group.lists].sort((a, b) => a.claimedByYou - b.claimedByYou)

  if (lists.length === 1) {
    const [list] = lists
    return (
      <Box px={4}>
        <SectionHeader title="Up Next" />
        <HStack gap={4} align="center">
          <Thumbnail list={list} size="7.5rem" radius="2xl" />
          <Box flex="1" minW={0}>
            <Text color={COLORS.white} fontSize="1.25rem" fontWeight="semibold" lineHeight="1.25" lineClamp={2}>
              {list.title}
            </Text>
            <Text color={PHONE.textSecondary} fontSize="0.9375rem" mt={0.5} lineClamp={1}>{list.ownerName}</Text>
            <Text color={dateColor} fontSize="0.875rem" fontWeight="medium" mt={1.5}>{date}</Text>
          </Box>
        </HStack>
        <Box mt={4}>
          <ClaimProgress list={list} track={PHONE.surfacePressed} />
        </Box>
        <OwnListNote titles={ownListTitles} />
        <Button
          w="100%"
          h="2.75rem"
          mt={4}
          borderRadius="xl"
          bg={COLORS.white}
          color={COLORS.background}
          fontWeight="semibold"
          onClick={() => onOpenList(list.id)}
        >
          View list
        </Button>
      </Box>
    )
  }

  const visible = lists.slice(0, MAX_ROWS)
  const overflow = lists.length - visible.length

  return (
    <Box px={4}>
      <SectionHeader title="Up Next" />
      <Text color={dateColor} fontSize="0.9375rem" fontWeight="medium" mt={-1} mb={1}>{date}</Text>
      <Box>
        {visible.map((list) => (
          <PlainRow
            key={list.id}
            leading={<Thumbnail list={list} size="3.5rem" radius="xl" />}
            title={`${list.ownerName} • ${list.title}`}
            subtitle={claimLine(list)}
            trailing={<Box as={LuChevronRight} boxSize="18px" color={PHONE.textSecondary} flexShrink={0} />}
            onClick={() => onOpenList(list.id)}
          />
        ))}
      </Box>
      {overflow > 0 && (
        <Text color={PHONE.textSecondary} fontSize="0.875rem" mt={2}>+{overflow} more that day</Text>
      )}
      <OwnListNote titles={ownListTitles} />
    </Box>
  )
}

export default MobileUpNext
