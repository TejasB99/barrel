import type { QueryClient } from "@tanstack/react-query";
import { onDataset } from "@/api/client";

/**
 * Keep one screen on one dataset. Every answer names the version it came from. A newer name means that a refresh has
 * published new data, so BARREL asks again for everything on screen at once, and two versions never stand side by side.
 * The names sort by time. An answer that set out before the refresh and comes in after it is too old, so it is fetched again.
 * Returns a function that stops this.
 */
export function followDataset(client: QueryClient, say: (message: string) => void): () => void {
  let shown = "";
  return onDataset((version) => {
    if (version <= shown) return version < shown;
    if (shown) {
      client.removeQueries({ predicate: (q) => q.getObserversCount() === 0 });      // a closed screen must not open with the old figures
      void client.invalidateQueries();
      say("New data has arrived. BARREL loads every figure on screen again.");
    }
    shown = version;
    return false;
  });
}
