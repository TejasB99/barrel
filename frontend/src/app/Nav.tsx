import { create } from "zustand";
import { Kbd } from "@/ui";
import { Icon } from "@/ui/icons";
import { useEscape, useKeys } from "./keys";
import { GROUPS, WORKSPACES } from "./registry";
import { useApp } from "./store";
import { formatUrl } from "./url";
import s from "./shell.module.css";

/** In a small window, such as on a phone, the navigation is a sheet over the screen. A button in the top bar opens it. */
export const useSheet = create<{ isOpen: boolean }>()(() => ({ isOpen: false }));
const closeSheet = () => useSheet.setState({ isOpen: false });

/** Finished screens only. Each item is a real link, so it can be opened in a new tab. */
export function Nav() {
  const current = useApp((a) => a.workspace), going = useKeys((k) => k.going), isOpen = useSheet((n) => n.isOpen), small = useApp((a) => a.navCollapsed) && !isOpen;
  // The links carry the product, region and date on screen, so follow those too.
  useApp((a) => formatUrl({ ...a, workspace: "", params: {} }));
  useEscape(isOpen, closeSheet);
  return (
    <>
      {isOpen && <div className={s.shade} onClick={closeSheet} />}
      <nav className={s.nav} data-small={small} data-open={isOpen} aria-label="Screens">
        {GROUPS.map((group) => [
          <h2 key={group}>{group}</h2>,
          ...WORKSPACES.filter((w) => w.group === group).map((w) => (
            <a key={w.id} className={s.item} href={formatUrl({ ...useApp.getState(), workspace: w.id, params: {} })} aria-label={w.label} aria-current={w.id === current ? "page" : undefined} data-tip={small ? w.label : undefined}
              onPointerEnter={() => void w.preload().catch(() => undefined)} onClick={(e) => { if (e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); useApp.getState().open(w.id); closeSheet(); }}>
              {going ? <Kbd>{w.key.toUpperCase()}</Kbd> : <Icon path={w.icon} />}{!small && <span>{w.label}</span>}
            </a>
          )),
        ])}
        <button type="button" className={`${s.item} ${s.fold}`} aria-label={small ? "Show names" : "Hide names"} data-tip={small ? "Show names" : undefined} onClick={() => useApp.getState().toggleNav()}>
          <Icon name="sidebar" />{!small && <span>Hide names</span>}
        </button>
      </nav>
    </>
  );
}
