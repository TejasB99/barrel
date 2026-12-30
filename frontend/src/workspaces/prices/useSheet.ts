import { useCallback, useEffect, useMemo, useState } from "react";
import { useParam } from "@/app/params";
import { enter, formatDeal, parseDeal, reusable, type Cell, type Deal } from "./deal";

/** Costs stay on this computer between visits. Typed prices and the pipeline do not: they belong to one route. */
const STORE = "barrel.deal";
const kept = () => { try { return formatDeal(reusable(parseDeal(localStorage.getItem(STORE) ?? ""))); } catch { return ""; } };
const keep = (deal: Deal) => { try { const text = formatDeal(reusable(deal)); if (text) localStorage.setItem(STORE, text); else localStorage.removeItem(STORE); } catch { /* A browser without storage forgets the costs. Nothing else depends on it. */ } };

export interface Sheet {
  /** Everything entered, with the text that is being typed if it is a number. */
  deal: Deal;
  /** The cell that is being typed in. */
  draft: { cell: Cell; text: string } | null;
  /** The text in that cell is not a number. */
  bad: boolean;
  edit: (cell: Cell, text: string) => void;
  /** Keep what was typed. Text that is not a number goes back to what the cell held. */
  commit: () => void;
  cancel: () => void;
  change: (patch: Partial<Deal>) => void;
  clear: () => void;
}

/** The worksheet as it is typed. Results follow every key; the address follows every finished cell. */
export function useSheet(): Sheet {
  const [text, setText] = useParam("deal", ""), saved = useMemo(() => parseDeal(text), [text]), [draft, setDraft] = useState<Sheet["draft"]>(null);
  const typed = useMemo(() => (draft ? enter(saved, draft.cell, draft.text) : saved), [saved, draft]), deal = typed ?? saved;
  const save = useCallback((next: Deal) => { keep(next); setText(formatDeal(next) || null); }, [setText]);

  // Coming back to the screen brings the last costs back, unless the address holds a worksheet of its own.
  useEffect(() => { const last = kept(); if (!text && last) setText(last); }, []);

  return {
    deal, draft, bad: typed === null,
    edit: (cell, value) => setDraft({ cell, text: value }),
    commit: () => { if (draft && typed) save(typed); if (draft) setDraft(null); },
    cancel: () => setDraft(null),
    change: (patch) => { setDraft(null); save({ ...deal, ...patch }); },
    clear: () => { setDraft(null); save({}); },
  };
}
