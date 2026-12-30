import { useMemo } from "react";
import { useOpener } from "@/app/useOpener";
import { Calendar, Combobox, day as dayName, Popover, type Option } from "@/ui";
import type { Area } from "./data";
import s from "./specs.module.css";

/** Where and when: the two choices that more than one panel offers. Each one changes the whole screen. */

interface AreaPickerProps {
  label: string;
  /** Every area of the year. */
  areas: readonly Area[];
  regionName: (id: string) => string;
  /** The area on screen. Left out, the box is empty and only finds another one. */
  value?: string;
  placeholder?: string;
  width: number;
  onPick: (area: Area) => void;
}

/** Find an area by its name, its state or a part of either. */
export function AreaPicker({ label, areas, regionName, value, placeholder, width, onPick }: AreaPickerProps) {
  // The largest market of a region comes first, so "Philadelphia" finds the city before its suburb in Maryland.
  const options = useMemo(() => [...areas].sort((a, b) => a.padd.localeCompare(b.padd) || (b.share.value ?? 0) - (a.share.value ?? 0)).map((a): Option => ({ value: a.id, label: a.label, group: regionName(a.padd), words: `${a.state} ${a.name}` })), [areas, regionName]);
  return <Combobox label={label} placeholder={placeholder} value={value ?? null} onChange={(id) => { const area = areas.find((a) => a.id === id); if (area) onPick(area); }} options={options} width={width} />;
}

/** A day as a button that opens a calendar. */
export function DayButton({ label, day, range, onPick }: { label: string; day: string; range: { first: string; last: string }; onPick: (day: string) => void }) {
  const { button, anchor, open, close } = useOpener();
  return (
    <>
      <button type="button" className={s.date} aria-label={`${label}. Now ${dayName(day)}`} {...button}>{dayName(day)}</button>
      {open && (
        <Popover anchor={anchor} onClose={close} label={label}>
          <Calendar unit="day" value={day} min={range.first} max={range.last} onPick={(d) => { onPick(d); close(); anchor.current?.focus(); }} />
        </Popover>
      )}
    </>
  );
}
