"""TalentLens API: explainable AI resume screening on FastAPI."""
from __future__ import annotations

from typing import Optional

import csv
import io
import json
import logging
import time
import zipfile
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import config, storage
from .extraction import analyze_job, canonicalize
from .parsing import ParseError, parse_file
from .schemas import AnalyzeRequest, AnalyzeResponse, StatusUpdate
from .scoring import JobSpec, build_candidate, normalize_weights, score_candidates

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("talentlens")


@asynccontextmanager
async def lifespan(_: FastAPI):
    storage.init_db()
    log.info("Database ready at %s", config.DB_PATH)
    yield


app = FastAPI(
    title="TalentLens API",
    version="1.0.0",
    description="Rank resumes against a job description with transparent, explainable scores.",
    lifespan=lifespan,
)

# ------------------------------------------------------------- guardrails ---

_hits: dict[str, deque] = defaultdict(deque)


def _rate_limit(request: Request) -> None:
    """Tiny in-memory limiter for the expensive endpoint (per client IP)."""
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    now, window = time.time(), _hits[ip]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= config.RATE_LIMIT_PER_MIN:
        raise HTTPException(429, "Too many screenings in a minute. Wait a moment and try again.")
    window.append(now)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    msgs = []
    for err in exc.errors():
        msg = str(err.get("msg", "Invalid input")).removeprefix("Value error, ")
        msgs.append(msg)
    return JSONResponse(status_code=422, content={"detail": " ".join(dict.fromkeys(msgs))})


@app.exception_handler(Exception)
async def unhandled_handler(_: Request, exc: Exception):
    log.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Something failed on the server. Try again; if it repeats, check the server logs."})


# ---------------------------------------------------------------- helpers ---

def _parse_skill_list(raw: Optional[str], field: str) -> list[str]:
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except json.JSONDecodeError:
        items = [s for s in raw.split(",")]
    if not isinstance(items, list):
        raise HTTPException(422, f"{field} must be a JSON list of skill names.")
    out: list[str] = []
    for s in items:
        if isinstance(s, str) and s.strip():
            c = canonicalize(s)
            if c not in out:
                out.append(c)
    if len(out) > 40:
        raise HTTPException(422, f"Too many {field.replace('_', ' ')}. Keep it to 40 or fewer.")
    return out


# ----------------------------------------------------------------- routes ---

@app.get("/api/health")
def health():
    return {"status": "ok", "version": app.version}


@app.get("/api/samples/jobs")
def sample_jobs():
    jobs = []
    for p in sorted((config.SAMPLES_DIR / "jobs").glob("*.txt")):
        text = p.read_text(encoding="utf-8")
        title, _, body = text.partition("\n")
        jobs.append({"id": p.stem, "title": title.strip(), "description": body.strip()})
    return jobs


@app.get("/api/samples/resumes.zip")
def sample_resumes_zip():
    """Fictional resumes for trying the app. They are only screened if the user uploads them."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted((config.SAMPLES_DIR / "resumes").iterdir()):
            if p.is_file():
                zf.write(p, arcname=f"talentlens-sample-resumes/{p.name}")
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="talentlens-sample-resumes.zip"'},
    )


@app.post("/api/jobs/analyze", response_model=AnalyzeResponse)
def analyze(req: AnalyzeRequest):
    return analyze_job(req.description)


@app.post("/api/screenings")
async def create_screening(
    request: Request,
    title: str = Form("Untitled role", max_length=120),
    description: str = Form(...),
    required_skills: Optional[str] = Form(None),
    nice_skills: Optional[str] = Form(None),
    min_years: Optional[str] = Form(None),
    blind: bool = Form(False),
    weights: Optional[str] = Form(None),
    files: Optional[list[UploadFile]] = File(None),
):
    _rate_limit(request)
    AnalyzeRequest(title=title, description=description)  # same JD validation as /analyze
    description = description.strip()

    # Requirements: explicit from the UI, else auto-detected from the JD.
    auto = analyze_job(description)
    req = _parse_skill_list(required_skills, "required_skills") if required_skills is not None else auto["required_skills"]
    nice = _parse_skill_list(nice_skills, "nice_skills") if nice_skills is not None else auto["nice_skills"]
    nice = [s for s in nice if s not in req]
    try:
        years = float(min_years) if min_years not in (None, "", "null") else auto["min_years"]
    except ValueError:
        raise HTTPException(422, "Minimum experience must be a number of years.")
    if years is not None and not (0 <= years <= 40):
        raise HTTPException(422, "Minimum experience must be between 0 and 40 years.")
    years = years or None
    try:
        w = normalize_weights(json.loads(weights) if weights else None)
    except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
        raise HTTPException(422, "Weights must be a JSON object like {\"required\": 0.5}.")

    uploads: list[tuple[str, bytes]] = []
    for f in files or []:
        if not f.filename:
            continue
        data = await f.read(config.MAX_FILE_BYTES + 1)
        uploads.append((f.filename, data))
    if not uploads:
        raise HTTPException(422, "Add at least one resume to screen.")
    if len(uploads) > config.MAX_FILES:
        raise HTTPException(413, f"Too many files: {len(uploads)}. Screen up to {config.MAX_FILES} at a time.")

    candidates, errors, seen = [], [], {}
    for name, data in uploads:
        try:
            parsed = parse_file(name, data)
        except ParseError as exc:
            errors.append({"filename": name, "error": str(exc)})
            continue
        except Exception:  # noqa: BLE001 - never let one bad file sink the batch
            log.exception("Parser crashed on %s", name)
            errors.append({"filename": name, "error": "File could not be read."})
            continue
        if parsed.sha256 in seen:
            errors.append({"filename": name, "error": f"Duplicate of {seen[parsed.sha256]}; skipped."})
            continue
        seen[parsed.sha256] = name
        candidates.append(build_candidate(parsed.filename, parsed.text, blind, len(candidates) + 1))

    if not candidates:
        raise HTTPException(422, {"message": "None of the files could be read.", "errors": errors})

    job = JobSpec(title=title.strip() or "Untitled role", description=description,
                  required_skills=req, nice_skills=nice, min_years=years)
    results = score_candidates(job, candidates, w)

    cfg = {"required_skills": req, "nice_skills": nice, "min_years": years, "blind": blind, "weights": w}
    sid = storage.save_screening(job.title, description, cfg, results, errors)
    log.info("Screening %s: %d ranked, %d rejected files", sid, len(results), len(errors))
    return storage.get_screening(sid)


@app.get("/api/screenings")
def list_screenings():
    return storage.list_screenings()


@app.get("/api/screenings/{sid}")
def get_screening(sid: str):
    s = storage.get_screening(sid)
    if not s:
        raise HTTPException(404, "Screening not found. It may have been deleted.")
    return s


@app.patch("/api/screenings/{sid}/candidates/{cid}")
def update_status(sid: str, cid: str, body: StatusUpdate):
    if not storage.set_status(sid, cid, body.status):
        raise HTTPException(404, "Candidate not found in this screening.")
    return {"id": cid, "status": body.status}


@app.delete("/api/screenings/{sid}")
def delete_screening(sid: str):
    if not storage.delete_screening(sid):
        raise HTTPException(404, "Screening not found.")
    return {"deleted": sid}


@app.get("/api/screenings/{sid}/export.csv")
def export_csv(sid: str):
    s = storage.get_screening(sid)
    if not s:
        raise HTTPException(404, "Screening not found.")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["rank", "candidate", "file", "fit_score", "tier", "ats_score", "ats_grade", "percentile",
                     "status", "seniority", "years", "education", "matched_required", "listed_only",
                     "missing_required", "matched_nice", "summary", "strengths", "concerns", "flags"])
    for c in s["candidates"]:
        ats, prof, ins = c.get("ats") or {}, c.get("profile") or {}, c.get("insights") or {}
        writer.writerow([c["rank"], c["display_name"], c["filename"], c["score"], c["tier"],
                         ats.get("score", ""), ats.get("grade", ""), c.get("percentile", ""), c["status"],
                         prof.get("seniority", ""), c["years"] if c["years"] is not None else "", c["education"] or "",
                         "; ".join(c["matched_required"]), "; ".join(c.get("listed_only", [])),
                         "; ".join(c["missing_required"]), "; ".join(c["matched_nice"]), c["summary"],
                         " | ".join(ins.get("strengths", [])), " | ".join(ins.get("concerns", [])), " | ".join(c["flags"])])
    safe = "".join(ch if ch.isalnum() else "-" for ch in s["title"]).strip("-")[:40] or "screening"
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe}-ranking.csv"'},
    )


# ------------------------------------------------------------- frontend ---

app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(config.STATIC_DIR / "index.html")


@app.get("/how-it-works", include_in_schema=False)
def how_it_works():
    return FileResponse(config.STATIC_DIR / "how-it-works.html")
