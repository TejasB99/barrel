import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, get } from "@/api/client";
import { SNAPSHOT } from "@/api/snapshot";
import { Button, Empty, ErrorNote, toast } from "@/ui";
import { ToastHost } from "@/ui/Dialog";
import { TooltipHost } from "@/ui/Tooltip";
import { BalanceStrip } from "./BalanceStrip";
import { ContextPanel } from "./ContextPanel";
import { followDataset } from "./dataset";
import { HelpSheet } from "./HelpSheet";
import { connectKeys, useEscape, useShortcut } from "./keys";
import { useMeta, useVocab } from "./meta";
import { Nav } from "./Nav";
import { WORKSPACES } from "./registry";
import { DEFAULTS, useApp } from "./store";
import { TopBar } from "./TopBar";
import { useBusyFlag } from "./useBusyFlag";
import { WorkspaceHost } from "./WorkspaceHost";
import s from "./shell.module.css";

export function App() {
  const meta = useMeta(), [help, setHelp] = useState(false), context = useApp((a) => a.context), asOf = useApp((a) => a.asOf), main = useRef<HTMLElement>(null);
  useEffect(() => connectKeys((letter) => {
    const hit = WORKSPACES.find((w) => w.key.toLowerCase() === letter);
    if (hit) useApp.getState().open(hit.id);
    return !!hit;
  }), []);
  useShortcut("?", "Show the shortcuts", useCallback(() => setHelp(true), []));
  useEscape(!!context, useApp.getState().closeContext);
  usePageTitle();
  useKnownSubject();
  useFreshData();
  useRecovery();
  useBusyFlag();

  if (meta.error && !meta.data) {
    // Only the view of a past date is missing, so there is a way back to today.
    if (asOf) return <Empty title="BARREL cannot show this date" action={<Button onClick={() => useApp.getState().set({ asOf: null })}>Back to today</Button>}>{meta.error.message}</Empty>;
    return <ErrorNote title="BARREL cannot start" error={meta.error} onRetry={() => void meta.refetch()} />;
  }
  return (
    <div className={s.app}>
      {/* Seen only when the keyboard reaches it. Without it, more than thirty controls stand before the first figure. */}
      <button type="button" className={s.skip} onClick={() => main.current?.focus()}>Skip the menus</button>
      <TopBar onHelp={() => setHelp(true)} />
      <BalanceStrip />
      <Nav />
      <main ref={main} tabIndex={-1} className={s.main}><WorkspaceHost /></main>
      <ContextPanel />
      {help && <HelpSheet onClose={() => setHelp(false)} />}
      <TooltipHost /><ToastHost />
    </div>
  );
}

function usePageTitle() {
  const workspace = useApp((a) => a.workspace), product = useApp((a) => a.product), region = useApp((a) => a.region), vocab = useVocab();
  useEffect(() => {
    const parts = [vocab.product(product)?.short, vocab.region(region)?.short, WORKSPACES.find((w) => w.id === workspace)?.label];
    document.title = [...parts.filter(Boolean), "BARREL"].join(" | ");
  }, [workspace, product, region, vocab]);
}

/** An address can name a product or a region that does not exist. Then the usual one is on screen, and a message says so. */
function useKnownSubject() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), vocab = useVocab();
  useEffect(() => {
    if (!vocab.products.length) return;
    const patch = { ...(!vocab.product(product) && { product: DEFAULTS.product }), ...(!vocab.region(region) && { region: DEFAULTS.region }) };
    if (patch.product) toast(`There is no product called ${product}. This is ${vocab.product(patch.product)?.short.toLowerCase()}.`, { bad: true });
    if (patch.region) toast(`There is no region called ${region}. This is the ${vocab.region(patch.region)?.short}.`, { bad: true });
    if (patch.product || patch.region) useApp.getState().set(patch);
  }, [product, region, vocab]);
}

/** When a refresh has published new data, reload everything on screen. The timer asks for a page that nobody touches. */
function useFreshData() {
  const client = useQueryClient(), { refetch } = useMeta();
  useEffect(() => followDataset(client, toast), [client]);
  useEffect(() => { const timer = setInterval(() => void refetch(), 5 * 60_000); return () => clearInterval(timer); }, [refetch]);
}

/** How long to wait before asking whether the server is back, in milliseconds. The pauses grow, in case only one request keeps failing. */
const KNOCK = { first: 3000, longest: 30_000 };

/** When a request that failed works again, the server is back. Ask again for everything else that failed. While nobody answers, the page knocks by itself. */
function useRecovery() {
  const client = useQueryClient();
  useEffect(() => {
    const failed = new Set<string>(), again = () => void client.refetchQueries({ type: "active", predicate: (q) => q.state.status === "error" });
    let timer = 0, wait = KNOCK.first;
    const knock = () => { timer = window.setTimeout(() => { get("/api/meta").then(() => { timer = 0; again(); }, knock); }, wait); wait = Math.min(wait * 1.6, KNOCK.longest); };
    const stop = client.getQueryCache().subscribe((e) => {
      if (e.type !== "updated") return;
      if (e.action.type === "error") {
        failed.add(e.query.queryHash);
        if (!timer && !SNAPSHOT && e.action.error instanceof ApiError && e.action.error.isAway) knock();
      } else if (e.action.type === "success" && failed.delete(e.query.queryHash)) { wait = KNOCK.first; again(); }
    });
    return () => { clearTimeout(timer); stop(); };
  }, [client]);
}
