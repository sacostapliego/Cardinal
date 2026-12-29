import { Button, Heading, HStack } from '@chakra-ui/react'
import { COLORS, PHONE } from '../../styles/common'

interface SectionHeaderProps {
  title: string
  /** Adds a "Show all" link at the end of the line. */
  onShowAll?: () => void
}

/** Phone section heading, sized one step below the page title. */
export function SectionHeader({ title, onShowAll }: SectionHeaderProps) {
  return (
    <HStack justify="space-between" minH="2.75rem" mb={1}>
      <Heading size="xl" color={COLORS.white}>{title}</Heading>
      {onShowAll && (
        <Button
          variant="plain"
          h="2.75rem"
          px={0}
          color={PHONE.textSecondary}
          fontSize="0.875rem"
          aria-label={`Show all: ${title}`}
          onClick={onShowAll}
        >
          Show all
        </Button>
      )}
    </HStack>
  )
}

export default SectionHeader
