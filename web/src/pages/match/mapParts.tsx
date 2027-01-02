import { type MatchBundle } from './model'

// the map pieces live in components/map so the per-map dashboard page draws the
// same radar, markers and panels; this file only names the match payload type
export * from '../../components/map/mapParts'
export type { MapViewData } from '../../components/map/types'
export type MapData = MatchBundle['tabs']['map']
