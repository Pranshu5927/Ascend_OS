# Build plan: Milestone 1

**Goal:** paste a JD, get a one-page PDF resume with every bullet traceable to evidence. Scope and success criteria are in [SPEC.md](SPEC.md).

## Approach

- Build the pipeline as a command-line tool first, then put a web page on top.
- Start with PDF rendering: it is the least proven part and needs no AI.
- End every phase with something that runs and has been checked.

## How it fits together

```
JD + profile -> analyze -> select -> rewrite -> verify -> render -> save
                 (LLM)     (code)     (LLM)     (code     (LaTeX)   (SQLite)
                                                + LLM)
```

Models only ever return JSON. Code decides what is accepted, and code writes the LaTeX.

## Phases

### 1. Render the current resume

- Set up the Python project, tests and a LaTeX compiler (Tectonic).
- Turn the External resume into a template filled from JSON. Tectonic does not use pdfTeX, so the template's `[pdftex]` hyperref option has to go.
- Escape all inserted text, so a stray `&` or `%` cannot break the PDF.

**Done when:** the current resume is rebuilt from JSON, fits one page, and looks the same as the original.

### 2. Strengthen the evidence

- Add what the profile lacks: contact links, the original resume bullets, and the tools used in each experience. For example, the segmentation entry lists only "K-Prototypes clustering", so a bullet mentioning Python there would be rejected.
- Validate the profile on load: unique IDs and required fields.

**Done when:** every bullet on the current resume passes the number and tool checks against its own entry.

### 3. Analyze a JD

- Port the Assignment 2 analysis, validation and single retry to Python, with Gemini and OpenAI behind one interface.
- Add clear scoring guidance to the prompt, since both models misjudged fit in Assignment 2.
- Run the 10 labelled JDs on both models and pick a default.

**Done when:** at least 8 of 10 fit scores land in the labelled range, with cost and latency recorded.

### 4. Tailor and verify

- Select experiences by relevance, always keeping the current job.
- Rewrite bullets in the existing "Problem | Method | Impact" format, each citing experience IDs.
- Verify in two layers:
  1. **Code:** every number and known tool must appear in the cited experience.
  2. **Model:** a second call checks for inflated claims, such as "led" when the evidence says "supported".
- On failure, retry once with the errors, then use the original bullet.
- Test the verifier with deliberately false bullets: wrong numbers, added tools, inflated roles.

**Done when:** the code check catches every planted number and tool error, and the model check's catch rate on inflated claims is measured.

### 5. Fit one page and save

- Count the pages after compiling. If it overflows, tighten spacing, then drop the least relevant bullets.
- Save the JD, analysis, resume version, evidence links and PDF together.

**Done when:** one command turns each of the 10 JDs into a saved one-page PDF.

### 6. Web page

- Paste a JD, watch progress, review the fit, then compare each bullet with its evidence.
- Edit, accept or revert any bullet, then download the PDF.

**Done when:** a real application can be prepared without touching the command line.

### 7. Prove it

- Run the full evaluation and manually review every generated bullet for invented claims.
- Use it on 3 to 5 real applications and fix what gets in the way.

**Done when:** every success criterion in the spec is met.

## Code layout

```
ascend/
  profile.py     load and validate the career profile
  llm.py         Gemini and OpenAI, cost and latency
  analyze.py     JD fit analysis
  tailor.py      select and rewrite
  verify.py      evidence checks
  render.py      LaTeX to PDF, one-page fit
  store.py       SQLite tables, each with user_id
  pipeline.py    runs the steps in order
  web/           pages
templates/       resume template
evals/           evaluation runners
tests/
```

## Risks

| Risk | Response |
|---|---|
| Invented or inflated claims | Two-layer check, fallback to the original bullet, user review before download |
| Resume overflows one page | Automatic fit loop, tested on all 10 JDs |
| Fit scores stay unreliable | Show the evidence beside the score; never block on the score alone |
| JD contains instructions aimed at the model | Treat JDs as data, accept only validated JSON, test with a malicious JD |
| Confidential employer details reach model providers | Keep only resume-safe facts in the profile |
| Tuning to the same 10 JDs | Check the final version on new, unseen JDs |

## Before hosting it for others

Accounts, separate storage per user, cost limits, resume import, more templates, and a sandbox for PDF generation. None of this blocks Milestone 1.
