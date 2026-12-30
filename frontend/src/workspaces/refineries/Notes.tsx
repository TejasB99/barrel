import { useApi } from "@/api/hooks";
import { MethodNotes } from "@/ui";
import { useEconomics, useEvery, useRun, useSubject, useThen } from "./data";
import type { Tab } from "./index";
import { moneyBody, NO_MONEY, runBody, subjectText, USUAL } from "./settings";

/** How the figures of the open tab are made, and what they cannot say. All words come from the server. */
export const Notes = ({ tab }: { tab: Tab }) => (tab === "process" ? <OfRun /> : tab === "economics" ? <OfMargin /> : tab === "calibration" ? <OfCheck /> : <OfList />);

function OfList() {
  const d = useEvery().data;
  return <MethodNotes parts={[{ title: "The list", lines: [d?.note] }, { title: "The columns", lines: d?.columns.map((c) => `${c.name}: ${c.note}`) }, { title: "Limits", lines: d?.limitations }]} />;
}

// The words do not depend on the settings, so the usual run answers, which the tab has asked for already.
function OfRun() {
  const { subject, size } = useSubject(), d = useRun(`${subjectText(subject)} ${size}`, runBody(subject, size, USUAL)).shown;
  return <MethodNotes parts={[{ title: "How the model works", lines: d?.method }, { title: "Limits", lines: d?.limitations }]} />;
}

function OfMargin() {
  const { subject, size } = useSubject(), d = useEconomics(`${subjectText(subject)} ${size}`, moneyBody(subject, size, USUAL, NO_MONEY)).shown;
  return <MethodNotes parts={[{ title: "How the margin is worked out", lines: d?.method }, { title: "What it leaves out", lines: d?.left_out }]} />;
}

function OfCheck() {
  const d = useApi("/api/refining/calibration", undefined, useThen()).data;
  return <MethodNotes parts={[{ title: "How the test works", lines: d?.method }, { title: "Limits", lines: d?.limitations }]} />;
}
