import { useMemo, type ReactNode } from "react";
import { Button, cx, num, NumberBox, Select, Skeleton, Slider, TextButton, type Option } from "@/ui";
import type { List, Live, Parameters, Result } from "./data";
import { changesIn, USUAL, type Run } from "./settings";
import s from "./process.module.css";

interface ControlsProps { live: Live<Result>; run: Run; setRun: (run: Run) => void; parameters: Parameters | undefined; isListed: boolean; onList: () => void }

/** Highest crude run that the model takes, in percent of calendar-day capacity. */
const MOST = 120;

/** What the reader can change about the whole plant, in one row above the diagram. Units have their switches in the diagram itself. */
export function Controls({ live, run, setRun, parameters, isListed, onList }: ControlsProps) {
  const r = live.shown, choices = useMemo(() => crudes(parameters), [parameters]), size = r?.plant.capacity.value ?? 0, usual = r?.base_utilization.value ?? 0, count = changesIn(run);
  const pct = run.rate?.unit === "pct" ? run.rate.value : run.rate && size ? (100 * run.rate.value) / size : usual;
  const setPct = (value: number) => setRun({ ...run, rate: Math.abs(value - usual) < 0.05 ? undefined : { unit: "pct", value } });
  const setKbd = (value: number | null) => setRun({ ...run, rate: value === null || Math.abs((100 * value) / size - usual) < 0.02 ? undefined : { unit: "kbd", value } });
  const kbd = run.rate?.unit === "kbd" ? run.rate.value : (pct * size) / 100, digits = size >= 100 ? 0 : size >= 10 ? 1 : 2;
  return (
    <div className={s.controls} role="group" aria-label="Settings of the run">
      <Cell wide title="Crude run" note={r && <span data-tip={r.base_utilization.note ?? undefined}>usual {num(usual, "%")}%</span>}>
        {!r ? <Skeleton rows={1} /> : (
          <>
            <Slider compact label="Crude run, percent of capacity" value={Number(pct.toFixed(2))} original={Number(usual.toFixed(2))} source="" min={1} max={MOST} step={0.5} digits={1} unit="%" onChange={setPct} />
            <NumberBox label="Crude run, thousand barrels a day" value={Number(kbd.toFixed(3))} onChange={setKbd} min={size * 0.01} max={size * (MOST / 100)} step={size >= 200 ? 10 : 1} digits={digits} unit="kb/d" changed={!!run.rate} width={44} />
          </>
        )}
      </Cell>
      <Cell title="Crude" note={r && <span data-tip={r.crude.note ?? undefined}>{num(r.crude.gravity, "", 1)} °API, {num(r.crude.sulfur, "", 2)}% sulfur</span>}>
        <Select label="Crude" value={run.crude ?? ""} width="100%" disabled={!parameters} onChange={(id) => setRun({ ...run, crude: id || undefined })} options={choices} />
      </Cell>
      <Cell wide title="More gasoline or more diesel" note={run.shift === 0 ? "usual" : run.shift < 0 ? "towards gasoline" : "towards diesel"}>
        <Slider compact label="From most gasoline, minus 100, to most diesel, 100" value={run.shift} original={0} source="" min={-100} max={100} step={5} digits={0} unit="%" disabled={!r} onChange={(shift) => setRun({ ...run, shift })} />
      </Cell>
      <Cell title="Extra gain or loss" note="of crude">
        <NumberBox label="Extra volume gain, percent of crude. A minus sign makes it a loss" value={run.gain} onChange={(gain) => setRun({ ...run, gain: gain ?? 0 })} min={-5} max={5} step={0.1} digits={1} unit="%" changed={run.gain !== 0} width={36} disabled={!r} />
      </Cell>
      <div className={s.end}>
        <Button small aria-pressed={isListed} onClick={onList} data-tip="Every number that the model uses, with its range and source">Assumptions{Object.keys(run.own).length > 0 && ` (${Object.keys(run.own).length} yours)`}</Button>
        {count > 0 ? <TextButton onClick={() => setRun(USUAL)}>Back to the usual run</TextButton> : <span className={s.quiet}>This is the usual run</span>}
      </div>
    </div>
  );
}

const Cell = ({ title, note, wide, children }: { title: string; note?: ReactNode; wide?: boolean; children: ReactNode }) => (
  <div className={cx(s.cell, wide && s.wide)}><p><b>{title}</b>{note && <span>{note}</span>}</p><div>{children}</div></div>
);

/** The usual crude first, then real crudes from light to heavy, then the averages of the regions. */
function crudes(parameters: Parameters | undefined): Option[] {
  if (!parameters) return [{ value: "", label: "Usual crude" }];
  const { usual_crude: usual, crudes: all } = parameters, words = (c: Parameters["crudes"][number]) => `${num(c.gravity, "", 1)} °API, ${num(c.sulfur, "", 2)}% S`, option = (group: string) => (c: Parameters["crudes"][number]): Option => ({ value: c.id, label: c.name, group, hint: words(c) });
  const real = all.filter((c) => c.basis === "published").sort((a, b) => b.gravity - a.gravity), averages = all.filter((c) => c.basis !== "published");
  return [{ value: "", label: usual.name, brief: `Usual: ${usual.name}`, group: "Usual crude", hint: words(usual) }, ...real.map(option("Crudes with a published assay")), ...averages.map(option("Averages of a region"))];
}

/** Regions, average plants and refineries, as one list to choose the plant of the model from. */
export function subjects(list: List | undefined, choices: Parameters | undefined): Option[] {
  const sizes = (list?.refineries ?? []).filter((r) => r.capacity_kbd > 0), padds = new Map(list?.options.padd.map((p) => [p.id, p.name]));
  return [
    ...(choices?.regions ?? []).map((r): Option => ({ value: r.id, label: r.name, group: r.id.startsWith("RD_") ? "Refining districts" : "Regions, all refineries added together", words: `${r.id} region` })),
    ...(choices?.types ?? []).map((t): Option => ({ value: `type-${t.id}`, label: t.name, group: "Average US plant of a type", hint: `${t.sites} sites`, words: `${t.what} simple conversion complex` })),
    ...["P1", "P2", "P3", "P4", "P5"].flatMap((padd) => sizes.filter((r) => r.padd === padd).map((r): Option => ({ value: r.id, label: r.name, group: `Refineries, ${padds.get(padd) ?? padd}`, hint: `${num(r.capacity_kbd, "kb/d")} kb/d`, words: `${r.operator} ${r.parent} ${r.site} ${r.state}` }))),
  ];
}
