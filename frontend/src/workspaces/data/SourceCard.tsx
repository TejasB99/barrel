import { useState } from "react";
import { SNAPSHOT } from "@/api/snapshot";
import { useNow } from "@/app/useNow";
import { day, moment, num, Panel, TextButton } from "@/ui";
import { dayOf, useNews, useZone } from "./data";
import { Collected } from "./Collected";
import { age, RESALE, RETRIEVED, ROLES, sizes, standing, type Source } from "./facts";
import { Dot, Fact, Out, place } from "./parts";
import type { Row } from "./Sources";
import s from "./sources.module.css";

/** One source: whether it can be relied on now, what it is for, what is wrong with it, and what its owner allows. */
export function SourceCard({ row, note }: { row: Row; note: string }) {
  return (
    <Panel title={row.name}>
      <div className={s.card} tabIndex={0} role="region" aria-label={`Details of ${row.name}`}>
        {row.source ? <Details source={row.source} note={note} /> : row.collected ? <Collected facts={row.collected} /> : <section><p className={s.standing}>BARREL does not use this source.</p><p>{row.reason}</p></section>}
      </div>
    </Panel>
  );
}

function Details({ source: x, note }: { source: Source; note: string }) {
  const zone = useZone(), now = useNow(60_000), { isLate, next, help } = useNews(), state = standing(x, isLate), [answer, , meaning] = RESALE[x.commercial_redistribution ?? ""] ?? ["Not clear", 3, ""];
  const at = x.last_retrieved, exact = at && at.length > 10;
  return (
    <>
      <section>
        <p className={s.standing}><Dot mark={state.mark} />{state.word}{x.newest && <>. <span>{x.newest}</span></>}</p>
        {x.problem && <p className={s.problem}>The last try to get it failed: {x.problem}. The copy before it stays in use.</p>}
        {state.isDue && <p className={s.problem}>{next} {SNAPSHOT ? "The daily update brings it." : help}</p>}
        {at && <p>{exact ? `Last checked ${moment(at, zone, true)}, ${age(at, now)}.` : `${x.retrieved_from === "read" ? "Read" : "Retrieved"} on ${day(at)}.`} {RETRIEVED[x.retrieved_from ?? ""]}</p>}
        <p className={s.faint}>{ROLES[x.role as keyof typeof ROLES]?.about}</p>
      </section>
      {x.used_for.length > 0 && <section><h3>Used for</h3><ul>{x.used_for.map((t) => <li key={t}>{t}</li>)}</ul></section>}
      {x.limitations.length > 0 && <section><h3>Limits</h3><ul>{x.limitations.map((t) => <li key={t}>{t}</li>)}</ul></section>}
      <section>
        <h3>What it holds</h3>
        <dl>
          <Fact name="Publisher">{x.publisher}</Fact>
          <Fact name="Address">{x.url && <Out href={x.url}>{place(x.url)}</Out>}</Fact>
          <Fact name="Published">{x.frequency}</Fact>
          <Fact name="Delay">{x.publication_lag}</Fact>
          <Fact name="History">{x.historical_coverage}</Fact>
          <Fact name="Units">{x.units}</Fact>
          <Fact name="Detail">{x.geographic_resolution}</Fact>
          <Fact name="Last changed">{x.published && `${dayOf(x.published, zone)}, by the date that the publisher's server gives`}</Fact>
        </dl>
      </section>
      <section>
        <h3>Terms</h3>
        <dl>
          <Fact name="Resale">{answer}. {meaning}</Fact>
          <Fact name="Licence">{x.licence}</Fact>
          <Fact name="In its words">{x.licence_evidence && <q>{x.licence_evidence}</q>}</Fact>
          <Fact name="Credit">{x.attribution}</Fact>
          <Fact name="Terms">{x.licence_url && <Out href={x.licence_url}>{place(x.licence_url)}</Out>}{x.checked_on && <> Read on {day(x.checked_on)}.</>}</Fact>
        </dl>
        {/lawyer/.test(note) && <p className={s.faint}>An AI agent read the terms and no lawyer has checked them. Get legal advice before you sell the product or its data.</p>}
      </section>
      {x.map_layers.length > 0 && (
        <section>
          <h3>On the map</h3>
          <table><thead><tr><th>Layer</th><th>Edition</th></tr></thead><tbody>{x.map_layers.map((l) => <tr key={l.title}><td>{l.title}</td><td>{l.edition ?? "not stated"}</td></tr>)}</tbody></table>
        </section>
      )}
      {x.files.length > 0 && <Files source={x} zone={zone} />}
    </>
  );
}

const FIRST = 8;

function Files({ source, zone }: { source: Source; zone: string | undefined }) {
  const [all, setAll] = useState(false), files = all ? source.files : source.files.slice(0, FIRST), listed = source.files.length, n = source.file_count, size = sizes(source.files.map((f) => f.megabytes)), total = sizes([source.megabytes]);
  // The publisher's server writes its date in the form of an e-mail header.
  const date = (t: string | null) => (t ? dayOf(new Date(t).toISOString(), zone) : "not stated");
  // Two folders can hold a file of the same name.
  const short = (name: string) => name.split("/").slice(1).join("/") || name, names = source.files.map((f) => short(f.name)), called = (name: string) => (names.indexOf(short(name)) === names.lastIndexOf(short(name)) ? short(name) : name);
  return (
    <section>
      <h3>{n === 1 ? "File" : `${num(n, "", 0)} files`}{SNAPSHOT ? " behind it" : " on this computer"}{n > 1 && `, ${total.text(source.megabytes)} ${total.unit}`}</h3>
      <table>
        <thead><tr><th>File</th><th data-tip="When these bytes were first downloaded.">Downloaded</th><th data-tip="The date that the publisher's server gave the file.">Published</th><th>{size.unit}</th></tr></thead>
        <tbody>
          {files.map((f) => (
            <tr key={f.name}>
              <td data-tip={f.error ? `The last try failed: ${f.error}` : (f.url ?? undefined)}>{f.stale && <Dot mark="partial" />}{called(f.name)}{f.newer_copy && <small> A newer copy waits for the next build.</small>}</td>
              <td>{date(f.retrieved_at)}</td><td>{date(f.published)}</td><td>{size.text(f.megabytes)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {listed > FIRST && <TextButton onClick={() => setAll(!all)}>{all ? "Show fewer files" : listed < n ? `Show the ${listed} newest files` : `Show all ${n} files`}</TextButton>}
    </section>
  );
}
