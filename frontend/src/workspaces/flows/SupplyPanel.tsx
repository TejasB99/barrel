import { useMemo, useState, type KeyboardEvent } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { Boundary } from "@/app/Boundary";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Sankey, type SankeyPick, type TipRow } from "@/charts";
import { Button, delta, Empty, ErrorNote, Legend, month, num, Panel, Segmented, Skeleton, some, TextButton, type Choice } from "@/ui";
import { inText, useNames, type Flows, type View } from "./data";
import { awayOf, chosenIn, classesIn, diagram, ends, FAMILIES, movements, shareInNetwork, touches, type Diagram, type Flow } from "./facts";
import { hasStage, Stage } from "./stage";
import s from "./flows.module.css";

/** Where the barrels of a region came from and where they went. What enters equals what leaves, to the last barrel. */
export function SupplyPanel({ flows }: { flows: Flows }) {
  const { product, region, at, net, view, show, chosen, pick } = flows, names = useNames(), vocab = useVocab(), set = useApp((a) => a.set);
  const [small, setSmall] = useParam("small", ""), scope = view === "us" ? "US" : region;
  // Supply cannot be split for some products without counting a barrel twice. Their movements can still be drawn.
  const reason = vocab.product(product)?.no_split ?? null, query = useApi("/api/flows/sankey", { product, region: scope, at }, { enabled: !reason }), shown = useLabel(query, { product, scope });
  // The server refuses to split some months. A server that does not answer has refused nothing: its status is 0, and the reader has to know that the figures are missing.
  const data = reason ? undefined : query.data, error = reason ? flows.error : query.error, refused = !!error && error.status >= 400 && error.status < 500;
  const partial = (!!reason || refused) && !!net?.edges.length, stale = reason || error ? flows.stale : query.isPlaceholderData, subject = reason || error ? { product: net?.product ?? product, scope } : shown;
  const answer = useMemo(() => (partial ? movements(net!, scope, chosen) : data), [partial, net, scope, chosen, data]);
  const drawn = useMemo(() => answer && diagram(answer, { keep: chosen, all: !!small }), [answer, chosen, small]);

  const nation = subject.scope === "US", place = names.region(subject.scope), name = names.product(subject.product), date = reason || error ? net?.period : data?.period, parent = partial ? rootOf(vocab, product) : null;
  const say = useMemo(() => describe(net, nation ? null : place, partial), [net, nation, place, partial]);
  const views: Choice<View>[] = [...(region === "US" ? [] : [{ value: "region" as const, label: names.region(region) }]), { value: "us", label: "United States" }, ...(hasStage ? [{ value: "map" as const, label: "Map" }] : [])];
  const tools = views.length > 1 && <Segmented small label="What to show" value={view === "region" && region === "US" ? "us" : view} onChange={show} options={views} />;
  if (view === "map" && hasStage) {
    // The map is a large piece of its own. If it fails, the rest of the screen and the way back to the diagram stay.
    return <Panel title={`${name} movements on the map`} unit="kb/d" note={net && month(net.period)} tools={tools}><Boundary title="The map could not be shown" reset={`${product} ${region} ${at}`}><Stage flows={flows} /></Boundary></Panel>;
  }

  const title = partial ? `${name} movements, ${place}` : `${name} supply and use, ${place}`;
  return (
    <Panel title={title} unit="kb/d" classes={drawn ? classesIn(answer!.links.map((l) => l.volume)) : []} tools={tools} stale={stale} source="EIA" date={drawn && date && month(date)}
      footer={drawn && <div className={s.sum}>
        <span>In {whole(drawn.into)}, out {whole(drawn.out)} b/d, difference {whole(Math.abs(drawn.into - drawn.out))}.</span>
        {!!drawn.folded && <span>{drawn.folded} small flows are added together. <TextButton onClick={() => setSmall("1")}>Show each one</TextButton></span>}
        {small && <TextButton onClick={() => setSmall(null)}>Add small flows together</TextButton>}
        {!error && data?.notes.map((n) => <span key={n}>{n}</span>)}
      </div>}>
      {error && !partial ? <ErrorNote error={error} onRetry={reason ? flows.retry : () => void query.refetch()} /> : !drawn ? <Skeleton rows={12} /> : !drawn.flows.length ? <Empty title="Nothing moved">EIA reports no {inText(name)} movements for {place} in {date && month(date)}.</Empty> : <>
        <p className={s.say}>{partial ? <>{reason ? `Movements only, without production and use. ${reason}` : error!.message} {parent && <Button small onClick={() => set({ product: parent })}>Show {inText(names.product(parent))}</Button>}</> : data!.headline}</p>
        <Picture of={drawn} label={`${title}, ${date ? month(date) : ""}`} nation={nation} chosen={chosenIn(drawn, chosen)} say={say} region={region} partial={partial}
          onPick={(p) => choose(p, drawn, { pick, group: () => setSmall("1") })} />
      </>}
    </Panel>
  );
}

const whole = (kbd: number) => num(Math.round(kbd * 1000), "", 0);
/** The product at the top of the family, which can be split: total motor gasoline for its blending components. */
function rootOf(vocab: ReturnType<typeof useVocab>, product: string): string | null {
  const up = vocab.product(product)?.parent;
  return up ? (rootOf(vocab, up) ?? up) : null;
}

/** What a click does: choose a corridor, open small flows, open the source of a figure, or go to a region. */
function choose({ kind, id }: SankeyPick, { flows }: Diagram, act: { pick: Flows["pick"]; group: () => void }) {
  const { explain, selectRegion } = useApp.getState(), flow = kind === "link" ? flows.find((f) => f.id === id) : undefined;
  if (flow?.corridor) return act.pick(flow.corridor, { list: true });
  if (flow?.group) return act.group();
  if (flow?.ref) return explain(flow.ref);
  // Imports or exports of a region added up: its largest corridor is the first.
  if (flow?.corridors[0]) return act.pick(flow.corridors[0], { list: true });
  const place = kind === "node" ? regionOf(id) : null;
  if (place) return selectRegion(place);
  const own = kind === "node" ? flows.filter((f) => f.from === id || f.to === id) : [];
  if (own.length === 1) choose({ kind: "link", id: own[0]!.id }, { flows } as Diagram, act);
}
/** The region behind a place in the diagram: "in:P3", "use:P1" or the region itself. */
const regionOf = (node: string) => /^(?:\w+:)?(P[1-5])$/.exec(node)?.[1] ?? null;

/**
 * What a tooltip says under the volume. The share is the one printed beside the name and in the corridor panel, so that one corridor
 * never has two. `place` is the region of the diagram, and null for the whole country, where a flow that is no corridor gives its share of both ends.
 */
function describe(net: Flows["net"], place: string | null, partial: boolean): (flow: Flow, into: boolean) => TipRow[] | undefined {
  const by = new Map(net?.edges.map((e) => [e.id, e]));
  return (flow, into) => {
    const e = flow.corridor ? by.get(flow.corridor) : undefined, pct = e ? awayOf(e.volume) : null, inside = e && net ? shareInNetwork(e, net) : null;
    if (!place && !e) return undefined;
    const share = place ? (flow.share === null ? null : { of: partial ? (into ? "what came in" : "what went out") : `${place} ${into ? "supply" : "use"}`, value: flow.share }) : inside;
    return [...(share ? [{ name: `Share of ${share.of}`, value: share.value, unit: "%" }] : []), ...(e && pct !== null ? [{ name: `Against the ${e.volume.years === 5 ? "five" : e.volume.years}-year average`, text: delta(pct, "%"), unit: "%" }] : [])];
  };
}

interface PictureProps { of: Diagram; label: string; nation: boolean; chosen: string | null; say: ReturnType<typeof describe>; region: string; partial: boolean; onPick: (pick: SankeyPick) => void }

/** The least height for a number of places in one column, in pixels: a line of text for each, and for a long list some room for the flows too. In a lower panel the diagram scrolls. */
const heightFor = (places: number) => (places > 16 ? places * 22 : places * 13 + 50);

/** The diagram itself. The pointer or the arrow keys move from flow to flow. */
function Picture({ of, label, nation, chosen, say, region, partial, onPick }: PictureProps) {
  const [inside, setInside] = useState(false), [cursor, setCursor] = useState<string | null>(null), pointed = useApp((a) => a.hoverRegion), hover = useApp((a) => a.hover);
  const links = useMemo(() => { const starts = new Set(of.nodes.map((n) => n.id)); for (const f of of.flows) starts.delete(f.to); return of.flows.map((f) => ({ ...f, share: nation ? undefined : f.share, details: say(f, starts.has(f.from)) })); }, [of, nation, say]);
  // Read from left to right and from top to bottom, as the diagram does.
  const walk = useMemo(() => { const row = new Map(of.nodes.map((n, i) => [n.id, i])); return [...of.flows].sort((a, b) => row.get(a.from)! - row.get(b.from)! || row.get(a.to)! - row.get(b.to)!); }, [of]);
  const names = useMemo(() => new Map(of.nodes.map((n) => [n.id, n.name])), [of]);
  const lit = useMemo(() => {
    if (cursor) return new Set([cursor]);
    if (inside || !pointed || (!nation && pointed === region)) return null;
    return new Set(of.flows.filter((f) => regionOf(f.from) === pointed || regionOf(f.to) === pointed || f.corridors.some((c) => touches(c, pointed))).map((f) => f.id));
  }, [cursor, inside, pointed, nation, region, of]);

  const words = (f: Flow) => `${names.get(f.from)} to ${names.get(f.to)}, ${some(f.value)} kb/d`, at = walk.findIndex((f) => f.id === cursor);
  const key = (e: KeyboardEvent) => {
    const to = { ArrowDown: at + 1, ArrowRight: at + 1, ArrowUp: at - 1, ArrowLeft: at - 1, Home: 0, End: walk.length - 1 }[e.key];
    if (to !== undefined) { e.preventDefault(); setCursor(walk[Math.max(0, Math.min(walk.length - 1, to))]!.id); }
    else if ((e.key === "Enter" || e.key === " ") && cursor) { e.preventDefault(); onPick({ kind: "link", id: cursor }); }
    else if (e.key === "Escape" && cursor) { e.preventDefault(); setCursor(null); }
  };
  const over = (p: SankeyPick | null) => {
    const link = p?.kind === "link" ? of.flows.find((f) => f.id === p.id) : null, ids = p?.kind === "node" ? [p.id] : link ? [link.from, link.to] : [];
    const place = ids.map(regionOf).find((r) => r && (nation || r !== region)) ?? (link?.corridor && ends(link.corridor)?.origin === region ? region : null);
    hover(place ?? null);
  };
  // A chosen country puts one more column in the national diagram of crude: all imports on their way to the regions. It needs no heading, because its only place says what it is.
  const headings = (columns: number) => (partial ? (nation ? ["Shipped from", "Received in"] : ["Came from", "", "Went to"]) : nation ? ["Source", ...(columns > 4 ? [""] : []), "Supply of the region", "Region it went to", "Use"] : ["Where it came from", "", "Where it went"]);
  const starts = of.nodes.filter((n) => !of.flows.some((f) => f.to === n.id)).length, most = Math.max(starts, of.nodes.filter((n) => !of.flows.some((f) => f.from === n.id)).length);
  return (
    <>
      <div className={s.picture} role="listbox" aria-label={`${label}. Arrow keys move from flow to flow.`} tabIndex={0} aria-activedescendant={at >= 0 ? `flow-${at}` : undefined} onKeyDown={key} onBlur={() => setCursor(null)}
        onPointerEnter={() => setInside(true)} onPointerLeave={() => { setInside(false); hover(null); }}>
        <div className={s.canvas} style={{ minHeight: heightFor(most) }}><Sankey label={label} nodes={of.nodes} links={links} unit="kb/d" selected={chosen} mark highlight={lit} headings={headings} onPick={onPick} onHover={over} /></div>
        <div className={s.unseen}>{walk.map((f, i) => <div key={f.id} id={`flow-${i}`} role="option" aria-selected={f.id === chosen}>{words(f)}</div>)}</div>
      </div>
      <div className={s.key}>
        <Legend items={FAMILIES.filter((f) => of.flows.some((x) => x.colour === f.colour)).map((f) => ({ ...f, label: nation && f.id === "own" ? "Produced and used in the region" : nation && f.id === "regions" ? "Moved between regions" : f.label, mark: "square" as const }))} />
        {/* The flow under the keyboard cursor stands over the key, where it covers no name of the diagram. */}
        {at >= 0 && <div className={s.status} aria-hidden="true">{words(walk[at]!)}</div>}
      </div>
    </>
  );
}
