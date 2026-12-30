import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Scenario } from "./scenario";
import { linkTo, pack, unpack } from "./scenarioLink";
import { DEFAULTS, useApp } from "./store";

const spec = { name: "Größere Störung, 517 kb/d", horizon_days: 120, draws: 500, share_loss: true, responses: null, overrides: [], focus: null, shocks: [{ id: "s1", type: "refinery_outage", region: "P3", capacity_kbd: 517, days: 14, start: "2027-01-01" }] } as unknown as Scenario;
const origin = "2026-12-18";

beforeEach(() => { vi.stubGlobal("location", { origin: "https://example.org", hash: "" }); useApp.setState({ ...DEFAULTS, product: "GASOLINE" }); });

describe("a scenario in a link", () => {
  it("comes out as it went in, with names of any alphabet", () => expect(unpack(pack({ spec, origin }))).toEqual({ spec, origin }));
  it("uses only characters that every program leaves alone in an address", () => expect(pack({ spec, origin })).toMatch(/^[A-Za-z0-9_-]+$/));
  it("stands behind the #, so that no host sees it, and keeps the product on screen", () => {
    const link = linkTo({ spec, origin });
    expect(link.startsWith("https://example.org/scenarios?p=GASOLINE#scenario=")).toBe(true);
    expect(unpack(link.split("#scenario=")[1]!)?.spec.name).toBe(spec.name);
  });
  it("is refused when it was cut or changed on the way", () => {
    const text = pack({ spec, origin });
    expect([unpack(text.slice(0, 40)), unpack("%%%"), unpack(""), unpack(btoa('{"origin":"2026-12-18"}')), unpack(btoa('{"origin":"soon","spec":{"name":"x","shocks":[],"horizon_days":1}}'))]).toEqual([null, null, null, null, null]);
  });
});
