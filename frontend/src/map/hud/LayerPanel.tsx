import { useMemo } from "react";
import { SNAPSHOT } from "@/api/snapshot";
import { Checkbox, TextButton } from "@/ui";
import { cx } from "@/ui/cx";
import { LAYERS, type LayerGroup, type LayerId, type LayerInfo } from "../engine/layers";
import type { MapMode } from "../engine/types";
import { classOf, type MeasureId } from "../measures";
import { isOn, type Switches } from "./address";
import { EVIDENCE, EvidenceLine } from "./facts";
import s from "./hud.module.css";

/** What a reader asks for first comes first. The drawing order in `layers.ts` is another matter. */
const GROUPS: LayerGroup[] = ["Market", "Conditions", "Movement", "Industry", "Land", "Names"];

/** A reason as short as this stands beside the name. A longer one gets its own line. */
const SHORT = 12;

/** Weather alerts are live, and the public site asks no other website. So it has no switch for them. */
const ENTRIES = (Object.entries(LAYERS) as [LayerId, LayerInfo][]).filter(([id]) => !(SNAPSHOT && id === "weather"));
/** Layers that the mode can show, by group. */
export function layersOf(mode: MapMode): [LayerGroup, [LayerId, LayerInfo][]][] {
  const all = ENTRIES.filter(([, l]) => !l.fixed && !l.partOf && l.modes[mode] > 0);
  return GROUPS.map((group): [LayerGroup, [LayerId, LayerInfo][]] => [group, all.filter(([, l]) => l.group === group)]).filter(([, list]) => list.length);
}

interface Props {
  mode: MapMode;
  /** The figure behind the colours of the regions. */
  measure: MeasureId | null;
  switches: Switches;
  /** The reader switched something. */
  isChanged: boolean;
  onSwitch: (switches: Switches) => void;
  /** Layers with nothing to show now, each with the reason. */
  empty: Partial<Record<LayerId, string>>;
  /** The period that the figures of a layer cover. */
  dates: Partial<Record<LayerId, string>>;
}

/** Turn layers on and off. The line beside a name shows where its figures come from. */
export function LayerPanel({ mode, measure, switches, isChanged, onSwitch, empty, dates }: Props) {
  const groups = useMemo(() => layersOf(mode), [mode]);
  return (
    <div className={s.layers}>
      {groups.map(([group, layers]) => (
        <fieldset key={group}>
          <legend>{group}</legend>
          {layers.map(([id, { name, note }]) => {
            const evidence = classOf(id, measure), on = isOn(switches, id), why = on ? empty[id] : undefined, isShort = why !== undefined && why.length <= SHORT;
            const parts = on ? ENTRIES.filter(([, l]) => l.partOf === id && l.modes[mode] > 0) : [];
            const about = evidence ? `${EVIDENCE[evidence].name}. ${note ?? EVIDENCE[evidence].about}` : note;
            return (
              <div key={id} className={cx(s.layer, why && s.idle)} data-tip={about}>
                <Checkbox checked={on} onChange={(v) => onSwitch({ ...switches, [id]: v })}>{name}{evidence && <span className="sr">, {EVIDENCE[evidence].name.toLowerCase()}</span>}</Checkbox>
                <span>{isShort ? why : dates[id]}{evidence && <EvidenceLine of={evidence} width={18} />}</span>
                {why && !isShort && <small>{why}</small>}
                {parts.length > 0 && <div role="group" aria-label={`Parts of ${name.toLowerCase()}`} className={s.parts}>{parts.map(([part, { name }]) => <Checkbox key={part} checked={isOn(switches, part)} onChange={(v) => onSwitch({ ...switches, [part]: v })}>{name}</Checkbox>)}</div>}
              </div>
            );
          })}
        </fieldset>
      ))}
      {isChanged && <p className={s.panelFoot}><TextButton onClick={() => onSwitch({})}>Back to the usual layers</TextButton></p>}
    </div>
  );
}
