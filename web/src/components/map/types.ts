/** The radar view both map pages draw: the match tab's `tabs.map` and the
 *  per-map dashboard payload share this shape (points are open rows). */

export type MapPoint = Record<string, unknown>

export interface MapViewData {
  map?: string | null
  player_name?: string
  points: MapPoint[]
  has_positions: boolean
  radar_uri: string | null
  radar_size: number
  has_lower: boolean
  weapon_icons?: Record<string, [string, number, number]>
}

/** Kills and deaths of one place (or weapon, opponent - whatever grouped them). */
export interface PlaceCount {
  name: string
  kills: number
  deaths: number
}
