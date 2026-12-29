import { Button, Text, VStack } from '@chakra-ui/react'
import { COLORS, PHONE } from '../../styles/common'

interface EmptyStateProps {
  title: string
  message: string
  action?: { label: string; onClick: () => void }
}

/** Phone message for a page with nothing on it yet, with the next thing to do. */
export function EmptyState({ title, message, action }: EmptyStateProps) {
  return (
    <VStack gap={1} py={12} textAlign="center">
      <Text color={COLORS.white} fontSize="1.125rem" fontWeight="semibold">{title}</Text>
      <Text color={PHONE.textSecondary} fontSize="0.9375rem" maxW="20rem">{message}</Text>
      {action && (
        <Button
          mt={4}
          h="2.75rem"
          px={6}
          borderRadius="full"
          bg={COLORS.white}
          color={COLORS.background}
          fontWeight="semibold"
          onClick={action.onClick}
        >
          {action.label}
        </Button>
      )}
    </VStack>
  )
}

export default EmptyState
