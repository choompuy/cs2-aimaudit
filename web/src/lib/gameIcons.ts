import { useQuery } from '@tanstack/react-query'
import { api } from './api'

/** One installed CS2 icon: [data-uri, width, height]. */
export type GameIcon = [string, number, number]
export type GameIcons = Record<string, GameIcon>

/**
 * The interface icons (GET /api/icons): the game's own Panorama art for the
 * app chrome. Installed once per session; keys that are not downloaded are
 * absent and the components fall back to their built-in glyphs.
 */
export function useGameIcons() {
  return useQuery({
    queryKey: ['game-icons'],
    queryFn: () => api<GameIcons>('/api/icons'),
    staleTime: Infinity,
    gcTime: Infinity,
  })
}
