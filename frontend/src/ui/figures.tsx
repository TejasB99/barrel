import type { Schema } from "@/api/client";
import { useApp } from "@/app/store";
import { cx } from "./cx";
import { delta, NOT_REPORTED, num } from "./format";
import type { Lineage } from "./table";
import s from "./figures.module.css";

export type DataClass = Schema<"DataClass">;
/** What a tag can say. YOURS stands for a price from the reader's own file, which BARREL cannot check. The server files it under what was published. */
export type TagClass = DataClass | "YOURS";
/** A number from the API with everything needed to show it honestly. `Seasonal` values fit too. */
export type Quantity = Pick<Schema<"Seasonal">, "value" | "unit" | "data_class" | "ref" | "note">;

const CLASSES: Record<TagClass, [letter: string, meaning: string]> = {
  REPORTED: ["R", "Reported. Published directly by a verified source."],
  DERIVED: ["D", "Derived. Calculated with fixed arithmetic from reported observations."],
  ESTIMATED: ["E", "Estimated. Produced by an analytical model or a proxy."],
  FORECAST: ["F", "Forecast. A statement about a future period from a documented model."],
  SCENARIO: ["S", "Scenario. An assumption you control, or a result that depends on one."],
  UNAVAILABLE: ["U", "Unavailable. Not reliably available from public sources."],
  YOURS: ["Y", "Your file. You imported it, and BARREL has not checked it against any source."],
};

/** Says whether a number was reported, derived, estimated, forecast or assumed. */
export function ClassTag({ of }: { of: TagClass }) {
  const [letter, meaning] = CLASSES[of];
  return <span className={cx(s.tag, s[of])} data-tip={meaning} aria-label={meaning.split(".")[0]}>{letter}</span>;
}

interface NumProps {
  /** A quantity from the API. It supplies the value, unit, lineage and note. */
  of?: Quantity | null;
  value?: number | null;
  unit?: string;
  digits?: number;
  /** Print the unit after the figure. Leave it out where a header already says it. */
  showUnit?: boolean;
  /** Reference from the API, or a function that describes how the figure was worked out. It makes the figure open its lineage. */
  lineage?: Lineage;
  /** Write the sign, as for a change. */
  change?: boolean;
  /** Why there is no value. Shown when the pointer is over `n/r`. */
  missing?: string;
  tip?: string;
  /** Print these words instead, such as "27.5 MMbbl" inside a sentence that the server wrote. A missing value still reads `n/r`. */
  text?: string;
  /** The one large figure a panel may have. */
  lead?: boolean;
  className?: string;
}

const NO_VALUE = "EIA did not report a value for this period.";

/** A figure. Click it to see where it came from. */
export function Num({ of, value = of?.value, unit = of?.unit ?? "", lineage = of?.ref, digits, showUnit, change, missing = of?.note ?? NO_VALUE, tip, text: words, lead, className }: NumProps) {
  const own = (change ? delta : num)(value, unit, digits), text = own === NOT_REPORTED ? own : (words ?? own);
  if (text === NOT_REPORTED && !lineage) return <span className={cx(s.num, s.missing, className)} data-tip={missing} aria-label={`Not reported. ${missing}`}>{text}</span>;
  const absent = text === NOT_REPORTED;
  const body = <>{text}{showUnit && !absent && unit && <span className={s.unit}>{unit}</span>}</>;
  const names = cx(s.num, absent && s.missing, lead && s.lead, className);
  if (!lineage) return <span className={names} data-tip={tip}>{body}</span>;
  const open = () => { const { explain, explainCalculation } = useApp.getState(); if (typeof lineage === "string") explain(lineage); else explainCalculation(lineage()); };
  return <button type="button" className={names} data-tip={absent ? missing : tip} onClick={open}>{body}</button>;
}

/** Below or above zero, as a class name. A change that rounds to nothing stays grey. */
export const signClass = (value: number | null | undefined, unit = "", digits?: number) => {
  const text = delta(value, unit, digits);
  return text === NOT_REPORTED ? undefined : text.startsWith("+") ? s.up : text.startsWith("\u2212") ? s.down : s.flat;
};

/** A change or a distance from normal: always signed, red below and teal above. */
export function Delta({ className, ...props }: Omit<NumProps, "change" | "lead">) {
  const unit = props.unit ?? props.of?.unit ?? "", value = props.value === undefined ? props.of?.value : props.value;
  return <Num {...props} change className={cx(signClass(value, unit, props.digits), className)} />;
}
