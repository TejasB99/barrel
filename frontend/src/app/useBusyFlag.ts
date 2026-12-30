import { useIsFetching } from "@tanstack/react-query";
import { useEffect } from "react";

/** Marks the page while requests are running, so the screenshot tool knows when it is complete. */
export function useBusyFlag(): void {
  const busy = useIsFetching() > 0;
  useEffect(() => { document.documentElement.dataset.busy = String(busy); }, [busy]);
}
