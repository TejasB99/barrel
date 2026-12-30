import type { ReactNode } from "react";
import { useApp } from "@/app/store";
import { WORKSPACES } from "@/app/registry";
import { Button, TextButton } from "@/ui";
import type { Trouble } from "../data";
import { restartMap, useMapHost, type MapStatus } from "../engineHost";
import s from "./hud.module.css";
import { PlainMap } from "./PlainMap";

const toTables = () => WORKSPACES.some((w) => w.id === "balance") && <Button onClick={() => useApp.getState().open("balance")}>Open the balance tables</Button>;

type Gone = Extract<MapStatus, "none" | "lost" | "failed">;
const GONE: Record<Gone, readonly [title: string, text: string]> = {
  none: ["This browser cannot draw the full map.", "The map needs WebGL 2. It may be switched off in the browser's settings, or the graphics driver may be too old."],
  lost: ["The graphics chip stopped the map.", "It did not come back by itself. Your product, region, date and scenario are safe."],
  failed: ["The map did not load.", "A file of the map is missing or damaged."],
};

/** Stands in for the picture when there is none: why, a way on, and the regional figures as a plain drawing. */
export function NoPicture({ status, hasFigures, children }: { status: Gone; /** The screen is about the figures of the regions, so the plain map belongs there. */ hasFigures: boolean; /** Controls that the screen puts on the map. They must not go with it. */ children?: ReactNode }) {
  const [title, text] = GONE[status];
  return (
    <div className={s.gone}>
      <div className={s.goneNote} role="status">
        <p><b>{title}</b> {text} {hasFigures ? "The plain map below has the same figures for the regions, and the tables have all others." : "The figures are in the tables."}</p>
        {status !== "none" && <Button icon="reset" onClick={restartMap}>Try again</Button>}{toTables()}{children}
      </div>
      {hasFigures && <PlainMap />}
    </div>
  );
}

interface Props { troubles: Trouble[]; /** Offer the lighter map. */ isSlow: boolean; onTerminal: () => void }

/** Small notes at the foot of the picture. They never cover its middle. */
export function Notices({ troubles, isSlow, onTerminal }: Props) {
  if (!troubles.length && !isSlow) return null;
  return (
    <div className={s.notices} role="status">
      {isSlow && (
        <div>
          <p>This computer draws Hex World slowly, even at the lowest picture quality. Terminal shows the same figures and is lighter.</p>
          <p><TextButton onClick={() => { useMapHost.setState({ slow: false }); onTerminal(); }}>Use Terminal</TextButton><TextButton onClick={() => useMapHost.setState({ slow: false })}>Stay here</TextButton></p>
        </div>
      )}
      {troubles.map(({ what, error, retry }) => <div key={what}><p><b>{what} did not load.</b> {error.message} <TextButton onClick={retry}>Try again</TextButton></p></div>)}
    </div>
  );
}
