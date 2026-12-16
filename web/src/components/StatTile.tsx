import type { ReactNode } from "react";
import { gradeColor, gradeMetric, type GradeThresholds } from "../lib/grading";

export interface StatScale {
  min: number;
  max: number;
  good: number;
  bad: number;
  lowerIsBetter?: boolean;
}

export function StatTile({ label, value, numericValue, thresholds, scale, delta, deltaLabel, sampleLabel, labels, sparkline, className = "" }: {
  label: string;
  value: string;
  numericValue: number | null | undefined;
  thresholds: GradeThresholds;
  scale: StatScale;
  delta?: number | null;
  deltaLabel?: string;
  sampleLabel?: string;
  labels: { excellent: string; good: string; normal: string; poor: string };
  sparkline?: ReactNode;
  className?: string;
}) {
  const level = gradeMetric(numericValue, thresholds);
  const color = gradeColor(level);
  const span = Math.max(1e-9, scale.max - scale.min);
  const point = numericValue == null || !Number.isFinite(numericValue)
    ? null
    : Math.max(0, Math.min(100, ((numericValue - scale.min) / span) * 100));
  const goodAt = Math.max(0, Math.min(100, ((scale.good - scale.min) / span) * 100));
  const badAt = Math.max(0, Math.min(100, ((scale.bad - scale.min) / span) * 100));
  const goodWidth = scale.lowerIsBetter ? goodAt : 100 - goodAt;
  const normalWidth = Math.max(0, Math.abs(badAt - goodAt));
  const poorWidth = scale.lowerIsBetter ? 100 - badAt : badAt;
  const deltaText = delta == null || !Number.isFinite(delta) ? null : `${delta > 0 ? "+" : ""}${delta.toFixed(2)}`;
  const deltaImproved = delta != null && Number.isFinite(delta) && ((delta > 0) !== Boolean(scale.lowerIsBetter));
  return <article className={`stat-tile-card${className ? ` ${className}` : ""}`}>
    <header className="stat-tile-head"><span>{label}</span>{sparkline}</header>
    <div className="stat-tile-reading">
      <strong style={color ? { color } : undefined}>{value}</strong>
      {level && <span className={`stat-grade stat-grade-${level}`}>{labels[level]}</span>}
    </div>
    <div className={`stat-scale${scale.lowerIsBetter ? " lower-better" : ""}`} role="img" aria-label={`${label}: ${level ? labels[level] : "—"}`}>
      {scale.lowerIsBetter ? <>
        <i className="stat-scale-good" style={{ width: `${goodWidth}%` }} />
        <i className="stat-scale-normal" style={{ width: `${normalWidth}%` }} />
        <i className="stat-scale-poor" style={{ width: `${poorWidth}%` }} />
      </> : <>
        <i className="stat-scale-poor" style={{ width: `${poorWidth}%` }} />
        <i className="stat-scale-normal" style={{ width: `${normalWidth}%` }} />
        <i className="stat-scale-good" style={{ width: `${goodWidth}%` }} />
      </>}
      {point != null && <i className="stat-scale-marker" style={{ left: `${point}%` }} />}
    </div>
    <div className={`stat-scale-labels${scale.lowerIsBetter ? " lower-better" : ""}`}>
      <small>{scale.lowerIsBetter ? labels.good : labels.poor}</small>
      <small>{labels.normal}</small>
      <small>{scale.lowerIsBetter ? labels.poor : labels.good}</small>
    </div>
    <footer className="stat-tile-foot">
      <span>{deltaText && <b className={deltaImproved ? "delta-up" : delta !== 0 ? "delta-down" : ""}>{deltaText}</b>} {deltaLabel}</span>
      {sampleLabel && <small>{sampleLabel}</small>}
    </footer>
  </article>;
}
