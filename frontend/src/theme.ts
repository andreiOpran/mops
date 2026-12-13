import { createContext, useContext } from 'react'

export type Theme = { dark: boolean; toggle: () => void }

export const ThemeContext = createContext<Theme>({ dark: false, toggle: () => {} })

export function useTheme(): Theme {
  return useContext(ThemeContext)
}

// Stops on the map: a warm terracotta that stands out on the toned-down tiles.
// Concrete colours, because Leaflet draws on a canvas (no CSS variables).
export function pinColors(dark: boolean) {
  return dark
    ? { fill: '#e8915f', selected: '#fde4d2', stroke: '#3a3a3a' }
    : { fill: '#cc6633', selected: '#7a2e10', stroke: '#ffffff' }
}
