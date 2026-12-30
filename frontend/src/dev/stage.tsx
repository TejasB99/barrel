/**
 * The map as a part of a screen, in any preset and size: /src/dev/stage.html?preset=overview&w=620&h=360. It reads the
 * live API. `mode` and `layers` work as in the address of the application. For engineers only.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/ibm-plex-sans-condensed/latin-400.css";
import "@fontsource/ibm-plex-sans-condensed/latin-500.css";
import "@fontsource/ibm-plex-sans-condensed/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@/styles/base.css";
import { connectKeys } from "@/app/keys";
import { useApp } from "@/app/store";
import { MapStage, type Preset } from "@/map/MapStage";
import { TooltipHost } from "@/ui/Tooltip";

const query = new URLSearchParams(location.search), size = (name: string, usual: number) => Number(query.get(name)) || usual;
connectKeys(() => false);
useApp.setState({ product: query.get("p") ?? "DISTILLATE", params: { map: query.get("mode") ?? "hex", layers: query.get("layers") ?? "" } });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { staleTime: 300_000, retry: false } } })}>
      <div style={{ width: size("w", 620), height: size("h", 360), border: "1px solid var(--line-1)" }}><MapStage preset={(query.get("preset") ?? "overview") as Preset} /></div>
      <TooltipHost />
    </QueryClientProvider>
  </StrictMode>,
);
// The picture tool waits for this mark, which the application sets when its data has arrived.
document.documentElement.dataset.busy = "false";
