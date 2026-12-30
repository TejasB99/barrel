import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { post, remove, type ApiError, type Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { SNAPSHOT } from "@/api/snapshot";
import { Button, Checkbox, day, Dialog, ErrorNote, num, Skeleton, TextButton, toast } from "@/ui";
import search from "./search";
import s from "./import.module.css";

type Checked = Schema<"PriceImportResponse">;
interface File { text: string; name: string | null }
const plural = (n: number, one: string, many = `${one}s`) => `${num(n, "", 0)} ${n === 1 ? one : many}`;

/** Bring in prices of your own from a CSV file. The server checks every line before anything is saved. */
export function ImportDialog({ onClose, onSaved, onRemoved }: { onClose: () => void; onSaved: (id: string | undefined) => void; onRemoved: (id: string) => void }) {
  const client = useQueryClient(), stored = useApi("/api/prices/imports", undefined, { timeless: true });
  const [file, setFile] = useState<File>({ text: "", name: null }), [replace, setReplace] = useState(false), [leaving, setLeaving] = useState<string | null>(null), [over, setOver] = useState(false), chooser = useRef<HTMLInputElement>(null);
  /** Everything about prices is out of date, and so is the list in the search box. A series that is gone is not asked for again. */
  const fresh = (gone?: string) => client.invalidateQueries({ predicate: ({ queryKey: [path, ...rest] }) => (String(path).startsWith("/api/prices") && !(gone && JSON.stringify(rest).includes(`"${gone}"`))) || (path === "search" && rest[0] === search.group) });

  const check = useMutation<Checked, ApiError, File>({ mutationFn: (f) => post("/api/prices/import", { text: f.text, file_name: f.name, replace: false, check_only: true }) });
  const save = useMutation<Checked, ApiError, File>({
    mutationFn: (f) => post("/api/prices/import", { text: f.text, file_name: f.name, replace, check_only: false }),
    onSuccess: async (answer) => { await fresh(); toast(`${plural(answer.series.reduce((n, x) => n + x.rows, 0), "price")} imported. ${answer.message}`); onSaved(answer.series[0]?.id); },
  });
  const drop = useMutation<unknown, ApiError, string>({ mutationFn: (id) => remove("/api/prices/imports/{id}", { id }), onSuccess: async (_, id) => { setLeaving(null); onRemoved(id); await fresh(id); }, onError: (e) => toast(e.message, { bad: true }) });

  // Check as soon as the text stands still. An answer always belongs to the text on screen, because typing clears the old one.
  const { mutate, reset } = check;
  useEffect(() => { reset(); if (!file.text.trim()) return; const timer = setTimeout(() => mutate(file), 350); return () => clearTimeout(timer); }, [file, mutate, reset]);
  const read = async (from: globalThis.File | undefined) => { if (from) setFile({ text: await from.text(), name: from.name }); if (chooser.current) chooser.current.value = ""; };
  const dropped = (e: DragEvent) => { e.preventDefault(); setOver(false); void read(e.dataTransfer.files[0]); };

  const result = check.data, rows = result?.series.reduce((n, x) => n + x.rows, 0) ?? 0, ready = !!result && !result.problems.length && rows > 0, known = stored.data?.series ?? [], repeats = !!result?.series.some((x) => known.some((k) => k.id === x.id));
  return (
    <Dialog title="Import prices" width={680} onClose={onClose} footer={<>
      {ready && repeats && <span className={s.option}><Checkbox checked={replace} onChange={setReplace}>Remove the stored prices of these series first</Checkbox></span>}
      <Button onClick={onClose}>Close</Button><Button disabled={!ready || save.isPending} onClick={() => save.mutate(file)}>{ready ? `Import ${plural(rows, "price")}` : "Import"}</Button>
    </>}>
      <div className={s.top}><p>One price on each line: date, series, value and unit ($/bbl, $/gal or c/gal). {stored.data?.privacy}</p><Button icon="table" onClick={() => chooser.current?.click()}>Choose a CSV file</Button></div>
      <input ref={chooser} type="file" accept=".csv,.txt,text/csv,text/plain" hidden aria-label="CSV file" onChange={(e) => void read(e.target.files?.[0])} />
      <textarea className={s.text} data-over={over} aria-label="Prices as CSV" spellCheck={false} rows={6} value={file.text} placeholder={stored.data?.example} onChange={(e) => setFile({ text: e.target.value, name: null })}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={dropped} />
      <div className={s.result} aria-live="polite">
        {check.error ? <p className={s.bad}>{check.error.message}</p> : save.error ? <p className={s.bad}>{save.error.message}</p> : check.isPending ? <p>Checking every line.</p> : result ? (
          <>
            <p>{result.message}{file.name && ` File: ${file.name}.`}</p>
            {result.warnings.map((w) => <p key={w} className={s.warning}>{w}</p>)}
            {result.problems.length > 0 && <><h3>Rejected: {plural(result.problems.length, "line")}</h3><ul className={s.problems}>{result.problems.map((p) => <li key={`${p.line}${p.text}`}><span>Line {p.line}</span>{p.text}</li>)}</ul></>}
            {rows > 0 && <><h3>Accepted: {plural(rows, "price")}</h3><table><thead><tr><th>Series</th><th>Unit</th><th>Prices</th><th>First</th><th>Last</th></tr></thead><tbody>{result.series.map((x) => <tr key={x.id}><td>{x.name}</td><td>{x.unit}</td><td>{num(x.rows, "", 0)}</td><td>{day(x.start)}</td><td>{day(x.end)}</td></tr>)}</tbody></table></>}
          </>
        ) : <p>Nothing is saved until you press Import.</p>}
      </div>
      <section className={s.stored}>
        <h3>{SNAPSHOT ? "In this browser" : "On this computer"}</h3>
        {stored.error ? <ErrorNote inline error={stored.error} onRetry={() => void stored.refetch()} /> : !stored.data ? <Skeleton rows={2} /> : !known.length ? <p>You have not imported any prices.</p> : (
          <table><thead><tr><th>Series</th><th>Unit</th><th>Prices</th><th>First</th><th>Last</th><th /></tr></thead>
            <tbody>{known.map((x) => <tr key={x.id}><td data-tip={x.file ? `From ${x.file}` : undefined}>{x.name}</td><td>{x.unit}</td><td>{num(x.rows, "", 0)}</td><td>{day(x.start)}</td><td>{day(x.end)}</td>
              <td>{leaving === x.id ? <><TextButton disabled={drop.isPending} onClick={() => drop.mutate(x.id)}>Remove for good</TextButton> <TextButton onClick={() => setLeaving(null)}>Keep</TextButton></> : <TextButton aria-label={`Remove ${x.name}`} onClick={() => setLeaving(x.id)}>Remove</TextButton>}</td></tr>)}</tbody></table>
        )}
      </section>
    </Dialog>
  );
}
