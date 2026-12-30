import { useQuery } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";
import type { Schema } from "@/api/client";
import { useVocab } from "@/app/meta";
import { Popover } from "@/ui";
import { Icon } from "@/ui/icons";
import { OptionList, useList } from "@/ui/Select";
import { findPlaces, knownPlaces, loadPlaces, type Place } from "./places";
import s from "./hud.module.css";

/** Find a region, state, refinery, port, terminal, pipeline or city, and fly there. */
export function PlaceSearch({ plants, onGo }: { plants: Schema<"Plants"> | null; onGo: (place: Place) => void }) {
  const vocab = useVocab(), [open, setOpen] = useState(false), [query, setQuery] = useState("");
  const box = useRef<HTMLDivElement>(null), input = useRef<HTMLInputElement>(null);
  const sites = useQuery({ queryKey: ["geo", "places"], queryFn: loadPlaces, enabled: open, staleTime: Infinity });
  const all = useMemo((): Place[] => [...knownPlaces(vocab.regions, plants), ...(sites.data ?? [])], [vocab, plants, sites.data]);
  const found = useMemo(() => (query.trim() ? findPlaces(all, query).slice(0, 40) : all.slice(0, 24)), [all, query]);
  const close = () => { setOpen(false); setQuery(""); };
  const pick = (o: Place) => { close(); input.current?.blur(); onGo(o); };
  const list = useList(found, pick);
  return (
    <div ref={box} className={s.search} role="search">
      <Icon name="search" size={14} />
      <input ref={input} role="combobox" aria-label="Find a place on the map" aria-expanded={open} aria-autocomplete="list" aria-controls={open ? list.id : undefined}
        aria-activedescendant={open && found.length ? `${list.id}-${list.active}` : undefined} placeholder="Find a place" autoComplete="off" spellCheck={false} value={query}
        onFocus={() => { list.setActive(0); setOpen(true); }} onBlur={close} onChange={(e) => { setQuery(e.target.value); list.setActive(0); setOpen(true); }} onKeyDown={(e) => { if (open) list.onKey(e); }} />
      {open && (
        <Popover anchor={box} onClose={() => { close(); input.current?.blur(); }} align="end" className={s.results}>
          <OptionList options={found} active={list.active} id={list.id} label="Places" onPick={pick} onActive={list.setActive}
            empty={sites.isFetching ? "Loading ports, terminals, pipelines and cities" : `Nothing on the map is called "${query}".`} />
        </Popover>
      )}
    </div>
  );
}
