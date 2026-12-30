import { createContext, type ReactNode } from "react";

/** What the screen around a panel is about. A panel in full screen covers the title of its screen, so it repeats these words. */
export const ScreenContext = createContext<{ title: string; subtitle?: ReactNode } | null>(null);
