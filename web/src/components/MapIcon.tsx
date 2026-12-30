export function MapIcon({ src }: { src?: string }) {
  return src ? <img className="map-icon" src={src} alt="" /> : null
}
