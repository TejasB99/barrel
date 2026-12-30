import { useMemo } from "react";
import type { BalanceQuery } from "@/app/strip";
import type { DataClass, Lineage } from "@/ui";
import type { Balance } from "./data";

/** A column that another workspace adds to the workbook, such as next month's forecast or the figures under a scenario. */
export interface ExtraColumn {
  id: string;
  header: string;
  about?: string;
  data_class: DataClass;
  /** Write the sign, as for a difference from the published balance. */
  change?: boolean;
  /** Draw attention to the column, such as the month that the top bar names. */
  strong?: boolean;
  /** The figure for a line of the balance, by its id: MMbbl for stocks, kb/d for flows, days for days of supply. */
  value: (line: string) => number | null;
  lineage?: (line: string) => Lineage;
  /** False for a line that the column has no figure for by its nature. It prints n/a, and `tip` says why. Any other missing figure prints n/r. */
  covers?: (line: string) => boolean;
  tip?: (line: string) => string | undefined;
  /** What a click does where there is no lineage, or null where there is nothing to open. */
  open?: (line: string) => (() => void) | null;
}
export interface ExtraGroup { group: string; columns: ExtraColumn[] }

/**
 * To add columns, export a hook as the default of `src/workspaces/<name>/balance-columns.ts`. It receives the balance
 * on screen and returns groups of columns, or an empty list when it has nothing to say. Memoise what it returns.
 * The columns appear on the right of the workbook, after the five-year average.
 *
 * When two regions or products stand side by side the hook is called for each. `beside` is then the short name of the
 * side: put it in the heading of the group, and return two columns at most, because there is little room.
 */
export type UseExtraColumns = (query: BalanceQuery & { balance: Balance | undefined; beside?: string }) => ExtraGroup[];

const HOOKS = Object.entries(import.meta.glob<{ default: UseExtraColumns }>("../*/balance-columns.ts", { eager: true })).sort(([a], [b]) => a.localeCompare(b)).map(([, m]) => m.default);
const NONE: ExtraGroup[] = [];
/**
 * The list of hooks is fixed when the application is built, so calling them in a loop is safe. The result stays the
 * same object until one of them returns something new, so that the table is not laid out again for nothing.
 */
export const useExtraColumns: UseExtraColumns = (query) => {
  const found = HOOKS.map((use) => use(query));
  return useMemo(() => (found.some((g) => g.length) ? found.flat() : NONE), found);
};
