import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useTranslations } from "../lib/i18n";
import { JobProgress } from "./JobProgress";

/** Starts the server's summary recompute while the bundle lists pending matches,
 * shows its progress and refetches the Dashboard once it ends. */
export function PendingStats({ pending, filterKey }: { pending: number; filterKey: string }) {
  const { t } = useTranslations();
  const client = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);
  const asked = useRef<string | null>(null);

  useEffect(() => {
    if (!pending || jobId || asked.current === filterKey) return;
    asked.current = filterKey;
    api<{ job_id: string | null }>(`/api/dashboard/recompute?${filterKey}`, { method: "POST" })
      .then((data) => setJobId(data.job_id))
      .catch(() => undefined);
  }, [pending, jobId, filterKey]);

  const finished = useCallback(() => {
    setJobId(null);
    void client.invalidateQueries({ queryKey: ["dashboard"] });
  }, [client]);

  if (!jobId) return null;
  return <div className="content-section">
    <div className="filter-note">{t("dash_q_running", "Computing match summaries for the dashboard…")}</div>
    <JobProgress jobId={jobId} onFinished={finished} />
  </div>;
}
