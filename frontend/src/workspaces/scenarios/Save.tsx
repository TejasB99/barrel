import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, post, put, remove, type Schema } from "@/api/client";
import { SNAPSHOT } from "@/api/snapshot";
import { discard, isDraft, isSaved, leaveScenario, lookUp, runKey, useTemplates, type Scenario, type ScenarioState } from "@/app/scenario";
import { useApp } from "@/app/store";
import { Button, Dialog, toast } from "@/ui";
import s from "./scenarios.module.css";

type Saved = Schema<"ScenarioSaved">;

/**
 * Save the scenario on screen under a name, or over the one with this id. The answer and the result go straight into the
 * cache under the new id, so that nothing on screen moves.
 */
function useStore(state: ScenarioState, onDone?: () => void) {
  const client = useQueryClient(), asOf = useApp((a) => a.asOf), { data: templates } = useTemplates(), query = asOf ? { as_of: asOf } : {};
  return useMutation<Saved, ApiError, { name: string; over: string | null }>({
    mutationFn: ({ name, over }) => {
      const body: Scenario = { ...state.spec!, name };
      return over ? put("/api/scenario/saved/{id}", body, { id: over }, query) : post("/api/scenario/saved", body, undefined, query);
    },
    onSuccess: (saved) => {
      client.setQueryData(["/api/scenario/saved/{id}", { id: saved.id }, query], saved);
      const { spec } = lookUp(saved.id, { templates, trouble: null, drafts: {}, saved: new Map([[saved.id, { data: saved, error: null }]]) }), { result } = state;
      if (spec && result && state.isCurrent) client.setQueryData(runKey(asOf, spec, state.isPartial), { ...result, scenario: { ...result.scenario, name: saved.name }, overlay: { ...result.overlay, name: saved.name } });
      useApp.getState().set({ scenario: saved.id });
      if (isDraft(state.id)) discard(state.id);
      void client.invalidateQueries({ queryKey: ["/api/scenario/saved"] });
      toast(`Saved "${saved.name}"`);
      onDone?.();
    },
    onError: (error) => { if (!onDone) toast(error.message, { bad: true }); },
  });
}

/** Save the changes of a saved scenario in place. */
export function useSaveOver(state: ScenarioState) {
  const store = useStore(state);
  return { save: () => store.mutate({ name: state.spec!.name, over: state.source.id }), isSaving: store.isPending };
}

export function SaveDialog({ state, rename, onClose }: { state: ScenarioState; rename?: boolean; onClose: () => void }) {
  const { spec, source } = state, [name, setName] = useState(rename || !["template", "saved"].includes(source.kind) ? (spec?.name ?? "") : `${(spec?.name ?? "").slice(0, 71)}, ${isDraft(state.id) ? "changed" : "copy"}`), store = useStore(state, onClose), text = name.trim();
  const save = () => { if (text && spec && !store.isPending) store.mutate({ name: text, over: rename && isSaved(state.id) ? state.id : null }); };
  return (
    <Dialog title={rename ? "Rename the scenario" : "Save the scenario"} width={420} onClose={onClose} footer={<><Button quiet onClick={onClose}>Cancel</Button><Button onClick={save} disabled={!text || store.isPending}>{rename ? "Rename" : "Save"}</Button></>}>
      <div className={s.dialog}>
        <label htmlFor="scenario-name">Name</label>
        <input id="scenario-name" className={s.text} autoFocus value={name} maxLength={80} autoComplete="off" spellCheck={false} onFocus={(e) => e.target.select()} onChange={(e) => { setName(e.target.value); store.reset(); }} onKeyDown={(e) => { if (e.key === "Enter") save(); }} />
        {store.error ? <p className={s.warning} role="alert">{store.error.message}</p> : <p>{SNAPSHOT ? "BARREL keeps it in this browser" : "BARREL keeps it on this computer"}, with its shocks, responses and changed assumptions.{SNAPSHOT && " To open it elsewhere, use Copy link."}</p>}
      </div>
    </Dialog>
  );
}

export function DeleteDialog({ id, name, onClose }: { id: string; name: string; onClose: () => void }) {
  const client = useQueryClient();
  const store = useMutation<Schema<"ScenarioDeleted">, ApiError>({
    mutationFn: () => remove("/api/scenario/saved/{id}", { id }),
    onSuccess: () => {
      if (useApp.getState().scenario === id) leaveScenario();
      client.removeQueries({ queryKey: ["/api/scenario/saved/{id}", { id }] });
      void client.invalidateQueries({ queryKey: ["/api/scenario/saved"] });
      toast(`Deleted "${name}"`);
      onClose();
    },
  });
  return (
    <Dialog title="Delete the scenario" width={420} onClose={onClose} footer={<><Button quiet onClick={onClose}>Cancel</Button><Button onClick={() => store.mutate()} disabled={store.isPending}>Delete</Button></>}>
      <div className={s.dialog}><p>Delete "{name}"? You cannot get it back.</p>{store.error && <p className={s.warning} role="alert">{store.error.message}</p>}</div>
    </Dialog>
  );
}
