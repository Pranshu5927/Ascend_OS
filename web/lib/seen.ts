"use client";

import { useSyncExternalStore } from "react";
import type { JobCard } from "./api";

/* Which state of each job the owner has already looked at, so a change (an email moved its
   status, a rerun changed its score) stays marked until the job is opened. Stored in this browser. */

const KEY = "ascend.seen.v1";
type Seen = Record<string, string>;
const listeners = new Set<() => void>();
let cache: Seen | null = null;

function read(): Seen {
  if (cache) return cache;
  try { cache = JSON.parse(localStorage.getItem(KEY) ?? "{}"); } catch { cache = {}; }
  return cache!;
}

export function fingerprint(job: Pick<JobCard, "status" | "consider_score">): string {
  return `${job.status}|${job.consider_score ?? ""}`;
}

export function markSeen(job: JobCard): void {
  const next = { ...read(), [job.id]: fingerprint(job) };
  cache = next;
  localStorage.setItem(KEY, JSON.stringify(next));
  listeners.forEach((l) => l());
}

const EMPTY: Seen = {};

export function useSeen(): Seen {
  return useSyncExternalStore(
    (cb) => { listeners.add(cb); return () => listeners.delete(cb); },
    read,
    () => EMPTY,
  );
}

/** Changed since last opened. A job never opened is not "changed"; it is simply new on the board. */
export function changed(seen: Seen, job: JobCard): boolean {
  const before = seen[job.id];
  return before !== undefined && before !== fingerprint(job) && job.status !== "processing";
}
