"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Fragment, Suspense, useEffect, useState } from "react";
import { Barcode, Capacity, Meter, SalaryScale, STATUSES, StatusMark, statusLabel, Tick } from "@/components/marks";
import { StepList } from "@/components/trace";
import { api, ApiError, pdfUrl, pngUrl, type JobDetail, type ResumeOut } from "@/lib/api";
import { accession, day, money, score, when } from "@/lib/format";
import { useRun } from "@/lib/useRun";
import { markSeen } from "@/lib/seen";

const TABS = ["overview", "posting", "resume", "trace", "log"] as const;
type Tab = (typeof TABS)[number];
type Grade = { model: string; overall?: number; error?: string; summary?: string; top_fixes?: string[] };
type Match = { requirement: string; kind: string; status: string; experience_ids?: string[]; evidence_quote?: string | null; note?: string };
type Point = { source_url: string; quote: string; annual: number; relevance?: string };
type Issue = { path: string; severity: string; rule: string; message: string; fix_hint: string; layer: string };

export default function JobPage() {
  return <Suspense fallback={<p className="label p-6">Loading job…</p>}><JobView /></Suspense>;
}

function JobView() {
  const { id } = useParams<{ id: string }>();
  const jobId = Number(id);
  const [tab, setTab] = useState<Tab>("overview");
  const job = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.job(jobId),
    refetchInterval: (q) => (q.state.data?.latest_run?.status === "running" ? 3000 : false),
  });

  useEffect(() => {
    if (job.data && job.data.status !== "processing") markSeen(job.data);
  }, [job.data]);

  if (job.isLoading) return <p className="label px-6 py-8 dashed-crawl">loading {accession(jobId)}</p>;
  if (job.error || !job.data) {
    return (
      <div className="px-6 py-8">
        <p className="font-semibold">{(job.error as ApiError)?.status === 404 ? `There is no job ${accession(jobId)}.` : "This job could not load."}</p>
        <p className="mt-1">{(job.error as ApiError)?.message}</p>
        <Link href="/" className="mt-4 inline-block underline">Back to the board</Link>
      </div>
    );
  }
  const j = job.data;
  return (
    <div>
      <Header job={j} />
      <nav role="tablist" aria-label="Job sections" className="label flex gap-1 overflow-x-auto border-b border-current px-4 sm:px-6">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={`px-2 py-2 ${tab === t ? "inverted" : "hover:underline"}`}>
            {t}{t === "resume" ? ` ${j.resumes.length}` : t === "log" ? ` ${j.events.length}` : t === "trace" ? ` ${j.runs.length}` : ""}
          </button>
        ))}
      </nav>
      <main className="px-4 py-6 sm:px-6">
        {tab === "overview" && <Overview job={j} />}
        {tab === "posting" && <Posting job={j} />}
        {tab === "resume" && <Resumes job={j} />}
        {tab === "trace" && <Traces job={j} />}
        {tab === "log" && <Log job={j} />}
      </main>
    </div>
  );
}

function Header({ job }: { job: JobDetail }) {
  const qc = useQueryClient();
  const patch = useMutation({
    mutationFn: (status: string) => api.patchJob(job.id, { status }),
    onSuccess: () => qc.invalidateQueries(),
  });
  const rerun = useMutation({ mutationFn: () => api.rerun(job.id), onSuccess: () => qc.invalidateQueries() });
  const running = job.latest_run?.status === "running";
  const editable = job.status !== "processing" && job.status !== "failed";

  return (
    <header className="inverted">
      <div className="flex items-center justify-between gap-4 px-4 pt-3 sm:px-6">
        <Link href="/" className="label hover:underline">← board</Link>
        <span className="label">{accession(job.id)} · added {day(job.created_at)}</span>
      </div>
      <div className="flex flex-wrap items-end gap-x-10 gap-y-4 px-4 pb-4 pt-3 sm:px-6">
        <div className="min-w-0 flex-1">
          <h1 className="text-title font-semibold leading-tight">{job.company ?? (job.status === "failed" ? "Posting not read" : "Reading the posting…")}</h1>
          <p className="mt-0.5">{job.role}</p>
          <p className="label mt-1">
            {[job.city, job.country].filter(Boolean).join(", ") || "location not stated"}
            {job.url && <> · <a href={job.url} target="_blank" rel="noreferrer" className="underline">source posting</a></>}
          </p>
        </div>
        <div className="text-right">
          <div className="text-figure font-semibold leading-none">{score(job.consider_score, 2)}</div>
          <div className="label mt-1">{job.recommendation ?? "not scored"} · consider</div>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-ink px-4 py-2 sm:px-6">
        <StatusMark status={job.status} />
        {editable && (
          <label className="label flex items-center gap-2">
            <span>set status</span>
            <select value={job.status} onChange={(e) => patch.mutate(e.target.value)} disabled={patch.isPending}
              className="border border-ink bg-paper px-1 py-0.5 text-ink">
              {STATUSES.map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
            </select>
          </label>
        )}
        {editable && job.status !== "applied" && !job.applied_at && (
          <button onClick={() => patch.mutate("applied")} className="border border-ink px-2 py-0.5 hover:bg-ink hover:text-paper">Mark applied</button>
        )}
        {job.applied_at && <span className="label">applied {day(job.applied_at)}</span>}
        <button onClick={() => rerun.mutate()} disabled={running || rerun.isPending}
          className="label ml-auto hover:underline disabled:line-through">{running ? "agent running" : "run the agent again"}</button>
      </div>
      {(patch.error || rerun.error) && <p role="alert" className="px-4 pb-2 sm:px-6">{((patch.error || rerun.error) as ApiError).message}</p>}
      {job.flags.length > 0 && (
        <p className="label border-t border-ink px-4 py-2 sm:px-6">flags: {job.flags.map((f) => f.replaceAll("_", " ")).join(" · ")}</p>
      )}
    </header>
  );
}

function Section({ title, children, aside }: { title: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <section className="border-t border-current pb-8 pt-3">
      <div className="mb-3 flex items-baseline justify-between gap-4"><h2 className="font-semibold">{title}</h2>{aside && <span className="label">{aside}</span>}</div>
      {children}
    </section>
  );
}

function Graders({ grades, median, ceiling }: { grades: Grade[]; median: number | null | undefined; ceiling?: number | null }) {
  const ok = grades.filter((g) => g.overall != null);
  const spread = ok.length ? Math.max(...ok.map((g) => g.overall!)) - Math.min(...ok.map((g) => g.overall!)) : null;
  return (
    <div>
      <table className="w-full max-w-xl">
        <tbody>
          {grades.map((g) => (
            <tr key={g.model} className="border-b border-current">
              <td className="label py-1.5 pr-4">{g.model}</td>
              <td className="py-1.5 pr-4"><Meter label={g.model} value={g.overall} ceiling={ceiling} width={100} /></td>
              <td className="py-1.5 text-right">{g.overall != null ? g.overall.toFixed(1) : <span className="line-through">failed</span>}</td>
            </tr>
          ))}
          <tr>
            <td className="label py-1.5 pr-4">median</td>
            <td className="py-1.5 pr-4"><Meter label="Median" value={median} ceiling={ceiling} width={100} /></td>
            <td className="py-1.5 text-right font-semibold">{score(median)}</td>
          </tr>
        </tbody>
      </table>
      {spread != null && <p className="label mt-2">spread {spread.toFixed(1)}{spread >= 3 ? " — graders disagree" : ""}</p>}
    </div>
  );
}

function Overview({ job }: { job: JobDetail }) {
  const a = job.analysis;
  const best = job.resumes.find((r) => r.is_best);
  const goal = (a?.goal_fit ?? null) as null | { score: number; model_score?: number; aligned?: { goal: string; evidence: string }[];
    conflicts?: { goal: string; evidence: string }[]; deal_breakers_hit?: { deal_breaker: string }[]; unknowns?: string[]; summary?: string };
  const strengths = (a?.strengths ?? []) as Match[];
  const gaps = (a?.gaps ?? []) as Match[];
  const s = job.salary;
  const points = (s?.data_points ?? []) as Point[];

  if (!a && !job.summary) {
    return <p className="max-w-[68ch]">{job.status === "processing" ? "The agent is still working on this job. Its findings appear here as each step finishes." : "No analysis was saved for this job. Run the agent again from the header."}</p>;
  }
  return (
    <div className="grid gap-x-12 xl:grid-cols-2">
      <div>
        {job.summary && <p className="mb-8 max-w-[68ch] text-[15px] leading-relaxed">{job.summary}</p>}
        <Section title="Profile fit" aside="your whole experience, three graders">
          <Graders grades={(a?.profile_grades ?? []) as Grade[]} median={a?.profile_median} />
          {a?.coverage != null && <p className="mt-3">Must-have coverage {Math.round(a.coverage * 100)}%.</p>}
        </Section>
        <Section title={`Resume grade${best ? ` · v${best.version}` : ""}`} aside={<><Tick /> = profile ceiling</>}>
          {best ? <Graders grades={best.grades as Grade[]} median={best.median} ceiling={a?.profile_median} />
            : <p>No resume was graded.</p>}
        </Section>
        <Section title="Career goals" aside={goal ? `score ${goal.score}${goal.model_score !== undefined && goal.model_score !== goal.score ? ` (capped from ${goal.model_score})` : ""}` : undefined}>
          {goal ? (
            <div className="space-y-3">
              {goal.summary && <p className="max-w-[68ch]">{goal.summary}</p>}
              <GoalList title="aligned" items={goal.aligned?.map((x) => `${x.goal} — ${x.evidence}`)} />
              <GoalList title="conflicts" items={goal.conflicts?.map((x) => `${x.goal} — ${x.evidence}`)} />
              <GoalList title="deal-breakers" items={goal.deal_breakers_hit?.map((x) => x.deal_breaker)} strike />
              <GoalList title="unknown" items={goal.unknowns} />
            </div>
          ) : <p>Goal fit was not measured.</p>}
        </Section>
      </div>
      <div>
        <Section title="Market salary" aside={s ? `${s.n_points} sourced points · ${s.confidence} confidence` : undefined}>
          {job.salary_posted && <p className="mb-3">Posted on the job: <span className="font-semibold">{job.salary_posted}</span></p>}
          {s && s.n_points > 0 ? (
            <>
              <dl className="mb-4 grid max-w-md grid-cols-4 gap-2">
                {([["min", s.min], ["median", s.median], ["mean", s.mean], ["max", s.max]] as const).map(([k, v]) => (
                  <div key={k}><dt className="label">{k}</dt><dd className={k === "median" ? "font-semibold" : ""}>{money(v, null)}</dd></div>
                ))}
              </dl>
              <SalaryScale points={points.map((p) => p.annual)} min={s.min} max={s.max} median={s.median} />
              <p className="label mt-1">annual {s.currency} · each bar a sourced figure · <Tick /> median</p>
              <ol className="mt-4 space-y-2">
                {points.map((p, i) => (
                  <li key={i} className="border-l border-current pl-3">
                    <span className="font-semibold">{money(p.annual, s.currency)}</span> — “{p.quote}”{" "}
                    <a href={p.source_url} target="_blank" rel="noreferrer" className="label underline">{new URL(p.source_url).hostname}</a>
                  </li>
                ))}
              </ol>
            </>
          ) : <p>No sourced salary figures{s ? " were found" : " yet"}.</p>}
        </Section>
        <Section title="Requirements" aside={`${strengths.length} met · ${gaps.length} gaps`}>
          <ul className="space-y-2">
            {[...strengths, ...gaps].map((m, i) => (
              <li key={i} className="grid grid-cols-[5rem_1fr] gap-3">
                <span className={`label pt-px ${m.status === "gap" ? "line-through" : m.status === "strong" ? "font-semibold" : ""}`}>{m.status} · {m.kind}</span>
                <div>
                  <div>{m.requirement}</div>
                  {m.evidence_quote && <div className="mt-0.5">“{m.evidence_quote}” <span className="label">{m.experience_ids?.join(", ")}</span></div>}
                  {m.status === "gap" && m.note && <div className="mt-0.5">{m.note}</div>}
                </div>
              </li>
            ))}
          </ul>
        </Section>
      </div>
    </div>
  );
}

function GoalList({ title, items, strike }: { title: string; items?: string[]; strike?: boolean }) {
  if (!items?.length) return null;
  return (
    <div className="grid grid-cols-[7rem_1fr] gap-3">
      <span className={`label pt-px ${strike ? "line-through" : ""}`}>{title}</span>
      <ul className="space-y-1">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>
    </div>
  );
}

function Posting({ job }: { job: JobDetail }) {
  const p = (job.posting ?? {}) as Record<string, unknown>;
  const list = (k: string) => (Array.isArray(p[k]) ? (p[k] as string[]) : []);
  const facts = [["years asked", p.years_required], ["seniority", p.seniority], ["work mode", p.work_mode], ["salary posted", p.salary_posted]]
    .filter(([, v]) => v) as [string, string][];
  return (
    <div className="grid gap-x-12 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <div>
        {typeof p.summary === "string" && <p className="mb-6 max-w-[68ch] text-[15px] leading-relaxed">{p.summary}</p>}
        {facts.length > 0 && (
          <dl className="mb-6 grid grid-cols-[8rem_1fr] gap-y-1">{facts.map(([k, v]) => <Fragment key={k}><dt className="label pt-px">{k}</dt><dd>{v}</dd></Fragment>)}</dl>
        )}
        {[["must have", "must_have"], ["nice to have", "nice_to_have"], ["responsibilities", "responsibilities"]].map(([title, key]) =>
          list(key).length > 0 && (
            <Section key={key} title={title}>
              <ul className="space-y-1">{list(key).map((x, i) => <li key={i} className="grid grid-cols-[1.5rem_1fr]"><span className="label pt-px">{i + 1}</span><span>{x}</span></li>)}</ul>
            </Section>
          ))}
        {!job.posting && <p>The posting has not been read yet.</p>}
      </div>
      <Section title="Original text" aside={job.url ? <a href={job.url} target="_blank" rel="noreferrer" className="underline">open the source</a> : "pasted"}>
        <pre className="max-h-[70vh] max-w-[80ch] overflow-auto whitespace-pre-wrap break-words">{job.jd_text ?? "—"}</pre>
      </Section>
    </div>
  );
}

function Resumes({ job }: { job: JobDetail }) {
  const qc = useQueryClient();
  const best = job.resumes.find((r) => r.is_best) ?? job.resumes.at(-1);
  const [selected, setSelected] = useState<number | undefined>(best?.version);
  const submit = useMutation({ mutationFn: (v: number) => api.submit(job.id, v), onSuccess: () => qc.invalidateQueries() });
  const v = job.resumes.find((r) => r.version === selected);
  if (job.resumes.length === 0) return <p>No resume versions yet.</p>;
  return (
    <div className="grid gap-x-12 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div>
        <table className="w-full">
          <thead>
            <tr className="label border-b border-current text-left">
              <th className="py-2 pr-3 font-normal">ver.</th><th className="pr-3 font-normal">checks</th><th className="pr-3 font-normal">page</th>
              <th className="pr-3 text-right font-normal">grade</th><th className="font-normal"></th>
            </tr>
          </thead>
          <tbody>
            {job.resumes.map((r) => <VersionRow key={r.version} r={r} active={r.version === selected} onSelect={() => setSelected(r.version)} />)}
          </tbody>
        </table>
        {v && <Issues r={v} />}
      </div>
      {v && (
        <div className="mt-8 xl:mt-0">
          <div className="mb-3 flex flex-wrap items-center gap-4">
            <h2 className="font-semibold">Resume v{v.version}{v.is_best ? " — best" : ""}</h2>
            {v.has_pdf && <a href={pdfUrl(job.id, v.version)} target="_blank" rel="noreferrer" className="inverted px-2 py-0.5 font-semibold">Open PDF</a>}
            {v.has_pdf && (
              <button onClick={() => submit.mutate(v.version)} disabled={v.is_submitted || submit.isPending}
                className="border border-current px-2 py-0.5 hover:bg-paper hover:text-ink disabled:no-underline">
                {v.is_submitted ? "Applied with this version" : "I applied with this version"}
              </button>
            )}
          </div>
          {v.has_preview ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={pngUrl(job.id, v.version)} alt={`Page 1 of resume version ${v.version}`} className="w-full max-w-[640px] border border-current" />
          ) : <p>{v.passed ? "This version was not rendered." : "Only versions that pass validation are rendered."}</p>}
        </div>
      )}
    </div>
  );
}

function VersionRow({ r, active, onSelect }: { r: ResumeOut; active: boolean; onSelect: () => void }) {
  const issues = ((r.validation?.issues ?? []) as Issue[]);
  const errors = issues.filter((i) => i.severity === "error").length;
  const check = r.pdf_check as null | { passed: boolean; space_left_pct?: number };
  return (
    <tr onClick={onSelect} className={`cursor-pointer border-b border-current ${active ? "inverted" : "hover:bg-paper hover:text-ink"}`}>
      <td className="py-2 pr-3">v{r.version}{r.feedback_from ? <span className="label"> ← v{r.feedback_from}</span> : ""}</td>
      <td className="pr-3">
        <span className={r.validation ? (r.passed ? "" : "line-through") : ""}>{r.validation ? (r.passed ? "valid" : `${errors} errors`) : "—"}</span>
        {check && <span className={check.passed ? "" : "line-through"}> · pdf</span>}
      </td>
      <td className="pr-3"><Capacity spaceLeftPct={check?.space_left_pct} pages={r.page_count} /></td>
      <td className="pr-3 text-right">{score(r.median)}</td>
      <td className="label">{r.is_best ? "best" : ""}{r.is_submitted ? " · applied" : ""}</td>
    </tr>
  );
}

function Issues({ r }: { r: ResumeOut }) {
  const issues = ((r.validation?.issues ?? []) as Issue[]);
  const pdf = ((r.pdf_check as null | { issues?: string[] })?.issues ?? []);
  if (!issues.length && !pdf.length) return <p className="mt-4">v{r.version}: no validation or PDF problems.</p>;
  return (
    <div className="mt-6">
      <h3 className="label mb-2">what the checks found in v{r.version}</h3>
      <ul className="space-y-2">
        {issues.map((i, k) => (
          <li key={k} className="grid grid-cols-[4.5rem_1fr] gap-3">
            <span className={`label pt-px ${i.severity === "error" ? "inverted px-1 self-start" : ""}`}>{i.severity}</span>
            <div><div>{i.message}</div><div className="label mt-0.5 normal-case tracking-normal">{i.rule} · {i.layer} · {i.path} → {i.fix_hint}</div></div>
          </li>
        ))}
        {pdf.map((m, k) => <li key={`p${k}`} className="grid grid-cols-[4.5rem_1fr] gap-3"><span className="label inverted self-start px-1">pdf</span><div>{m}</div></li>)}
      </ul>
    </div>
  );
}

function Traces({ job }: { job: JobDetail }) {
  const [runId, setRunId] = useState<number | undefined>(job.runs.at(-1)?.id);
  const run = job.runs.find((r) => r.id === runId);
  return (
    <div className="grid gap-x-10 lg:grid-cols-[260px_minmax(0,1fr)]">
      <ol className="mb-6 space-y-1">
        {job.runs.map((r) => (
          <li key={r.id}>
            <button onClick={() => setRunId(r.id)} className={`w-full px-2 py-2 text-left ${r.id === runId ? "inverted" : "hover:bg-paper hover:text-ink"}`}>
              <div className="flex justify-between"><span>run {r.id}</span><span className="label">{r.status}</span></div>
              <div className="mt-1 overflow-hidden"><Barcode signature={r.signature || "t"} height={12} /></div>
              <div className="label mt-1">{when(r.started_at)} · {r.steps} steps · ${r.cost_usd.toFixed(3)}</div>
            </button>
          </li>
        ))}
      </ol>
      {run ? (run.status === "running" ? <LiveRun id={run.id} /> : <SavedRun id={run.id} />) : <p>No runs yet.</p>}
    </div>
  );
}

function SavedRun({ id }: { id: number }) {
  const run = useQuery({ queryKey: ["run", id], queryFn: () => api.run(id), staleTime: Infinity });
  if (run.isLoading) return <p className="label dashed-crawl">loading run {id}</p>;
  if (!run.data) return <p>Run {id} could not load.</p>;
  return (
    <div>
      <p className="label mb-3">{run.data.goal}</p>
      <StepList steps={run.data.trace} />
      {run.data.error && <p className="mt-3 line-through">{run.data.error}</p>}
    </div>
  );
}

function LiveRun({ id }: { id: number }) {
  const { steps } = useRun(id);
  return <div><p className="label mb-3 dashed-crawl">running</p><StepList steps={steps} /></div>;
}

function Log({ job }: { job: JobDetail }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const add = useMutation({
    mutationFn: () => api.addNote(job.id, text),
    onSuccess: () => { setText(""); qc.invalidateQueries({ queryKey: ["job", job.id] }); },
  });
  const events = [...job.events].reverse();
  return (
    <div className="max-w-3xl">
      <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) add.mutate(); }} className="mb-8">
        <label className="label mb-1 block" htmlFor="note">add a note</label>
        <textarea id="note" value={text} onChange={(e) => setText(e.target.value)} rows={3}
          placeholder="Referral from a friend, recruiter call on Monday…"
          className="w-full border border-current bg-transparent p-2 outline-none placeholder:italic placeholder:text-paper" />
        <div className="mt-2 flex items-center gap-4">
          <button type="submit" disabled={!text.trim() || add.isPending} className="inverted px-3 py-1 font-semibold disabled:bg-transparent disabled:text-paper disabled:line-through">Save note</button>
          {add.error && <span role="alert">{(add.error as ApiError).message}</span>}
        </div>
      </form>
      <ol>
        {events.map((e) => {
          const d = (e.data ?? {}) as { quote?: string; subject?: string; sender?: string; confidence?: number };
          return (
            <li key={e.id} className="grid grid-cols-[7.5rem_6.5rem_1fr] gap-3 border-t border-current py-2">
              <span className="label pt-px">{when(e.created_at)}</span>
              <span className={`label pt-px ${e.kind === "suggestion" ? "dashed-crawl self-start" : e.kind === "status_change" ? "font-semibold" : ""}`}>
                {e.kind.replace("_", " ")} · {e.author}
              </span>
              <div>
                <p>{e.text}</p>
                {d.quote && <p className="mt-1 border-l border-current pl-3">“{d.quote}”<span className="label block">{d.sender} · {d.subject}{d.confidence != null ? ` · confidence ${d.confidence}` : ""}</span></p>}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
