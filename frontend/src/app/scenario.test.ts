import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import type { ProductMeta, RegionMeta, Vocab } from "./meta";
import { change, discard, draftId, lookUp, onDates, PAUSE, readDrafts, restore, runNow, scenarioGap, shareScenario, startDraft, titleOf, undo, useDrafts, withIds, type Draft, type Opened, type Scenario } from "./scenario";
import { DEFAULTS, useApp } from "./store";

const spec = (more: Partial<Scenario> = {}): Scenario => ({ name: "A cut", horizon_days: 120, draws: 500, share_loss: false, responses: null, shocks: [{ type: "corridor_cut", destination: "P1", product: "DISTILLATE", size: 100, days: 14, start: "2027-01-01" }], ...more }) as Scenario;
const sizeOf = (s?: Scenario) => (s?.shocks?.[0] as { size: number }).size;
const resize = (size: number) => (s: Scenario): Scenario => ({ ...s, shocks: s.shocks!.map((x) => ({ ...x, size })) }) as Scenario;

const templates = { origin: "2026-12-18", templates: [
  { id: "receipts-cut", name: "Less from the Gulf Coast", about: "", size: "", compare: false, available: true, reason: null, scenarios: [spec()] },
  { id: "unit-outages", name: "Two units", about: "", size: "", compare: true, available: false, reason: "It needs the process model.", scenarios: [] },
  { id: "two-cuts", name: "Two cuts", about: "", size: "", compare: true, available: true, reason: null, scenarios: [spec({ name: "Small cut" }), spec({ name: "Large cut" })] },
] } as unknown as Parameters<typeof lookUp>[1]["templates"];
const shelf = (more = {}) => ({ templates, trouble: null, drafts: useDrafts.getState().drafts, saved: new Map(), ...more });
const now = () => lookUp(useApp.getState().scenario ?? "receipts-cut", shelf());

beforeEach(() => { vi.useFakeTimers(); useDrafts.setState({ drafts: {}, auto: true }); useApp.setState({ ...DEFAULTS, scenario: "receipts-cut" }); });

describe("ids", () => {
  it("numbers shocks and responses like the server, and leaves complete lists alone", () => {
    const named = withIds(spec({ shocks: [{ id: "s2" }, {}, {}] as never, responses: [{}] as never }));
    expect([named.shocks!.map((s) => s.id), named.responses!.map((r) => r.id)]).toEqual([["s2", "s1", "s3"], ["r1"]]);
    expect(withIds(named)).toBe(named);
  });
});

describe("dates", () => {
  const start = (s: Scenario) => s.shocks![0]!.start;
  it("keeps the dates while they lie ahead", () => { const s = spec(); expect(onDates(s, "2026-12-11", "2026-12-18")).toBe(s); });
  it("starts two weeks ahead once the date has passed", () => expect(start(onDates(spec(), "2026-12-18", "2027-01-08"))).toBe("2027-01-22"));
  it("moves back by as many days in a view of the past", () => expect(start(onDates(spec(), "2026-12-18", "2021-09-10"))).toBe("2021-09-24"));
  it("keeps the last shock inside the scenario", () => {
    const two = spec({ horizon_days: 28, shocks: [{ start: "2027-01-01" }, { start: "2027-02-10" }] as never });
    expect(onDates(two, "2026-12-18", "2027-01-08")).toMatchObject({ horizon_days: 55, shocks: [{ start: "2027-01-22" }, { start: "2027-03-03" }] });
  });
});

it("finds the second scenario of an entry that holds two", () => {
  expect([lookUp("two-cuts", shelf()), lookUp("two-cuts:2", shelf())].map((x) => [x.source.id, x.source.name, x.spec?.name])).toEqual([["two-cuts", "Small cut", "Small cut"], ["two-cuts:2", "Large cut", "Large cut"]]);
  expect([lookUp("two-cuts:3", shelf()).error?.status, lookUp("unit-outages", shelf()).error?.message]).toEqual([404, "It needs the process model."]);
});

describe("an edit", () => {
  it("makes an unsaved copy and asks the server at once", () => {
    change(now(), resize(150));
    expect(useApp.getState().scenario).toBe("draft.receipts-cut");
    expect([sizeOf(now().asked), now().spec === now().asked]).toEqual([150, true]);
    expect(sizeOf(lookUp("receipts-cut", shelf()).spec)).toBe(100);      // the ready-made one is untouched
  });
  it("waits while changes follow each other, such as a held arrow key", () => {
    change(now(), resize(110));
    for (const size of [120, 130, 140]) { vi.advanceTimersByTime(PAUSE - 1); change(now(), resize(size)); }
    expect([sizeOf(now().spec), sizeOf(now().asked), now().spec === now().asked]).toEqual([140, 110, false]);
    vi.advanceTimersByTime(PAUSE - 1);
    expect(sizeOf(now().asked)).toBe(110);
    vi.advanceTimersByTime(1);
    expect([sizeOf(now().asked), now().spec === now().asked]).toEqual([140, true]);
  });
  it("waits for the button when automatic runs are off", () => {
    useDrafts.setState({ auto: false });
    change(now(), resize(150));
    vi.advanceTimersByTime(10_000);
    expect(sizeOf(now().asked)).toBe(100);
    runNow("draft.receipts-cut");
    expect(sizeOf(now().asked)).toBe(150);
  });
  it("can be taken back one step at a time, and thrown away", () => {
    change(now(), resize(150)); change(now(), resize(200));
    undo("draft.receipts-cut"); expect(sizeOf(now().spec)).toBe(150);
    undo("draft.receipts-cut"); expect(sizeOf(now().spec)).toBe(100);
    undo("draft.receipts-cut"); expect(sizeOf(now().spec)).toBe(100);
    discard("draft.receipts-cut");
    expect([useApp.getState().scenario, useDrafts.getState().drafts]).toEqual(["receipts-cut", {}]);
  });
  it("comes back with all its changes when the reader threw it away by mistake", () => {
    change(now(), resize(150)); change(now(), resize(200));
    const draft = useDrafts.getState().drafts["draft.receipts-cut"]!;
    discard("draft.receipts-cut");
    restore("draft.receipts-cut", draft);
    expect([useApp.getState().scenario, sizeOf(now().spec)]).toEqual(["draft.receipts-cut", 200]);
    undo("draft.receipts-cut"); expect(sizeOf(now().spec)).toBe(150);
  });
  it("does not put another scenario on every screen when it is thrown away and came from nowhere", () => {
    startDraft({ kind: "new", id: "new", name: "My own" }, spec({ name: "My own" }), "2026-12-18");
    shareScenario(true, "draft.new");
    discard("draft.new");
    expect(useApp.getState()).toMatchObject({ mode: "historical", scenario: null });
  });
  it("does nothing when nothing changes", () => { change(now(), resize(100)); expect(useApp.getState().scenario).toBe("receipts-cut"); });
});

it("tells a changed copy from its original by name", () => {
  const made = { kind: "template", id: "receipts-cut", name: "A cut" } as const;
  expect([titleOf("receipts-cut", made, "A cut"), titleOf("draft.receipts-cut", made, "A cut"), titleOf("draft.receipts-cut", made, "My cut"), titleOf("draft.new", { kind: "new", id: "new", name: "New scenario" }, "New scenario")])
    .toEqual(["A cut", "A cut, changed", "My cut", "New scenario"]);
});

describe("the copies in this browser", () => {
  it("survive a new visit, and damaged ones are left out", () => {
    startDraft({ kind: "new", id: "new", name: "My own" }, spec({ name: "My own" }), "2026-12-18");
    const { drafts } = useDrafts.getState(), text = JSON.stringify({ auto: false, drafts: { ...drafts, "draft.bad": { spec: 3 }, odd: drafts["draft.new"] } }), back = readDrafts(text);
    expect([Object.keys(back.drafts), back.auto, back.drafts["draft.new"]!.asked === back.drafts["draft.new"]!.spec]).toEqual([["draft.new"], false, true]);
    expect([readDrafts("{oops"), readDrafts(null)]).toEqual([{ drafts: {}, auto: true }, { drafts: {}, auto: true }]);
  });
  it("keeps the twelve newest", () => {
    for (let i = 0; i < 14; i += 1) { vi.setSystemTime(1_000 + i); startDraft({ kind: "template", id: `t${i}`, name: "" }, spec(), "2026-12-18"); }
    const ids = Object.keys(useDrafts.getState().drafts);
    expect([ids.length, ids.includes("draft.t0"), ids.includes("draft.t13")]).toEqual([12, false, true]);
  });
});

describe("what an id stands for", () => {
  const words = ({ error, note, spec: s }: Opened) => error?.message ?? note ?? s?.name;
  it("says why there is nothing to show", () => {
    expect(words(lookUp("nonsense", shelf()))).toBe("There is no ready-made scenario called nonsense.");
    expect(words(lookUp("unit-outages", shelf()))).toBe("It needs the process model.");
    expect(words(lookUp("draft.gone", shelf()))).toBe("This scenario was not saved, and this browser no longer holds it.");
    expect(words(lookUp("0123456789ab", shelf({ saved: new Map([["0123456789ab", { error: new ApiError("There is no saved scenario with this id.", 404) }]]) })))).toBe("There is no saved scenario with this id.");
    expect(words(lookUp(null, shelf({ templates: undefined, trouble: new ApiError("Down.", 0) })))).toBe("Down.");
  });
  it("waits quietly while something loads", () => {
    for (const x of [lookUp("receipts-cut", shelf({ templates: undefined })), lookUp("0123456789ab", shelf())]) expect([x.spec, x.error]).toEqual([undefined, undefined]);
  });
  it("uses the dates that the server chose for a saved scenario", () => {
    const data = { id: "0123456789ab", name: "Mine", scenario: spec(), moved: spec({ horizon_days: 200 }), note: "BARREL moved it." };
    expect(lookUp("0123456789ab", shelf({ saved: new Map([["0123456789ab", { data, error: null }]]) }))).toMatchObject({ source: { kind: "saved", name: "Mine" }, spec: { horizon_days: 200 }, note: "BARREL moved it." });
  });
  it("moves an unsaved copy in a view of the past, and says so", () => {
    const source = { kind: "new", id: "new", name: "" } as const, s = spec(), draft: Draft = { spec: s, asked: s, source, origin: "2026-12-18", past: [], edited: 0 };
    const seen = lookUp(draftId(source), shelf({ templates: { ...templates!, origin: "2021-09-10" }, drafts: { "draft.new": draft } }));
    expect([seen.spec?.shocks?.[0]?.start, seen.spec === seen.asked, !!seen.note]).toEqual(["2021-09-24", true, true]);
  });
});

it("a shared scenario clears an earlier date, and the published figures come back afterwards", () => {
  useApp.setState({ at: "2025-06-30" });
  shareScenario(true, "receipts-cut");
  expect(useApp.getState()).toMatchObject({ mode: "scenario", scenario: "receipts-cut", at: null });
  shareScenario(false, "receipts-cut");
  expect(useApp.getState()).toMatchObject({ mode: "historical", scenario: "receipts-cut" });
});

describe("a product or region without scenario figures", () => {
  const product = (id: string, name: string, parent: string | null) => ({ id, name, short: name, parent }) as ProductMeta, region = (id: string, name: string, parent: string | null) => ({ id, name, short: name, parent }) as RegionMeta;
  const products = [product("GASOLINE", "Total motor gasoline", null), product("GASOLINE_BC", "Motor gasoline blending components", "GASOLINE"), product("RBOB", "Reformulated blendstock (RBOB)", "GASOLINE_BC"), product("DISTILLATE", "Distillate fuel oil", null), product("PROPANE", "Propane", null)];
  const regions = [region("P1", "East Coast (PADD 1)", "US"), region("P1A", "New England (PADD 1A)", "P1"), region("US", "United States", null)];
  const vocab: Vocab = { products, regions, product: (id) => products.find((p) => p.id === id), region: (id) => regions.find((r) => r.id === id) };
  it("offers the nearest view", () => {
    expect(scenarioGap(vocab, "DISTILLATE", "P1")).toBeNull();
    expect(scenarioGap(vocab, "RBOB", "P1")).toEqual({ brief: "No scenario for reformulated blendstock (RBOB).", reason: "Scenarios follow gasoline, distillate, jet fuel and crude oil. They do not split out reformulated blendstock (RBOB).", fix: { label: "Show total motor gasoline", patch: { product: "GASOLINE" } } });
    expect(scenarioGap(vocab, "DISTILLATE", "P1A")).toEqual({ brief: "No scenario for New England (PADD 1A).", reason: "Scenarios work on whole regions, so there are no figures for New England (PADD 1A).", fix: { label: "Show East Coast (PADD 1)", patch: { region: "P1" } } });
    expect(scenarioGap(vocab, "PROPANE", "P1A")!.fix.patch).toEqual({ product: "DISTILLATE", region: "P1" });
  });
});
