import { describe, expect, it } from "vitest";
import { afterName, beyond, elsewhereInChain, together } from "./answer";

describe("the answer for a blend", () => {
  const reason = "This area takes reformulated gasoline in this season. CBOB above 7.4 psi may not enter.";

  it("does not print its reason again in the layer that decides", () => {
    expect(beyond(reason, reason)).toBe("");
    expect(beyond(`A waiver lets it in for now. ${reason}`, reason)).toBe("A waiver lets it in for now.");
    expect(beyond("The New York state limit allows 9.0 psi.", reason)).toBe("The New York state limit allows 9.0 psi.");
  });

  it("puts pipelines that say the same on one line, and keeps a different answer apart", () => {
    const say = (name: string, answer: "yes" | "no" | "unknown", text: string) => ({ name, answer, text }), none = "The document gives no CBOB limit for this area.";
    expect(together([say("Buckeye", "no", "It does not fit."), say("Explorer", "unknown", none), say("ONEOK", "unknown", none), say("Wolverine", "unknown", "Its tariff lists no grades.")]))
      .toEqual([{ names: ["Buckeye"], answer: "no", text: "It does not fit." }, { names: ["Explorer", "ONEOK"], answer: "unknown", text: none }, { names: ["Wolverine"], answer: "unknown", text: "Its tariff lists no grades." }]);
  });

  it("says the name of a pipeline once", () => {
    expect(["Wolverine", "Buckeye"].map((name) => name + afterName("Wolverine's public tariff lists no gasoline grades.", name))).toEqual(["Wolverine's public tariff lists no gasoline grades.", "Buckeye Wolverine's public tariff lists no gasoline grades."]);
  });

  it("explains the steps of the chain only where they differ from the one on screen", () => {
    const step = (level: "refinery" | "terminal" | "retail", answer: "yes" | "no") => ({ level, name: level, answer, text: answer }), may = [step("refinery", "no"), step("terminal", "no"), step("retail", "yes")];
    expect(elsewhereInChain(may, "no").map((x) => x.level)).toEqual(["retail"]);
    expect(elsewhereInChain(may, "yes").map((x) => x.level)).toEqual(["refinery", "terminal"]);
  });
});
