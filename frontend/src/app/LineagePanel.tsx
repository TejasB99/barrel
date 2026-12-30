import type { ReactNode } from "react";
import type { Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { SNAPSHOT } from "@/api/snapshot";
import { ClassTag, cx, day, delta, inSentence, Loaded, moment, num, Num, period } from "@/ui";
import { Icon } from "@/ui/icons";
import { COLUMN_NAMES, FRESHNESS_WORDS, isModelled, productInLine, STATUS_WORDS } from "./lineage";
import { useMeta } from "./meta";
import { ModelChart } from "./ModelChart";
import { usePrefs } from "./prefs";
import { RefChart, useRefSeason } from "./RefChart";
import type { Calculation } from "./store";
import s from "./side.module.css";

const Section = ({ title, children }: { title?: string; children: ReactNode }) => <section className={s.section}>{title && <h3>{title}</h3>}{children}</section>;
const Fact = ({ name, children }: { name: string; children: ReactNode }) => <><dt>{name}</dt><dd>{children}</dd></>;

/** Source, observation, units, transformations, formula and dates behind one number. */
export function LineagePanel({ source }: { source: string }) {
  const query = useApi("/api/lineage", { ref: source }), shown = useLabel(query, source);
  useRefSeason(source);         // so the chart is there as soon as the words are
  return <Loaded query={query} rows={10} className={s.whole}>{(data) => <Lineage answer={data} source={shown} />}</Loaded>;
}

function Lineage({ answer: a, source }: { answer: Schema<"Lineage">; source: string }) {
  const zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined, bases = useMeta().data?.release_bases;
  const column = a.comparison?.column, signed = column === "change" || column === "yoy" || column === "vs_avg";
  const updated = a.terms.map((t) => t.source_updated).filter(Boolean).sort().at(-1);
  return (
    <>
      <Section>
        <p className={s.title}>{a.title}{column && <>. {COLUMN_NAMES[column]}</>}</p>
        <div className={s.lead}>{(signed ? delta : num)(a.value, a.unit)}<small>{a.value !== null && a.unit}</small><ClassTag of={a.class} /><small className={s.when}>{period(a.period, a.freq)}</small></div>
        <p className={s.meaning}>{a.class_meaning}</p>
      </Section>
      {isModelled(source) ? <ModelChart source={source} answer={a} /> : <RefChart source={source} />}
      {a.model && <Trust of={a.model} unit={a.unit} value={a.value} />}
      {a.comparison && (
        <Section title="Comparison">
          <p>{a.comparison.meaning}.</p>
          <History of={a} />
        </Section>
      )}
      {a.formula && <Section title={a.comparison ? "Formula for each period" : "Formula"}><code className={s.formula}>{a.formula}</code></Section>}
      {!!a.inputs?.length && (
        <Section title="Built from">
          <table className={s.lines}><tbody>
            {a.inputs.map((i) => <tr key={i.id} data-tip={i.note || undefined}><td>{i.label}</td><td><Num value={i.value} unit={i.unit} lineage={i.ref} change={i.change} /></td><td className={s.unit}>{i.unit}</td></tr>)}
          </tbody></table>
        </Section>
      )}
      {a.terms.length > 0 && <Section title={a.terms.length > 1 ? "Source observations" : "Source observation"}>{a.terms.map((t) => <Term key={t.key} of={t} alone={a.terms.length === 1} />)}</Section>}
      {a.model && <Model of={a.model} zone={zone} />}
      {a.note && <Section title="What to know"><p>{a.note}</p></Section>}
      <Section title="Dates and status">
        <dl className={s.facts}>
          <Fact name="Period">{a.freq === "W" ? `Week ending ${day(a.period)}` : period(a.period, a.freq)}</Fact>
          <Fact name={a.freshness === "unpublished" ? (a.model ? "EIA's figure" : "Release date") : "Published"}>{moment(a.released_at, zone, true)} <small>{bases?.[a.release_basis]}</small></Fact>
          {updated && <Fact name="Series updated">{day(updated)} <small>by EIA, for any of its periods</small></Fact>}
          {a.retrieved_at && <Fact name="Downloaded">{moment(a.retrieved_at, zone, true)}</Fact>}
          {a.status && <Fact name="Status">{STATUS_WORDS[a.status]}</Fact>}
          <Fact name="Freshness">{FRESHNESS_WORDS[a.freshness]}</Fact>
          <Fact name="Dataset">{a.dataset_version}{a.stale && ", the last download failed"}</Fact>
        </dl>
      </Section>
    </>
  );
}

/** How far off an estimate may be: its ranges, its past misses, and what EIA published in the end. */
function Trust({ of: m, unit, value }: { of: Schema<"LineageModel">; unit: string; value: number | null }) {
  const range = (low: number | null, high: number | null) => (low === null || high === null ? null : `${num(low, unit)} to ${num(high, unit)}`), miss = m.actual !== null && value !== null ? value - m.actual : null;
  const rows = [["80% range", range(m.low80, m.high80)], ["95% range", range(m.low95, m.high95)], ["Typical miss", m.average_miss === null ? null : num(m.average_miss, unit)], [m.rule ? `Best simple rule: ${inSentence(m.rule)}` : "", m.rule_miss === null || m.is_rule ? null : num(m.rule_miss, unit)]].filter((r): r is [string, string] => r[1] !== null);
  if (!rows.length && !m.record) return null;
  return (
    <Section title={rows.length ? "How sure" : "What it is worth"}>
      {rows.length > 0 && (
        <table className={cx(s.lines, s.spaced)}><tbody>
          {miss !== null && <><tr><td>EIA then published</td><td>{num(m.actual, unit)}</td><td className={s.unit}>{unit}</td></tr><tr><td>The estimate was off by</td><td>{delta(miss, unit)}</td><td className={s.unit}>{unit}</td></tr></>}
          {rows.map(([name, text]) => <tr key={name}><td>{name}</td><td>{text}</td><td className={s.unit}>{unit}</td></tr>)}
        </tbody></table>
      )}
      <p>{m.record}{m.cover80 !== null && m.tests !== null && ` The 80% range held ${num(100 * m.cover80, "%", 0)}% of ${num(m.tests, "", 0)} published figures.`}</p>
    </Section>
  );
}

/** What produced an estimate, and what it had seen. */
function Model({ of: m, zone }: { of: Schema<"LineageModel">; zone?: string }) {
  return (
    <Section title={m.is_rule ? "Method" : "Model"}>
      <p><b>{m.name}.</b> {m.how}</p>
      <dl className={cx(s.facts, s.spaced)}>
        <Fact name="Looks">{m.horizon}</Fact>
        <Fact name="Made from">{m.made_from}</Fact>
        <Fact name="Known by">{moment(m.known_by, zone, true)}</Fact>
        {m.version && <Fact name="Version">{m.version}{!m.live && <small> backtest: worked out later with the data of that time</small>}</Fact>}
        {m.trained_through && <Fact name="Learned from">{m.trained_from ? `${day(m.trained_from)} to ` : "reports to "}{day(m.trained_through)}</Fact>}
        {m.trained_at && <Fact name="Trained">{moment(m.trained_at, zone, true)}</Fact>}
      </dl>
    </Section>
  );
}

/** The years behind a five-year average, or the two figures behind a change. */
function History({ of: a }: { of: Schema<"Lineage"> }) {
  const c = a.comparison!, unit = a.unit;
  if (c.history?.length) {
    const mean = c.history.reduce((n, h) => n + h.value, 0) / c.history.length;
    return (
      <table className={s.lines}><tbody>
        {c.history.map((h) => <tr key={h.year}><td>{h.year}</td><td>{num(h.value, unit)}</td><td className={s.unit}>{unit}</td></tr>)}
        <tr><td>Average of {c.history.length} years</td><td>{num(mean, unit)}</td><td className={s.unit}>{unit}</td></tr>
        {c.column === "vs_avg" && <tr><td>This period</td><td>{num(c.current, unit)}</td><td className={s.unit}>{unit}</td></tr>}
      </tbody></table>
    );
  }
  if ((c.column === "change" || c.column === "yoy") && a.value !== null && c.current !== null) {
    return (
      <table className={s.lines}><tbody>
        <tr><td>This period</td><td>{num(c.current, unit)}</td><td className={s.unit}>{unit}</td></tr>
        <tr><td>{c.column === "yoy" ? "A year earlier" : "The period before"}</td><td>{num(c.current - a.value, unit)}</td><td className={s.unit}>{unit}</td></tr>
      </tbody></table>
    );
  }
  return null;
}

function Term({ of: t, alone }: { of: Schema<"LineageTerm">; alone: boolean }) {
  const same = t.published_unit === t.unit, unit = t.published_unit === "kb" ? "thousand barrels" : t.published_unit;
  return (
    <div className={s.term}>
      <div className={s.termHead}>
        {!alone && <span className={s.sign}>{t.sign > 0 ? "+" : "\u2212"}</span>}
        <span className={s.name}>{t.component}, {productInLine(t.product)}{t.partner && `, ${t.partner}`}</span>
        <span>{num(t.value, t.unit)} <small>{t.value !== null && t.unit}</small></span>
      </div>
      <div className={s.termBody} style={alone ? { marginLeft: 0 } : undefined}>
        {t.missing_reason ? <p className={s.meaning}>{t.missing_reason}.</p> : !same && <div>Published as {num(t.published_value, t.published_unit)} {unit}. {t.conversion}</div>}
        {t.revisions.length > 0 && <div>EIA has changed this figure. BARREL saw {t.revisions.map((r) => `${num(r.value, t.published_unit)} on ${day(r.seen_at)}`).join(", then ")} ({unit}).</div>}
        <div>{t.publisher}</div>
        <a href={t.url} target="_blank" rel="noreferrer"><code>{t.source_series_id}</code><Icon name="external" size={11} /></a>
      </div>
    </div>
  );
}

/** A number worked out in the browser. Its inputs lead back to published figures. */
export function CalculationPanel({ calculation: c }: { calculation: Calculation }) {
  return (
    <>
      <Section>
        <p className={s.title}>{c.title}</p>
        <div className={s.lead}>{c.text ?? (c.change ? delta : num)(c.value, c.unit)}<small>{c.value !== null && c.unit}</small><ClassTag of={c.value === null && !c.text ? "UNAVAILABLE" : (c.data_class ?? "DERIVED")} /></div>
        <p className={s.meaning}>{(SNAPSHOT ? c.basis?.replace("BARREL's server", "BARREL") : c.basis) ?? "Calculated on this screen from the figures below."}</p>
      </Section>
      {c.formula && <Section title="Formula"><code className={s.formula}>{c.formula}</code></Section>}
      {c.inputs.length > 0 && (
        <Section title="Built from">
          <table className={s.lines}><tbody>
            {c.inputs.map((i, n) => <tr key={n}><td>{i.label}</td><td><Num value={i.value} unit={i.unit} lineage={i.ref} /></td><td className={s.unit}>{i.unit}</td></tr>)}
          </tbody></table>
        </Section>
      )}
      {c.note && <Section title="What to know"><p>{c.note}</p></Section>}
      {!!c.sources?.length && (
        <Section title={c.sources.length > 1 ? "Sources" : "Source"}>
          {c.sources.map((x) => <p key={`${x.publisher} ${x.title}`}>{x.publisher}: {x.url ? <a href={x.url} target="_blank" rel="noreferrer">{x.title}<Icon name="external" size={11} /></a> : x.title}{x.date && `, ${x.date}`}</p>)}
        </Section>
      )}
    </>
  );
}
