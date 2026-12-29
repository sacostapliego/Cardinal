"use client"

import { ChakraProvider, createSystem, defaultConfig } from "@chakra-ui/react"
import {
  ColorModeProvider,
  type ColorModeProviderProps,
} from "./color-mode"

const buttonRecipe = defaultConfig.theme!.recipes!.button

/**
 * Chakra's solid button swaps its background on hover for the theme's own solid
 * colour. In dark mode that is white, so any button given just `bg` and white
 * text (our red ones) turned white-on-white. Dim whatever colour it has instead.
 *
 * The recipe is replaced rather than passed as an override, because overrides
 * are merged and cannot take the default hover background away.
 */
const system = createSystem({
  ...defaultConfig,
  theme: {
    ...defaultConfig.theme,
    recipes: {
      ...defaultConfig.theme!.recipes,
      button: {
        ...buttonRecipe,
        variants: {
          ...buttonRecipe.variants,
          variant: {
            ...buttonRecipe.variants!.variant,
            solid: {
              bg: "colorPalette.solid",
              color: "colorPalette.contrast",
              borderColor: "transparent",
              _hover: { filter: "brightness(0.9)" },
            },
          },
        },
      },
    },
  },
})

/** Dark is forced: every page is drawn on black, whatever the device is set to. */
export function Provider(props: ColorModeProviderProps) {
  return (
    <ChakraProvider value={system}>
      <ColorModeProvider forcedTheme="dark" {...props} />
    </ChakraProvider>
  )
}
