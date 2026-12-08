import { Box, Button, VStack, Text, Slider, HStack } from '@chakra-ui/react'
import { useState, useRef, useCallback, useEffect } from 'react'
import { COLORS } from '../../styles/common'

interface ThumbnailCropperProps {
  imageSrc: string
  onCropComplete: (croppedBlob: Blob) => void
  onCancel: () => void
  /**
   * Let the photo shrink until all of it fits, leaving transparent space around
   * it. Off for list thumbnails, which must be filled; on for item photos, which
   * are usually shown whole.
   */
  allowZoomOut?: boolean
  /** Start zoomed out to the whole photo rather than filling the square. Needs allowZoomOut. */
  startFitted?: boolean
  /** Side of the saved square, in px. Defaults to 400 at the screen's pixel density. */
  outputSize?: number
  saveLabel?: string
}

const CROP_SIZE = 260 // px — the visible square crop area
const MAX_SCALE = 3

type Point = { x: number; y: number }

const distance = (a: React.Touch, b: React.Touch) =>
  Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)

/**
 * Square crop: drag to move, pinch or slide to zoom. Scale 1 means the photo
 * just fills the square; below 1 (when allowed) it shrinks inside it.
 */
export function ThumbnailCropper({
  imageSrc,
  onCropComplete,
  onCancel,
  allowZoomOut = false,
  startFitted = false,
  outputSize,
  saveLabel = 'Save',
}: ThumbnailCropperProps) {
  const [scale, setScale] = useState(1)
  const [minScale, setMinScale] = useState(1)
  const [offset, setOffset] = useState<Point>({ x: 0, y: 0 })
  const [isDragging, setIsDragging] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const dragStart = useRef<Point>({ x: 0, y: 0 })
  const pinch = useRef<{ distance: number; scale: number } | null>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const imageRef = useRef<HTMLImageElement | null>(null)

  /** Drawn size of the photo at a given scale. */
  const drawSize = useCallback((s: number) => {
    const img = imageRef.current
    if (!img) return { w: CROP_SIZE, h: CROP_SIZE }
    const fill = Math.max(CROP_SIZE / img.naturalWidth, CROP_SIZE / img.naturalHeight)
    return { w: img.naturalWidth * fill * s, h: img.naturalHeight * fill * s }
  }, [])

  /**
   * Keep the photo where it can be: covering the square when it is bigger than
   * it, and inside the square when it is smaller.
   */
  const clampOffset = useCallback(
    (x: number, y: number, s: number): Point => {
      const { w, h } = drawSize(s)
      const clamp = (v: number, d: number) =>
        Math.max(Math.min(0, CROP_SIZE - d), Math.min(Math.max(0, CROP_SIZE - d), v))
      return { x: clamp(x, w), y: clamp(y, h) }
    },
    [drawSize]
  )

  const centred = useCallback(
    (s: number): Point => {
      const { w, h } = drawSize(s)
      return { x: (CROP_SIZE - w) / 2, y: (CROP_SIZE - h) / 2 }
    },
    [drawSize]
  )

  // Load image once
  useEffect(() => {
    const img = new Image()
    img.onload = () => {
      imageRef.current = img
      const fill = Math.max(CROP_SIZE / img.naturalWidth, CROP_SIZE / img.naturalHeight)
      const fit = Math.min(CROP_SIZE / img.naturalWidth, CROP_SIZE / img.naturalHeight)
      const lowest = allowZoomOut ? fit / fill : 1
      const initial = allowZoomOut && startFitted ? lowest : 1
      setMinScale(lowest)
      setScale(initial)
      setOffset(centred(initial))
      setLoaded(true)
    }
    img.src = imageSrc
  }, [imageSrc, allowZoomOut, startFitted, centred])

  const draw = useCallback(
    (ctx: CanvasRenderingContext2D, size: number) => {
      const img = imageRef.current
      if (!img) return
      const ratio = size / CROP_SIZE
      const { w, h } = drawSize(scale)
      const at = clampOffset(offset.x, offset.y, scale)
      ctx.clearRect(0, 0, size, size) // keep transparency
      ctx.imageSmoothingQuality = 'high'
      ctx.drawImage(img, at.x * ratio, at.y * ratio, w * ratio, h * ratio)
    },
    [scale, offset, drawSize, clampOffset]
  )

  // Redraw the preview whenever scale/offset/image changes
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || !loaded) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    const dpr = window.devicePixelRatio || 1
    canvas.width = CROP_SIZE * dpr
    canvas.height = CROP_SIZE * dpr
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    draw(ctx, CROP_SIZE)
  }, [draw, loaded])

  /** Zoom about the middle of the square, so what is centred stays centred. */
  const zoomTo = (next: number) => {
    const s = Math.min(MAX_SCALE, Math.max(minScale, next))
    const k = s / scale
    const at = clampOffset(offset.x, offset.y, scale)
    setOffset(clampOffset(CROP_SIZE / 2 - (CROP_SIZE / 2 - at.x) * k, CROP_SIZE / 2 - (CROP_SIZE / 2 - at.y) * k, s))
    setScale(s)
  }

  const startDrag = (x: number, y: number) => {
    setIsDragging(true)
    dragStart.current = { x: x - offset.x, y: y - offset.y }
  }

  const moveDrag = (x: number, y: number) => {
    if (!isDragging) return
    setOffset(clampOffset(x - dragStart.current.x, y - dragStart.current.y, scale))
  }

  const endDrag = () => setIsDragging(false)

  const handleTouchStart = (e: React.TouchEvent) => {
    if (e.touches.length === 2) {
      setIsDragging(false)
      pinch.current = { distance: distance(e.touches[0], e.touches[1]), scale }
      return
    }
    const t = e.touches[0]
    startDrag(t.clientX, t.clientY)
  }

  const handleTouchMove = (e: React.TouchEvent) => {
    if (e.touches.length === 2 && pinch.current) {
      const ratio = distance(e.touches[0], e.touches[1]) / pinch.current.distance
      zoomTo(pinch.current.scale * ratio)
      return
    }
    const t = e.touches[0]
    moveDrag(t.clientX, t.clientY)
  }

  const handleTouchEnd = (e: React.TouchEvent) => {
    pinch.current = null
    // Lifting one finger of a pinch carries on as a drag from where it is
    if (e.touches.length === 1) {
      const t = e.touches[0]
      startDrag(t.clientX, t.clientY)
    } else {
      endDrag()
    }
  }

  const handleSave = useCallback(() => {
    if (!imageRef.current) return
    const size = Math.round(outputSize ?? 400 * (window.devicePixelRatio || 1))
    const offscreen = document.createElement('canvas')
    offscreen.width = size
    offscreen.height = size
    const ctx = offscreen.getContext('2d')
    if (!ctx) return
    draw(ctx, size)
    offscreen.toBlob(
      (blob) => {
        if (blob) onCropComplete(blob)
      },
      'image/png' // PNG to preserve transparency
    )
  }, [draw, outputSize, onCropComplete])

  return (
    <VStack align="stretch" gap={4}>
      {/* Crop canvas */}
      <Box display="flex" justifyContent="center">
        <Box
          position="relative"
          w={`${CROP_SIZE}px`}
          h={`${CROP_SIZE}px`}
          borderRadius="xl"
          overflow="hidden"
          cursor={isDragging ? 'grabbing' : 'grab'}
          userSelect="none"
          // The page must not scroll or zoom while a finger is moving the photo
          css={{ touchAction: 'none' }}
          onMouseDown={(e) => startDrag(e.clientX, e.clientY)}
          onMouseMove={(e) => moveDrag(e.clientX, e.clientY)}
          onMouseUp={endDrag}
          onMouseLeave={endDrag}
          onTouchStart={handleTouchStart}
          onTouchMove={handleTouchMove}
          onTouchEnd={handleTouchEnd}
          onTouchCancel={handleTouchEnd}
          // Checkerboard pattern so transparent areas are visible
          backgroundImage="linear-gradient(45deg, #333 25%, transparent 25%), linear-gradient(-45deg, #333 25%, transparent 25%), linear-gradient(45deg, transparent 75%, #333 75%), linear-gradient(-45deg, transparent 75%, #333 75%)"
          backgroundSize="16px 16px"
          backgroundPosition="0 0, 0 8px, 8px -8px, -8px 0px"
          bg="#1a1a1a"
        >
          <canvas
            ref={canvasRef}
            style={{ width: `${CROP_SIZE}px`, height: `${CROP_SIZE}px`, display: 'block' }}
          />
        </Box>
      </Box>

      <Text fontSize="xs" color={COLORS.text.muted} textAlign="center">
        Drag to move, pinch or use the slider to zoom
      </Text>

      {/* Zoom slider */}
      <VStack align="stretch" gap={2}>
        <HStack justify="space-between">
          <Text fontSize="sm" fontWeight="medium" color={COLORS.text.primary}>
            Zoom
          </Text>
          <Text fontSize="xs" color={COLORS.text.muted}>
            {Math.round(scale * 100)}%
          </Text>
        </HStack>
        <Slider.Root
          value={[scale]}
          onValueChange={(details) => zoomTo(details.value[0])}
          min={minScale}
          max={MAX_SCALE}
          step={0.01}
        >
          <Slider.Control>
            <Slider.Track bg={COLORS.cardDarkLight}>
              <Slider.Range bg={COLORS.primary} />
            </Slider.Track>
            <Slider.Thumb index={0} bg={COLORS.primary} borderColor={COLORS.primary}>
              <Slider.HiddenInput />
            </Slider.Thumb>
          </Slider.Control>
        </Slider.Root>
      </VStack>

      {/* Actions */}
      <HStack gap={2}>
        <Button flex={1} onClick={onCancel} variant="outline">
          Cancel
        </Button>
        <Button flex={1} onClick={handleSave} bg={COLORS.primary} color="white" disabled={!loaded}>
          {saveLabel}
        </Button>
      </HStack>
    </VStack>
  )
}
