"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { API, type Step } from "./api";

export type RunSummary = { status: string; steps: number; cost_usd: number; error: string | null; job_id: number | null };

/** Follow a run's steps live (server-sent events). Reconnects resume after the last step seen. */
export function useRun(runId: number | null) {
  // State is tagged with its run, so switching runs shows an empty trace without a reset in the effect.
  type Live = { run: number | null; steps: Step[]; summary: RunSummary | null; ended: boolean };
  const [live, setLive] = useState<Live>({ run: null, steps: [], summary: null, ended: false });
  const qc = useQueryClient();

  useEffect(() => {
    if (runId == null) return;
    const update = (f: (l: Live) => Partial<Live>) =>
      setLive((prev) => {
        const base = prev.run === runId ? prev : { run: runId, steps: [], summary: null, ended: false };
        return { ...base, ...f(base) };
      });
    const es = new EventSource(`${API}/runs/${runId}/events`);
    es.addEventListener("step", (e) => {
      const step = JSON.parse((e as MessageEvent).data) as Step;
      update((l) => ({ steps: l.steps.some((s) => s.seq === step.seq) ? l.steps : [...l.steps, step] }));
      if (step.type === "tool_result") qc.invalidateQueries({ queryKey: ["jobs"] });
    });
    es.addEventListener("run", (e) => update(() => ({ summary: JSON.parse((e as MessageEvent).data) })));
    es.addEventListener("end", (e) => {
      update(() => ({ summary: JSON.parse((e as MessageEvent).data), ended: true }));
      es.close();
      qc.invalidateQueries();
    });
    return () => es.close();
  }, [runId, qc]);

  const current = live.run === runId ? live : null;
  return { steps: current?.steps ?? [], summary: current?.summary ?? null, ended: current?.ended ?? false };
}
