"""Read a resume the way a recruiter does.

Beyond keyword hits, this module recovers the *structure* of a resume:
sections, each role (title, company, dates), each project, the bullet points
under them, career progression, employment gaps, and whether a skill is
actually used in work or projects or only listed in a skills block.

Everything is rule-based and deterministic so each conclusion can be traced
back to a line in the resume.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional

from .extraction import _EDU_LINE, _RANGE_RX, _month_index, group_members, has_skill

# ------------------------------------------------------------- sections ---

SECTION_ALIASES: Dict[str, List[str]] = {
    "summary": ["summary", "professional summary", "profile", "about", "about me", "objective",
                "career objective", "career summary", "overview"],
    "experience": ["experience", "work experience", "professional experience", "employment",
                   "employment history", "work history", "work", "internship", "internships",
                   "internship experience", "relevant experience", "career history"],
    "projects": ["projects", "personal projects", "academic projects", "key projects", "project experience",
                 "side projects", "selected projects", "project work"],
    "education": ["education", "academic background", "academics", "educational qualifications", "qualifications"],
    "skills": ["skills", "technical skills", "key skills", "core skills", "tech stack", "technologies",
               "skills and tools", "skills & tools", "tools", "core competencies", "competencies", "expertise"],
    "certifications": ["certifications", "certificates", "licenses", "courses", "certifications and courses"],
    "achievements": ["achievements", "awards", "honors", "honours", "accomplishments", "awards and achievements"],
    "leadership": ["leadership", "extracurricular", "extra-curricular activities", "activities", "volunteering",
                   "volunteer experience", "positions of responsibility"],
    "publications": ["publications", "research", "papers"],
}
_HEADING_LOOKUP = {alias: canon for canon, aliases in SECTION_ALIASES.items() for alias in aliases}
STANDARD_SECTIONS = ["summary", "experience", "projects", "education", "skills"]

_BULLET_RX = re.compile(r"^\s*(?:[-•*▪●◦·‣–]|\d{1,2}[.)])\s+")


def _heading_of(line: str) -> Optional[str]:
    clean = re.sub(r"[:\-–—_=*#|]+\s*$", "", line.strip()).strip(" :*#").lower()
    clean = re.sub(r"\s+", " ", clean)
    if not clean or len(clean.split()) > 5:
        return None
    return _HEADING_LOOKUP.get(clean)


def split_sections(text: str) -> Dict[str, List[str]]:
    """Map canonical section name -> its lines. Text above the first heading is 'header'."""
    sections: Dict[str, List[str]] = {"header": []}
    current = "header"
    for raw in text.splitlines():
        line = raw.rstrip()
        heading = _heading_of(line)
        if heading:
            current = heading
            sections.setdefault(current, [])
            continue
        if line.strip():
            sections.setdefault(current, []).append(line.strip())
    return sections


# ------------------------------------------------------- roles & projects ---

SENIORITY_LEVELS = ["Intern", "Junior", "Mid-level", "Senior", "Lead"]
_SENIORITY_RX = [
    ("Intern", r"\b(intern|trainee|apprentice)\b"),
    ("Junior", r"\b(junior|jr\.?|associate|graduate|entry)\b"),
    ("Lead", r"\b(lead|principal|staff|head|director|architect|vp|engineering manager|senior manager)\b"),
    ("Senior", r"\b(senior|sr\.?)\b"),
]


def seniority_of(title: str) -> str:
    for level, rx in _SENIORITY_RX:
        if re.search(rx, title, re.I):
            return level
    return "Mid-level"


@dataclass
class Role:
    title: str
    company: str
    start: int          # months since year 0
    end: int
    current: bool
    bullets: List[str] = field(default_factory=list)

    @property
    def months(self) -> int:
        return max(1, self.end - self.start + 1)

    @property
    def text(self) -> str:
        return " ".join([self.title, self.company, *self.bullets])

    def as_dict(self) -> dict:
        return {
            "title": self.title, "company": self.company,
            "start": f"{self.start // 12}-{self.start % 12 + 1:02d}",
            "end": "Present" if self.current else f"{self.end // 12}-{self.end % 12 + 1:02d}",
            "start_year": round(self.start / 12, 2), "end_year": round((self.end + 1) / 12, 2),
            "months": self.months, "current": self.current, "seniority": seniority_of(self.title),
            "bullets": self.bullets[:8],
        }


@dataclass
class Project:
    name: str
    bullets: List[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join([self.name, *self.bullets])


def _strip_bullet(line: str) -> str:
    return _BULLET_RX.sub("", line).strip()


def _parse_range(m: re.Match, now_idx: int):
    m1, y1, m2, y2 = m.groups()
    start = _month_index(m1, int(y1), 1)
    current = y2.lower() in {"present", "current", "now", "today", "date"}
    end = now_idx if current else _month_index(m2, int(y2), 12)
    return start, min(end, now_idx), current


def parse_roles(lines: List[str], today: Optional[date] = None) -> List[Role]:
    today = today or date.today()
    now_idx = today.year * 12 + today.month - 1
    roles: List[Role] = []
    prev_plain: Optional[str] = None
    for line in lines:
        m = _RANGE_RX.search(line)
        if m and not _BULLET_RX.match(line) and not _EDU_LINE.search(line):
            start, end, current = _parse_range(m, now_idx)
            before = line[:m.start()].strip(" ,|–—-()")
            if not before and prev_plain:
                before = prev_plain
            parts = [p.strip() for p in re.split(r"\s*(?:,|\bat\b|\||—|–|\s-\s|@)\s*", before) if p.strip()]
            title = parts[0] if parts else "Role"
            company = parts[1] if len(parts) > 1 else ""
            roles.append(Role(title=title[:80], company=company[:80], start=start, end=end, current=current))
            prev_plain = None
            continue
        if roles and (_BULLET_RX.match(line) or len(line) > 40):
            roles[-1].bullets.append(_strip_bullet(line))
        elif not _BULLET_RX.match(line):
            prev_plain = line
    roles.sort(key=lambda r: r.start, reverse=True)
    return roles


def parse_projects(lines: List[str]) -> List[Project]:
    projects: List[Project] = []
    for line in lines:
        is_bullet = bool(_BULLET_RX.match(line))
        body = _strip_bullet(line)
        named = re.match(r"^([^:]{3,60}):\s+(.+)$", body)
        if is_bullet and named:
            projects.append(Project(name=named.group(1).strip(), bullets=[named.group(2).strip()]))
        elif not is_bullet and len(body) <= 90:
            name = re.split(r"\s+[|–—-]\s+|\s*\(", body)[0].strip()
            projects.append(Project(name=name[:60] or "Project"))
        elif projects:
            projects[-1].bullets.append(body)
        else:
            projects.append(Project(name=" ".join(body.split()[:6]), bullets=[body]))
    return [p for p in projects if p.text.strip()][:12]


# --------------------------------------------------------- writing quality ---

ACTION_VERBS = set("""
achieved analysed analyzed architected automated boosted built championed collaborated configured created cut
debugged decreased defined delivered deployed designed developed directed drove engineered enhanced established
executed expanded facilitated founded generated grew guided handled identified implemented improved increased
initiated integrated introduced launched led maintained managed mentored migrated modelled modeled monitored
negotiated optimised optimized orchestrated organised organized overhauled owned partnered pioneered planned
presented produced programmed published raised ran rebuilt redesigned reduced refactored resolved restructured
reviewed saved scaled secured shipped simplified spearheaded standardised standardized streamlined supported
tested trained transformed tuned upgraded wrote analysed authored coordinated conducted converted cleaned
""".split())
WEAK_PHRASES = ["responsible for", "worked on", "helped with", "duties included", "assisted in", "involved in"]
_METRIC_RX = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:%|x\b|k\b|m\b|ms\b|tb\b|gb\b|\+)|[$₹€£]\s?\d|\b\d{2,}(?:,\d{3})*\b(?!\s*[-–]\s*\d))", re.I)
_YEAR_RX = re.compile(r"\b(19|20)\d{2}\b")


def bullet_stats(bullets: List[str]) -> dict:
    quantified, action, weak = [], [], []
    for b in bullets:
        no_years = _YEAR_RX.sub("", b)
        if _METRIC_RX.search(no_years):
            quantified.append(b)
        first = re.sub(r"[^a-z]", "", (b.split() or [""])[0].lower())
        if first in ACTION_VERBS:
            action.append(b)
        if any(p in b.lower() for p in WEAK_PHRASES):
            weak.append(b)
    n = len(bullets)
    return {
        "bullets": n,
        "quantified": len(quantified),
        "action_verbs": len(action),
        "weak_phrases": len(weak),
        "quantified_ratio": round(len(quantified) / n, 3) if n else 0.0,
        "action_ratio": round(len(action) / n, 3) if n else 0.0,
        "examples": quantified[:3],
    }


# ----------------------------------------------------------------- profile ---

@dataclass
class ResumeProfile:
    sections: Dict[str, List[str]]
    roles: List[Role]
    projects: List[Project]
    bullets: List[str]
    writing: dict
    word_count: int
    has_email: bool
    has_phone: bool
    has_links: bool

    @property
    def seniority(self) -> str:
        return seniority_of(self.roles[0].title) if self.roles else "Not stated"

    def career(self) -> dict:
        roles = sorted(self.roles, key=lambda r: r.start)
        gaps = []
        for a, b in zip(roles, roles[1:]):
            gap = b.start - a.end - 1
            if gap >= 6:
                gaps.append({"after": a.company or a.title, "months": gap})
        completed = [r for r in roles if not r.current and seniority_of(r.title) != "Intern"]
        short = [r for r in completed if r.months < 12]
        levels = [SENIORITY_LEVELS.index(seniority_of(r.title)) for r in roles]
        progression = len(levels) >= 2 and levels[-1] > levels[0]
        tenure = round(sum(r.months for r in completed) / len(completed), 1) if completed else None
        return {
            "roles": len(roles), "avg_tenure_months": tenure, "gaps": gaps,
            "short_stints": len(short), "progression": progression,
        }

    def skill_evidence(self, skill: str) -> str:
        """'applied' if used in a role or project, 'listed' if only mentioned elsewhere, else 'missing'."""
        applied_text = " ".join([*(r.text for r in self.roles), *(p.text for p in self.projects)]).lower()
        if applied_text and has_skill(applied_text, skill):
            return "applied"
        everything = " ".join(" ".join(v) for v in self.sections.values()).lower()
        return "listed" if has_skill(everything, skill) else "missing"

    def recent_skill(self, skill: str) -> bool:
        if not self.roles:
            return False
        return has_skill(self.roles[0].text.lower(), skill)


_EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RX = re.compile(r"(?:\+?\d[\d\s().-]{8,}\d)")
_LINK_RX = re.compile(r"(linkedin\.com|github\.com|https?://|www\.|\[link\])", re.I)


def build_profile(text: str, today: Optional[date] = None) -> ResumeProfile:
    sections = split_sections(text)
    exp_lines = sections.get("experience", [])
    roles = parse_roles(exp_lines, today)
    if not roles:  # resumes without an Experience heading: look everywhere except education
        roles = parse_roles([l for k, v in sections.items() if k not in ("education",) for l in v], today)
    projects = parse_projects(sections.get("projects", []))
    bullets = [b for r in roles for b in r.bullets] + [b for p in projects for b in p.bullets]
    if not bullets:
        bullets = [_strip_bullet(l) for l in text.splitlines() if _BULLET_RX.match(l)]
    header = " ".join(sections.get("header", [])[:8]) + " " + text[:600]
    return ResumeProfile(
        sections=sections, roles=roles, projects=projects, bullets=bullets,
        writing=bullet_stats(bullets), word_count=len(re.findall(r"\w+", text)),
        has_email=bool(_EMAIL_RX.search(text)) or "[email]" in text,
        has_phone=bool(_PHONE_RX.search(header)) or "[phone]" in text,
        has_links=bool(_LINK_RX.search(text)),
    )


def entry_texts(profile: ResumeProfile) -> List[dict]:
    """Roles and projects as scoreable units for relevance-to-job."""
    out = []
    for r in profile.roles:
        out.append({"kind": "role", "name": f"{r.title}{', ' + r.company if r.company else ''}", "text": r.text,
                    "detail": " ".join(r.bullets)[:280]})
    for p in profile.projects:
        out.append({"kind": "project", "name": p.name, "text": p.text, "detail": " ".join(p.bullets)[:280]})
    return out


def skills_in(text_lower: str, skills: List[str]) -> List[str]:
    return [s for s in skills if any(has_skill(text_lower, m) for m in group_members(s))]
