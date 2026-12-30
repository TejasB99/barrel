import { useCallback } from "react";
import { useApp } from "./store";

/**
 * A setting that belongs to one workspace and lives in the address bar, like `useState` for a bookmarkable value.
 * Choose a short lower-case name. The fallback is never written to the address. Name the allowed values if there
 * are only a few: `useParam<"chart" | "table">("view", "chart")`.
 */
export function useParam(name: string, fallback: string): [string, (value: string | null) => void];
export function useParam<T extends string>(name: string, fallback: T): [T, (value: T | null) => void];
export function useParam<T extends string>(name: string, fallback: T): [T, (value: T | null) => void] {
  const value = useApp((s) => (s.params[name] as T | undefined) ?? fallback);
  const set = useCallback((next: T | null) => {
    const { params, set: update } = useApp.getState();
    const { [name]: _, ...rest } = params;
    update({ params: next === null || next === fallback ? rest : { ...rest, [name]: next } });
  }, [name, fallback]);
  return [value, set];
}
