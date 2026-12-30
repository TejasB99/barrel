import { useOpener } from "@/app/useOpener";
import { Button } from "./controls";
import { Popover } from "./Popover";
import s from "./MethodNotes.module.css";

/** One heading with its sentences. A part without any is left out. */
export interface MethodPart { title: string; lines: (string | null | undefined)[] | undefined }

/** A button that opens how the figures on screen are made, and what they cannot say. The words come from the server. */
export function MethodNotes({ parts, small }: { parts: MethodPart[]; small?: boolean }) {
  const box = useOpener(), known = parts.map((p) => ({ title: p.title, lines: (p.lines ?? []).filter((l): l is string => !!l) })).filter((p) => p.lines.length);
  return (
    <>
      <Button quiet small={small} disabled={!known.length} {...box.button}>Method and limits</Button>
      {box.open && (
        <Popover anchor={box.anchor} onClose={box.close} label="Method and limits" align="end" className={s.notes}>
          {known.map((p) => <section key={p.title}><h3>{p.title}</h3><ul>{p.lines.map((l) => <li key={l}>{l}</li>)}</ul></section>)}
        </Popover>
      )}
    </>
  );
}
