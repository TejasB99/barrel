import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/ibm-plex-sans-condensed/latin-400.css";
import "@fontsource/ibm-plex-sans-condensed/latin-500.css";
import "@fontsource/ibm-plex-sans-condensed/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "./styles/base.css";
import { isWorthAnother, pauseBefore } from "./api/client";
import { App } from "./app/App";
import { Boundary } from "./app/Boundary";
import { connectPrefs } from "./app/prefs";
import { knownWorkspace } from "./app/registry";
import "./app/scenarioLink";
import { DEFAULTS } from "./app/store";
import { connectUrl } from "./app/url";
import { inSentence, toast } from "./ui";

const warn = (message: string) => toast(message, { bad: true });
connectUrl((id) => {
  const known = knownWorkspace(id);
  if (known && known.id !== id && id !== DEFAULTS.workspace) warn(`There is no screen called ${id}. This is the ${inSentence(known.label)}.`);
  return known?.id ?? id;
}, warn);
connectPrefs();

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60_000, gcTime: 15 * 60_000, refetchOnWindowFocus: false,
      retry: isWorthAnother, retryDelay: pauseBefore,
      // The server is on this computer, so a lost internet connection is no reason to wait. The public site then says what is wrong.
      networkMode: "always",
    },
    mutations: { networkMode: "always" },
  },
});

// Charts measure text before they draw it, so the font has to be ready first. It is bundled, so this takes milliseconds.
const fonts = ["400", "500", "600"].map((weight) => document.fonts.load(`${weight} 12px "IBM Plex Sans Condensed"`));
await Promise.race([Promise.allSettled(fonts), new Promise((done) => setTimeout(done, 1500))]);

createRoot(document.getElementById("root")!).render(
  <StrictMode><QueryClientProvider client={client}><Boundary title="BARREL stopped working"><App /></Boundary></QueryClientProvider></StrictMode>,
);
