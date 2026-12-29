import { Box, HStack, VStack } from '@chakra-ui/react'
import { Sk } from '../home/HomeSkeleton'

/** Phone placeholder in the shape of the friends list. */
export function FriendsSkeleton() {
  return (
    <Box display={{ base: 'block', md: 'none' }} p={4} aria-busy="true" aria-label="Loading friends">
      <Box py={1}><Sk w="8rem" h="2.25rem" /></Box>
      <Box mt={3} mb={6}><Sk w="4.5rem" h="0.875rem" /></Box>
      {[0, 1, 2, 3, 4, 5].map((n) => (
        <HStack key={n} py={3} gap={4}>
          <Sk w="3.5rem" h="3.5rem" rounded="full" />
          <VStack align="start" gap={2}>
            <Sk w="9rem" h="1rem" />
            <Sk w="6rem" h="0.75rem" />
          </VStack>
        </HStack>
      ))}
    </Box>
  )
}

export default FriendsSkeleton
