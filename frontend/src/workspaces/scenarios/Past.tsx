import { useApp } from "@/app/store";
import { day, TextButton } from "@/ui";
import s from "./scenarios.module.css";

/** Said while the rest of BARREL shows an earlier date: what a scenario starts from, and how to start in the past. */
export function Past() {
  const at = useApp((a) => a.at);
  return at && <p className={s.aside}>A scenario starts from the latest stocks, not from {day(at)}. <TextButton onClick={() => useApp.getState().set({ asOf: at, at: null })}>Start from what was known then</TextButton></p>;
}
