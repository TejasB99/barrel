import { createContext, useContext, useEffect, useRef } from "react";
import type { PanelData } from "./csv";

export type DataKind = "chart" | "table";
export interface PanelRegistry { add: (id: symbol, kind: DataKind, data: PanelData) => void; drop: (id: symbol) => void }
export const PanelContext = createContext<PanelRegistry | null>(null);

/**
 * Give the surrounding panel the figures behind a chart or table. That is all it takes to get the
 * table view and CSV buttons. Memoise `data`: a new object counts as new figures.
 */
export function usePanelData(data: PanelData | null, kind: DataKind = "chart"): void {
  const panel = useContext(PanelContext), id = useRef(Symbol()).current;
  useEffect(() => { if (panel && data) panel.add(id, kind, data); else panel?.drop(id); }, [panel, data, kind, id]);
  useEffect(() => () => panel?.drop(id), [panel, id]);
}
