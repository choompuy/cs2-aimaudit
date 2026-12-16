export type GradeLevel = "excellent" | "good" | "normal" | "poor";

export interface GradeThresholds {
  bad: number;
  good: number;
  excellent?: number;
  lowerIsBetter?: boolean;
}

export type GradeRule = GradeThresholds | { quality: true };

/** The single client-side grading rule used by metric tiles, badges, charts and tables. */
export function gradeMetric(value: number | null | undefined, rule: GradeRule): GradeLevel | null {
  if (value == null || !Number.isFinite(value)) return null;

  if ("quality" in rule) {
    if (value < 0.6) return "poor";
    if (value >= 1) return "good";
    return "normal";
  }

  const lower = rule.lowerIsBetter ?? false;
  if (rule.excellent != null && (lower ? value <= rule.excellent : value >= rule.excellent)) {
    return "excellent";
  }
  if (lower ? value <= rule.good : value >= rule.good) return "good";
  if (lower ? value > rule.bad : value < rule.bad) return "poor";
  return "normal";
}

export function gradeColor(level: GradeLevel | null): string | undefined {
  if (level == null) return undefined;
  return `var(--tier-rating-${level})`;
}

export function gradeLabel(level: GradeLevel | null, labels: Record<GradeLevel, string>): string {
  return level == null ? "" : labels[level];
}
