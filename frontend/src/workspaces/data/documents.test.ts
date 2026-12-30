import { expect, it } from "vitest";
import { find, sectionsOf, target, type Found } from "./documents";

it("opens links between the documents here, and pages outside in the browser", () => {
  expect(target("METHODOLOGY.md#21-weather", "limitations")).toEqual({ kind: "section", doc: "methodology", id: "21-weather" });
  expect(target("docs/LIMITATIONS.md", "methodology")).toEqual({ kind: "section", doc: "limitations", id: "" });
  expect(target("#7-seasonal-comparison", "methodology")).toEqual({ kind: "section", doc: "methodology", id: "7-seasonal-comparison" });
  expect(target("https://www.eia.gov/petroleum/", "methodology")).toEqual({ kind: "page", url: "https://www.eia.gov/petroleum/" });
});

it("does not link what it cannot open", () => {
  for (const href of ["ARCHITECTURE.md", "../.env", "javascript:alert(1)", "data:text/html,x", "#", "backend/barrel/config.py"]) expect(target(href, "methodology"), href).toBeNull();
});

it("knows the chapter of a section, and skips a list of contents", () => {
  const all = sectionsOf({ id: "methodology", title: "Methodology" }, "# Methodology\n\n## Contents\n\n1. Days of supply\n\n## 5. Days of supply\n\nStocks over demand.\n\n### Inputs\n\nWeekly stocks.\n\n## 6. Regions\n");
  expect(all.map((x) => [x.text, x.chapter])).toEqual([["Methodology", undefined], ["5. Days of supply", undefined], ["Inputs", "5. Days of supply"], ["6. Regions", undefined]]);
});

it("finds sections by their heading first, and then by their text", () => {
  const at = (id: string, text: string, body: string): Found => ({ id, text, body, level: 2, doc: "methodology", title: "Methodology" });
  const all = [at("a", "Forecasts", " uses days of supply"), at("b", "Days of supply", " stocks over demand"), at("c", "Weather", " degree days")];
  expect(find(all, "supply days").map((x) => x.id)).toEqual(["b", "a"]);
  expect(find(all, "  ")).toEqual([]);
  expect(find(all, "refinery")).toEqual([]);
});
