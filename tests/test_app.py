import io
import json

import pytest
from fastapi.testclient import TestClient

from app import config


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 1000)
    from app.main import app
    with TestClient(app) as c:
        yield c


SAMPLE_DIR = config.SAMPLES_DIR / "resumes"


def sample_files():
    """Upload the sample resumes the way a user would."""
    return [("files", (p.name, p.read_bytes(), "application/octet-stream")) for p in sorted(SAMPLE_DIR.iterdir())]


def sample_job(client, slug="backend-python-engineer"):
    return next(j for j in client.get("/api/samples/jobs").json() if j["id"] == slug)


# ---------------------------------------------------------------- unit ---

def test_skill_extraction_aliases_and_boundaries():
    from app.extraction import extract_skills
    found = extract_skills("Worked with Postgres, k8s and Node.js; wrote JavaScript, not Java.")
    assert {"PostgreSQL", "Kubernetes", "Node.js", "JavaScript"} <= set(found)
    assert "SQL" not in extract_skills("I use MySQL daily")  # boundary: no bare 'sql' match


def test_either_or_requirement_and_implied_skill():
    from app.extraction import analyze_job, has_skill
    jd = "Requirements\n- 3+ years experience\n- FastAPI, Django or Flask\n- SQL\nNice to have\n- Kafka"
    a = analyze_job(jd)
    assert "FastAPI or Django or Flask" in a["required_skills"]
    assert a["nice_skills"] == ["Kafka"]
    assert a["min_years"] == 3
    assert has_skill("built apis in flask", "FastAPI or Django or Flask")
    assert has_skill("tuned postgresql queries", "SQL")  # implied


def test_experience_merges_overlaps_and_skips_education():
    from datetime import date
    from app.extraction import estimate_experience_years
    text = "Engineer, A — Jan 2020 – Dec 2021\nConsultant, B — Jun 2021 – Dec 2022\nB.Tech, XYZ University 2016 - 2020"
    assert estimate_experience_years(text, today=date(2026, 1, 1)) == 3.0


def test_blind_mode_masks_pii():
    from app.extraction import mask_pii
    out = mask_pii("Asha Rao\nasha@example.com +91 98765 43210 linkedin.com/in/asha", "Asha Rao")
    assert "asha@example.com" not in out and "98765" not in out and "Asha" not in out


# ----------------------------------------------------------------- api ---

def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_analyze_rejects_short_jd(client):
    r = client.post("/api/jobs/analyze", json={"description": "too short"})
    assert r.status_code == 422 and "too short" in r.json()["detail"]


def test_full_screening_with_samples(client):
    job = sample_job(client)
    r = client.post("/api/screenings", data={"title": job["title"], "description": job["description"]}, files=sample_files())
    assert r.status_code == 200, r.text
    s = r.json()
    assert len(s["candidates"]) == 10
    assert s["candidates"][0]["filename"] == "aarav_sharma.txt"
    assert [e["filename"] for e in s["errors"]] == ["scanned_resume.pdf"]
    scores = [c["score"] for c in s["candidates"]]
    assert scores == sorted(scores, reverse=True)

    cid = s["candidates"][0]["id"]
    assert client.patch(f"/api/screenings/{s['id']}/candidates/{cid}", json={"status": "shortlisted"}).status_code == 200
    assert client.get(f"/api/screenings/{s['id']}").json()["candidates"][0]["status"] == "shortlisted"

    csv_text = client.get(f"/api/screenings/{s['id']}/export.csv").text
    assert csv_text.splitlines()[0].startswith("rank,candidate")
    assert client.delete(f"/api/screenings/{s['id']}").status_code == 200
    assert client.get(f"/api/screenings/{s['id']}").status_code == 404


def test_bad_files_are_reported_not_fatal(client):
    job = sample_job(client)
    good = ("good.txt", io.BytesIO(b"Jane Doe\nPython FastAPI PostgreSQL Docker developer. " * 10), "text/plain")
    files = [
        ("files", good),
        ("files", ("dup.txt", io.BytesIO(b"Jane Doe\nPython FastAPI PostgreSQL Docker developer. " * 10), "text/plain")),
        ("files", ("fake.pdf", io.BytesIO(b"not really a pdf"), "application/pdf")),
        ("files", ("photo.png", io.BytesIO(b"\x89PNG...."), "image/png")),
        ("files", ("empty.txt", io.BytesIO(b""), "text/plain")),
    ]
    r = client.post("/api/screenings", data={"description": job["description"], "required_skills": json.dumps(["python", "k8s"])}, files=files)
    assert r.status_code == 200, r.text
    s = r.json()
    assert len(s["candidates"]) == 1
    assert s["config"]["required_skills"] == ["Python", "Kubernetes"]  # canonicalised
    errors = {e["filename"]: e["error"] for e in s["errors"]}
    assert "Duplicate" in errors["dup.txt"]
    assert "not a PDF" in errors["fake.pdf"]
    assert "Unsupported" in errors["photo.png"]
    assert "empty" in errors["empty.txt"]


def test_all_files_bad_returns_clear_error(client):
    job = sample_job(client)
    r = client.post("/api/screenings", data={"description": job["description"]},
                    files=[("files", ("x.exe", io.BytesIO(b"MZ"), "application/octet-stream"))])
    assert r.status_code == 422
    assert r.json()["detail"]["errors"][0]["filename"] == "x.exe"


def test_no_resumes_is_rejected(client):
    job = sample_job(client)
    r = client.post("/api/screenings", data={"description": job["description"]})
    assert r.status_code == 422 and "at least one resume" in r.json()["detail"]


def test_samples_are_never_added_automatically(client):
    job = sample_job(client)
    # Even if an old client sends use_samples, nothing is screened without uploads.
    r = client.post("/api/screenings", data={"description": job["description"], "use_samples": "true"})
    assert r.status_code == 422


def test_invalid_inputs(client):
    job = sample_job(client)
    base = {"description": job["description"]}
    assert client.post("/api/screenings", data={**base, "min_years": "abc"}, files=sample_files()).status_code == 422
    assert client.post("/api/screenings", data={**base, "weights": "{bad"}, files=sample_files()).status_code == 422
    assert client.patch("/api/screenings/nope/candidates/nope", json={"status": "shortlisted"}).status_code == 404
    assert client.patch("/api/screenings/nope/candidates/nope", json={"status": "hired"}).status_code == 422


def test_blind_screening_hides_names(client):
    job = sample_job(client)
    s = client.post("/api/screenings", data={"description": job["description"], "blind": "true"}, files=sample_files()).json()
    assert all(c["display_name"].startswith("Candidate ") and c["email"] is None for c in s["candidates"])


def test_frontend_served(client):
    assert "TalentLens" in client.get("/").text
    assert "How it works" in client.get("/how-it-works").text


# ------------------------------------------------- resume reading & ATS ---

RESUME = """Asha Rao
asha@example.com | +91 98765 43210

SUMMARY
Backend engineer.

WORK EXPERIENCE
Senior Backend Engineer, Acme — Jan 2022 – Dec 2024
- Built FastAPI services handling 2M requests a day
- Reduced p95 latency 40% with Redis caching
Backend Engineer, Beta Labs — Jan 2019 – Dec 2020
- Responsible for maintaining Django APIs

PROJECTS
- Ledger: PostgreSQL double-entry ledger with Docker

SKILLS
Python, FastAPI, Redis, Kubernetes, PostgreSQL

EDUCATION
B.Tech Computer Science, Some University, 2015 - 2019
"""


def test_profile_reads_sections_roles_projects_and_gaps():
    from datetime import date
    from app.profile import build_profile
    p = build_profile(RESUME, today=date(2026, 1, 1))
    assert {"summary", "experience", "projects", "skills", "education"} <= set(p.sections)
    assert [r.title for r in p.roles] == ["Senior Backend Engineer", "Backend Engineer"]
    assert p.roles[0].company == "Acme" and p.seniority == "Senior"
    assert p.projects[0].name == "Ledger"
    assert p.career()["gaps"][0]["months"] == 12          # 2021 off work
    assert p.career()["progression"] is True
    assert p.writing["quantified"] == 2 and p.writing["weak_phrases"] == 1


def test_skill_evidence_distinguishes_used_from_listed():
    from app.profile import build_profile
    p = build_profile(RESUME)
    assert p.skill_evidence("Redis") == "applied"          # in a bullet
    assert p.skill_evidence("PostgreSQL") == "applied"     # in a project
    assert p.skill_evidence("Kubernetes") == "listed"      # only in skills
    assert p.skill_evidence("Kafka") == "missing"


def test_ats_score_checks_and_tips():
    from app.ats import ats_score
    from app.profile import build_profile
    p = build_profile(RESUME)
    req = ["Python", "Kubernetes", "Kafka"]
    ev = {s: p.skill_evidence(s) for s in req}
    a = ats_score(RESUME, p, "Backend Engineer", req, [], ev)
    assert 0 <= a["score"] <= 100 and a["grade"]
    cats = {c["key"]: c for c in a["categories"]}
    assert sum(c["max"] for c in cats.values()) == 100
    kw = {c["label"]: c for c in cats["keywords"]["checks"]}
    assert kw["Required keywords"]["detail"].startswith("2 of 3")
    assert kw["Job title match"]["earned"] == 5
    weak = {c["label"]: c for c in cats["impact"]["checks"]}["No weak phrasing"]
    assert weak["tip"]                                      # "responsible for" was flagged


def test_screening_returns_profile_ats_and_insights(client):
    job = sample_job(client)
    s = client.post("/api/screenings", data={"title": job["title"], "description": job["description"]},
                    files=sample_files()).json()
    top = s["candidates"][0]
    assert set(top["components"]) == {"required", "relevance", "semantic", "experience", "ats", "nice"}
    assert top["ats"]["score"] > 80
    assert top["profile"]["roles"] and top["profile"]["entries"]
    assert top["insights"]["strengths"] and top["insights"]["questions"]
    assert top["percentile"] == 100
    assert {m["status"] for m in top["skill_matrix"]} <= {"applied", "listed", "missing"}
