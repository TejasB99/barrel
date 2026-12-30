import type { Schema } from "@/api/client";
import type { Calculation } from "@/app/store";
import { month } from "@/ui/format";

type Edge = Schema<"FlowEdge">;

/**
 * Trade with a group of countries is a sum, so it has no single source. The reader then gets the sum itself, and each
 * country opens its own source. Null when the server names no parts.
 */
export function sumOf({ kind, origin_name, destination_name, volume: { value, unit, period }, members, keys }: Edge): Calculation | null {
  if (!members.length || !period) return null;
  return {
    title: `${origin_name} to ${destination_name}, ${month(period)}`, value, unit,
    formula: `${kind === "import" ? "Imports from" : "Exports to"} each country of the group, added together`,
    inputs: members.map(({ name, value }) => {
      const key = keys.find((k) => k.slice(k.lastIndexOf(".") + 1) === name);
      return { label: name, value, unit, ref: key && `series:${key}@${period}` };
    }),
  };
}
