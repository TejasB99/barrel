import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, get, isWorthAnother, pauseBefore } from "./client";

const tries = (status: number) => { const error = new ApiError("", status); let n = 0; while (isWorthAnother(n, error)) n++; return n; };

it("asks an absent server twice more, a refused request once more, and nothing else again", () => {
  expect([0, 502, 503, 504].map(tries)).toEqual([2, 2, 2, 2]);
  expect(tries(422)).toBe(1);
  expect([400, 404, 409, 500].map(tries)).toEqual([0, 0, 0, 0]);
  expect(isWorthAnother(0, new Error("a fault in the page"))).toBe(false);
});

it("asks again at once after a collision, and gives an absent server time", () => {
  expect(pauseBefore(0, new ApiError("", 422))).toBeLessThan(200);
  expect([0, 1].map((n) => pauseBefore(n, new ApiError("", 0)))).toEqual([1000, 2000]);
});

describe("a refusal of the server", () => {
  const see = { text: "Spot prices at EIA", url: "https://www.eia.gov/dnav/pet/pet_pri_spt_s1_d.htm" };
  const reply = (body: unknown, status: number) => vi.stubGlobal("fetch", async () => new Response(JSON.stringify(body), { status }));
  afterEach(() => vi.unstubAllGlobals());
  it("keeps its words and the page that shows what is missing", async () => {
    reply({ error: "This public edition has no spot prices.", see }, 404);
    await expect(get("/api/prices/detail", { id: "WTI" })).rejects.toMatchObject({ message: "This public edition has no spot prices.", status: 404, see });
  });
  it("needs no such page", async () => {
    reply({ error: "Unknown product." }, 404);
    const error = await get("/api/prices/detail", { id: "x" }).catch((e: unknown) => e as ApiError);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).see).toBeUndefined();
  });
});
