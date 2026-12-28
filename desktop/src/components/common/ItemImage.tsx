import { Image, type ImageProps } from '@chakra-ui/react'
import type { ImageFit } from '../../types/types'

interface ItemImageProps {
  src: string
  alt: string
  /** 'cover' fills the square edge to edge; anything else shows the whole photo. */
  fit?: ImageFit | null
  /** Padding around a contained photo. Ignored for cover, which has none. */
  p?: ImageProps['p']
  /** Grow small photos to fill the padded box, rather than showing them at their own size. */
  upscale?: boolean
  draggable?: boolean
}

/**
 * An item's photo inside its square, honouring the owner's choice of fit.
 * The parent supplies the square (size, colour, rounding, overflow hidden).
 */
export function ItemImage({ src, alt, fit, p, upscale = false, draggable }: ItemImageProps) {
  if (fit === 'cover') {
    return <Image src={src} alt={alt} w="100%" h="100%" objectFit="cover" draggable={draggable} />
  }

  return upscale ? (
    <Image src={src} alt={alt} w="100%" h="100%" objectFit="contain" p={p} draggable={draggable} />
  ) : (
    <Image src={src} alt={alt} maxW="100%" maxH="100%" objectFit="contain" p={p} draggable={draggable} />
  )
}
