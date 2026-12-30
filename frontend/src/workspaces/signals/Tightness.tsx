import { useIsFetching } from "@tanstack/react-query";
import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { addDays } from "@/app/periods";
import { inSentence, num, Panel, PanelGrid, SplitPane, useSize, type MethodPart } from "@/ui";
import { Beside } from "./Beside";
import { Early, Gap, useNotes, Waiting } from "./bits";
import { useCoverage, useStale, useSubject, useWeights } from "./data";
import { differs, isNarrow, MAIN } from "./facts";
import { PartsHistory, ScoreHistory } from "./History";
import { Matrix } from "./Matrix";
import { Parts, type Shown } from "./Parts";
import { Ruler } from "./Ruler";
import s from "./signals.module.css";

/** How tight every market is, why the chosen one is, and how much of that rests on the weights. */
export function Tightness() {
  const subject = useSubject(), { product, region, at, asOf, week, latest, key, pickWeek } = subject, vocab = useVocab();
  const weights = useWeights(useIsFetching({ predicate: (q) => String(q.queryKey[0]).startsWith("/api/signals/tightness") }) > 0), chosen = weights.query;
  const { query: known, ready, dated, gap, early, view } = useCoverage("tightness", subject);
  // ULSD and residual fuel have scores too. Their column appears when one of them is on screen.
  const products = view && view.product === product && !MAIN.includes(product) ? [...MAIN, product].join(",") : undefined;
  const board = useApi("/api/signals/tightness/board", { at, weights: chosen, products }, { enabled: dated }), history = useApi("/api/signals/tightness/history", { start: week && addDays(week, -371), weights: chosen, products }, { enabled: dated });
  const detail = useApi("/api/signals/tightness", { product, region, at, weights: chosen }, { enabled: ready });
  const boardStale = useStale(board, [at, asOf, products].join("|")), stale = useStale(detail, key) || !view;
  const [measure, size] = useSize<HTMLDivElement>(), [drawn, setDrawn] = useParam<"score" | "parts">("draw", "score"), [shown, setShown] = useParam<Shown>("readings", "counted"), tall = size.height >= 1000, stacked = isNarrow(size.width);
  const about = board.data, parts = detail.data?.parts, inputs = detail.data?.inputs, beside = detail.data?.context;
  useNotes(useMemo((): MethodPart[] | undefined => about && [
    { title: "How the score is made", lines: [about.method] },
    { title: "The parts, with their documented weights", lines: parts?.map((p) => `${p.label}, ${num(detail.data?.default_weights[p.id], "", 0)}%. ${p.definition} ${p.why}`) },
    { title: "The twelve inputs that BARREL looked at", lines: inputs?.map((i) => `${i.label}, ${i.part ? `counted in ${inSentence(parts?.find((p) => p.id === i.part)?.label.split(",")[0] ?? i.part)}` : "left out"}. ${i.note}`) },
    { title: "What the inputs that are left out would change", lines: beside?.map((c) => c.test && `${c.label}. ${c.test}`) },
    { title: "Limits", lines: about.limitations },
  ], [about, parts, inputs, beside, detail.data?.default_weights]));

  if (early) return <Early view={early} />;
  if (known.error) return <Waiting rows={14} request={known} />;
  const d = detail.data, shared = { stale, latest, onPickDate: pickWeek };
  // The words follow the answer on screen, not the hand on the slider, so old figures never pass for the new weights.
  const documented = d?.default_weights, own = board.data && documented ? differs(board.data.weights, documented) : !!weights.chosen;
  return (
    <div ref={measure} className={s.room}>
      <SplitPane key={String(stacked)} id={stacked ? "signals-tightness-stacked" : "signals-tightness"} direction={stacked ? "column" : "row"} initial={stacked ? 0.55 : 0.415} min={stacked ? [240, 200] : [400, 460]}>
        {board.error || !board.data ? <Panel title="Tightness by region and product"><Waiting rows={14} request={board} /></Panel>
          : <Matrix board={board.data} history={history} vocab={vocab} selected={subject} stale={boardStale} own={own} />}
        {gap ? <Gap view={gap} />
          : detail.error || !d ? <Panel title="Parts of the score"><Waiting rows={14} request={detail} /></Panel> : (
            <PanelGrid rows={tall ? "max-content max-content max-content minmax(0, 1.2fr) minmax(0, 1fr)" : "max-content max-content minmax(240px, 1fr)"} className={s.scroll}>
              {tall ? <Parts detail={d} stale={stale} weights={weights} /> : <Parts detail={d} stale={stale} weights={weights} shown={shown} onShow={setShown} />}
              {tall && <Beside detail={d} stale={stale} />}
              <Ruler detail={d} stale={stale} weights={weights} />
              <ScoreHistory detail={d} {...shared} parts={tall ? undefined : { shown: drawn === "parts", onChange: (x) => setDrawn(x ? "parts" : "score") }} />
              {tall && <PartsHistory detail={d} {...shared} />}
            </PanelGrid>
          )}
      </SplitPane>
    </div>
  );
}
