import { describe, expect, it } from "vitest";
import { filterOptions, type Option } from "./Select";

const option = (group: string, label: string, words?: string): Option => ({ value: `${group}/${label}`, label, group, words });
const all = [option("Screens", "Physical map"), option("Products", "Crude oil"), option("Regions", "Midwest (PADD 2)"), option("Regions", "Gulf Coast (PADD 3)"), option("Gasoline rules", "Gulf Coast"), option("On the map", "Gulf Coast"), option("On the map", "Gulf Coast Energy, TX")];
const found = (query: string) => filterOptions(all, query).map((o) => o.value);

describe("the order of what a search finds", () => {
  it("puts a region before a place of the same name, because equal groups keep the order they were given in", () => {
    expect(found("gulf coast")).toEqual(["Regions/Gulf Coast (PADD 3)", "Gasoline rules/Gulf Coast", "On the map/Gulf Coast", "On the map/Gulf Coast Energy, TX"]);
  });
  it("still starts with the group that holds the best match, and needs every word", () => {
    expect(filterOptions([option("Regions", "Lower Atlantic (PADD 1C)", "houston"), option("On the map", "Houston, TX")], "houston").map((o) => o.group)).toEqual(["On the map", "Regions"]);
    expect(found("gulf energy")).toEqual(["On the map/Gulf Coast Energy, TX"]);
    expect(found("  ")).toHaveLength(all.length);
  });
});
