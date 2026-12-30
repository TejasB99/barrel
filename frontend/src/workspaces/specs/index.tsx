import { useCallback, useMemo, useState } from "react";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, day as dayName, Empty, ErrorNote, inSentence, productColour, Segmented, SplitPane, TextButton, Workspace } from "@/ui";
import { AreaPanel } from "./AreaPanel";
import type { Shade } from "./areas";
import { useArea, useAreaRules, useBlend, useBlendBody, useChoices, useDay, useDelivery, useLevel, useRuleMap } from "./data";
import { Delivery } from "./Delivery";
import { Lead } from "./Lead";
import { LEVELS, levelName } from "./limits";
import { Method } from "./Method";
import { yearOf } from "./when";

const TITLE = "Gasoline specifications";

/**
 * Which gasoline can be sold where, on what date? The order of reading:
 * 1. one sentence: what holds on the day on screen;
 * 2. the map: the tighter the limit, the brighter the area, with the demand behind each limit in its key;
 * 3. the year under it: a slider on the same months as the calendar below, which shows who has to change on which day;
 * 4. at the right, one place in full, and whether the reader's own blend may go there.
 */
export default function Specs() {
  const { day, now, setDay } = useDay(), [level, setLevel] = useLevel(), asOf = useApp((a) => a.asOf), vocab = useVocab();
  const options = useChoices(), choices = options.data, first = choices?.first_date ?? "2015-01-01", last = choices?.last_date ?? "2031-12-31", range = useMemo(() => ({ first, last }), [first, last]), isCovered = day >= first && day <= last;
  const [shown, setShade] = useParam<Shade>("show", "limit"), [showMethod, setShowMethod] = useState(false);

  const rules = useRuleMap(day, level, isCovered), map = rules.data, { area, ask, choose } = useArea(map?.areas);
  // Every year has areas of its own. Until those of this year are here, nobody can ask about one of them.
  const place = map && yearOf(map.date) === yearOf(day) ? ask : undefined, detail = useAreaRules(place, day, level);
  const { blend, change, isReady } = useBlend(), delivery = useDelivery(useBlendBody(blend, isReady, place, day, level)), check = delivery.data;
  const nameOf = useCallback((id: string) => vocab.region(id)?.name ?? id, [vocab]);

  if (!isCovered) return <Workspace title={TITLE}><Outside day={day} range={range} /></Workspace>;
  if (rules.error && !map) return <Workspace title={TITLE}><ErrorNote error={rules.error} onRetry={() => void rules.refetch()} /></Workspace>;
  const on = map?.date ?? day;
  return (
    <Workspace title={TITLE} subtitle={<>Rules on {dayName(on)} for {levelName(map?.level ?? level)}{asOf && `, as they were known ${asOf === on ? "then" : `on ${dayName(asOf)}`}`}<Balance /></>}
      tools={<>
        <Segmented label="Who has to meet the limit" value={level} onChange={setLevel} options={[...LEVELS]} />
        <Button quiet onClick={() => setShowMethod(true)}>Method and limits</Button>
      </>}>
      <SplitPane id="specs" initial={0.635} min={[520, 380]}>
        <Lead rules={rules} day={day} now={now} range={range} level={level} area={area} delivery={delivery} shown={shown} onDay={setDay} onArea={choose} onShade={setShade} nameOf={nameOf} />
        <SplitPane id="specs-place" direction="column" initial={0.42} min={[180, 200]}>
          <AreaPanel query={detail} map={map} regionName={nameOf} level={level} onPick={choose} onLevel={setLevel} />
          <Delivery blend={blend} kinds={choices?.types ?? []} octanes={choices?.octanes ?? []} onChange={change} query={delivery} choices={options} areas={map?.areas ?? []} area={area} regionName={nameOf} onArea={choose} day={day} range={range} onDay={setDay} level={level}
            isOnMap={shown === "blend"} onMap={(yes) => setShade(yes ? "blend" : "limit")} />
        </SplitPane>
      </SplitPane>
      {showMethod && <Method map={map} day={day} level={level} delivery={check} onClose={() => setShowMethod(false)} />}
    </Workspace>
  );
}

/** The balance strip follows the product of the top bar. If that is another one, say so and offer gasoline. */
function Balance() {
  const product = useApp((a) => a.product), vocab = useVocab(), name = vocab.product(product)?.short;
  if (!name || productColour(product) === "--p-gasoline") return null;
  return <>. The balance above is for {inSentence(name)}. <TextButton onClick={() => useApp.getState().set({ product: "GASOLINE" })}>Show gasoline there</TextButton></>;
}

/** A day before the first rule on file or after the last year that BARREL looks ahead. */
function Outside({ day, range: { first, last } }: { day: string; range: { first: string; last: string } }) {
  const asOf = useApp((a) => a.asOf), set = useApp((a) => a.set), isEarly = day < first, nearest = yearOf(isEarly ? first : last);
  return (
    <Empty title={isEarly ? `The rules here start in ${nearest}` : `The rules here end in ${nearest}`} action={<>
      {/* With what was known before the first rule on file, every later year would be empty as well. */}
      {!(asOf && asOf < first) && <Button onClick={() => set({ at: `${nearest}-07-15` })}>Show summer {nearest}</Button>}
      <Button onClick={() => set({ at: null, asOf: null })}>Back to today</Button></>}>
      {isEarly ? `For ${dayName(day)} BARREL would need rules whose first days are not on file.` : `BARREL does not look further ahead than ${nearest}.`}
    </Empty>
  );
}
