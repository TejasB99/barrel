import { create } from "zustand";
import { useApp, type Context } from "./store";

/** What the right-hand panel showed before, so a reader can follow a number to its inputs and come back. */
export const useTrail = create<{ steps: NonNullable<Context>[] }>()(() => ({ steps: [] }));

let returning = false;
useApp.subscribe((s, old) => {
  if (s.context === old.context || returning) return;
  const before = old.context;
  if (!s.context || !before) useTrail.setState({ steps: [] });
  else if (before.kind !== "region" || s.context.kind !== "region") useTrail.setState((t) => ({ steps: [...t.steps, before].slice(-20) }));
});

export function goBack(): void {
  const { steps } = useTrail.getState(), context = steps.at(-1);
  if (!context) return;
  returning = true;
  useApp.setState({ context, refinery: context.kind === "refinery" ? context.id : null });
  returning = false;
  useTrail.setState({ steps: steps.slice(0, -1) });
}
