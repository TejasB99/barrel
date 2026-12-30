import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ApiError, Page } from "@/api/client";
import { Button } from "./controls";
import { cx } from "./cx";
import { Icon } from "./icons";
import s from "./states.module.css";

/** Grey bars where text will be. For the first load only: after that the old data stays on screen. */
export function Skeleton({ rows = 6 }: { rows?: number }) {
  return <div className={s.skeleton} aria-busy="true" aria-label="Loading">{Array.from({ length: rows }, (_, i) => <span key={i} style={{ width: `${92 - ((i * 37) % 46)}%` }} />)}</div>;
}

/** Nothing to show. Say why, and what would fill it. */
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className={s.note}><div><strong>{title}</strong>{children}</div>{action && <div className={s.actions}>{action}</div>}</div>;
}

/** The page outside BARREL that shows what this edition leaves out. Put it behind the sentence that says so. */
export function See({ at }: { at: Page | null | undefined }) {
  return at ? <> <a className={s.see} href={at.url} target="_blank" rel="noreferrer">{at.text}<Icon name="external" size={11} /></a></> : null;
}

/** Something failed. The server writes `error.message` for the user. A request for what does not exist fails every time, so it gets no "Try again". */
export function ErrorNote({ error, onRetry, title, inline, action }: { error: Pick<Error, "message"> & { status?: number; see?: Page | null }; onRetry?: () => void; title?: string; inline?: boolean; /** The nearest thing that works. */ action?: ReactNode }) {
  const lasting = error.status !== undefined && error.status >= 400 && error.status < 500;
  return (
    <div className={cx(s.note, inline && s.inline)} role="alert">
      <div><strong>{title ?? (lasting ? "There is nothing to show" : "This could not be loaded")}</strong>{error.message}<See at={error.see} /></div>
      {(action || (onRetry && !lasting)) && <div className={s.actions}>{onRetry && !lasting && <Button icon="reset" onClick={onRetry}>Try again</Button>}{action}</div>}
    </div>
  );
}

/** The three states of a request, handled once: grey bars at first, a note if it fails, dimmed old data while new data loads. */
export function Loaded<T>({ query, rows, empty, className, children }: {
  query: UseQueryResult<T, ApiError>; rows?: number; empty?: (data: T) => ReactNode; className?: string; children: (data: T) => ReactNode;
}) {
  if (query.error) return <ErrorNote error={query.error} onRetry={() => void query.refetch()} />;
  if (query.data === undefined) return <Skeleton rows={rows} />;
  return <div className={cx(className, query.isPlaceholderData && s.dim)} style={className ? undefined : { display: "contents" }}>{empty?.(query.data) || children(query.data)}</div>;
}

/** Class name for content that is about to be replaced. */
export const dimmed = (stale: boolean) => (stale ? s.dim : undefined);
