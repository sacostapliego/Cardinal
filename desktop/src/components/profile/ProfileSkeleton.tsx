import { Box, SimpleGrid, VStack } from '@chakra-ui/react'
import { Sk } from '../home/HomeSkeleton'

/** Phone placeholder in the shape of a friend's profile. */
export function ProfileSkeleton() {
  return (
    <Box display={{ base: 'block', md: 'none' }} px={4} pt={14} aria-busy="true" aria-label="Loading profile">
      <VStack gap={3}>
        <Sk w="10rem" h="10rem" rounded="full" />
        <Sk w="9rem" h="1.75rem" />
        <Sk w="6rem" h="1rem" />
      </VStack>
      <Box mt={10} mb={4}><Sk w="4.5rem" h="1.25rem" /></Box>
      <SimpleGrid columns={2} gap={3}>
        {[0, 1, 2, 3].map((n) => <Sk key={n} w="100%" h="5.25rem" rounded="2xl" />)}
      </SimpleGrid>
    </Box>
  )
}

export default ProfileSkeleton
