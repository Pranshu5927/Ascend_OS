"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import type { Step } from "@/lib/api";
import { useRun } from "@/lib/useRun";
import { Barcode, stepCode } from "./marks";

type Content = Record<string, unknown>;

function compact(value: unknown, limit = 160): string {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return text.length > limit ? `${text.slice(0, limit)}…` : text;
}

/** The fields of a tool result worth reading first, without the bookkeeping. */
function resultBody(c: Content): Content {
  const rest = { ...c };
  for (const k of ["ok", "kind", "trace"]) delete rest[k];
  return rest;
}

function StepRow({ step }: { step: Step }) {
  const c = step.content as Content;
  const seq = <span className="label w-8 shrink-0 pt-px text-right">{step.seq}</span>;

  if (step.type === "thought") {
    return <li className="flex gap-3 py-1.5">{seq}<p className="max-w-[68ch]">{String(c.text)}</p></li>;
  }
  if (step.type === "tool_call") {
    const args = (c.args ?? {}) as Content;
    const shown = Object.keys(args).length ? compact(args, 120) : "";
    return (
      <li className="flex gap-3 py-1">
        {seq}
        <p><span className="font-semibold">call {step.tool}</span>{shown && <span> {shown}</span>}</p>
      </li>
    );
  }
  if (step.type === "tool_result") {
    const failed = Boolean(c.error) || c.ok === false;
    const kind = String(c.kind ?? (failed ? "refused" : "ok"));
    const body = resultBody(c);
    return (
      <li className="flex gap-3 py-1">
        {seq}
        <details className="min-w-0 flex-1">
          <summary className="flex min-w-0 items-baseline gap-2">
            <span className={failed ? "inverted label px-1" : "label"}>{failed ? kind : "result"}</span>
            <span className="shrink-0">{step.tool}</span>
            <span className="truncate">{failed ? String(c.error) : compact(body, 140)}</span>
          </summary>
          <pre className="mt-1 max-h-80 overflow-auto whitespace-pre-wrap break-words border-l border-current pl-3">
            {JSON.stringify(body, null, 1)}
          </pre>
        </details>
      </li>
    );
  }
  if (step.type === "final") {
    return <li className="inverted my-2 flex gap-3 py-2 pr-2">{seq}<p className="font-semibold">{String(c.answer)}</p></li>;
  }
  return (
    <li className="flex gap-3 py-1">
      {seq}<p><span className="label line-through">error</span> {String(c.message ?? compact(c))}</p>
    </li>
  );
}

export function StepList({ steps }: { steps: Step[] }) {
  return <ol className="divide-y divide-current/0">{steps.map((s) => <StepRow key={s.seq} step={s} />)}</ol>;
}

/** The live run, docked to the right edge. Not a modal: the board stays usable behind it. */
export function RunDrawer({ runId, onClose }: { runId: number; onClose: () => void }) {
  const { steps, summary, ended } = useRun(runId);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [steps.length]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);

  const signature = steps.map(stepCode).join("");
  const status = summary?.status ?? "running";
  return (
    <aside aria-label={`Run ${runId}`} aria-live="polite"
      className="fixed inset-y-0 right-0 z-20 flex w-full flex-col border-l border-current bg-ink sm:w-[560px]">
      <header className={`border-b border-current px-4 py-3 ${ended ? "frame-invert" : ""}`}>
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="font-semibold">Run {runId}</h2>
          <button onClick={onClose} className="label hover:underline">Close [esc]</button>
        </div>
        <div className="mt-2 flex items-center justify-between gap-4">
          <div className="min-h-4 overflow-hidden"><Barcode signature={signature || "t"} live={!ended} /></div>
          <p className="label whitespace-nowrap">
            <span className={ended ? "" : "dashed-crawl"}>{status}</span>
            {" · "}{steps.length} steps · ${(summary?.cost_usd ?? 0).toFixed(3)}
          </p>
        </div>
        {ended && summary?.job_id != null && (
          <p className="mt-2"><Link href={`/jobs/${summary.job_id}`} className="underline">Open the job →</Link></p>
        )}
        {summary?.error && <p className="mt-2 line-through decoration-1">{summary.error}</p>}
      </header>
      <div className="flex-1 overflow-y-auto px-2 py-2">
        {steps.length === 0 && <p className="label px-2 py-4 dashed-crawl">waiting for the first step</p>}
        <StepList steps={steps} />
        <div ref={end} />
      </div>
    </aside>
  );
}
