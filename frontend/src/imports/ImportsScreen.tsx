import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { FollowBatch } from "./BatchStage";
import { Dropzone } from "./Dropzone";
import { History } from "./History";
import { MonthBar, type Month } from "./MonthBar";
import { Preview } from "./Preview";
import { StatusStrip } from "./StatusStrip";
import type { Batch } from "./useBatch";

type Me = components["schemas"]["Me"];

/** Plan 7.3: a month's files, from upload to a published run. The month's imports are loaded
 * once here and shared by the history, the preview and the status strip. */
export function ImportsScreen({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [month, setMonth] = useState<Month | null>(null);
  const [batches, setBatches] = useState<Batch[] | "failed" | null>(null);
  const [reviewing, setReviewing] = useState<number | null>(null);
  const [version, setVersion] = useState(0);
  const may = (p: string) => me.permissions.includes(p);
  const period = month?.period;

  /** Something changed on the server: read the month and its files again. */
  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    setReviewing(null);
    setBatches(null); // never the previous month's files under this month's name
  }, [period]);

  useEffect(() => {
    if (!period) return;
    let live = true;
    api.GET("/api/v1/imports", { params: { query: { period, limit: 200 } } }).then(
      ({ data }) => live && setBatches(data ? data.items : "failed"),
      () => live && setBatches("failed"),
    );
    return () => {
      live = false;
    };
  }, [period, version]);

  if (!may("imports:read")) {
    return (
      <>
        <h1>{t("admin.noAccess")}</h1>
        <p className="muted">{t("admin.noAccessWhy")}</p>
      </>
    );
  }

  const list = Array.isArray(batches) ? batches : [];
  const review = list.find((b) => b.id === reviewing && b.status === "needs_review");
  const replaces = review && list.find((b) => b.status === "ready" && b.source_type === review.source_type);
  return (
    <>
      <h1>{t("imports.title")}</h1>
      <MonthBar me={me} onMonth={setMonth} refresh={version} />
      {month && (
        <>
          {may("runs:read") && <StatusStrip key={month.period} me={me} month={month} batches={list} onChanged={reload} />}
          {may("imports:create") && (
            <Dropzone key={`drop-${month.period}`} period={month.period} locked={month.status === "locked"}
              onUploaded={() => undefined} onRefused={reload} sent={(id) => <FollowBatch id={id} listed={list.find((b) => b.id === id)} onSettled={reload} />} />
          )}
          {review && (
            <Preview key={review.id} batch={review} ready={replaces} canConfirm={may("imports:confirm") && month.status !== "locked"}
              onChanged={() => { setReviewing(null); reload(); }} onRefused={reload} />
          )}
          <h2>{t("imports.history.title")}</h2>
          <History batches={batches} canDownload={may("imports:download")} onReview={setReviewing} />
        </>
      )}
    </>
  );
}
