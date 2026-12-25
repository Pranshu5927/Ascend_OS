"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";

/** Adds a job inline under the top rule: a URL by default, the pasted description when a site blocks reading. */
export function AddJob({ onStarted, onClose }: { onStarted: (runId: number | null, jobId: number, created: boolean) => void; onClose: () => void }) {
  const [mode, setMode] = useState<"url" | "text">("url");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const qc = useQueryClient();
  const add = useMutation({
    mutationFn: () => api.addJob(mode === "url" ? { url: url.trim() } : { jd_text: text.trim() }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["jobs"] });
      onStarted(r.run_id, r.job_id, r.created);
    },
  });
  const ready = mode === "url" ? /^https?:\/\/\S+$/.test(url.trim()) : text.trim().length > 200;

  return (
    <form
      className="border-b border-current px-4 py-4 sm:px-6"
      onSubmit={(e) => { e.preventDefault(); if (ready) add.mutate(); }}
    >
      <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
        <h2 className="font-semibold">Add a job</h2>
        <div role="tablist" aria-label="Source" className="label flex gap-4">
          {(["url", "text"] as const).map((m) => (
            <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
              className={mode === m ? "inverted px-1" : "px-1 hover:underline"}>
              {m === "url" ? "careers-page link" : "paste the description"}
            </button>
          ))}
        </div>
        <button type="button" onClick={onClose} className="label ml-auto hover:underline">Cancel</button>
      </div>

      {mode === "url" ? (
        <label className="mt-3 block">
          <span className="sr-only">Job posting URL</span>
          <input autoFocus value={url} onChange={(e) => setUrl(e.target.value)} type="url" inputMode="url"
            placeholder="https://jobs.lever.co/company/1234"
            className="w-full border-b border-current bg-transparent py-2 outline-none placeholder:italic placeholder:text-paper focus-visible:outline-0" />
        </label>
      ) : (
        <label className="mt-3 block">
          <span className="sr-only">Job description</span>
          <textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} rows={8}
            placeholder="Paste the full job description: title, company, location, requirements."
            className="w-full resize-y border border-current bg-transparent p-2 outline-none placeholder:italic placeholder:text-paper" />
        </label>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-4">
        <button type="submit" disabled={!ready || add.isPending}
          className="inverted px-3 py-1.5 font-semibold disabled:bg-transparent disabled:text-paper disabled:line-through">
          {add.isPending ? "Starting…" : "Run the agent"}
        </button>
        <p className="label">
          {mode === "url" ? "Reads the posting, rates the fit, researches salary, writes and verifies a resume."
            : `${text.trim().length} characters${text.trim().length <= 200 ? " — paste the whole description" : ""}`}
        </p>
      </div>
      {add.error && <p role="alert" className="mt-3">{(add.error as ApiError).message}</p>}
    </form>
  );
}
