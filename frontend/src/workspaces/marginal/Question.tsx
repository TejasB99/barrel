import { useMemo } from "react";
import { addDays } from "@/app/periods";
import { useApp } from "@/app/store";
import { useOpener } from "@/app/useOpener";
import { Button, Calendar, Checkbox, Combobox, cx, day, inSentence, NumberBox, Popover, Select, TextButton, type Option } from "@/ui";
import { gradeOf, isIn, marketOf, WAYS, type Ask, type Catalogue, type Way } from "./ask";
import type { Result } from "./data";
import s from "./supply.module.css";

const WAY_NAMES: Record<Way, string> = { pipeline: "Pipeline", marine: "Ship", rail: "Rail", truck: "Truck" };

interface QuestionProps {
  catalogue: Catalogue; ask: Ask; change: ReturnType<typeof import("./ask").useAsk>["change"];
  /** The destination and grade in force. */
  to: string; grade: string;
  answer: Result | undefined;
}

/** What is needed, where, when, and by which means. Every control starts from a stated default, and one button brings them all back. */
export function Question({ catalogue, ask, change, to, grade, answer }: QuestionProps) {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), { defaults } = catalogue, isGasoline = catalogue.products.some((p) => p.id === "GASOLINE" && p.grades.some((g) => g.id === grade)), order = ask.order ?? defaults.order_date, need = ask.need ?? addDays(order, 30);
  const places = useMemo(() => [...catalogue.destinations].sort((a, b) => a.region.localeCompare(b.region) || a.name.localeCompare(b.name)).map((d): Option => ({ value: d.id, label: d.name, group: d.region_name, hint: d.has_price ? "public price" : undefined })), [catalogue]);
  const grades = useMemo(() => catalogue.products.flatMap((p) => p.grades.map((g): Option => ({ value: g.id, label: g.name, group: p.name }))), [catalogue]);

  /** A place in another region moves every screen there, and so does a grade of another product. */
  const go = (id: string | null) => {
    const place = catalogue.destinations.find((d) => d.id === id);
    if (!place || place.id === to) return;
    const home = isIn(place.region, region) ? region : place.region;
    change({ to: place.id === marketOf(home) ? undefined : place.id }, home === region ? undefined : { region: home });
  };
  const pick = (id: string) => {
    const kind = catalogue.products.find((p) => p.grades.some((g) => g.id === id))!, stays = kind.grades.some((g) => g.id === grade);
    change({ grade: stays && id === gradeOf(product, to) ? undefined : id }, stays ? undefined : { product: kind.id });
  };

  const trips = new Map(answer?.modes.map((m) => [m.mode as Way, m.trips])), on = ask.ways.length ? ask.ways : [...WAYS], some = WAYS.filter((w) => trips.get(w) !== 0), used = some.filter((w) => on.includes(w));
  const allow = (way: Way, yes: boolean) => { const next = WAYS.filter((w) => (w === way ? yes : on.includes(w))); change({ ways: next.length === WAYS.length ? [] : next }); };
  const isChanged = !!(ask.to || ask.grade || ask.kb || ask.days || ask.order || ask.need || ask.ways.length || ask.rvp || ask.own.length || ask.edits.length || Object.keys(ask.waits).length);
  const when = (value: string, usual: string) => (value === usual ? undefined : value);

  return (
    <div className={s.question} role="group" aria-label="What you need">
      <label className={s.ask}>To <Combobox label="Destination" value={to} onChange={go} options={places} width={172} /></label>
      <Select label="Grade" value={grade} onChange={pick} options={grades} width={176} />
      <span className={s.ask}>
        <NumberBox label="Volume, thousand barrels" value={ask.kb ?? defaults.volume_kb} changed={ask.kb !== undefined} onChange={(v) => change({ kb: v === null || v === defaults.volume_kb ? undefined : v })} unit="kb" min={1} max={100_000} step={50} digits={0} width={42} tip="Thousand barrels. One medium tanker carries about 300." />
        over
        <NumberBox label="Days over which the volume is lifted" value={ask.days ?? defaults.window_days} changed={ask.days !== undefined} onChange={(v) => change({ days: v === null || v === defaults.window_days ? undefined : Math.round(v) })} unit="days" min={1} max={365} step={5} digits={0} width={26} tip="A longer period leaves more room on each route" />
      </span>
      {isGasoline && (
        <span className={s.ask}>RVP
          <NumberBox label="Vapor pressure (RVP) of your gasoline, psi" value={ask.rvp ?? null} changed={ask.rvp !== undefined} onChange={(v) => change({ rvp: v ?? undefined })} unit="psi" placeholder="none" min={5} max={16} step={0.1} digits={1} width={30} tip="Reid vapor pressure. BARREL needs it to check the gasoline rules at the destination on the day of arrival." />
        </span>
      )}
      <Day name="Order" value={order} min={defaults.order_date} max={addDays(defaults.order_date, 365)} changed={!!ask.order} onPick={(d) => change({ order: when(d, defaults.order_date), need: d >= need ? undefined : ask.need })} />
      <Day name="Need by" value={need} min={order} max={addDays(order, 365)} changed={!!ask.need} onPick={(d) => change({ need: when(d, addDays(order, 30)) })} />
      <span className={s.ways} role="group" aria-label="Transport to allow">
        {WAYS.map((w) => {
          const none = trips.get(w) === 0, only = used.length === 1 && used[0] === w;
          return <span key={w} data-tip={none ? `BARREL has no trip to ${answer!.destination.name} by ${inSentence(WAY_NAMES[w])}.` : only ? "At least one way of transport must stay." : undefined}><Checkbox checked={!none && on.includes(w)} disabled={none || only} onChange={(yes) => allow(w, yes)}>{WAY_NAMES[w]}</Checkbox></span>;
        })}
      </span>
      {isChanged && <TextButton className={s.reset} onClick={() => change({ to: undefined, grade: undefined, kb: undefined, days: undefined, order: undefined, need: undefined, ways: [], rvp: undefined, own: [], edits: [], waits: {} })}>Start again</TextButton>}
    </div>
  );
}

function Day({ name, value, min, max, changed, onPick }: { name: string; value: string; min: string; max: string; changed: boolean; onPick: (date: string) => void }) {
  const box = useOpener();
  return (
    <>
      <Button className={cx(changed && s.changed)} {...box.button}><span className={s.quiet}>{name}</span>{day(value)}</Button>
      {box.open && <Popover anchor={box.anchor} onClose={box.close} label={name}><Calendar unit="day" value={value} min={min} max={max} onPick={(d) => { onPick(d); box.close(); box.anchor.current?.focus(); }} /></Popover>}
    </>
  );
}
