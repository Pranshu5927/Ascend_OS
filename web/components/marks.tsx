/* The Datamatics vocabulary: every measurement is drawn with hairline bars in one ink.
   Nothing here uses colour; state is carried by fill, outline, strike, dash and height. */

import type { Step } from "@/lib/api";

const STATUS: Record<string, { label: string; mark: React.ReactNode }> = {
  processing: { label: "processing", mark: <rect x="1.5" y="1.5" width="9" height="9" fill="none" stroke="currentColor" strokeDasharray="2 2" /> },
  drafted: { label: "drafted", mark: <rect x="1.5" y="1.5" width="9" height="9" fill="none" stroke="currentColor" /> },
  needs_review: { label: "needs review", mark: <><rect x="1.5" y="1.5" width="9" height="9" fill="none" stroke="currentColor" /><path d="M1.5 10.5 10.5 1.5" stroke="currentColor" /></> },
  applied: { label: "applied", mark: <rect x="1" y="1" width="10" height="10" fill="currentColor" /> },
  assessment: { label: "assessment", mark: <><rect x="1" y="1" width="10" height="10" fill="currentColor" /><rect x="13" y="1" width="1" height="10" fill="currentColor" /></> },
  interview: { label: "interview", mark: <><rect x="1" y="1" width="10" height="10" fill="currentColor" /><rect x="13" y="1" width="1" height="10" fill="currentColor" /><rect x="16" y="1" width="1" height="10" fill="currentColor" /></> },
  offer: { label: "offer", mark: <><rect x="1" y="1" width="10" height="10" fill="currentColor" /><rect x="13" y="1" width="4" height="10" fill="currentColor" /></> },
  rejected: { label: "rejected", mark: <><rect x="1.5" y="1.5" width="9" height="9" fill="none" stroke="currentColor" /><path d="M0 6h17" stroke="currentColor" strokeWidth="1.5" /></> },
  withdrawn: { label: "withdrawn", mark: <path d="M0 6h12" stroke="currentColor" strokeDasharray="2 2" /> },
  no_response: { label: "no response", mark: <path d="M0 6h12" stroke="currentColor" strokeDasharray="1 3" /> },
  failed: { label: "failed", mark: <path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" strokeWidth="1.5" /> },
};

export const STATUSES = ["drafted", "needs_review", "applied", "assessment", "interview", "offer", "rejected",
  "withdrawn", "no_response"] as const;

export function statusLabel(s: string) {
  return STATUS[s]?.label ?? s;
}

export function StatusMark({ status, showLabel = true }: { status: string; showLabel?: boolean }) {
  const s = STATUS[status] ?? STATUS.drafted;
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <svg width="18" height="12" viewBox="0 0 18 12" aria-hidden="true">{s.mark}</svg>
      {showLabel && <span className={status === "processing" ? "dashed-crawl" : ""}>{s.label}</span>}
    </span>
  );
}

/** A 1-10 score as twenty hairline bars: filled bars stand full height, the rest stay short.
 *  `ceiling` draws the profile's own rating as a taller double bar, the reference the score is judged by. */
export function Meter({ value, ceiling, label, width = 80 }: { value: number | null | undefined; ceiling?: number | null; label: string; width?: number }) {
  const n = 20;
  const pitch = width / n;
  const filled = value == null ? 0 : Math.round(value * 2);
  const ceil = ceiling == null ? null : Math.round(ceiling * 2);
  const desc = value == null ? `${label}: not measured` : `${label}: ${value.toFixed(1)} of 10${ceiling != null ? `, reference ${ceiling.toFixed(1)}` : ""}`;
  return (
    <svg width={width} height="16" viewBox={`0 0 ${width} 16`} role="img" aria-label={desc}>
      {Array.from({ length: n }, (_, i) => {
        const on = i < filled;
        return <rect key={i} x={i * pitch} y={on ? 3 : 12} width="1" height={on ? 13 : 4} fill="currentColor" />;
      })}
      {ceil != null && (
        <g>
          <rect x={Math.max(0, ceil * pitch - pitch / 2 - 1)} y="0" width="1" height="16" fill="currentColor" />
          <rect x={Math.max(2, ceil * pitch - pitch / 2 + 1)} y="0" width="1" height="16" fill="currentColor" />
        </g>
      )}
    </svg>
  );
}

const BAR: Record<string, { w: number; h: number; dash?: boolean }> = {
  t: { w: 1, h: 1 },      // thought
  c: { w: 2, h: 1 },      // tool call
  r: { w: 3, h: 1 },      // result
  x: { w: 3, h: 1, dash: true }, // refused or failed result
  f: { w: 6, h: 1 },      // final answer
  e: { w: 2, h: 0.4 },    // error
};

export function stepCode(step: Step): string {
  if (step.type === "tool_result") {
    const c = step.content as { ok?: boolean; error?: string };
    return c.error || c.ok === false ? "x" : "r";
  }
  return ({ thought: "t", tool_call: "c", final: "f" } as Record<string, string>)[step.type] ?? "e";
}

/** A run as a barcode: one bar per step, so retries, refusals and length read at a glance. */
export function Barcode({ signature, height = 16, live = false }: { signature: string; height?: number; live?: boolean }) {
  let x = 0;
  const bars = [...signature].map((code, i) => {
    const b = BAR[code] ?? BAR.e;
    const h = Math.round(height * b.h);
    const el = b.dash ? (
      <g key={i}>
        {Array.from({ length: Math.ceil(height / 3) }, (_, k) => (
          <rect key={k} x={x} y={k * 3} width={b.w} height="1.5" fill="currentColor" />
        ))}
      </g>
    ) : (
      <rect key={i} x={x} y={height - h} width={b.w} height={h} fill="currentColor" />
    );
    x += b.w + 2;
    return el;
  });
  const refusals = [...signature].filter((c) => c === "x").length;
  return (
    <svg width={Math.max(x, 1)} height={height} viewBox={`0 0 ${Math.max(x, 1)} ${height}`} role="img"
      aria-label={`${signature.length} steps${refusals ? `, ${refusals} refused or failed` : ""}${live ? ", running" : ""}`}>
      {bars}
    </svg>
  );
}

/** Salary data points on one axis: each sourced point is a bar, the median a double bar. */
export function SalaryScale({ points, min, max, median, width = 300 }: {
  points: number[]; min: number | null; max: number | null; median: number | null; width?: number;
}) {
  if (min == null || max == null) return null;
  const lo = min * 0.9;
  const hi = max * 1.1;
  const at = (v: number) => ((v - lo) / (hi - lo)) * width;
  return (
    <svg width={width} height="28" viewBox={`0 0 ${width} 28`} role="img"
      aria-label={`${points.length} data points from ${Math.round(min)} to ${Math.round(max)}`}>
      <rect x="0" y="27" width={width} height="1" fill="currentColor" />
      {points.map((p, i) => <rect key={i} x={at(p)} y="10" width="1" height="17" fill="currentColor" />)}
      {median != null && <><rect x={at(median) - 2} y="0" width="1" height="27" fill="currentColor" /><rect x={at(median) + 1} y="0" width="1" height="27" fill="currentColor" /></>}
    </svg>
  );
}

/** The share of a page that is filled, as a capacity bar: the resume must fit one page. */
export function Capacity({ spaceLeftPct, pages }: { spaceLeftPct: number | null | undefined; pages: number | null | undefined }) {
  if (pages == null) return <span>—</span>;
  const used = pages > 1 ? 100 : 100 - (spaceLeftPct ?? 0);
  const n = 25;
  return (
    <span className="inline-flex items-center gap-2">
      <svg width="50" height="10" viewBox="0 0 50 10" role="img" aria-label={pages > 1 ? `${pages} pages, over capacity` : `${used}% of one page used`}>
        {Array.from({ length: n }, (_, i) => (
          <rect key={i} x={i * 2} y={i < Math.round((used / 100) * n) ? 0 : 7} width="1" height={i < Math.round((used / 100) * n) ? 10 : 3} fill="currentColor" />
        ))}
      </svg>
      <span>{pages > 1 ? `${pages} pp — over` : `${used}%`}</span>
    </span>
  );
}

/** The double hairline used for a ceiling or a median, for inline legends. */
export function Tick() {
  return (
    <svg width="5" height="10" viewBox="0 0 5 10" aria-hidden="true" className="inline-block align-[-1px]">
      <rect x="0" y="0" width="1" height="10" fill="currentColor" /><rect x="3" y="0" width="1" height="10" fill="currentColor" />
    </svg>
  );
}
