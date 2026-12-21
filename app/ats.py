"""ATS score: how well a resume would survive an applicant tracking system.

Modelled on the dimensions commercial ATS checkers report:
keyword match against the job, keywords used in context, parseability
(standard headings, contact details), structure, and impact (quantified
results, action verbs). Every check returns the points earned, the maximum,
and a concrete tip, so the score is never a mystery number.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from .extraction import has_skill
from .profile import ResumeProfile

_TITLE_STOP = {"and", "the", "for", "with", "of", "a", "an", "to", "in", "on", "role", "position", "job"}


def _check(label: str, earned: float, maximum: float, detail: str, tip: str = "") -> dict:
    earned = round(max(0.0, min(maximum, earned)), 1)
    return {"label": label, "earned": earned, "max": maximum, "passed": earned >= 0.8 * maximum,
            "detail": detail, "tip": "" if earned >= maximum else tip}


def title_words(title: str) -> List[str]:
    clean = re.sub(r"\(.*?\)", " ", title or "")
    clean = re.split(r"[,–—|:]", clean)[0]
    return [w for w in re.findall(r"[a-z][a-z+#.]+", clean.lower()) if w not in _TITLE_STOP and len(w) > 2]


def ats_score(text: str, profile: ResumeProfile, job_title: str, required: List[str], nice: List[str],
              evidence: Dict[str, str]) -> dict:
    low = text.lower()
    found_req = [s for s in required if evidence.get(s) in ("applied", "listed")]
    found_nice = [s for s in nice if has_skill(low, s)]
    applied = [s for s in found_req if evidence.get(s) == "applied"]
    w = profile.writing

    # 1. Keyword match (35)
    kw = []
    if required:
        r = len(found_req) / len(required)
        kw.append(_check("Required keywords", 25 * r, 25, f"{len(found_req)} of {len(required)} required skills appear",
                         "Mirror the job's required skills in the resume wording, where they are genuinely held."))
    else:
        kw.append(_check("Required keywords", 25, 25, "No required skills set for this job"))
    if nice:
        kw.append(_check("Nice-to-have keywords", 5 * len(found_nice) / len(nice), 5,
                         f"{len(found_nice)} of {len(nice)} bonus skills appear",
                         "Mention relevant bonus skills from the posting."))
    else:
        kw.append(_check("Nice-to-have keywords", 5, 5, "No nice-to-haves set for this job"))
    tw = title_words(job_title)
    hits = [t for t in tw if re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", low)]
    kw.append(_check("Job title match", 5 * (len(hits) / len(tw)) if tw else 5, 5,
                     f"Title words found: {', '.join(hits) or 'none'}" if tw else "No job title given",
                     "Use the target job title (or its closest real equivalent) in the summary or headline."))

    # 2. Keywords in context (15)
    ctx_ratio = len(applied) / len(found_req) if found_req else 0.0
    ctx = [_check("Skills shown in work or projects", 15 * ctx_ratio, 15,
                  f"{len(applied)} of {len(found_req)} matched skills are used in a role or project" if found_req
                  else "No required skills matched",
                  "Show each key skill inside an experience or project bullet, not only in a skills list.")]

    # 3. Parseability & sections (20)
    secs = profile.sections
    parse = [
        _check("Readable text", 4, 4, "Text extracted cleanly"),
        _check("Experience section", 4 if "experience" in secs else 0, 4,
               "Found" if "experience" in secs else "No standard Experience heading",
               "Use a standard heading such as “Work Experience”."),
        _check("Education section", 3 if "education" in secs else 0, 3,
               "Found" if "education" in secs else "No Education heading", "Add an “Education” section."),
        _check("Skills section", 3 if "skills" in secs else 0, 3,
               "Found" if "skills" in secs else "No Skills heading", "Add a “Skills” section ATS parsers can index."),
        _check("Email address", 3 if profile.has_email else 0, 3,
               "Present" if profile.has_email else "Missing", "Put an email address at the top."),
        _check("Phone number", 3 if profile.has_phone else 0, 3,
               "Present" if profile.has_phone else "Missing", "Put a phone number at the top."),
    ]

    # 4. Structure (10)
    wc = profile.word_count
    length_pts = 5 if 250 <= wc <= 1100 else 3 if 150 <= wc < 250 or 1100 < wc <= 1600 else 1
    structure = [
        _check("Length", length_pts, 5, f"{wc} words",
               "Aim for roughly 250–1,100 words: enough detail without padding." ),
        _check("Dated roles", 5 if profile.roles else 0, 5,
               f"{len(profile.roles)} role(s) with dates" if profile.roles else "No roles with clear dates",
               "Give each role a start and end date, e.g. “Jan 2022 – Present”."),
    ]

    # 5. Impact & language (20)
    impact = [
        _check("Quantified results", 10 * min(1.0, w["quantified_ratio"] / 0.4), 10,
               f"{w['quantified']} of {w['bullets']} bullet points include a number",
               "Add numbers to outcomes: %, time saved, users, revenue, scale."),
        _check("Action verbs", 7 * min(1.0, w["action_ratio"] / 0.7), 7,
               f"{w['action_verbs']} of {w['bullets']} bullet points start with an action verb",
               "Start bullets with verbs like Built, Led, Reduced, Launched."),
        _check("No weak phrasing", 3 - min(3, w["weak_phrases"]), 3,
               "None found" if not w["weak_phrases"] else f"{w['weak_phrases']} bullet(s) use “responsible for” / “worked on”",
               "Replace duty phrases with what you achieved."),
    ]

    groups = [
        ("keywords", "Keyword match", kw),
        ("context", "Keywords in context", ctx),
        ("parse", "Parseability and sections", parse),
        ("structure", "Structure", structure),
        ("impact", "Impact and language", impact),
    ]
    categories = []
    for key, label, checks in groups:
        categories.append({"key": key, "label": label,
                           "earned": round(sum(c["earned"] for c in checks), 1),
                           "max": sum(c["max"] for c in checks), "checks": checks})
    score = round(sum(c["earned"] for c in categories), 1)
    grade = "Excellent" if score >= 80 else "Good" if score >= 65 else "Needs work" if score >= 50 else "Poor"
    tips = [c["tip"] for cat in categories for c in cat["checks"] if c["tip"]]
    return {"score": score, "grade": grade, "categories": categories, "top_fixes": tips[:3]}
