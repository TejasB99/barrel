import { useMemo, useState, type ReactNode } from "react";
import { SNAPSHOT } from "@/api/snapshot";
import { useShortcut } from "@/app/keys";
import { useParam } from "@/app/params";
import { change, discard, isDraft, isSaved, restore, runNow, startDraft, undo, useDrafts, useTemplates, type Scenario, type ScenarioState } from "@/app/scenario";
import { linkTo } from "@/app/scenarioLink";
import { useApp } from "@/app/store";
import { Button, Checkbox, Combobox, ErrorNote, Icon, NumberField, Skeleton, TextButton, cx, moment, num, shortDay, shortSpan, toast, withUnit } from "@/ui";
import { EMPTY, freeName, NEW, newResponse, newShock, responsesOf, useChoices, useForms, useOptionsTrouble, usePlace, useSavedList, type Forms, type Used } from "./data";
import { putResponse, putShock, reach, takeResponse, takeShock } from "./edit";
import { Field, type Known } from "./Fields";
import { DeleteDialog, SaveDialog, useSaveOver } from "./Save";
import { placeText, responseText, sizeText, timeText, type Fields, type Options, type Response, type Shock } from "./words";
import s from "./scenarios.module.css";

/** What happens, and what the market does about it. Every change makes an unsaved copy, so nothing here can damage a ready-made or saved scenario. */
export function Inputs({ state, onCompare }: { state: ScenarioState; onCompare: () => void }) {
  const { spec } = state, forms = useForms(state), trouble = useOptionsTrouble(), [open, setOpen] = useParam("row", ""), place = usePlace(), auto = useDrafts((d) => d.auto), edit = (make: (s: Scenario) => Scenario) => change(state, make), toggle = (row: string) => setOpen(open === row ? null : row);
  return (
    <section className={s.inputs} aria-label="Inputs of the scenario">
      <Picker state={state} />
      <div className={cx(s.scroller, "fades")}>
        {!spec || !forms ? (spec && trouble ? <ErrorNote inline title="The inputs could not be loaded" {...trouble} /> : state.error ? null : <Skeleton rows={10} />) : (
          <>
            <Shocks {...{ state, spec, forms, open, toggle, edit, place }} onAdded={setOpen} />
            <Responses {...{ state, spec, forms, open, toggle, edit, place }} onAdded={setOpen} />
            <section className={s.group}>
              <h3>Settings</h3>
              <NumberField label={`Days shown after ${shortDay(state.origin ?? forms.options.origin)}`} value={spec.horizon_days} original={forms.before?.horizon_days ?? EMPTY.horizon_days} source="" unit="days" min={forms.options.horizon.low!} max={forms.options.horizon.high!} step={7} digits={0} onChange={(v) => edit((x) => ({ ...x, horizon_days: v }))} />
              {spec.shocks?.some((x) => forms.options.refining.includes(x.type)) && (
                <div className={s.line} data-tip={forms.options.share.about}><Checkbox checked={spec.share_loss} onChange={(v) => edit((x) => ({ ...x, share_loss: v }))}>{forms.options.share.title}</Checkbox></div>
              )}
              <Changed spec={spec} known={state.result} edit={edit} />
            </section>
          </>
        )}
      </div>
      <Foot state={state} auto={auto} onCompare={onCompare} />
    </section>
  );
}

// Which scenario

function Picker({ state }: { state: ScenarioState }) {
  const { id, source, note, origin } = state, choices = useChoices(true), { data: templates } = useTemplates(), { data: saved, error: lost, refetch } = useSavedList(), drafts = useDrafts((d) => d.drafts), [ask, setAsk] = useState<"rename" | "delete" | null>(null);
  const template = !isDraft(id) && source.kind === "template" ? templates?.templates.find((t) => t.id === id.split(":")[0]) : undefined, kept = isSaved(id) ? saved?.items.find((x) => x.id === id) : undefined, hasOrigin = source.kind === "template" || source.kind === "saved";
  const pick = (next: string | null) => {
    if (next === NEW && origin) { const { id: free, name } = freeName(NEW, EMPTY.name); startDraft({ kind: "new", id: free, name }, { ...EMPTY, name }, origin); }
    else if (next) useApp.getState().set({ scenario: next });
  };
  // One click takes many changes away, so one click brings them back.
  const throwAway = () => { const draft = drafts[id]!; discard(id); toast(hasOrigin ? "The original is back." : `"${draft.spec.name}" is gone.`, { action: { label: "Undo", run: () => restore(id, draft) } }); };
  useShortcut("z", "Take back the last change of the scenario", () => undo(id), !!drafts[id]?.past.length);
  return (
    <div className={s.picker}>
      <Combobox label="Scenario" width={300} value={choices.some((c) => c.value === id) ? id : null} options={choices} placeholder="Choose a scenario" onChange={pick} />
      {template && <p>{template.about} {template.size}{template.compare && <>{" "}<TextButton onClick={() => useApp.getState().set({ params: { view: "compare", ids: template.scenarios.map((_, i) => (i ? `${template.id}:${i + 1}` : template.id)).join(","), show: "output" } })}>Compare them</TextButton></>}</p>}
      {kept && <p>Saved {moment(kept.updated)}. <TextButton onClick={() => setAsk("rename")}>Rename</TextButton> <TextButton onClick={() => setAsk("delete")}>Delete</TextButton></p>}
      {isDraft(id) && drafts[id] && (
        <p>
          {hasOrigin ? `Changed from the ${source.kind === "saved" ? "saved" : "ready-made"} scenario, and not saved yet.` : "Not saved yet."}{" "}
          {drafts[id].past.length > 0 && <><TextButton onClick={() => undo(id)} data-tip="Take back the last change (Z)">Undo</TextButton>{" or "}</>}<TextButton onClick={throwAway}>{drafts[id].past.length ? (hasOrigin ? "go back to the original" : "throw it away") : hasOrigin ? "Go back to the original" : "Throw it away"}</TextButton>
        </p>
      )}
      {note && <p>{note}</p>}
      {lost && <p role="alert">Your saved scenarios could not be loaded. <TextButton onClick={() => void refetch()}>Try again</TextButton></p>}
      {saved?.problems.map((x) => <p key={x} className={s.warning}>{x}</p>)}
      {ask === "rename" && <SaveDialog state={state} rename onClose={() => setAsk(null)} />}
      {ask === "delete" && <DeleteDialog id={id} name={kept?.name ?? ""} onClose={() => setAsk(null)} />}
    </div>
  );
}

// Shocks and responses

interface ListProps {
  state: ScenarioState; spec: Scenario; forms: Forms; open: string; place: { region: string; product: string };
  toggle: (row: string) => void; edit: (make: (s: Scenario) => Scenario) => void; onAdded: (row: string | null) => void;
}
/** Fields that say what and where come first, then when. */
const LAST = ["start", "days", "recovery", "recovery_days", "label"], order = (name: string) => LAST.indexOf(name);

function Shocks({ state, spec, forms, open, toggle, edit, onAdded, place }: ListProps) {
  const { options, plants } = forms, shocks = spec.shocks ?? [], full = shocks.length >= options.max_shocks, nameOf = (type: string) => options.shocks.find((x) => x.type === type)?.name ?? type;
  const { origin = "" } = state, put = (id: string, patch: Fields) => edit((x) => reach(putShock(x, state.result, id, patch), origin));
  const add = (shock: Shock) => { const taken = new Set(shocks.map((x) => x.id)); let n = 1; while (taken.has(`s${n}`)) n += 1; edit((x) => reach({ ...x, shocks: [...(x.shocks ?? []), { ...shock, id: `s${n}` }] }, origin)); onAdded(`s${n}`); };
  return (
    <section className={s.group}>
      <header><h3>What happens</h3>
        <Combobox label="Add a shock" width={128} value={null} placeholder={full ? "Twelve at most" : "Add a shock"} options={full ? [] : options.shocks.map((x) => ({ value: x.type, label: x.name, disabled: !x.available, hint: x.available ? undefined : "not available yet", words: x.about }))}
          onChange={(type) => type && add(newShock(type as Shock["type"], options, place))} />
      </header>
      {!shocks.length && (
        <>
          <p className={s.quiet}>Nothing yet, so stocks follow the baseline. Choose what goes wrong.</p>
          <ul className={s.types}>{options.shocks.map((x) => <li key={x.type}><button type="button" disabled={!x.available} data-tip={x.available ? x.about : x.reason ?? undefined} onClick={() => add(newShock(x.type as Shock["type"], options, place))}>{x.name}</button></li>)}</ul>
        </>
      )}
      <ul>
        {shocks.map((x) => (
          <Row key={x.id} id={x.id!} isOpen={open === x.id} onToggle={toggle} isOn={x.enabled !== false} onSwitch={(on) => put(x.id!, { enabled: on })} name={x.label || nameOf(x.type)} figure={sizeText(x, (id) => plants.find((p) => p.value === id)?.kbd)} detail={`${placeText(x, (id) => plants.find((p) => p.value === id)?.label)}, ${timeText(x)}`}>
            <Form fields={options.shocks.find((o) => o.type === x.type)!.fields} all={x as unknown as Fields} known={forms.shock(x)} onChange={(patch) => put(x.id!, patch)} />
            <div className={s.rowFoot}>
              <Button small quiet disabled={full} onClick={() => add(x)}>Make a copy</Button>
              <Button small quiet onClick={() => { edit((y) => takeShock(y, x.id!)); toggle(x.id!); }}>Remove</Button>
            </div>
          </Row>
        ))}
      </ul>
      {state.result?.warnings.map((w) => <p key={w} className={cx(s.warning, !state.isCurrent && s.old)}>{w}</p>)}
    </section>
  );
}

/** Which fields count at the moment. The others would do nothing. */
function counts(name: string, x: Fields): boolean {
  if (name === "enabled" || (name === "unit" && "size" in x)) return false;          // the switch is in the row, and the unit beside the size
  if (name === "recovery_days") return x.recovery !== "immediate";
  if (x.refinery_id && (name === "region" || name === "capacity_kbd")) return false;
  if (Array.isArray(x.refinery_ids) && x.refinery_ids.length && name === "refining_pct") return false;
  if (name === "partner") return x.type === "receipts" || x.type === "runs";
  return true;
}

function Form({ fields, all, known, onChange }: { fields: Options["response_fields"]; all: Fields; known: Known; onChange: (patch: Fields) => void }) {
  const shown = useMemo(() => fields.filter((f) => counts(f.name, all)).sort((a, b) => order(a.name) - order(b.name)), [fields, all]);
  return <div className={s.form}>{shown.map((f) => <Field key={f.name} spec={f} all={all} known={known} onChange={onChange} />)}</div>;
}

function Responses({ state, spec, forms, open, toggle, edit, onAdded, place }: ListProps) {
  const { options } = forms, [showIdle, setIdle] = useState(false), isOwn = !!spec.responses, rows = useMemo(() => responsesOf(spec, state.result), [spec, state.result]), { isCurrent } = state;
  // A suggestion belongs to the last answer. Until the next one is here, nobody can edit it.
  const isLocked = !isOwn && !isCurrent;
  const put = (id: string, patch: Fields) => edit((x) => putResponse(x, state.result, id, patch));
  const add = (type: Response["type"]) => { const taken = new Set(rows.map((x) => x.spec.id)); let n = 1; while (taken.has(`r${n}`)) n += 1; edit((x) => ({ ...x, responses: [...rows.map((y) => y.spec), { ...newResponse(type, place), id: `r${n}` }] })); onAdded(`r${n}`); };
  const helps = ({ used, spec: r }: (typeof rows)[number]) => (r.enabled !== false && used ? used.product_volume : 0), busy = rows.filter((x) => helps(x) > 0.005 || open === x.spec.id || (isOwn && !x.used)).sort((a, b) => helps(b) - helps(a)), idle = rows.filter((x) => !busy.includes(x));
  const row = ({ spec: r, used }: (typeof rows)[number]) => (
      <Row key={r.id} id={r.id!} isOpen={open === r.id} onToggle={toggle} isOn={r.enabled !== false} isLocked={isLocked} onSwitch={(on) => put(r.id!, { enabled: on })} name={used && isSame(used, r) ? used.label : responseText(r, options)} isOld={!isCurrent}
        figure={helps({ spec: r, used }) > 0.005 ? withUnit(used!.product_volume, "MMbbl") : ""} detail={r.enabled === false ? "Off" : used ? useText(used) : "Not worked out yet"}>
        <Form fields={options.response_fields} all={r as unknown as Fields} known={forms.response(r, used, spec.horizon_days)} onChange={(patch) => put(r.id!, patch)} />
        {used && <p className={s.basis}>{used.basis}</p>}
        <div className={s.rowFoot}><Button small quiet disabled={isLocked} onClick={() => { edit((x) => takeResponse(x, state.result, r.id!)); toggle(r.id!); }}>Remove</Button></div>
      </Row>
  );
  return (
    <section className={s.group}>
      <header><h3>What the market does</h3>
        <Combobox label="Add a response" width={128} value={null} placeholder="Add a response" options={isLocked ? [] : options.responses.map((x) => ({ value: x.type, label: x.name }))} onChange={(type) => type && add(type as Response["type"])} />
      </header>
      {isOwn ? <p className={s.quiet}>Your own list. <TextButton onClick={() => edit((x) => ({ ...x, responses: null }))}>Let BARREL suggest</TextButton>{rows.length > 0 && <>{" or "}<TextButton onClick={() => edit((x) => ({ ...x, responses: [] }))}>assume none</TextButton></>}</p>
        : <p className={s.quiet}>{rows.length ? <>Suggested by BARREL. Change one, or <TextButton disabled={isLocked} onClick={() => edit((x) => ({ ...x, responses: [] }))}>assume none</TextButton>.</> : state.result ? "Nothing is short, so BARREL suggests no response." : "BARREL suggests responses when the scenario has run."}</p>}
      <ul className={cx(!isCurrent && !isOwn && s.old)}>{busy.map(row)}{showIdle && idle.map(row)}</ul>
      {idle.length > 0 && <button type="button" className={s.more} aria-expanded={showIdle} onClick={() => setIdle(!showIdle)}><Icon name={showIdle ? "down" : "right"} size={12} />{idleText(idle.length, idle.filter((x) => x.spec.enabled === false).length)}</button>}
    </section>
  );
}

const isSame = (a: Used, b: Response) => a.type === b.type && a.region === b.region && a.product === b.product && (!b.partner || a.partner === b.partner);
const idleText = (all: number, off: number) => (off === all ? `${all} switched off` : off ? `${all - off} not needed, ${off} switched off` : `${all} not needed`);
/** What a response really did in the last run. */
function useText(x: Used): string {
  if (x.volume <= 0.005 || !x.start || !x.end) return "Not needed";
  return `Up to ${num(x.peak, "kb/d", 0)} of ${num(x.limit, "kb/d", 0)} kb/d${x.type === "runs" ? " of crude" : ""}, ${shortSpan(x.start, x.end)}`;
}

/** One shock or response: a switch, a line that says it all, and the form under it. */
function Row({ id, name, figure, detail, isOn, isOpen, isLocked, isOld, onSwitch, onToggle, children }: { id: string; name: string; figure: string; detail: string; isOn: boolean; isOpen: boolean; isLocked?: boolean; isOld?: boolean; onSwitch: (on: boolean) => void; onToggle: (id: string) => void; children: ReactNode }) {
  return (
    <li className={cx(s.row, !isOn && s.off, isOpen && s.isOpen)}>
      <div className={s.rowHead}>
        <Checkbox checked={isOn} disabled={isLocked} onChange={onSwitch}><span className="sr">{name}</span></Checkbox>
        <button type="button" className={s.rowMain} aria-expanded={isOpen} disabled={isLocked && !isOpen} onClick={() => onToggle(id)}>
          <span className={s.rowName}>{name}</span><span className={cx(s.rowFigure, isOld && s.old)}>{figure}</span>
          <span className={cx(s.rowDetail, isOld && s.old)} data-tip-cut={detail}>{detail}</span><span className={s.rowArrow}><Icon name={isOpen ? "down" : "right"} size={12} /></span>
        </button>
      </div>
      {isOpen && <div className={s.rowBody}>{children}</div>}
    </li>
  );
}

/** Assumptions that the user changed elsewhere, so that no change is hidden. */
function Changed({ spec, known, edit }: { spec: Scenario; known: ScenarioState["result"]; edit: ListProps["edit"] }) {
  const [, setTab] = useParam("tab", "balance"), n = spec.overrides?.length ?? 0;
  if (!n) return null;
  const names = spec.overrides!.map((o) => known?.assumptions.find((a) => a.id === o.id)?.label ?? o.id);
  return <p className={s.quiet} data-tip={names.join(". ")}>{n === 1 ? "One changed assumption" : `${n} changed assumptions`}. <TextButton onClick={() => setTab("assumptions")}>Show</TextButton> <TextButton onClick={() => edit((x) => ({ ...x, overrides: [] }))}>Put back</TextButton></p>;
}

// Run, save, compare

function Foot({ state, auto, onCompare }: { state: ScenarioState; auto: boolean; onCompare: () => void }) {
  const { id, spec, isCurrent, isRunning, error, source } = state, [saving, setSaving] = useState(false), { save, isSaving } = useSaveOver(state), isKept = isSaved(id), isOver = isDraft(id) && source.kind === "saved";
  const run = () => { if (state.asked === spec && error) state.retry(); else runNow(id); }, isWaiting = !!spec && state.asked !== spec;
  // A scenario of the reader's own is in this browser only. The link holds the scenario itself, so it opens anywhere.
  const copy = () => void navigator.clipboard.writeText(linkTo({ spec: spec!, origin: state.origin! })).then(() => toast("Copied. The link holds the whole scenario."), () => toast("The browser did not allow copying", { bad: true }));
  useShortcut("r", "Run the scenario", run, isWaiting);
  return (
    <footer className={s.foot}>
      <div>
        <Button onClick={run} disabled={!spec || (!isWaiting && !error)} data-tip={isCurrent ? "The result is up to date" : isRunning && !isWaiting ? "Running" : undefined}>{isRunning && !isWaiting && spec ? "Running" : "Run scenario"}</Button>
        <Button onClick={() => (isOver ? save() : setSaving(true))} disabled={!spec || isKept || isSaving || !!error} data-tip={isKept ? "Everything is saved" : isOver ? `Save the changes in ${source.name}` : undefined}>Save</Button>
        {isOver && <Button quiet onClick={() => setSaving(true)} disabled={!spec || !!error}>Save as new</Button>}
        <Button onClick={onCompare} disabled={!spec}>Compare</Button>
        {SNAPSHOT && <Button quiet onClick={copy} disabled={!spec} data-tip="For a colleague or another browser. The link holds the whole scenario.">Copy link</Button>}
      </div>
      <Checkbox checked={auto} onChange={(on) => { useDrafts.setState({ auto: on }); if (on) runNow(id); }}>Run after every change</Checkbox>
      {saving && <SaveDialog state={state} onClose={() => setSaving(false)} />}
    </footer>
  );
}
