import type { KeyboardEvent } from "react";
import { useShortcut } from "@/app/keys";
import { cx } from "@/ui/cx";
import { Icon } from "@/ui/icons";
import { MAP_MODES, type MapMode } from "../engine/types";
import s from "./ModeBar.module.css";

/** Name, tooltip and sign of each mode. The signs are drawn on a 16 by 16 grid, stroke only. */
export const MODES: Record<MapMode, { label: string; about: string; path: string }> = {
  hex: { label: "Hex World", about: "The country as a scale model: terrain, plants, tanks and ships", path: "M8 1.7 13.5 4.9v6.3L8 14.3l-5.5-3.1V4.9zM2.5 4.9 8 8.1l5.5-3.2M8 8.1v6.2" },
  terminal: { label: "Terminal", about: "The clean map: true coasts and borders, sites and pipelines", path: "M2.5 4.3 6 2.8l4 1.6 3.5-1.6v9L10 13.3l-4-1.6-3.5 1.6zM6 2.8v8.9M10 4.4v8.9" },
  fundamentals: { label: "Fundamentals", about: "One measure, with one colour for each reporting region", path: "M2.5 13.5V9.2h3.2v4.3M6.4 13.5V5.6h3.2v7.9M10.3 13.5V2.5h3.2v11M1.5 13.5h13" },
  flows: { label: "Flows", about: "Movements between regions, sea lanes and pipelines", path: "M2 12.4c4.6 0 3.4-7.6 8-7.6h3.6M11 2.2l2.7 2.6L11 7.4" },
};

interface Props {
  mode: MapMode;
  onChange: (mode: MapMode) => void;
  /** For small frames: only the chosen mode keeps its name. The others show their sign. */
  compact?: boolean;
  /** Keys 1 to 4 choose a mode. Only one map on the screen should have them. */
  keys?: boolean;
}

/** Choose how the map looks. The camera, product, region, date and scenario stay as they are. */
export function ModeBar({ mode, onChange, compact = false, keys = true }: Props) {
  useShortcut("1", `Map: ${MODES.hex.label}`, () => onChange("hex"), keys);
  useShortcut("2", `Map: ${MODES.terminal.label}`, () => onChange("terminal"), keys);
  useShortcut("3", `Map: ${MODES.fundamentals.label}`, () => onChange("fundamentals"), keys);
  useShortcut("4", `Map: ${MODES.flows.label}`, () => onChange("flows"), keys);

  const move = (e: KeyboardEvent<HTMLElement>) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = (MAP_MODES.indexOf(mode) + step + MAP_MODES.length) % MAP_MODES.length;
    onChange(MAP_MODES[next]!);
    (e.currentTarget.children[next] as HTMLElement | undefined)?.focus();
  };

  return (
    <div role="radiogroup" aria-label="Map mode" className={cx(s.bar, compact && s.compact)} onKeyDown={move}>
      {MAP_MODES.map((m, i) => (
        <button key={m} type="button" role="radio" aria-checked={m === mode} aria-label={MODES[m].label} tabIndex={m === mode ? 0 : -1}
          data-tip={`${compact && m !== mode ? `${MODES[m].label}. ` : ""}${MODES[m].about}${keys ? `. Key ${i + 1}` : ""}`} className={s.mode} onClick={() => { if (m !== mode) onChange(m); }}>
          <Icon path={MODES[m].path} size={14} />
          {(!compact || m === mode) && <span>{MODES[m].label}</span>}
        </button>
      ))}
    </div>
  );
}
