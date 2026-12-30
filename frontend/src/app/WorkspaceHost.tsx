import { Suspense, useEffect } from "react";
import { startEngine } from "@/api/snapshot";
import { Button, Empty, inSentence, Skeleton } from "@/ui";
import { Boundary } from "./Boundary";
import { WORKSPACES } from "./registry";
import { useApp } from "./store";

/** Screens where every choice of the reader is a calculation. The public site loads its engine when one of them opens. */
const CALCULATES = ["scenarios", "marginal"];

export function WorkspaceHost() {
  const id = useApp((a) => a.workspace), found = WORKSPACES.find((w) => w.id === id);
  useEffect(() => { if (CALCULATES.includes(id)) startEngine(); }, [id]);
  if (!found) return <Empty title="This screen does not exist" action={WORKSPACES[0] && <Button onClick={() => useApp.getState().open(WORKSPACES[0]!.id)}>Open {inSentence(WORKSPACES[0].label)}</Button>}>Choose one on the left.</Empty>;
  const { View } = found;
  return <Boundary key={id}><Suspense fallback={<Skeleton rows={12} />}><View /></Suspense></Boundary>;
}
