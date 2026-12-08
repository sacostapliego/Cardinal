import { useEffect, useState } from 'react'
import { Box, Button, Dialog, Spinner, Text, VStack } from '@chakra-ui/react'
import { COLORS } from '../../styles/common'
import { wishlistAPI } from '../../services/wishlist'
import { toaster } from '../ui/toaster'
import { apiMessage } from '../../utils/apiError'
import { WishlistThumbnail } from '../wishlists/WishlistThumbnail'
import type { Wishlist } from '../../types/types'

interface CopyItemsDialogProps {
  isOpen: boolean
  onClose: () => void
  itemIds: string[]
  /** The list the items are on now; it is left out of the choices. */
  currentWishlistId: string
  onCopied: () => void
}

/**
 * Copy the selected items onto another of the owner's lists - e.g. last year's
 * birthday list into this Christmas. The originals stay where they are, and the
 * copies start unclaimed.
 */
export function CopyItemsDialog({ isOpen, onClose, itemIds, currentWishlistId, onCopied }: CopyItemsDialogProps) {
  const [lists, setLists] = useState<Wishlist[] | null>(null)
  const [copyingTo, setCopyingTo] = useState<string | null>(null)

  useEffect(() => {
    if (!isOpen) return
    let cancelled = false
    wishlistAPI
      .getWishlists()
      .then((all) => {
        if (!cancelled) setLists(all.filter((list) => list.id !== currentWishlistId))
      })
      .catch(() => {
        if (!cancelled) setLists([])
      })
    return () => {
      cancelled = true
    }
  }, [isOpen, currentWishlistId])

  const count = `${itemIds.length} ${itemIds.length === 1 ? 'item' : 'items'}`

  const copyTo = async (list: Wishlist) => {
    setCopyingTo(list.id)
    try {
      await wishlistAPI.copyItems(itemIds, list.id)
      toaster.create({
        title: 'Copied',
        description: `${count} copied to "${list.title}".`,
        type: 'success',
      })
      onCopied()
      onClose()
    } catch (error) {
      toaster.create({
        title: 'Error',
        description: apiMessage(error, 'Could not copy the items. Please try again.'),
        type: 'error',
      })
    } finally {
      setCopyingTo(null)
    }
  }

  return (
    <Dialog.Root open={isOpen} onOpenChange={(e) => !e.open && !copyingTo && onClose()} size="sm">
      <Dialog.Backdrop />
      <Dialog.Positioner>
        <Dialog.Content>
          <Dialog.Header>
            <Dialog.Title>Copy {count} to…</Dialog.Title>
          </Dialog.Header>

          <Dialog.Body>
            <Text color={COLORS.text.secondary} fontSize="sm" mb={3}>
              They stay on this list too. Copies start unclaimed.
            </Text>

            {lists === null ? (
              <Box display="flex" justifyContent="center" py={6}>
                <Spinner color={COLORS.primary} />
              </Box>
            ) : lists.length === 0 ? (
              <Text color={COLORS.text.secondary} fontSize="sm">
                You don&apos;t have another list yet. Create one first.
              </Text>
            ) : (
              <VStack align="stretch" gap={1} maxH="50vh" overflowY="auto">
                {lists.map((list) => (
                  <Button
                    key={list.id}
                    variant="ghost"
                    justifyContent="flex-start"
                    h="auto"
                    py={2}
                    px={2}
                    gap={3}
                    disabled={copyingTo !== null}
                    onClick={() => copyTo(list)}
                  >
                    <WishlistThumbnail wishlist={list} boxSize="2.5rem" iconSize="1.25rem" bgColor={list.color} />
                    <Text flex={1} textAlign="left" lineClamp={1} color={COLORS.text.primary}>
                      {list.title}
                    </Text>
                    {copyingTo === list.id && <Spinner size="sm" />}
                  </Button>
                ))}
              </VStack>
            )}
          </Dialog.Body>

          <Dialog.Footer>
            <Button variant="outline" onClick={onClose} disabled={copyingTo !== null}>
              Cancel
            </Button>
          </Dialog.Footer>
        </Dialog.Content>
      </Dialog.Positioner>
    </Dialog.Root>
  )
}
