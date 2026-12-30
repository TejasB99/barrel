import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import type { Schema } from "@/api/client";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { useNow } from "@/app/useNow";
import { Loaded, moment, num, Panel, SplitPane, usePanelData } from "@/ui";
import { dayOf, useNews, useZone } from "./data";
import { age, covers, coversInShort, first, owner, RESALE, ROLES, standing, type Collected, type Role, type Source } from "./facts";
import { Dot, Fitted, type Fitting } from "./parts";
import { SourceCard } from "./SourceCard";
import s from "./sources.module.css";

type Answer = Schema<"Sources">;
/** A text for one line of the table, and the whole of it for the tooltip and the file. */
type Short = [text: string, full: string];
export interface Row {
  id: string; name: string; role: Role; publisher: Short; usedFor: string; covers: Short;
  /** When BARREL last got it, or when somebody read it. */
  asked: string | null;
  /** A key of RESALE. */
  resale?: string | null;
  source?: Source; collected?: Collected; reason?: string;
}

/** Rejected sources have no id in the register, so the name gives them one for the address bar. */
const idOf = (name: string) => `left-out-${name.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 40)}`;
const same = (text: string): Short => [text, text], ORDER = Object.keys(ROLES);
const rowsOf = (d: Answer): Row[] => [
  ...d.sources.map((x): Row => ({ id: x.id, name: x.name, role: x.role as Role, publisher: [owner(x.publisher ?? ""), x.publisher ?? ""], usedFor: x.used_for.join(". "), covers: [coversInShort(x), covers(x)], asked: x.last_retrieved, resale: x.commercial_redistribution, source: x })),
  ...d.collected.map((x): Row => ({ id: `by-hand-${x.id}`, name: x.name, role: "collected", publisher: same(`${num(x.publishers, "", 0)} publisher${x.publishers === 1 ? "" : "s"}`), usedFor: x.used_for.join(". "), covers: same(`${num(x.pages.length, "", 0)} public pages`), asked: x.read_on, resale: x.public, collected: x })),
  ...d.rejected.map((x): Row => ({ id: idOf(x.name), name: x.name, role: "rejected", publisher: same(""), usedFor: "", covers: [first(x.reason), x.reason], asked: null, reason: x.reason })),
].sort((a, b) => ORDER.indexOf(a.role) - ORDER.indexOf(b.role));

/** Every public source: how old it is, whether its data may be passed on, and what stands behind it. */
export function Sources() {
  const query = useApi("/api/data/sources", undefined, { timeless: true }), [id, setId] = useParam("source", "eia_pet"), isPast = useApp((a) => a.asOf !== null);
  const rows = useMemo(() => (query.data ? rowsOf(query.data) : []), [query.data]), row = rows.find((r) => r.id === id) ?? rows[0], used = rows.filter((r) => r.asked).length;
  if (query.error) return <Panel title="Sources"><Loaded query={query}>{() => null}</Loaded></Panel>;
  return (
    <SplitPane id="data-sources" initial={0.67} min={[440, 340]}>
      <Panel title="Sources" file="Sources" note={rows.length ? `${used} in use, ${rows.length - used} not used or left out` : undefined} footer={`${isPast ? "This list is today's, whatever the date on screen. " : ""}The CSV file holds every field of the register, for all sources.`}>
        <Loaded query={query} rows={16}>{() => <Table rows={rows} selected={row?.id ?? null} onSelect={(r) => setId(r.id)} />}</Loaded>
      </Panel>
      {row ? <SourceCard key={row.id} row={row} note={query.data?.note ?? ""} /> : <Panel title="Details"><Loaded query={query} rows={10}>{() => null}</Loaded></Panel>}
    </SplitPane>
  );
}

const CHECKED = "The last time BARREL got this source, or was told that nothing had changed. For facts by hand, the day on which the pages were read.";

function Table({ rows, selected, onSelect }: { rows: Row[]; selected: string | null; onSelect: (r: Row) => void }) {
  const { isLate } = useNews(), now = useNow(60_000), zone = useZone();
  const columns = useMemo((): Fitting<Row>[] => [
    { id: "name", header: "Source", width: 230, grow: 8, value: (r) => r.name },
    { id: "publisher", header: "Publisher", width: 90, grow: 1, align: "left", from: 760, value: (r) => r.publisher[1], cell: (r) => <Cut of={r.publisher} /> },
    { id: "used", header: "Used for", width: 260, grow: 2, align: "left", from: 1340, value: (r) => r.usedFor, cell: (r) => <Cut of={same(r.usedFor)} /> },
    { id: "covers", header: "Covers", width: 196, grow: 1, align: "left", from: 620, about: "The newest figure in the dataset, or the edition that the map uses. For facts by hand, the pages behind them.", value: (r) => r.covers[1], cell: (r) => <Cut of={r.covers} /> },
    { id: "age", header: "Last checked", width: 84, about: CHECKED, value: (r) => (r.asked ? now - Date.parse(r.asked) : null), text: (r) => (r.asked ? age(r.asked, now) : ""),
      tip: (r) => (r.asked ? (r.asked.length > 10 ? moment(r.asked, zone, true) : dayOf(r.asked)) : undefined) },
    { id: "date", header: "On", width: 86, from: 1000, value: (r) => r.asked ?? "", text: (r) => (r.asked ? dayOf(r.asked, zone) : "") },
    { id: "resale", header: "Resale", width: 78, align: "left", from: 700, about: "Whether the terms allow the data in a product that you sell.", value: (r) => termsOf(r)?.[0] ?? "", rank: (r) => termsOf(r)?.[1], tip: (r) => termsOf(r)?.[2] },
    { id: "status", header: "Status", width: 100, align: "left", value: (r) => stateOf(r, isLate).word, cell: (r) => { const x = stateOf(r, isLate); return <span className={x.mark === "none" ? s.faint : undefined}>{x.mark !== "none" && <Dot mark={x.mark} />}{x.word}</span>; } },
  ], [now, zone, isLate]);
  useRegister(rows);
  return <Fitted label="Sources" columns={columns} rows={rows} rowKey={(r) => r.id} sortable follow selected={selected} onSelect={onSelect} exportable={false} sectionOf={sectionOf} rowTip={rowTip} weight={weightOf} />;
}
const termsOf = (r: Row) => RESALE[r.resale ?? ""];
export const stateOf = (r: Row, isLate: boolean) => (r.source ? standing(r.source, isLate) : { word: r.collected ? "Reference file" : "Left out", mark: "none" as const });
/** A text in one line. Pointing at it shows the rest, or the full text if this one is an abbreviation. */
const Cut = ({ of: [text, full] }: { of: Short }) => <span className={s.cut} data-tip={full !== text ? full : undefined} data-tip-cut={text}>{text}</span>;
const sectionOf = (r: Row) => ROLES[r.role].name, rowTip = (r: Row) => ROLES[r.role].about, weightOf = (r: Row) => (r.role === "planned" || r.role === "rejected" || r.role === "withheld" ? "quiet" : undefined);

/** The CSV file holds the whole register, not only what fits on screen. */
function useRegister(rows: Row[]) {
  usePanelData(useMemo(() => ({
    name: "Sources",
    columns: ["Source", "How it is used", "Status", "Publisher", "Address", "Covers", "Last checked", "Published", "Frequency", "History", "Units", "Detail", "Delay", "Licence", "May be passed on commercially", "Credit", "Terms", "Terms read on", "Limits", "Used for", "Reason for leaving it out"].map((label) => ({ label })),
    rows: () => rows.map(({ name, role, source: x, collected: c, publisher, covers: about, asked, resale, reason }) => [name, ROLES[role].name, x?.status ?? (c ? "reference file" : "left out"), publisher[1], x?.url, reason ? "" : about[1], asked, x?.published, x?.frequency, x?.historical_coverage, x?.units, x?.geographic_resolution, x?.publication_lag, x?.licence ?? c?.terms, resale, x?.attribution, x?.licence_url, x?.checked_on, x?.limitations.join(" "), (x ?? c)?.used_for.join("; "), reason]),
  }), [rows]), "table");
}
