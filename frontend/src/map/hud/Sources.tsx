import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { mapFile } from "@/api/files";
import { SNAPSHOT } from "@/api/snapshot";
import { Button, Dialog, ErrorNote, Skeleton, day } from "@/ui";
import s from "./hud.module.css";

/** The list of every map file, as the build tools write it. */
interface Manifest {
  attribution: string[];
  layers: { id: string; title: string; retrieved: string; sources: { source: string; url: string; vintage: string; licence: string; citation?: string }[] }[];
  unavailable: { what: string; why: string; instead: string }[];
}

const read = async (): Promise<Manifest> => {
  const reply = await mapFile("manifest.json");
  if (!reply.ok) throw new Error(`The list of sources did not load (${reply.status}).`);
  return (await reply.json()) as Manifest;
};

/** Source, edition, licence and credit of every file behind the map. */
export function Sources() {
  const [open, setOpen] = useState(false), query = useQuery({ queryKey: ["geo", "credits"], queryFn: read, enabled: open, staleTime: Infinity });
  return (
    <>
      <Button quiet small aria-haspopup="dialog" onClick={() => setOpen(true)}>Sources</Button>
      {open && (
        <Dialog title="Sources of the map" width={960} onClose={() => setOpen(false)}>
          {query.error ? <ErrorNote error={query.error} onRetry={() => void query.refetch()} /> : !query.data ? <Skeleton rows={10} /> : (
            <>
              <p className={s.sourcesNote}>Figures come from the U.S. Energy Information Administration. Each tooltip names its report and its period.{!SNAPSHOT && " Weather alerts come live from the National Weather Service and active storms from the National Hurricane Center."} Each event names its own sources.</p>
              <p className={s.sourcesNote}>Credits: {query.data.attribution.join("; ")}.</p>
              <table className={s.sources}>
                <thead><tr><th scope="col">Part of the map</th><th scope="col">Source</th><th scope="col">Edition</th><th scope="col">Licence</th></tr></thead>
                {query.data.layers.map(({ id, title, retrieved, sources }) => (
                  <tbody key={id}>
                    {sources.map((x, i) => (
                      <tr key={x.source}>
                        {i === 0 && <th scope="rowgroup" rowSpan={sources.length}>{title}<small>Copied on {day(retrieved)}</small></th>}
                        <td><a href={x.url} target="_blank" rel="noreferrer">{x.source}</a>{x.citation && <small>{x.citation}</small>}</td>
                        <td>{x.vintage}</td>
                        <td>{x.licence}</td>
                      </tr>
                    ))}
                  </tbody>
                ))}
              </table>
              <h3 className={s.sourcesHead}>What no open source offers</h3>
              <table className={s.sources}>
                <tbody>{query.data.unavailable.map(({ what, why, instead }) => <tr key={what}><th scope="row">{what}</th><td>{why}</td><td>{instead}</td></tr>)}</tbody>
              </table>
            </>
          )}
        </Dialog>
      )}
    </>
  );
}
