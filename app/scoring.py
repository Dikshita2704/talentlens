"""Hybrid, explainable candidate scoring that reads the whole resume.

Fit score = Σ weight_i × component_i, every component in [0, 1]:

  required    must-have skills, weighted by evidence: used in a role or
              project = 1.0, only listed (e.g. in a skills block) = 0.6
  relevance   how closely the candidate's best roles and projects match the
              job (TF-IDF similarity per entry, top two averaged)
  semantic    TF-IDF similarity of the whole resume to the job description
  experience  detected years / minimum years (capped, no over-qualification penalty)
  ats         ATS resume score / 100 (parseability, keywords, impact)
  nice        nice-to-have skills found

Components are returned individually so the UI can re-weight without
another round-trip, and every number comes with a plain-language reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from . import config
from .ats import ats_score
from .extraction import (
    estimate_experience_years,
    extract_education,
    extract_email,
    extract_skills,
    group_members,
    guess_name,
    has_skill,
    mask_pii,
    skill_evidence,
)
from .profile import ResumeProfile, build_profile, entry_texts

# Raw TF-IDF cosine between a JD and a full resume rarely exceeds ~0.25, so map
# [FLOOR, CEIL] -> [0, 1]. Single roles/projects are shorter and score lower,
# so they get their own range. Tuned on the bundled samples.
SEM_FLOOR, SEM_CEIL = 0.02, 0.20
ENTRY_FLOOR, ENTRY_CEIL = 0.02, 0.16
LISTED_ONLY_CREDIT = 0.6


@dataclass
class JobSpec:
    title: str
    description: str
    required_skills: List[str]
    nice_skills: List[str]
    min_years: Optional[float]


@dataclass
class Candidate:
    filename: str
    text: str
    display_name: str = ""
    email: Optional[str] = None
    skills: List[str] = field(default_factory=list)
    years: Optional[float] = None
    education: Optional[str] = None
    profile: Optional[ResumeProfile] = None


def normalize_weights(weights: Optional[dict]) -> dict:
    w = {k: max(0.0, float((weights or {}).get(k, v))) for k, v in config.DEFAULT_WEIGHTS.items()}
    total = sum(w.values())
    if total <= 0:
        return dict(config.DEFAULT_WEIGHTS)
    return {k: v / total for k, v in w.items()}


def tier_for(score: float) -> str:
    if score >= 75:
        return "Strong match"
    if score >= 55:
        return "Potential match"
    return "Weak match"


def _calibrate(sim: float, floor: float = SEM_FLOOR, ceil: float = SEM_CEIL) -> float:
    return max(0.0, min(1.0, (sim - floor) / (ceil - floor)))


def build_candidate(filename: str, text: str, blind: bool, index: int) -> Candidate:
    name = guess_name(text)
    clean = mask_pii(text, name) if blind else text
    return Candidate(
        filename=filename,
        text=clean,
        display_name=f"Candidate {index}" if blind else (name or filename.rsplit(".", 1)[0]),
        email=None if blind else extract_email(text),
        skills=extract_skills(text),
        years=estimate_experience_years(text),
        education=extract_education(text),
        profile=build_profile(clean),
    )


def score_candidates(job: JobSpec, candidates: List[Candidate], weights: Optional[dict] = None) -> List[dict]:
    if not candidates:
        return []
    w = normalize_weights(weights)

    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True, max_features=20000)
    matrix = vec.fit_transform([job.description, *[c.text for c in candidates]])
    jd_vec = matrix[0:1]
    sims = cosine_similarity(jd_vec, matrix[1:]).ravel()

    req, nice = job.required_skills, job.nice_skills
    results = []
    for cand, raw_sim in zip(candidates, sims):
        prof = cand.profile or build_profile(cand.text)
        low = cand.text.lower()
        flags: List[str] = []

        # --- skills, with evidence of use -------------------------------------
        evidence = {s: prof.skill_evidence(s) for s in req}
        matched_req = [s for s in req if evidence[s] != "missing"]
        missing_req = [s for s in req if evidence[s] == "missing"]
        listed_only = [s for s in matched_req if evidence[s] == "listed"]
        matched_nice = [s for s in nice if has_skill(low, s)]
        missing_nice = [s for s in nice if s not in matched_nice]
        listed = {m for s in (*req, *nice) for m in group_members(s)}
        extra = [s for s in cand.skills if s not in listed][:12]

        c_required = (sum(1.0 if evidence[s] == "applied" else LISTED_ONLY_CREDIT for s in matched_req) / len(req)
                      if req else None)
        c_nice = len(matched_nice) / len(nice) if nice else None
        c_sem = _calibrate(float(raw_sim))

        # --- relevance of each role and project to the job ---------------------
        entries = entry_texts(prof)
        if entries:
            e_sims = cosine_similarity(jd_vec, vec.transform([e["text"] for e in entries])).ravel()
            for e, s in zip(entries, e_sims):
                e["relevance"] = round(_calibrate(float(s), ENTRY_FLOOR, ENTRY_CEIL), 3)
                e["skills"] = [x for x in req + nice if has_skill(e["text"].lower(), x)][:8]
                e["text"] = e["text"][:280]
            ranked = sorted(entries, key=lambda e: e["relevance"], reverse=True)
            top = [e["relevance"] for e in ranked[:2]]
            c_rel = sum(top) / len(top)
        else:
            ranked, c_rel = [], c_sem
            flags.append("No roles or projects could be separated out; relevance uses the whole resume.")

        # --- experience --------------------------------------------------------
        if job.min_years:
            if cand.years is None:
                c_exp = 0.5
                flags.append("Experience could not be detected. Check the dates manually.")
            else:
                c_exp = min(1.0, cand.years / job.min_years)
        else:
            c_exp = None

        # --- ATS ---------------------------------------------------------------
        ats = ats_score(cand.text, prof, job.title, req, nice, evidence)
        c_ats = ats["score"] / 100

        comps = {"required": c_required, "relevance": c_rel, "semantic": c_sem,
                 "experience": c_exp, "ats": c_ats, "nice": c_nice}
        active = {k: v for k, v in comps.items() if v is not None}
        active_w = sum(w[k] for k in active)
        score = 100 * sum(w[k] * v for k, v in active.items()) / active_w if active_w else 0.0

        if req and len(missing_req) / len(req) > 0.5:
            flags.append(f"Missing {len(missing_req)} of {len(req)} required skills.")
        if job.min_years and cand.years is not None and cand.years < job.min_years:
            flags.append(f"{cand.years:g} yrs detected, role asks for {job.min_years:g}+.")
        career = prof.career()
        for g in career["gaps"]:
            flags.append(f"{g['months']}-month gap in employment after {g['after']}.")
        if career["short_stints"] >= 2:
            flags.append(f"{career['short_stints']} roles shorter than a year.")

        skill_matrix = [{"skill": s, "type": "required", "status": evidence[s], "recent": prof.recent_skill(s)}
                        for s in req]
        skill_matrix += [{"skill": s, "type": "nice", "status": "applied" if prof.skill_evidence(s) == "applied"
                          else ("listed" if s in matched_nice else "missing"), "recent": prof.recent_skill(s)}
                         for s in nice]

        results.append({
            "filename": cand.filename,
            "display_name": cand.display_name,
            "email": cand.email,
            "score": round(score, 1),
            "tier": tier_for(score),
            "components": {k: (round(v, 3) if v is not None else None) for k, v in comps.items()},
            "raw_similarity": round(float(raw_sim), 4),
            "years": cand.years,
            "education": cand.education,
            "matched_required": matched_req,
            "missing_required": missing_req,
            "listed_only": listed_only,
            "matched_nice": matched_nice,
            "missing_nice": missing_nice,
            "other_skills": extra,
            "evidence": {s: skill_evidence(cand.text, s) for s in matched_req[:8]},
            "skill_matrix": skill_matrix,
            "ats": ats,
            "profile": {
                "seniority": prof.seniority,
                "roles": [r.as_dict() for r in prof.roles][:8],
                "entries": ranked[:8],
                "career": career,
                "writing": prof.writing,
                "sections": [k for k in prof.sections if k != "header"],
                "word_count": prof.word_count,
            },
            "summary": _explain(job, cand, matched_req, missing_req, matched_nice, c_sem, ranked),
            "flags": flags,
            "status": "pending",
        })

    results.sort(key=lambda r: r["score"], reverse=True)
    n = len(results)
    for rank, r in enumerate(results, start=1):
        r["rank"] = rank
        below = sum(1 for o in results if o["score"] < r["score"])
        r["percentile"] = round(100 * below / (n - 1)) if n > 1 else 100
        r["insights"] = _insights(job, r)
    return results


def _explain(job, cand, matched_req, missing_req, matched_nice, c_sem, ranked) -> str:
    parts = []
    if job.required_skills:
        parts.append(f"Covers {len(matched_req)} of {len(job.required_skills)} required skills")
        if missing_req:
            parts[-1] += f" (missing {', '.join(missing_req[:3])}{'…' if len(missing_req) > 3 else ''})"
    if matched_nice:
        parts.append(f"plus {len(matched_nice)} nice-to-have")
    if cand.years is not None:
        req_txt = f" vs {job.min_years:g}+ asked" if job.min_years else ""
        parts.append(f"about {cand.years:g} yrs experience{req_txt}")
    if ranked and ranked[0]["relevance"] >= 0.5:
        kind = "project" if ranked[0]["kind"] == "project" else "role"
        parts.append(f"most relevant {kind}: {ranked[0]['name']}")
    else:
        tone = "closely" if c_sem >= 0.7 else "partly" if c_sem >= 0.35 else "loosely"
        parts.append(f"wording {tone} matches the job description")
    sentence = "; ".join(parts)
    return sentence[0].upper() + sentence[1:] + "."


def _insights(job: JobSpec, r: dict) -> dict:
    """Strengths, concerns and interview questions, derived from the evidence."""
    strengths, concerns, questions = [], [], []
    prof, ats = r["profile"], r["ats"]
    req = job.required_skills
    applied = [s for s in r["matched_required"] if s not in r["listed_only"]]

    if req and not r["missing_required"]:
        strengths.append(f"Meets every required skill ({len(req)} of {len(req)}).")
    if applied:
        strengths.append(f"Shows {len(applied)} required skill{'s' if len(applied) > 1 else ''} in real work or projects: "
                         f"{', '.join(applied[:5])}{'…' if len(applied) > 5 else ''}.")
    if prof["entries"] and prof["entries"][0]["relevance"] >= 0.5:
        e = prof["entries"][0]
        strengths.append(f"Highly relevant {'project' if e['kind'] == 'project' else 'role'}: {e['name']}.")
    if prof["writing"]["quantified"] >= 2:
        strengths.append(f"Backs claims with numbers in {prof['writing']['quantified']} bullet points.")
    if prof["career"]["progression"]:
        strengths.append("Career shows a step up in seniority over time.")
    if job.min_years and r["years"] and r["years"] >= job.min_years * 1.5:
        strengths.append(f"Experience ({r['years']:g} yrs) comfortably above the {job.min_years:g}-year minimum.")
    if r["percentile"] >= 80 and r["rank"] == 1:
        strengths.append("Top-ranked candidate in this pool.")

    if r["missing_required"]:
        concerns.append(f"Missing required: {', '.join(r['missing_required'][:5])}.")
    if r["listed_only"]:
        concerns.append(f"Listed but not shown in any role or project: {', '.join(r['listed_only'][:5])}.")
    if job.min_years and r["years"] is not None and r["years"] < job.min_years:
        concerns.append(f"Below the {job.min_years:g}-year experience minimum.")
    if ats["score"] < 60:
        concerns.append(f"ATS score {ats['score']:.0f}: {ats['top_fixes'][0] if ats['top_fixes'] else 'resume may parse poorly'}")
    if prof["writing"]["bullets"] and prof["writing"]["quantified"] == 0:
        concerns.append("No measurable results in any bullet point.")
    concerns += [f for f in r["flags"] if "gap" in f or "shorter than" in f]

    for s in r["missing_required"][:2]:
        questions.append(f"The role needs {s}. What exposure have you had, and how would you get up to speed?")
    for s in r["listed_only"][:2]:
        questions.append(f"You list {s}. Give a concrete example of using it and what the outcome was.")
    if prof["entries"]:
        e = prof["entries"][0]
        questions.append(f"Tell me about {e['name']}: the toughest call you made there and what you personally owned.")
    for g in prof["career"]["gaps"][:1]:
        questions.append(f"What were you doing in the {g['months']} months after {g['after']}?")
    if len(questions) < 2:
        questions.append("Which result on your resume are you proudest of, and how was it measured?")
    return {"strengths": strengths[:5], "concerns": concerns[:5], "questions": questions[:4]}
