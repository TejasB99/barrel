import { SNAPSHOT } from "@/api/snapshot";
import { Button, IconButton, Popover, Segmented, TextButton, toast } from "@/ui";
import { hasScreen } from "./links";
import { useMeta } from "./meta";
import { usePrefs, type Prefs } from "./prefs";
import { useApp } from "./store";
import { useOpener } from "./useOpener";
import s from "./shell.module.css";

/** Preferences for this computer. They change how things look, never what the numbers are. */
export function Settings({ onHelp }: { onHelp: () => void }) {
  const { data: meta } = useMeta(), { motion, zone, set } = usePrefs(), box = useOpener();
  return (
    <>
      <IconButton icon="settings" label="Settings" {...box.button} />
      {box.open && (
        <Popover anchor={box.anchor} onClose={box.close} align="end" label="Settings" className={s.sheet} style={{ width: 320 }}>
          <h3>Settings</h3>
          <div className={s.setting}>Release times
            <Segmented<Prefs["zone"]> small label="Release times" value={zone} onChange={(z) => set({ zone: z })} options={[{ value: "local", label: "My time zone" }, { value: "eastern", label: "Eastern" }]} />
          </div>
          <div className={s.setting}>Motion
            <Segmented<Prefs["motion"]> small label="Motion" value={motion} onChange={(m) => set({ motion: m })} options={[{ value: "system", label: "As the system" }, { value: "off", label: "Off" }]} />
          </div>
          <div className={s.sheetFoot}>
            <Button small onClick={() => { box.close(); onHelp(); }}>Keyboard shortcuts</Button>
            <Button small onClick={() => { set({ splits: {} }); toast("Panel sizes are back to normal."); }}>Reset panel sizes</Button>
          </div>
          {meta && (
            <>
              <div className={s.rule} />
              <p>BARREL {meta.app_version}. Most figures come from the U.S. Energy Information Administration.{hasScreen("data") && <> <TextButton onClick={() => { box.close(); useApp.getState().open("data"); }}>Data and methods</TextButton> lists every source and its terms.</>} {SNAPSHOT ? <>This is the public edition. <TextButton onClick={() => { box.close(); useApp.getState().open("about"); }}>About this site</TextButton></> : "Everything runs on this computer."}</p>
            </>
          )}
        </Popover>
      )}
    </>
  );
}
