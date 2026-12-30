import type { ReactNode } from "react";
import { useApi } from "@/api/hooks";
import type { Schema } from "@/api/client";
import { useSite } from "@/api/snapshot";
import { useMeta } from "@/app/meta";
import { usePrefs } from "@/app/prefs";
import { ago, CODE, codeAt, freshnessOf } from "@/app/site";
import { useApp } from "@/app/store";
import { useNow } from "@/app/useNow";
import { day, Loaded, moment, month, Panel, period, TextButton, Workspace } from "@/ui";
import { Icon } from "@/ui/icons";
import s from "./about.module.css";

const file = (name: string) => `${import.meta.env.BASE_URL}${name}`;
const Out = ({ href, children }: { href: string; children: ReactNode }) => <a className={s.out} href={href} target="_blank" rel="noreferrer">{children}<Icon name="external" size={11} /></a>;
const Screen = ({ id, params, children }: { id: string; params?: Record<string, string>; children: ReactNode }) => <TextButton onClick={() => useApp.getState().open(id, params && { params })}>{children}</TextButton>;

/** What the public site is, how fresh it is, what it leaves out, and whose work is in it. */
export default function About() {
  return (
    <Workspace title="About this site" subtitle="The public edition of BARREL" scroll>
      <div className={s.page}>
        <Panel title="This edition" hug padded hideFooter>
          <div className={s.text}>
            <p>BARREL shows the physical petroleum market of the United States as one balance: what refineries make, what pipelines and ships move, what people use, and the stocks that are left. This is its public edition. You need no account and no key.</p>
            <h3>How it works</h3>
            <p><strong>Saved answers.</strong> Every day a program asks the U.S. Energy Information Administration (EIA) for new figures. If there are any, it checks them, works out every balance and forecast again, and saves the answers as files. This page reads those files. No server stands behind it.</p>
            <p><strong>The engine.</strong> What was not saved, such as a scenario with your own figures or a date in the past, is worked out in your browser by the same program. The engine loads once, when you first need it.</p>
            <h3>What stays with you</h3>
            <p>Your watchlist, scenarios, imported prices and notes stay in this browser and are sent nowhere. The site sets no cookies, counts no visitors and loads nothing from other websites. The company that hosts these files sees the network address of your computer, as every web host does.</p>
            <h3>Before you use a figure</h3>
            <p>Click a figure to see where it comes from. <Screen id="data" params={{ tab: "methods" }}>Data and methods</Screen> explains every calculation and its limits. BARREL is for research. Its forecasts and scenarios are estimates, and EIA does not endorse them, so check a figure at its source before you act on it.</p>
            <h3>The code</h3>
            <p>The program is open source under the MIT licence: <Out href={CODE}>{CODE.replace("https://", "")}</Out>. On your own computer it does more: it refreshes its data by itself, shows daily spot prices and live weather alerts, and keeps your work in files.</p>
          </div>
        </Panel>
        <div className={s.side}>
          <Figures />
          <LeftOut />
          <Panel title="Licences" hug padded hideFooter>
            <div className={s.text}>
              <p>BARREL's own code has the <a href={file("barrel-licence.txt")} target="_blank" rel="noreferrer">MIT licence</a>. The libraries, the typeface and the Python for your browser keep their own: <a href={file("licences.txt")} target="_blank" rel="noreferrer">every licence, with its text</a>.</p>
            </div>
          </Panel>
        </div>
        <Credits />
      </div>
    </Workspace>
  );
}

function Figures() {
  const { status, isLost } = useSite(), { data: meta } = useMeta(), now = useNow(60_000), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined;
  const { state, words } = freshnessOf(status, isLost, now, meta?.releases.map((r) => r.next_release_at)), next = meta?.releases.filter((r) => Date.parse(r.next_release_at) > now).sort((a, b) => a.next_release_at.localeCompare(b.next_release_at))[0];
  return (
    <Panel title="Its figures" hug padded hideFooter>
      {words && <p className={state === "ok" || state === "due" ? s.words : s.warning}>{words}</p>}
      <dl className={s.facts}>
        {status && <>
          <dt>Cover</dt><dd>The week to {day(status.covers.week)}, and {month(status.covers.month)}</dd>
          <dt>Refreshed</dt><dd>{moment(status.refreshed_at, zone, true)}</dd>
          <dt>Last checked</dt><dd>{moment(status.checked_at, zone, true)}, {ago(now - Date.parse(status.checked_at))}</dd>
          {status.failed && <><dt>Last try</dt><dd>{moment(status.failed.at, zone, true)}. {status.failed.step}: {status.failed.reason}</dd></>}
        </>}
        {next && <><dt>Next report</dt><dd>{next.name}, {period(next.next_period, next.freq)}: {moment(next.next_release_at, zone, true)}</dd></>}
        {meta && <><dt>Data checks</dt><dd>{meta.checks_passed} of {meta.checks_total} passed. <Screen id="data" params={{ tab: "checks" }}>See them</Screen></dd></>}
        {status && <><dt>Site made</dt><dd>{moment(status.built_at, zone, true)}{status.commit && <>, from <Out href={codeAt(status.commit)}>{status.commit}</Out></>}</dd></>}
      </dl>
    </Panel>
  );
}

/** Files that no screen draws any more. Nobody can miss them. */
const UNUSED = "old_hillshade";
/** What a rule keeps out of the public edition, in a few words before the server's reason. */
const PART: Record<string, string> = { forecast: "Only the months that EIA forecasts are here.", "without prices": "The price figures are taken out." };

function LeftOut() {
  const query = useApi("/api/data/edition");
  return (
    <Panel title="What it leaves out" hug padded hideFooter>
      <Loaded query={query} rows={5}>{(d) => (
        <>
          <ul className={s.list}>
            {d.left_out.filter((x) => x.id !== UNUSED).map((x) => <li key={x.id}><strong>{x.name}.</strong> {PART[x.public]} {x.reason} {x.see && <Out href={x.see.url}>{x.see.text}</Out>}</li>)}
            <li><strong>Live weather alerts and storms.</strong> The page loads nothing from other websites, so it cannot ask the weather service. Past storms are on the map.</li>
          </ul>
          {d.instead.length > 0 && <><h3 className={s.instead}>What stands in for the prices</h3><ul className={s.list}>{d.instead.map((x) => <li key={x}>{x}</li>)}</ul></>}
        </>
      )}</Loaded>
    </Panel>
  );
}

type Source = Schema<"Source">;
/** Sources whose data or facts are in this edition. The prices that belong to private companies are not: the panel above says so. */
const isUsed = (x: Source) => ["dataset", "map", "reference"].includes(x.role) && x.id !== "eia_spot_and_futures_prices";

function Credits() {
  const query = useApi("/api/data/sources", undefined, { timeless: true });
  return (
    <Panel title="Whose data this is" hug hideFooter note="Each owner's own terms">
      <Loaded query={query} rows={10}>{(d) => (
        <div className={s.credits}>
          <table>
            <thead><tr><th scope="col">Source</th><th scope="col">Credit</th><th scope="col">Licence</th></tr></thead>
            <tbody>
              {d.sources.filter(isUsed).map((x) => (
                <tr key={x.id}>
                  <th scope="row">{x.url ? <Out href={x.url}>{x.name}</Out> : x.name}</th>
                  <td>{x.attribution ?? x.publisher}</td>
                  <td>{x.licence}{x.licence_url && <> <Out href={x.licence_url}>Terms</Out></>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}</Loaded>
    </Panel>
  );
}
