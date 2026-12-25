import type { components } from "./api-types";

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type S = components["schemas"];
export type JobCard = S["JobCard"];
export type JobDetail = S["JobDetail"];
export type ResumeOut = S["ResumeOut"];
export type EventOut = S["EventOut"];
export type RunBrief = S["RunBrief"];
export type RunDetail = S["RunDetail"];
export type Step = S["StepOut"];
export type Salary = S["SalaryOut"];
export type EmailStatus = S["EmailStatus"];
export type Health = S["Health"];

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(API + path, { ...init, headers: { "Content-Type": "application/json", ...init?.headers } });
  } catch {
    throw new ApiError(0, `Cannot reach the API at ${API}. Start it with: python -m uvicorn ascend.api.main:app`);
  }
  if (!r.ok) {
    let message = r.statusText;
    try {
      const body = await r.json();
      message = typeof body.detail === "string" ? body.detail : (body.detail?.[0]?.msg ?? message);
    } catch {}
    throw new ApiError(r.status, message);
  }
  return r.json() as Promise<T>;
}

export const api = {
  jobs: (status?: string) => req<JobCard[]>(`/jobs${status ? `?status=${status}` : ""}`),
  job: (id: number) => req<JobDetail>(`/jobs/${id}`),
  addJob: (body: { url?: string; jd_text?: string }) =>
    req<S["NewJobResult"]>("/jobs", { method: "POST", body: JSON.stringify(body) }),
  patchJob: (id: number, body: { status?: string; applied_at?: string }) =>
    req<JobCard>(`/jobs/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  addNote: (id: number, text: string) =>
    req<EventOut>(`/jobs/${id}/events`, { method: "POST", body: JSON.stringify({ text }) }),
  rerun: (id: number) => req<S["RunStarted"]>(`/jobs/${id}/rerun`, { method: "POST" }),
  submit: (id: number, version: number) =>
    req<ResumeOut>(`/jobs/${id}/resumes/${version}/submit`, { method: "POST" }),
  run: (id: number) => req<RunDetail>(`/runs/${id}`),
  refresh: () => req<S["RunStarted"]>("/email/refresh", { method: "POST" }),
  emailStatus: () => req<EmailStatus>("/email/status"),
  health: () => req<Health>("/health"),
};

export const pdfUrl = (job: number, v: number) => `${API}/jobs/${job}/resumes/${v}.pdf`;
export const pngUrl = (job: number, v: number) => `${API}/jobs/${job}/resumes/${v}.png`;
