import { useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useApi } from "@/api/hooks";
import { SNAPSHOT } from "@/api/snapshot";
import { Button, Calendar, ClassTag, countdown, day, IconButton, moment, period, Popover, productColour, Segmented, Select, shortDay, TextButton, type Option } from "@/ui";
import { filterOptions, OptionList, useList } from "@/ui/Select";
import { Icon } from "@/ui/icons";
import { useForecast } from "./forecast";
import { freshness, placeOf } from "./freshness";
import { useShortcut } from "./keys";
import { hasScreen } from "./links";
import { latestPeriod, useMeta, usePeriod, useVocab } from "./meta";
import { useSheet } from "./Nav";
import { EARLIEST, FIRST, isDay, stepPeriod, today } from "./periods";
import { usePrefs } from "./prefs";
import { MODES, WORKSPACES } from "./registry";
import { ReleaseTable } from "./ReleaseTable";
import { useSearchItems } from "./search";
import { Settings } from "./Settings";
import { EngineNote, SiteFreshness } from "./SiteStatus";
import { useApp, type Freq, type Mode } from "./store";
import { useNow } from "./useNow";
import { useOpener } from "./useOpener";
import s from "./shell.module.css";

export function TopBar({ onHelp }: { onHelp: () => void }) {
  return (
    <header className={s.bar}>
      <IconButton className={s.menu} icon="sidebar" label="Screens" onClick={() => useSheet.setState({ isOpen: true })} />
      <a className={s.brand} href={import.meta.env.BASE_URL} onClick={(e) => { if (e.ctrlKey || e.metaKey) return; e.preventDefault(); if (WORKSPACES[0]) useApp.getState().open(WORKSPACES[0].id); }}>
        <svg width={16} height={16} viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth={1.3} aria-hidden="true"><path d="M4 2.5h8M4 13.5h8M2.8 6.1h10.4M2.8 9.9h10.4M4 2.5C2.5 6 2.5 10 4 13.5M12 2.5c1.5 3.5 1.5 7.5 0 11" /></svg>
        BARREL
      </a>
      <div className={s.controls}>
        <Subject />
        <DateStepper />
        <AsOf />
        {MODES.length > 1 && <ModeSwitch />}
      </div>
      <span className={s.space} />
      <Search />
      {SNAPSHOT ? <><EngineNote /><SiteFreshness /></> : <Freshness />}
      <Settings onHelp={onHelp} />
    </header>
  );
}

const TIERS: Record<string, string> = { primary: "Main products", biofuel: "Biofuels", component: "Grades and components", other: "Total" };
const ORDER = ["primary", "biofuel", "component", "other"];

function Subject() {
  const vocab = useVocab(), product = useApp((a) => a.product), region = useApp((a) => a.region), set = useApp((a) => a.set);
  const products = useMemo(() => [...vocab.products].sort((a, b) => ORDER.indexOf(a.tier) - ORDER.indexOf(b.tier)).map((p): Option => ({
    value: p.id, label: p.name, brief: p.short, group: TIERS[p.tier], colour: productColour(p.id),
    hint: !p.monthly_regions.length ? "inventories only" : !p.weekly_regions.length ? "monthly" : undefined,
  })), [vocab]);
  const regions = useMemo(() => vocab.regions.map((r): Option => ({
    value: r.id, label: r.name, group: r.level === "national" ? "Country" : r.level === "padd" ? "PADDs" : "Parts of the East Coast", hint: r.level === "subpadd" ? "no balance" : undefined,
  })).sort((a, b) => ["Country", "PADDs", "Parts of the East Coast"].indexOf(a.group!) - ["Country", "PADDs", "Parts of the East Coast"].indexOf(b.group!)), [vocab]);
  return (
    <>
      <Select label="Product" width="var(--w-product)" value={product} options={products} onChange={(p) => set({ product: p })} />
      <Select label="Region" width="var(--w-region)" value={region} options={regions} onChange={(r) => set({ region: r })} />
    </>
  );
}

/** The period on screen. In forecast mode it goes on past the last report, for as many months as BARREL forecasts. */
function DateStepper() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), forecast = useForecast({ product, region }), ahead = forecast?.month ?? null;
  const { freq, latest, shown: published } = usePeriod(), shown = ahead?.month ?? published, last = forecast?.months.at(-1)?.month ?? latest;
  const set = useApp((a) => a.set), box = useOpener();
  // Without a date the screen shows the latest report, or the running month in forecast mode. There the latest report needs its date.
  const choose = (date: string) => set({ at: date === latest && last === latest ? null : date });
  const go = (steps: number) => {
    if (!shown || !last) return;
    const next = stepPeriod(shown, freq, steps);
    if (next >= FIRST[freq]) choose(next > last ? last : next);
  };
  useShortcut("[", freq === "M" ? "Back one month" : "Back one week", () => go(-1));
  useShortcut("]", freq === "M" ? "Forward one month" : "Forward one week", () => go(1));
  const word = freq === "M" ? "month" : "week", newest = !shown || shown === last;
  return (
    <>
      <Segmented<Freq> label="Frequency" value={freq} onChange={(f) => set({ freq: f })} options={[{ value: "M", label: "Monthly" }, { value: "W", label: "Weekly" }]} />
      <div className={s.together}>
        <IconButton className={s.step} icon="left" label={`Previous ${word} ( [ )`} disabled={!shown || shown <= FIRST[freq]} onClick={() => go(-1)} />
        <button type="button" className={s.date} aria-label={`Choose the ${word} on screen`} {...box.button}>{shown ? period(shown, freq) : "Loading"}{ahead && <ClassTag of={ahead.kind === "forecast" ? "FORECAST" : "ESTIMATED"} />}</button>
        <IconButton className={s.step} icon="right" label={`Next ${word} ( ] )`} disabled={newest} onClick={() => go(1)} />
      </div>
      {box.open && shown && latest && last && (
        <Popover anchor={box.anchor} onClose={box.close} align="center" label={`Choose a ${word}`}>
          <Calendar unit={word} value={shown} min={FIRST[freq]} max={last} onPick={(d) => { choose(d); box.close(); box.anchor.current?.focus(); }} />
          {last > latest && <p className={s.ahead}>Months after {period(latest, freq)} are forecasts. A screen without a forecast keeps the latest report.</p>}
          {shown !== latest && <div className={s.sheetFoot} style={{ margin: "0 8px 8px" }}><Button small onClick={() => { choose(latest); box.close(); }}>{last > latest ? "Last reported" : "Latest"}: {period(latest, freq)}</Button></div>}
        </Popover>
      )}
    </>
  );
}

/** Rewind the whole application to what had been published by a date. */
function AsOf() {
  const asOf = useApp((a) => a.asOf), set = useApp((a) => a.set), box = useOpener(), now = today();
  const [typed, setTyped] = useState(""), [isSent, setSent] = useState(false);
  const choose = (date: string | null) => { set({ asOf: date === now ? null : date, at: null }); setTyped(""); box.close(); box.anchor.current?.focus(); };
  const isRight = isDay(typed) && typed >= EARLIEST && typed <= now, isWrong = !!typed && !isRight && (isSent || typed.length >= 10);
  const send = (e: KeyboardEvent) => { if (e.key !== "Enter") return; e.preventDefault(); if (isRight) choose(typed); else setSent(true); };
  return (
    <>
      <button type="button" className={`${s.date} ${s.asOf} ${asOf ? "" : s.hideNarrow}`} data-on={!!asOf} data-tip={asOf ? "Only data published by this date is on screen." : "See only what had been published by a past date."} {...box.button}>
        {asOf ? `As of ${day(asOf)}` : "As of today"}
      </button>
      {box.open && (
        <Popover anchor={box.anchor} onClose={box.close} align="center" label="Point in time" className={s.sheet} style={{ width: 256 }}>
          <h3>Show what was known by</h3>
          <input className={s.dateInput} aria-label="Date, as year-month-day" aria-invalid={isWrong} placeholder="YYYY-MM-DD" value={typed} inputMode="numeric" onChange={(e) => { setTyped(e.target.value.trim()); setSent(false); }} onKeyDown={send} />
          {isWrong && <p className={s.wrong} role="alert">Type a day from {day(EARLIEST)} to today, such as 2025-03-10.</p>}
          <div style={{ margin: "0 -12px" }}><Calendar unit="day" value={asOf ?? now} min={EARLIEST} max={now} onPick={choose} /></div>
          <p>Hides everything EIA published after this date. The values are today's revised figures, because EIA does not offer past versions for download.</p>
          {asOf && <div className={s.sheetFoot}><Button small onClick={() => choose(null)}>Back to today</Button></div>}
        </Popover>
      )}
    </>
  );
}

function ModeSwitch() {
  const mode = useApp((a) => a.mode), at = useApp((a) => a.at), set = useApp((a) => a.set), { latest } = usePeriod();
  // The forecast starts at the running month, and the other modes have no months ahead.
  const choose = (m: Mode) => set({ mode: m, ...((m === "forecast" || (at && latest && at > latest)) && { at: null }) });
  return <Segmented<Mode> label="Mode" value={mode} onChange={choose} options={MODES.map((m) => ({ value: m, label: m[0]!.toUpperCase() + m.slice(1) }))} />;
}

function Search() {
  const [open, setOpen] = useState(false), [query, setQuery] = useState("");
  const box = useRef<HTMLDivElement>(null), input = useRef<HTMLInputElement>(null), before = useRef<Element | null>(null);
  const { options, run } = useSearchItems(open);
  const results = useMemo(() => filterOptions(options, query).slice(0, 60), [options, query]);
  const close = () => { setOpen(false); setQuery(""); };
  const pick = (o: Option) => { close(); input.current?.blur(); run(o.value); };
  const list = useList(results, pick);
  useShortcut("/", "Search", () => input.current?.focus());
  // Esc leads back to where the reader was, such as a cell of a table.
  const leave = () => { close(); input.current?.blur(); if (before.current instanceof HTMLElement && before.current.isConnected) before.current.focus({ preventScroll: true }); };
  const key = (e: KeyboardEvent) => { if (open) list.onKey(e); };
  return (
    <div ref={box} className={s.search} role="search">
      <Icon name="search" size={14} />
      <input ref={input} role="combobox" aria-label="Search screens, products, regions and refineries" aria-expanded={open} aria-autocomplete="list" aria-controls={open ? list.id : undefined} aria-activedescendant={open && results.length ? `${list.id}-${list.active}` : undefined}
        placeholder="Search" autoComplete="off" spellCheck={false} value={query} onFocus={(e) => { before.current = e.relatedTarget; list.setActive(0); setOpen(true); }} onBlur={close} onChange={(e) => { setQuery(e.target.value); list.setActive(0); setOpen(true); }} onKeyDown={key} />
      {!open && <kbd aria-hidden="true">/</kbd>}
      {open && (
        <Popover anchor={box} onClose={leave} align="end" className={s.results}>
          <OptionList options={results} active={list.active} id={list.id} label="Search results" onPick={pick} onActive={list.setActive} empty={`Nothing matches "${query}".`} />
        </Popover>
      )}
    </div>
  );
}

function Freshness() {
  const { data: meta } = useMeta(), now = useNow(), box = useOpener(), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined;
  const checks = useApi("/api/data/checks", undefined, { enabled: box.open }), failed = checks.data?.checks.filter((c) => !c.ok) ?? [];
  if (!meta) return null;
  const week = latestPeriod(meta, "W"), { state, label, words } = freshness(meta, now), openData = (params: Record<string, string>) => { box.close(); useApp.getState().open("data", { params }); };
  const next = meta.releases.filter((r) => Date.parse(r.next_release_at) > now).sort((a, b) => a.next_release_at.localeCompare(b.next_release_at))[0];
  return (
    <>
      <button type="button" className={s.fresh} aria-label="Data freshness" data-tip={meta.as_of ? undefined : [words, ...meta.problems.map((p) => p.text)].join("\n")} {...box.button}>
        {meta.as_of ? <>Weekly data to <b>{week && shortDay(week)}</b></> : (
          <><span className={s.dot} data-state={state} />{state === "ok" && next ? <><span>Next report in</span><b>{countdown(Date.parse(next.next_release_at) - now)}</b></> : <b className={s.why}>{label}</b>}</>
        )}
      </button>
      {box.open && (
        <Popover anchor={box.anchor} onClose={box.close} align="end" label="Data freshness" className={s.sheet}>
          <h3>{meta.as_of ? `Data published by ${day(meta.as_of)}` : words}</h3>
          {!meta.as_of && meta.problems.map((p) => <p key={p.text} className={s.problem}>{p.text} {hasScreen("data") && <TextButton onClick={() => openData(placeOf(p))}>{p.source ? "Show this source" : "Show the checks"}</TextButton>}</p>)}
          <ReleaseTable meta={meta} zone={zone} />
          <div className={s.rule} />
          <dl className={s.facts}>
            {meta.retrieved_at && <><dt>Downloaded</dt><dd>{moment(meta.retrieved_at, zone)}{meta.offline ? ", offline mode" : ""}</dd></>}
            {meta.reference_set && <><dt>Period</dt><dd>{meta.reference_set}</dd></>}
            <dt>Data checks</dt><dd>{meta.checks_passed} of {meta.checks_total} passed{failed.map((c) => <small key={c.name} data-tip={c.detail}>Not passed: {c.name}</small>)}</dd>
            <dt>Dataset</dt><dd>{meta.dataset_version}</dd>
            {Object.entries(meta.failed_features).map(([name, why]) => <FailedFeature key={name} name={name} why={why} />)}
          </dl>
          {/* That screen refreshes the data, and shows each source and each check. */}
          {hasScreen("data") && <div className={s.sheetFoot}><Button small onClick={() => openData(meta.problems.length ? placeOf(meta.problems[0]) : failed.length && state === "ok" ? { tab: "checks" } : {})}>Open data and methods</Button></div>}
        </Popover>
      )}
    </>
  );
}

const FailedFeature = ({ name, why }: { name: string; why: string }) => <><dt>Not running</dt><dd>{name}: {why}</dd></>;
