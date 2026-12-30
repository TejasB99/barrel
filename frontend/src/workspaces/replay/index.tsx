import { useEffect, useRef, useState } from "react";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, day, Tabs, TextButton, Workspace } from "@/ui";
import { Autopsy } from "./Autopsy";
import { Chooser } from "./Chooser";
import { eveOf, useBlind, useSubject } from "./data";
import { Replay } from "./Replay";
import { moveWeek, type Shared } from "./time";
import { TIME } from "./TimeStrip";
import s from "./replay.module.css";

type Tab = "replay" | "autopsy";

/** What did the market look like then, what was known, and what followed? */
export default function HistoricalReplay() {
  const [tab, setTab] = useParam<Tab>("tab", "replay"), subject = useSubject(), isBlind = useBlind(), [choosing, setChoosing] = useState(false);
  const { event, move, period } = subject, isAutopsy = tab === "autopsy", asOf = useApp((a) => a.asOf), region = useApp((a) => a.region), vocab = useVocab(), left = useRef<{ id: string | null; date: Shared } | null>(null);

  // The replay has a date of its own, and the autopsy stands on the eve of the event. Each finds its own again when the reader returns.
  const open = (next: Tab) => {
    if (next === tab) return;
    const { at, asOf, set } = useApp.getState();
    if (next === "autopsy") left.current = { id: subject.id, date: { at, asOf } };
    setTab(next);
    set(next === "autopsy" ? eveOf(period) : left.current?.id === subject.id ? left.current.date : { at: null, asOf: null });
  };
  const choose = () => setChoosing(true), hides = isBlind && !isAutopsy;
  // The window gives the focus back to its button, where the space bar would open it again. After a choice the reader wants to play.
  const hasChosen = useRef(false), done = (chosen?: boolean) => { hasChosen.current = !!chosen; setChoosing(false); };
  useEffect(() => { if (!choosing && hasChosen.current) document.getElementById(TIME)?.focus({ preventScroll: true }); }, [choosing]);
  const week = moveWeek(move), name = event ? (hides ? event.blind_title : event.title) : week ? `Four weeks to ${day(week)}` : period ? "Your own weeks" : "Choose an event";
  const about = isAutopsy ? (event || week) && `One event taken apart, with ${asOf ? `what was public by ${day(asOf)}` : "all that is known today"}.` : period && `${day(period.start)} to ${day(period.end)}, week by week.`;
  // The reader's own market stays on screen. Where the event happened is one click away.
  const home = event && vocab.region(event.regions[0] ?? ""), isElsewhere = !!home && home.id !== region && home.id !== "US" && !home.id.startsWith(region) && !region.startsWith(home.id);
  return (
    <Workspace title="Historical replay" subtitle={<div className={s.subject}><Button icon="calendar" aria-haspopup="dialog" className={s.chooser} onClick={choose} data-tip="Choose an event, a large move or dates of your own"><span>{name}</span></Button><span>{about}</span>{isElsewhere && <TextButton data-tip="Where the event happened" onClick={() => useApp.getState().set({ region: home.id })}>Show {home.short}</TextButton>}</div>}>
      <div className={s.screen}>
        <Tabs<Tab> label="View" value={isAutopsy ? "autopsy" : "replay"} onChange={open} options={[{ value: "replay", label: "Replay" }, { value: "autopsy", label: "Autopsy" }]} />
        <div className={s.view}>{isAutopsy ? <Autopsy subject={subject} onChoose={choose} onReplay={() => open("replay")} /> : <Replay subject={subject} onChoose={choose} onAutopsy={() => open("autopsy")} />}</div>
      </div>
      {choosing && <Chooser subject={subject} isBlind={hides} isAutopsy={isAutopsy} onClose={done} />}
    </Workspace>
  );
}
