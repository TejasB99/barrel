import { Component, useCallback, useEffect, useState, type ErrorInfo, type ReactNode } from "react";
import { SNAPSHOT } from "@/api/snapshot";
import { ErrorNote, Skeleton } from "@/ui";

/** What browsers say when the file behind a screen did not arrive. */
const GONE = /dynamically imported module|module script failed|preload CSS/i;
const RELOADED = "barrel.reloaded";

/** Keeps a mistake on one screen from taking the rest of the application with it. */
export class Boundary extends Component<{ children: ReactNode; title?: string; /** Part of a panel, not all of it. */ inline?: boolean; /** Try again when this changes. */ reset?: unknown; /** Shown in place of the note where a note has no room. */ instead?: (again: () => void) => ReactNode }, { error: Error | null }> {
  override state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  override componentDidUpdate(before: { reset?: unknown }) { if (this.state.error && before.reset !== this.props.reset) this.setState({ error: null }); }
  override componentDidCatch(error: Error, info: ErrorInfo) { if (!GONE.test(error.message)) console.error(error, info.componentStack); }
  override render() {
    const { error } = this.state, { children, title = "This screen stopped working", inline, instead } = this.props, again = () => this.setState({ error: null });
    if (!error) return children;
    return GONE.test(error.message) ? <NotLoaded /> : instead ? instead(again) : <ErrorNote title={title} inline={inline} error={error} onRetry={again} />;
  }
}

/**
 * After an update of BARREL, a page that is still open asks for files that are gone. It loads itself again,
 * and the address keeps the view. If the server does not answer, the page stays and says so.
 */
function NotLoaded() {
  const [why, setWhy] = useState("");
  const again = useCallback(async (asked: boolean) => {
    const answers = await fetch(import.meta.env.BASE_URL, { cache: "no-store" }).then((r) => r.ok, () => false);
    // Once, unless the user asks: a file that stays missing must end in a message, not in a loop.
    if (answers && (asked || Date.now() - Number(sessionStorage.getItem(RELOADED)) > 15_000)) {
      sessionStorage.setItem(RELOADED, String(Date.now()));
      location.reload();
    } else setWhy(answers ? "The file for this screen is missing from the last build of BARREL." : SNAPSHOT ? "This screen could not be loaded. Check your internet connection." : "BARREL's server is not responding. Check that start.ps1 is still running.");
  }, []);
  useEffect(() => void again(false), [again]);
  // Without a connection the screen waits for it, so the reader need not press the button.
  useEffect(() => {
    const back = () => void again(true);
    addEventListener("online", back);
    return () => removeEventListener("online", back);
  }, [again]);
  return why ? <ErrorNote error={new Error(why)} onRetry={() => void again(true)} /> : <Skeleton rows={12} />;
}
