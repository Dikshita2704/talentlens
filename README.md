# TalentLens: explainable AI resume screening

Paste a job description, drop in resumes (PDF, DOCX or TXT), and get a ranked shortlist where **every score shows its reasons**: which required skills were found (highlighted), which are missing (struck through), years of experience, how closely the wording matches, and the exact resume lines that prove each skill.

![TalentLens ranking view](docs/screenshot.png)

Built on **FastAPI** with a lightweight ML layer (TF-IDF similarity + skill taxonomy + experience parsing), SQLite, and a no-build vanilla JS front end. Ships as one Docker container.

---

## Run it locally (under 5 minutes)

Works on Python 3.9 to 3.13 (`python3 --version` to check).

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000. The **How it works** page (http://localhost:8000/how-it-works) explains the pipeline, the techniques used and how every score is calculated. Interactive API docs are at http://localhost:8000/docs.

TalentLens never screens a resume you didn't upload. To try it, click **Start with a sample job**, then use **Download sample resumes**, unzip, and drop the files in.

With Docker instead:

```bash
docker build -t talentlens .
docker run -p 8000:8000 talentlens
```

Run the tests:

```bash
pip install -r requirements-dev.txt
pytest -q
```

Sample data ships in `app/samples/`: 3 job descriptions, and 11 fictional resumes (including a DOCX, a PDF, and a deliberately scanned PDF that shows the error handling). The resumes are only offered as a download (`/api/samples/resumes.zip`) and are never added to a screening automatically. Regenerate them with `python scripts/make_samples.py`.

---

## Architecture

```
 Browser (static/index.html, app.js, styles.css)
     │  fetch / multipart
     ▼
 FastAPI (app/main.py) ── validation, rate limit, per-file error isolation
     │
     ├── parsing.py     PDF/DOCX/TXT → text; type sniffing, size limits, scanned-PDF detection
     ├── extraction.py  skills (taxonomy + aliases + either-or groups + implied skills),
     │                  years of experience (merged date ranges), education, PII masking
     ├── scoring.py     hybrid score + plain-language explanation per candidate
     └── storage.py     SQLite: screenings, candidates, shortlist status
```

**How a candidate is read.** `profile.py` splits each resume into sections, roles (title, company, dates) and projects. Every required skill is marked *used in work* (it appears in a role or project), *listed only*, or *missing*. It also derives seniority, career progression, gaps of 6+ months, short stints, and writing quality (bullets with numbers, action verbs, weak phrasing).

**How a candidate is scored** (all components 0–1, weights adjustable in the UI):

| Component | Default weight | What it measures |
|---|---|---|
| Must-have skills | 35% | 1 per required skill used in work, 0.6 if only listed, 0 if missing. Supports alternatives ("FastAPI or Django or Flask") and implied skills (PostgreSQL implies SQL). |
| Relevant work & projects | 20% | Each role and project compared with the JD on its own (TF-IDF); average of the best two. |
| Text similarity | 15% | TF-IDF (1–2 grams) cosine between JD and whole resume, calibrated to 0–1. |
| Experience | 10% | Years from merged employment dates (education ignored) or an explicit claim, vs the minimum. No penalty for more. |
| ATS score | 10% | The ATS score below ÷ 100. |
| Nice-to-haves | 10% | Share of bonus skills found. |

A component that doesn't apply drops out and its weight is redistributed rather than scoring a silent 0 or 100.

**ATS score (0–100)**, modelled on what commercial ATS checkers report, with a fix for every failed check (`ats.py`): keyword match 35 (required, nice-to-have, job-title words), keywords in context 15, parseability and sections 20 (standard headings, email, phone), structure 10 (length, dated roles), impact and language 20 (quantified bullets, action verbs, no weak phrasing).

**What a recruiter sees.** Ranked rows with fit score, ATS score and pool percentile. A **full profile** panel per candidate: verdict, strengths and concerns, a fit radar against the pool median, points breakdown, skills-evidence table, career timeline, most relevant roles and projects, ATS report, and suggested interview questions. An **Analytics** tab: KPIs, score composition per candidate, fit vs ATS scatter, talent gaps, a skill-coverage heatmap, and a sortable table of every score. Charts use Chart.js (bundled in `static/vendor`, so it works offline) with a colour-blind-checked palette.

**Why not an LLM or embeddings by default?** Deterministic scoring is reproducible, free, fast on a free-tier instance (~150 MB RAM), and every number can be explained in an interview. Swapping `_semantic_scores` in `scoring.py` for sentence-transformer embeddings is a one-function change (see Roadmap).

## Guardrails and error states

| Situation | What happens |
|---|---|
| Unsupported type, empty file, >5 MB, `.pdf` that isn't a PDF, old `.doc` | File is listed under "not scored" with the reason; the rest of the batch still ranks. Also checked in the browser before upload. |
| Scanned / image-only PDF | Detected (almost no text) and reported with a fix ("upload a text-based version"). |
| Password-protected or corrupt PDF/DOCX | Specific message per file; never a crash. |
| Duplicate resume (same text, different filename) | Skipped and reported as a duplicate. |
| Every file unusable | HTTP 422 with the per-file reasons. |
| Job description too short / too long | HTTP 422 with the limit. |
| No skills found in the JD | Warning shown; ranking falls back to similarity + experience. |
| Experience not detectable | Neutral 50% for that component, plus a flag asking for a manual check. |
| Too many files (>30), invalid weights or years | Clear 4xx message. |
| Over 20 screenings per minute from one IP | HTTP 429. |
| Unexpected server error | Logged with stack trace; user sees a JSON error, never a blank page. |
| Network failure / timeout in the browser | Toast explaining what happened; previous results stay on screen. |
| Bias reduction | "Blind screening" masks names, emails, phones and profile links before scoring and display. |

## API examples

```bash
# Health
curl http://localhost:8000/api/health

# Read requirements from a job description
curl -X POST http://localhost:8000/api/jobs/analyze \
  -H "Content-Type: application/json" \
  -d '{"description": "Requirements\n- 3+ years of experience\n- Python\n- FastAPI or Django\n- PostgreSQL and Docker\nNice to have\n- Kubernetes"}'

# Screen resumes (upload your own files, or use the bundled samples)
curl -X POST http://localhost:8000/api/screenings \
  -F "title=Backend Engineer" \
  -F "description=<jd.txt" \
  -F 'required_skills=["Python","FastAPI or Django","PostgreSQL","Docker"]' \
  -F 'nice_skills=["Kubernetes"]' \
  -F "min_years=3" \
  -F "blind=false" \
  -F "files=@resume1.pdf" -F "files=@resume2.docx"

# Shortlist a candidate
curl -X PATCH http://localhost:8000/api/screenings/<screening_id>/candidates/<candidate_id> \
  -H "Content-Type: application/json" -d '{"status": "shortlisted"}'

# Export the ranking
curl -o ranking.csv http://localhost:8000/api/screenings/<screening_id>/export.csv
```

Endpoints: `GET /api/health`, `GET /api/samples/jobs`, `GET /api/samples/resumes.zip`, `POST /api/jobs/analyze`, `POST /api/screenings`, `GET /api/screenings`, `GET /api/screenings/{id}`, `PATCH /api/screenings/{id}/candidates/{cid}`, `DELETE /api/screenings/{id}`, `GET /api/screenings/{id}/export.csv`.

## Deploy (free tier)

**Render (recommended):** push this folder to a GitHub repo, then in Render choose New → Blueprint → select the repo. `render.yaml` builds the Dockerfile and health-checks `/api/health`. Free instances sleep after ~15 minutes idle (first request takes ~30–50 s) and the disk is ephemeral, so screening history resets on redeploy. That's fine for a portfolio demo; attach a disk or move to Postgres for real use.

**Hugging Face Spaces (no sleep):** create a Docker Space, push this folder, and add `app_port: 7860` to the Space's README header plus `ENV PORT=7860` in the Dockerfile.

**Railway / Fly.io / Google Cloud Run:** the Dockerfile reads `$PORT`, so it deploys as-is.

Environment variables: `PORT`, `DB_PATH`, `MAX_FILES` (30), `MAX_FILE_MB` (5), `RATE_LIMIT_PER_MIN` (20).

## 60-second demo script

1. **(0–10 s) The problem.** "Recruiters skim hundreds of resumes per role, and keyword filters are opaque. TalentLens ranks candidates and shows *why*."
2. **(10–25 s) Click "Start with a sample job", then drop in the resumes** (have the unzipped sample resumes ready in a Finder window). "It read the job description and split requirements into must-haves and nice-to-haves. Note *FastAPI or Django or Flask* became one either-or requirement, not three. Nothing is screened until I add it."
3. **(25–40 s) Point at the top rows.** "The small coloured bar shows which factors earned the points. Yellow highlights are matched skills, red strikes are missing ones. Aarav ranks first: all 12 required skills, 8+ years. Ishita is second; the only gap is system design. Open 'Show score breakdown' to see each component and the exact resume line that proves each skill."
4. **(40–50 s) Open "Full profile and ATS report" on the top candidate.** "Here's the fit radar against the pool, which skills are used in real work versus only listed, the career timeline, the ATS report with fixes, and interview questions generated from the gaps." Then switch to **Analytics**: "The heatmap shows skill coverage across everyone; talent gaps show what's hardest to find."
5. **Guardrails.** "One file wasn't scored: it's a scanned PDF with no text, and the app says how to fix it instead of failing silently. Turn on blind screening and names, emails and phones disappear."
6. **(50–60 s) Adjust what matters.** Drag Experience up. "Rankings re-order instantly. Shortlist a candidate, export CSV, and it's saved in history." Finish on the **How it works** page: "No LLM, no paid API: TF-IDF and a skill dictionary, so every point is explainable."

## Project structure

```
talentlens/
├── app/
│   ├── main.py          FastAPI routes, validation, rate limiting, error handlers
│   ├── profile.py       reads sections, roles, projects, skill evidence, career, writing
│   ├── ats.py           ATS score with per-check fixes
│   ├── config.py        settings from environment variables
│   ├── parsing.py       file → text with safe, specific errors
│   ├── extraction.py    skills, experience, education, PII masking
│   ├── skills.py        skill taxonomy, aliases, implied skills
│   ├── scoring.py       hybrid explainable scorer
│   ├── storage.py       SQLite persistence
│   ├── schemas.py       request/response models
│   └── samples/         synthetic jobs and resumes
├── static/              index.html, app.js, insights.js, styles.css (screening app, profile panel, analytics)
│                        vendor/chart.umd.min.js (Chart.js 4.5.1, MIT)
│                        how-it-works.html, docs.css (explainer page)
├── tests/test_app.py    18 unit + API tests
├── scripts/make_samples.py
├── Dockerfile, render.yaml, requirements*.txt
```

## Roadmap (stretch features)

- Semantic embeddings (`sentence-transformers/all-MiniLM-L6-v2`) behind an env flag, for synonyms TF-IDF misses.
- Optional LLM-written interview questions per candidate, generated from their missing skills.
- Postgres + auth for multi-user use; background queue for 500+ resume batches.

*Scores support a recruiter's judgement; they do not replace it.*
