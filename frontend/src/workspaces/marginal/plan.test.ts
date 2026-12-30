import { describe, expect, it } from "vitest";
import { changesOf, generalOf, networkOf, planBody, readPlan, START, writePlan, type Plan } from "./plan";

const plan: Plan = {
  costs: "high", fixed: 40, cancels: true, credits: 3, demand: { P1: 50, P5: -20 }, prices: { "TR:Northwest Europe": 195.5 }, levers: { stocks: 44 },
  arcs: [{ id: "P3>P1:pipeline", field: "limit", value: 650 }, { id: "P3>P1:pipeline", field: "cost", value: 9 }, { id: "TR:Eastern Canada>P1", field: "minimum", value: 0 }],
};

describe("the plan in the address bar", () => {
  it("comes back the same, with names that hold spaces, colons and arrows", () => expect(readPlan(writePlan(plan))).toEqual(plan));

  it("leaves out what follows the starting values", () => {
    expect(writePlan(START)).toEqual({});
    expect(readPlan({})).toEqual({ ...START, fixed: undefined, credits: undefined });
  });

  it("ignores the broken parts of a shortened link", () => {
    expect(readPlan({ costs: "free", arc: "P3>P1:pipeline*speed*3**P3>P1:pipeline*limit*x**P3>P2:marine*cost*2", demand: "P1*many**P2*5", last: "magic*3" })).toEqual({ ...START, demand: { P2: 5 }, arcs: [{ id: "P3>P2:marine", field: "cost", value: 2 }] });
  });
});

describe("the request", () => {
  it("joins the changes to one movement, and names the month of the day on screen", () => {
    const body = planBody(plan, "DISTILLATE", "2026-03-31");
    expect(body).toMatchObject({ product: "DISTILLATE", month: "2026-03", cost_case: "high", committed_pct: 40, keep_two_way: false, fuel_credits: 3, stocks_cost: 44, exports_cost: null });
    expect(body.edits).toEqual([{ id: "P3>P1:pipeline", limit: 650, cost: 9 }, { id: "TR:Eastern Canada>P1", minimum: 0 }]);
    expect(planBody(START, "JET", null)).toMatchObject({ month: null, demand: [], edits: [], prices: [], fuel_credits: null });
  });

  it("asks for the family of a part, and for nothing where the model has no costs", () => expect(["RBOB", "ULSD", "DIST_HS", "CRUDE"].map(networkOf)).toEqual(["GASOLINE", "ULSD", "DISTILLATE", undefined]));
});

it("counts the changes, and keeps only the general ones for another product or month", () => {
  expect([changesOf(START), changesOf(plan)]).toEqual([0, 11]);
  expect(generalOf(plan)).toEqual({ ...START, costs: "high", fixed: 40, cancels: true });
});
