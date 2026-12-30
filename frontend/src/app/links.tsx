import { useCallback, type ReactNode } from "react";
import type { Schema } from "@/api/client";
import { cx } from "@/ui/cx";
import { latestPeriod, useMeta, type Meta } from "./meta";
import { WORKSPACES } from "./registry";
import { DEFAULTS, useApp, type Shared } from "./store";
import { formatUrl } from "./url";
import s from "./links.module.css";

/** A link from the server to the screen that shows a figure. The brief, the watchlist and the assistant send them. */
export type Link = Pick<Schema<"BriefLink">, "workspace" | "label" | "product" | "region" | "freq" | "at" | "params">;

export const hasScreen = (id: string) => WORKSPACES.some((w) => w.id === id);

/** What a link changes in the shared state. The latest period stays "the latest", so it gets no date and moves on with the next report. */
export function patchOf({ product, region, freq, at, params: { refinery, ...params } }: Link, meta: Meta | undefined): Partial<Shared> {
  return { product, region, freq, at: at === latestPeriod(meta, freq) ? null : at, refinery: refinery ?? null, params };
}

/** Open the place that a link points at. */
export function useFollow() {
  const { data: meta } = useMeta();
  return useCallback((link: Link) => {
    const { open, selectRefinery } = useApp.getState();
    open(link.workspace, patchOf(link, meta));
    if (link.params.refinery) selectRefinery(link.params.refinery);
  }, [meta]);
}

/** A link in the text. It is a real address, so it also opens in a new tab. While its screen does not exist, only the words show. */
export function Go({ link, className, children }: { link: Link; className?: string; children: ReactNode }) {
  const follow = useFollow(), { data: meta } = useMeta(), asOf = useApp((a) => a.asOf);
  if (!hasScreen(link.workspace)) return <span className={className}>{children}</span>;
  return (
    <a className={cx(s.go, className)} href={formatUrl({ ...DEFAULTS, workspace: link.workspace, asOf, ...patchOf(link, meta) })} data-tip={link.label}
      onClick={(e) => { if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return; e.preventDefault(); follow(link); }}>{children}</a>
  );
}
