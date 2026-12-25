"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { AddJob } from "@/components/add-job";
import { Barcode, Meter, StatusMark, statusLabel, Tick } from "@/components/marks";
import { RunDrawer } from "@/components/trace";
import { api, ApiError, type JobCard } from "@/lib/api";
import { accession, ago, money, score } from "@/lib/format";
import { changed, useSeen } from "@/lib/seen";

const FILTERS: { id: string; label: string; statuses: string[] | null }[] = [
  { id: "all", label: "all", statuses: null },
  { id: "open", label: "to apply", statuses: ["drafted", "needs_review"] },
  { id: "active", label: "in progress", statuses: ["applied", "assessment", "interview", "offer"] },
  { id: "closed", label: "closed", statuses: ["rejected", "withdrawn", "no_response", "failed"] },
];

function salaryCell(j: JobCard) {
  const s = j.salary;
  if (!s || s.n_points === 0) return j.salary_posted ? <span title="Posted on the job">{j.salary_posted}</span> : "—";
  return s.median != null ? money(s.median, s.currency) : `${money(s.min, s.currency)}–${money(s.max, null)}`;
}

function Row({ job, rank, isNew, onRun }: { job: JobCard; rank: number; isNew: boolean; onRun: (id: number) => void }) {
  const router = useRouter();
  const run = job.latest_run;
  const open = () => router.push(`/jobs/${job.id}`);
  return (
    <tr onClick={open} className="group cursor-pointer border-b border-current hover:bg-paper hover:text-ink">
      <td className="py-2 pl-4 pr-2 text-right align-top sm:pl-6">{rank}</td>
      <td className="label hidden px-2 py-2 align-top sm:table-cell">{accession(job.id)}</td>
      <td className="min-w-0 px-2 py-2 align-top">
        <Link href={`/jobs/${job.id}`} onClick={(e) => e.stopPropagation()} className="font-semibold hover:underline">
          {job.company ?? (job.status === "failed" ? "Posting not read" : "Reading the posting…")}
        </Link>
        {isNew && <span className="label ml-2 bg-paper px-1 text-ink group-hover:bg-ink group-hover:text-paper">changed</span>}
        <div className="truncate">{job.role ?? job.url ?? "pasted description"}</div>
        <div className="label mt-0.5">{[job.city, job.country].filter(Boolean).join(", ") || "\u00a0"}</div>
        <div className="mt-1 md:hidden"><StatusMark status={job.status} /></div>
      </td>
      <td className="hidden px-2 py-2 align-top lg:table-cell">
        <div className="grid grid-cols-[3.5rem_auto_2.5rem] items-center gap-x-2 gap-y-1">
          <span className="label">fit</span><Meter label="Profile fit" value={job.profile_median} /><span className="text-right">{score(job.profile_median)}</span>
          <span className="label">resume</span><Meter label="Resume grade" value={job.resume_median} ceiling={job.profile_median} /><span className="text-right">{score(job.resume_median)}</span>
        </div>
      </td>
      <td className="hidden px-2 py-2 align-top xl:table-cell">{salaryCell(job)}
        {job.salary && job.salary.n_points > 0 && <div className="label mt-0.5">{job.salary.n_points} pts · {job.salary.confidence}</div>}
      </td>
      <td className="px-2 py-2 pr-4 text-right align-top sm:pr-2">
        <div className="font-semibold">{score(job.consider_score, 2)}</div>
        <div className="label">{job.recommendation ?? "—"}</div>
      </td>
      <td className="hidden whitespace-nowrap px-2 py-2 align-top md:table-cell"><StatusMark status={job.status} /></td>
      <td className="hidden py-2 pl-2 pr-4 align-top sm:table-cell sm:pr-6">
        {run ? (
          <button onClick={(e) => { e.stopPropagation(); onRun(run.id); }} className="block text-left"
            aria-label={`Show run ${run.id}`}>
            <div className="max-w-[220px] overflow-hidden"><Barcode signature={run.signature || "t"} live={run.status === "running"} /></div>
            <div className="label mt-1">run {run.id} · {run.status === "running" ? <span className="dashed-crawl">running</span> : run.status} · ${run.cost_usd.toFixed(2)}</div>
          </button>
        ) : "—"}
      </td>
    </tr>
  );
}

export default function Board() {
  const [filter, setFilter] = useState("all");
  const [adding, setAdding] = useState(false);
  const [runId, setRunId] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const seen = useSeen();

  const jobs = useQuery({
    queryKey: ["jobs"],
    queryFn: () => api.jobs(),
    refetchInterval: (q) => (q.state.data?.some((j) => j.latest_run?.status === "running") ? 3000 : false),
  });
  const email = useQuery({ queryKey: ["email-status"], queryFn: api.emailStatus });
  const refresh = useMutation({
    mutationFn: api.refresh,
    onSuccess: (r) => { setRunId(r.run_id); setNote(null); },
    onError: (e) => setNote((e as ApiError).message),
  });

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement).closest("input, textarea, select");
      if (!typing && e.key.toLowerCase() === "n" && !e.metaKey && !e.ctrlKey) { e.preventDefault(); setAdding(true); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  const all = useMemo(() => jobs.data ?? [], [jobs.data]);
  const counts = useMemo(() => Object.fromEntries(FILTERS.map((f) => [f.id,
    f.statuses ? all.filter((j) => f.statuses!.includes(j.status)).length : all.length])), [all]);
  const shown = useMemo(() => {
    const f = FILTERS.find((x) => x.id === filter)!;
    return f.statuses ? all.filter((j) => f.statuses!.includes(j.status)) : all;
  }, [all, filter]);

  return (
    <div className={runId != null ? "sm:pr-[560px]" : ""}>
      <header className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-current px-4 py-3 sm:px-6">
        <h1 className="font-semibold tracking-[0.18em]">ASCEND OS</h1>
        <nav aria-label="Filter jobs" className="label flex flex-wrap gap-x-4 gap-y-1">
          {FILTERS.map((f) => (
            <button key={f.id} onClick={() => setFilter(f.id)} aria-pressed={filter === f.id}
              className={filter === f.id ? "inverted px-1" : "px-1 hover:underline"}>
              {f.label} {counts[f.id] ?? 0}
            </button>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-4">
          <span className="label hidden md:inline">
            {email.data?.connected ? `mail checked ${ago(email.data.last_synced_at)}` : "gmail not connected"}
          </span>
          <button onClick={() => refresh.mutate()} disabled={refresh.isPending}
            className="border border-current px-3 py-1 hover:bg-paper hover:text-ink disabled:line-through">
            {refresh.isPending ? "Starting…" : "Refresh email"}
          </button>
          <button onClick={() => setAdding(true)} className="inverted px-3 py-1 font-semibold"
            aria-keyshortcuts="n">Add job <span className="label">[n]</span></button>
        </div>
      </header>

      {note && (
        <p role="alert" className="flex items-baseline justify-between gap-4 border-b border-current px-4 py-2 sm:px-6">
          <span>{note}</span><button onClick={() => setNote(null)} className="label hover:underline">Dismiss</button>
        </p>
      )}

      {adding && (
        <AddJob onClose={() => setAdding(false)} onStarted={(rid, jobId, created) => {
          setAdding(false);
          if (rid != null) setRunId(rid);
          else if (!created) setNote(`That posting is already on the board as ${accession(jobId)}.`);
        }} />
      )}

      <main>
        {jobs.isLoading && <BoardSkeleton />}
        {jobs.error && (
          <div className="px-4 py-10 sm:px-6">
            <p className="font-semibold">The board could not load.</p>
            <p className="mt-1">{(jobs.error as ApiError).message}</p>
            <button onClick={() => jobs.refetch()} className="mt-3 border border-current px-3 py-1 hover:bg-paper hover:text-ink">Try again</button>
          </div>
        )}
        {jobs.data && all.length === 0 && <Empty onAdd={() => setAdding(true)} />}
        {jobs.data && all.length > 0 && (
          <table className="w-full table-fixed border-collapse">
            <thead>
              <tr className="label border-b border-current text-left">
                <th className="w-10 py-2 pl-4 pr-2 text-right font-normal sm:w-14 sm:pl-6">#</th>
                <th className="hidden w-20 px-2 font-normal sm:table-cell">acc.</th>
                <th className="px-2 font-normal">company / role</th>
                <th className="hidden w-[230px] px-2 font-normal lg:table-cell">readings <span className="normal-case"><Tick /> = profile ceiling</span></th>
                <th className="hidden w-32 px-2 font-normal xl:table-cell">market</th>
                <th className="w-24 px-2 pr-4 text-right font-normal sm:w-28 sm:pr-2">consider</th>
                <th className="hidden w-44 px-2 font-normal md:table-cell">status</th>
                <th className="hidden w-[250px] py-2 pl-2 pr-4 font-normal sm:table-cell sm:pr-6">last run</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((j, i) => (
                <Row key={j.id} job={j} rank={i + 1} isNew={changed(seen, j)} onRun={setRunId} />
              ))}
            </tbody>
          </table>
        )}
        {jobs.data && all.length > 0 && shown.length === 0 && (
          <p className="px-4 py-8 sm:px-6">No jobs are {FILTERS.find((f) => f.id === filter)?.label}.</p>
        )}
        {jobs.data && all.length > 0 && (
          <p className="label px-4 py-4 sm:px-6">
            ranked by consider score = 0.5 × fit + 0.3 × goal fit + 0.2 × salary · statuses: {["drafted", "applied", "interview", "offer", "rejected"].map(statusLabel).join(", ")}
          </p>
        )}
      </main>

      {runId != null && <RunDrawer runId={runId} onClose={() => setRunId(null)} />}
    </div>
  );
}

function BoardSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading jobs">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="flex items-center gap-6 border-b border-current px-4 py-4 sm:px-6">
          <div className="h-3 w-6 bg-[repeating-linear-gradient(90deg,currentColor_0_1px,transparent_1px_3px)]" />
          <div className="h-3 w-1/3 bg-[repeating-linear-gradient(90deg,currentColor_0_1px,transparent_1px_3px)]" />
          <div className="h-3 w-1/5 bg-[repeating-linear-gradient(90deg,currentColor_0_1px,transparent_1px_4px)]" />
        </div>
      ))}
    </div>
  );
}

function Empty({ onAdd }: { onAdd: () => void }) {
  return (
    <div className="max-w-[68ch] px-4 py-12 sm:px-6">
      <h2 className="text-title font-semibold">No jobs on the board yet.</h2>
      <p className="mt-3">
        Add a careers-page link. The agent reads the posting, matches it against your experience, rates the fit with three
        graders, checks it against your goals, researches the salary, then writes a one-page resume where every claim
        is checked against your evidence.
      </p>
      <button onClick={onAdd} className="inverted mt-5 px-3 py-1.5 font-semibold">Add the first job</button>
    </div>
  );
}
