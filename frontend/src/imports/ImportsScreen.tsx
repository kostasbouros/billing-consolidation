import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Language } from "../i18n";
import { formatPeriod } from "../i18n/format";
import { FollowBatch } from "./BatchStage";
import { ConfirmAll } from "./ConfirmAll";
import { useDistributors } from "./distributors";
import { Dropzone } from "./Dropzone";
import { History } from "./History";
import { MatchColumns } from "./MatchColumns";
import { MonthBar, type Month } from "./MonthBar";
import { Preview } from "./Preview";
import { StatusStrip } from "./StatusStrip";
import type { Batch } from "./useBatch";

type Me = components["schemas"]["Me"];

/** Plan 7.3: a month's files, from upload to a published run. The month's imports are loaded
 * once here and shared by the history, the preview and the status strip. */
export function ImportsScreen({ me }: { me: Me }) {
  const { t, i18n } = useTranslation();
  const [month, setMonth] = useState<Month | null>(null);
  const [batches, setBatches] = useState<Batch[] | "failed" | null>(null);
  const [reviewing, setReviewing] = useState<number | null>(null);
  const [matching, setMatching] = useState<number | null>(null);
  const [following, setFollowing] = useState<number | null>(null); // sent again with its columns matched
  const [version, setVersion] = useState(0);
  const [removed, setRemoved] = useState<number[]>([]);
  const [done, setDone] = useState<string | null>(null);
  const distributors = useDistributors();
  const notice = useRef<HTMLParagraphElement>(null);
  const may = (p: string) => me.permissions.includes(p);
  const period = month?.period;

  /** Something changed on the server: read the month and its files again. */
  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    setReviewing(null);
    setMatching(null);
    setFollowing(null);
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

  /** The file was read again: open what it needs next. */
  const readAgain = useCallback((b: Batch) => {
    setFollowing(null);
    if (b.status === "needs_mapping") setMatching(b.id);
    else setReviewing(b.id);
    reload();
  }, [reload]);

  useEffect(() => {
    if (done) notice.current?.focus(); // the button that was pressed is gone
  }, [done]);

  function fileRemoved(b: Batch) {
    setRemoved((old) => [...old, b.id]);
    setDone(t("imports.removal.fileDone", { name: b.original_filename }));
    reload();
  }

  if (!may("imports:read")) {
    return (
      <>
        <h1>{t("admin.noAccess")}</h1>
        <p className="muted">{t("admin.noAccessWhy")}</p>
      </>
    );
  }

  const list = Array.isArray(batches) ? batches : [];
  const known = Array.isArray(distributors) ? distributors : undefined;
  const inUse = known?.some((d) => !d.removed) ?? false;
  const review = list.find((b) => b.id === reviewing && b.status === "needs_review");
  const toMatch = list.find((b) => b.id === matching && ["needs_mapping", "needs_review"].includes(b.status));
  const followed = list.find((b) => b.id === following);
  const onMatch = may("imports:create") && month?.status !== "locked" ? setMatching : undefined;
  const canConfirm = may("imports:confirm") && month?.status !== "locked";
  return (
    <>
      <h1>{t("imports.title")}</h1>
      <MonthBar me={me} onMonth={setMonth} refresh={version}
        onDeleted={(p) => setDone(t("imports.removal.monthDone", { period: formatPeriod(p, i18n.language as Language) }))} />
      <p role="status" ref={notice} tabIndex={-1} className="removed">{done}</p>
      {distributors === "failed" && <p role="alert" className="error">{t("admin.distributors.failed")}</p>}
      {month && (
        <>
          {may("runs:read") && <StatusStrip key={`${month.period}-${removed.length}`} me={me} month={month} batches={list} distributors={inUse} onChanged={reload} />}
          {may("imports:create") && (
            <Dropzone key={`drop-${month.period}`} period={month.period} locked={month.status === "locked"} distributors={known}
              onUploaded={() => undefined} onRefused={reload} sent={(id) => removed.includes(id) ? <span className="muted">{t("imports.removal.removed")}</span>
                : <FollowBatch id={id} listed={list.find((b) => b.id === id)} onSettled={reload} onMatch={onMatch} />} />
          )}
          {followed && (
            <p>{followed.original_filename}: <FollowBatch id={followed.id} onSettled={readAgain} /></p>
          )}
          {toMatch && !followed && onMatch && (
            <MatchColumns key={`match-${toMatch.id}`} batch={toMatch} onCancel={() => setMatching(null)}
              onSent={() => { setMatching(null); setReviewing(null); setFollowing(toMatch.id); }} />
          )}
          {review && !toMatch && !followed && (
            <Preview key={review.id} batch={review} canConfirm={canConfirm}
              noDistributor={inUse && review.source_type !== "ax" && review.distributor_id === null}
              joins={list.some((b) => b.status === "ready" && b.source_type === review.source_type)}
              onMatch={onMatch && (() => onMatch(review.id))}
              onChanged={() => { setReviewing(null); reload(); }} onRefused={reload} />
          )}
          <h2>{t("imports.history.title")}</h2>
          {canConfirm && (
            <ConfirmAll key={`confirm-${month.period}`} waiting={list.filter((b) => b.status === "needs_review")} onDone={reload} />
          )}
          <History batches={batches} canDownload={may("imports:download")} onReview={(id) => { setMatching(null); setReviewing(id); }} onMatch={onMatch}
            onRemoved={may("imports:delete") ? fileRemoved : undefined}
            distributors={known} onDistributor={may("imports:create") && month.status !== "locked" ? reload : undefined} />
        </>
      )}
    </>
  );
}
