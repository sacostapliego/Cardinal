import type { ReactNode } from 'react'
import { HStack, Text, VStack } from '@chakra-ui/react'
import { COLORS, PHONE } from '../../styles/common'

const DIVIDER = `1px solid ${PHONE.divider}`

interface PlainRowProps {
  /** Avatar or thumbnail at the start of the row. */
  leading: ReactNode
  title: string
  subtitle?: string
  /** Chevron or buttons at the end of the row. */
  trailing?: ReactNode
  /** Makes the whole row a button, so leave it out when `trailing` holds buttons. */
  onClick?: () => void
}

/**
 * Phone list row in the style of the wishlist page: no card, just a hairline
 * between rows. Rows must share a parent for the last one to drop its line.
 */
export function PlainRow({ leading, title, subtitle, trailing, onClick }: PlainRowProps) {
  return (
    <HStack
      {...(onClick ? { as: 'button', onClick, cursor: 'pointer', _active: { bg: PHONE.surface } } : {})}
      w="100%"
      py="0.75rem"
      gap="1rem"
      textAlign="left"
      transition="background 0.2s"
      borderBottom={DIVIDER}
      _last={{ borderBottom: 'none' }}
      css={{ WebkitTapHighlightColor: 'transparent' }}
    >
      {leading}
      <VStack align="start" gap={0.5} flex="1" minW={0}>
        <Text color={COLORS.white} fontWeight="medium" fontSize="1rem" lineClamp={1}>
          {title}
        </Text>
        {subtitle && (
          <Text color={PHONE.textSecondary} fontSize="0.875rem" lineClamp={1}>
            {subtitle}
          </Text>
        )}
      </VStack>
      {trailing}
    </HStack>
  )
}

export default PlainRow
