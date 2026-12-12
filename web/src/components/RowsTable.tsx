import { useMemo } from "react";
import { DataTable, simplePayload, type SimpleColumn } from "./DataTable";
import { formatCell, metricLabel } from "../lib/cells";
import { useTranslations } from "../lib/i18n";

type Row = Record<string, unknown>;

const BAR_KEYS = new Set(["n", "duels", "shots", "hits", "count", "thrown"]);
const LOW_FIRST = new Set(["deaths", "err_med", "aim_err", "dur_med"]);

/** Plain API rows through the one DataTable: [key, label] columns, generic formatting. */
export function RowsTable({ rows, columns }: { rows: Row[]; columns?: Array<[string, string]> }) {
  const { t } = useTranslations();
  const payload = useMemo(() => {
    const fields = columns ?? (rows[0] ? Object.keys(rows[0]).slice(0, 8).map((key) => [key, metricLabel(key, t)] as [string, string]) : []);
    const cols: SimpleColumn<Row>[] = fields.map(([key, label], index) => ({
      key, label,
      kind: rows.some((r) => typeof r[key] === "number") ? "num" : "text",
      format: (value) => formatCell(key, value, t),
      bar: BAR_KEYS.has(key),
      best: LOW_FIRST.has(key) ? "low" : "high",
      sticky: index === 0,
    }));
    return simplePayload(rows, cols, {
      empty: t("no_data", "No data for the selected filters."),
      rowKey: (row, i) => String(row.demo_id ?? row.map ?? row.weapon ?? row.band ?? row.type ?? row.cause ?? row.tick ?? i),
    });
  }, [rows, columns, t]);
  return <DataTable payload={payload} />;
}
