import { useQuery } from '@tanstack/react-query'
import { api } from './api'

export type MapArtwork = { icon?: string; background?: string; screens?: string[] }

export function useMapArtwork(names: string[], gallery = false, iconsOnly = false) {
  const maps = [...new Set(names.map((name) => name.toLowerCase()).filter(Boolean))].sort().slice(0, 100).join(',')
  const query = useQuery({
    queryKey: ['map-artwork', maps, gallery, iconsOnly],
    queryFn: () =>
      api<{ status: 'ready' | 'missing'; images: Record<string, MapArtwork> }>(
        `/api/dashboard/maps/images?maps=${encodeURIComponent(maps)}&gallery=${gallery}&icons_only=${iconsOnly}`,
      ),
    enabled: Boolean(maps),
    staleTime: 300_000,
  })
  /** the artwork of one map, whatever the case of its name */
  const artOf = (map: string | null | undefined): MapArtwork | undefined => (map ? query.data?.images[map.toLowerCase()] : undefined)
  return { status: query.data?.status, artOf }
}
