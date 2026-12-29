import { useRef } from 'react'
import { Box, Button, HStack, IconButton, Input } from '@chakra-ui/react'
import { LuSearch, LuX } from 'react-icons/lu'
import { COLORS, PHONE } from '../../styles/common'
import type { ListSort } from '../../utils/listSearch'

const SORTS: { value: ListSort; label: string }[] = [
  { value: 'soonest', label: 'Soonest' },
  { value: 'newest', label: 'Newest' },
  { value: 'name', label: 'A–Z' },
]

interface ListSearchProps {
  query: string
  onQueryChange: (query: string) => void
  placeholder: string
  sort: ListSort | null
  onSortChange: (sort: ListSort | null) => void
}

/**
 * Phone search field with sort buttons under it. The buttons work like the ones
 * on the wishlist page: always in view, and tapping the chosen one clears it.
 */
export function ListSearch({ query, onQueryChange, placeholder, sort, onSortChange }: ListSearchProps) {
  const inputRef = useRef<HTMLInputElement>(null)

  return (
    <Box>
      <Box position="relative">
        <Box
          as={LuSearch}
          position="absolute"
          left={3}
          top="50%"
          transform="translateY(-50%)"
          boxSize="1.125rem"
          color={PHONE.textSecondary}
          pointerEvents="none"
          zIndex={1}
        />
        <Input
          ref={inputRef}
          aria-label={placeholder}
          placeholder={placeholder}
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          // The results are already on screen, so Search only needs to put the keyboard away
          onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
          enterKeyHint="search"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          h="2.75rem"
          pl={10}
          pr={11}
          fontSize="1rem"
          color={COLORS.white}
          bg={PHONE.surface}
          border="none"
          borderRadius="md"
          _placeholder={{ color: PHONE.textSecondary }}
        />
        {query && (
          <IconButton
            aria-label="Clear search"
            variant="plain"
            position="absolute"
            right={0}
            top={0}
            boxSize="2.75rem"
            color={PHONE.textSecondary}
            onClick={() => {
              onQueryChange('')
              inputRef.current?.focus()
            }}
          >
            <LuX />
          </IconButton>
        )}
      </Box>

      <HStack justify="flex-end" gap={1} mt={2} role="group" aria-label="Sort lists">
        {SORTS.map(({ value, label }) => {
          const isSelected = sort === value
          return (
            <Button
              key={value}
              h="2.75rem"
              px={3}
              borderRadius="md"
              fontSize="0.875rem"
              bg={isSelected ? PHONE.surfacePressed : 'transparent'}
              color={isSelected ? COLORS.white : PHONE.textSecondary}
              aria-pressed={isSelected}
              onClick={() => onSortChange(isSelected ? null : value)}
            >
              {label}
            </Button>
          )
        })}
      </HStack>
    </Box>
  )
}

export default ListSearch
