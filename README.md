# Ascend OS

The operating system for your career: one verified record of your work, used to tailor resumes, track applications and prepare for interviews.

**Status:** planning Milestone 1 v2 (dashboard + tailoring agent, EAG Assignment 3). PDF rendering is built. See the [spec](docs/SPEC.md) and [build plan](docs/PLAN.md).

## Setup (Windows, Git Bash)

Needs Python 3.13 or later.

```
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
```

Download [Tectonic](https://github.com/tectonic-typesetting/tectonic/releases) and unzip it into `.tools/tectonic/`, or set the `TECTONIC` environment variable to its path. The first render downloads LaTeX packages and takes a few minutes; later ones take seconds.

## Use

```
.venv/Scripts/python -m ascend.render data/resume.example.json output/example.pdf
.venv/Scripts/python -m pytest
```

## Layout

- `docs/SPEC.md`: scope, milestones and stack
- `ascend/`: application code
- `templates/`: LaTeX resume template
- `data/profile.example.json`: career profile format
- `data/resume.example.json`: structured resume format
- `data/private/`: your real profile and resume (git-ignored)
- `data/eval/jd_fit.json`: 10 job descriptions with labelled fit
- `reference/a2/`: earlier JavaScript prototype, to be ported to Python
