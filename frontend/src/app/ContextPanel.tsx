import { lazy, Suspense, type ComponentType } from "react";
import { IconButton, Skeleton } from "@/ui";
import { cx } from "@/ui/cx";
import { Boundary } from "./Boundary";
import { useVocab } from "./meta";
import { useApp, type Context } from "./store";
import { goBack, useTrail } from "./trail";
import s from "./shell.module.css";

const LineagePanel = lazy(() => import("./LineagePanel").then((m) => ({ default: m.LineagePanel })));
const CalculationPanel = lazy(() => import("./LineagePanel").then((m) => ({ default: m.CalculationPanel })));
const RegionPanel = lazy(() => import("./RegionPanel"));
/** Built by the refinery workspace. Until the file exists, nothing on screen can select a refinery. */
const refinery = Object.values(import.meta.glob<{ default: ComponentType<{ id: string }> }>("../workspaces/refineries/RefineryPanel.tsx"))[0];
const RefineryPanel = refinery && lazy(refinery);

/** The right-hand side: a region, a refinery, or where a number came from. */
export function ContextPanel() {
  const context = useApp((a) => a.context), region = useApp((a) => a.region), steps = useTrail((t) => t.steps), vocab = useVocab();
  if (!context || (context.kind === "refinery" && !RefineryPanel)) return null;
  const title: Record<NonNullable<Context>["kind"], string> = {
    region: vocab.region(region)?.name ?? "Region", refinery: "Refinery", lineage: "Where this number comes from", calculation: "How this was worked out",
  };
  return (
    <aside className={s.side} aria-label={title[context.kind]}>
      <header className={s.sideHead}>
        {steps.length > 0 && <IconButton small icon="back" label="Back" onClick={goBack} />}
        <h2>{title[context.kind]}</h2>
        <IconButton small icon="close" label="Close (Esc)" onClick={useApp.getState().closeContext} />
      </header>
      <div className={cx(s.sideBody, "fades")}>
        <Boundary reset={context} title="This panel stopped working">
          <Suspense fallback={<Skeleton rows={8} />}>
            {context.kind === "region" && <RegionPanel />}
            {context.kind === "lineage" && <LineagePanel source={context.ref} />}
            {context.kind === "calculation" && <CalculationPanel calculation={context.calculation} />}
            {context.kind === "refinery" && RefineryPanel && <RefineryPanel id={context.id} />}
          </Suspense>
        </Boundary>
      </div>
    </aside>
  );
}
