import { MapIcon } from './MapIcon'

/** A map name with its icon, as the tables show it. */
export function MapCell({ icon, name }: { icon?: string; name: unknown }) {
  return (
    <span className="map-identity">
      <MapIcon src={icon} />
      {String(name ?? '')}
    </span>
  )
}
