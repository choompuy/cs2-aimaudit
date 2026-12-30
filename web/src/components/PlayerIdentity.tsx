import { useEffect, useState } from 'react'
import { apiImage } from '../lib/api'
import { competitiveRankTooltip } from '../lib/rankNames'
import { useAppStore } from '../store/app'
import '../styles/player-identity.css'

export interface MatchRank {
  type: number
  old: number
  new: number
  change: number
  wins: number
}

export function premierTier(score: number): number {
  return Math.min(6, Math.max(0, Math.floor(score / 5000)))
}

export function rankDelta(rank: MatchRank): number {
  if (rank.type === 11) return Math.round(rank.change || (rank.old > 0 ? rank.new - rank.old : 0))
  return rank.old > 0 ? rank.new - rank.old : 0
}

// "20,000": the thousands digits and the comma stay at the badge size
// (font-size-xs), the last three digits shrink to font-size-2xs
export function PremierScore({ value }: { value: number }) {
  const text = Math.round(value).toLocaleString('en-US')
  const cut = text.lastIndexOf(',')
  if (cut < 0) return <span className="premier-score-lo">{text}</span>
  return (
    <>
      <span className="premier-score-hi">{text.slice(0, cut + 1)}</span>
      <span className="premier-score-lo">{text.slice(cut + 1)}</span>
    </>
  )
}

export function PlayerAvatar({ steamId, name }: { steamId: string; name: string }) {
  const [src, setSrc] = useState<string>()
  useEffect(() => {
    const controller = new AbortController()
    let url: string | undefined
    setSrc(undefined)
    if (/^\d{17}$/.test(steamId)) {
      apiImage(`/api/profiles/${steamId}/avatar`, controller.signal)
        .then((blob) => {
          if (controller.signal.aborted) return
          url = URL.createObjectURL(blob)
          setSrc(url)
        })
        .catch(() => {})
    }
    return () => {
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [steamId])
  return (
    <span className="player-avatar" aria-hidden="true">
      {src ? <img src={src} alt="" onError={() => setSrc(undefined)} /> : name.slice(0, 2).toUpperCase()}
    </span>
  )
}

export function PlayerIdentity({ steamId, name }: { steamId: string; name: string }) {
  return (
    <div className="player-identity">
      <PlayerAvatar steamId={steamId} name={name} />
      <span className="player-identity-name" title={name}>
        {name}
      </span>
    </div>
  )
}

export function RankDisplay({ rank, rankImages }: { rank?: MatchRank | null; rankImages?: Record<number, string> }) {
  const language = useAppStore((state) => state.language)
  if (!rank) return <span>—</span>
  const delta = rankDelta(rank)
  const icon = rank.type === 12 ? rankImages?.[rank.new] : undefined
  const premierTitle = rank.old > 0 && rank.old !== rank.new ? `${rank.old} → ${rank.new}` : String(rank.new)
  const rankTitle = rank.type === 12 ? competitiveRankTooltip(rank.old, rank.new, language) : premierTitle
  const signedDelta = `${delta > 0 ? '+' : ''}${delta}`
  return (
    <div className="rank-display">
      {rank?.type === 11 && (
        <span className={`premier-rating premier-tier-${premierTier(rank.new)}`} title={rankTitle}>
          <PremierScore value={rank.new} />
        </span>
      )}
      {icon && <img className="competitive-rank" src={icon} alt={rankTitle} title={rankTitle} />}
      {rank.type === 12 && !icon && <span className="rank-name">{rankTitle}</span>}

      {delta !== 0 && (
        <span className={`rank-change ${delta > 0 ? 'rank-up' : 'rank-down'}`}>{rank.type === 11 ? signedDelta : delta > 0 ? '+' : '−'}</span>
      )}
    </div>
  )
}
