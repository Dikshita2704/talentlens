"""Turn raw resume / job-description text into structured signals.

Everything here is deterministic and explainable: each extracted fact can be
traced back to a regex or taxonomy match, which is what makes the ranking
defensible in front of a recruiter (or an interviewer).
"""
from __future__ import annotations

from typing import Optional

import re
from datetime import date

from .skills import IMPLIED_BY, SKILLS

# ---------------------------------------------------------------- skills ---

def _alias_pattern(alias: str) -> str:
    # Word-ish boundaries that also work for "c++", "c#", ".net", "node.js".
    return r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9+#])"


_SKILL_REGEX: dict[str, re.Pattern] = {
    canonical: re.compile("|".join(_alias_pattern(a) for a in sorted(aliases, key=len, reverse=True)))
    for canonical, aliases in SKILLS.items()
}


def extract_skills(text: str) -> list[str]:
    """Return canonical skills found in text, in taxonomy order."""
    low = text.lower()
    return [skill for skill, rx in _SKILL_REGEX.items() if rx.search(low)]


_ALIAS_TO_CANONICAL = {a: c for c, aliases in SKILLS.items() for a in aliases} | {c.lower(): c for c in SKILLS}
_custom_cache: dict[str, re.Pattern] = {}


GROUP_SEP = " or "


def canonicalize(skill: str) -> str:
    """Map user-typed skills ("postgres", "k8s") onto taxonomy names; keep unknown ones as typed.

    "fastapi or django" becomes the either-or requirement "FastAPI or Django".
    """
    parts = [re.sub(r"\s+", " ", p).strip()[:60] for p in re.split(r"\s+or\s+|\s*\|\s*", skill, flags=re.I)]
    parts = [_ALIAS_TO_CANONICAL.get(p.lower(), p) for p in parts if p]
    return GROUP_SEP.join(dict.fromkeys(parts))


def group_members(skill: str) -> list[str]:
    return skill.split(GROUP_SEP)


def _regex_for(skill: str) -> re.Pattern:
    if skill in _SKILL_REGEX:
        return _SKILL_REGEX[skill]
    if skill not in _custom_cache:
        _custom_cache[skill] = re.compile(_alias_pattern(skill.lower()))
    return _custom_cache[skill]


def has_skill(text_lower: str, skill: str) -> bool:
    """Works for taxonomy skills, custom skills, either-or groups and implied skills."""
    for m in group_members(skill):
        if _regex_for(m).search(text_lower):
            return True
        if any(_regex_for(sub).search(text_lower) for sub in IMPLIED_BY.get(m, [])):
            return True
    return False


def skill_evidence(text: str, skill: str, width: int = 60) -> Optional[str]:
    """A short snippet around the first mention of a skill (for the UI)."""
    low = text.lower()
    m = None
    for member in group_members(skill):
        for candidate in (member, *IMPLIED_BY.get(member, [])):
            m = _regex_for(candidate).search(low)
            if m:
                break
        if m:
            break
    if not m:
        return None
    start, end = max(0, m.start() - width), min(len(text), m.end() + width)
    snippet = re.sub(r"\s+", " ", text[start:end]).strip()
    return ("…" if start > 0 else "") + snippet + ("…" if end < len(text) else "")


# ------------------------------------------------------- job description ---

_NICE_HEADER = re.compile(
    r"^\s*(nice[\s-]to[\s-]have|good[\s-]to[\s-]have|preferred|bonus|pluses|plus points|desirable|optional)\b",
    re.I,
)
_REQ_HEADER = re.compile(
    r"^\s*(requirements?|required|must[\s-]haves?|qualifications|what you.?ll need|you have|"
    r"skills|responsibilities|about the role|what you.?ll do|key skills)\b",
    re.I,
)
_YEARS_RX = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)", re.I)


def analyze_job(description: str) -> dict:
    """Split JD skills into required vs nice-to-have and read minimum years.

    Section headers decide the bucket. A line that itself says "nice to have"
    or "preferred" is treated as nice-to-have even outside a section.
    """
    required: list[str] = []
    nice: list[str] = []
    section = "required"
    for line in description.splitlines():
        if _NICE_HEADER.search(line):
            section = "nice"
        elif _REQ_HEADER.search(line):
            section = "required"
        line_is_nice = section == "nice" or re.search(r"\b(nice to have|preferred|is a plus|bonus)\b", line, re.I)
        found = extract_skills(line)
        if not line_is_nice and len(found) >= 2 and re.search(r"\bor\b", line, re.I):
            # "FastAPI, Django or Flask" -> one requirement satisfied by any of them
            found = [GROUP_SEP.join(found)]
        for s in found:
            bucket = nice if line_is_nice else required
            if s not in bucket:
                bucket.append(s)
    groups = [r for r in required if GROUP_SEP in r]
    in_group = {m for g in groups for m in group_members(g)}
    # A skill named alone in "what you'll do" but listed as one of several
    # options under requirements is an option, not a hard requirement.
    required = [r for r in required if GROUP_SEP in r or r not in in_group]
    covered = {m for r in required for m in group_members(r)}
    nice = [s for s in nice if s not in covered]

    years = [int(m.group(1)) for m in _YEARS_RX.finditer(description) if 0 < int(m.group(1)) <= 25]
    # The headline requirement is usually the largest one ("5+ years overall,
    # 2+ with Kafka"), so take the max.
    min_years = max(years) if years else None

    warnings = []
    if not required and not nice:
        warnings.append(
            "No known skills were found in this description. Add required skills manually, "
            "or ranking will rely on text similarity only."
        )
    elif not required:
        warnings.append("Every detected skill is nice-to-have. Mark at least one as required.")
    if min_years is None:
        warnings.append("No minimum experience found. Set one if it matters for this role.")
    return {"required_skills": required, "nice_skills": nice, "min_years": min_years, "warnings": warnings}


# ------------------------------------------------------------ experience ---

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_MONTH = r"(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?"
_RANGE_RX = re.compile(
    _MONTH + r"((?:19|20)\d{2})\s*(?:-|–|—|to|until)\s*" + _MONTH + r"((?:19|20)\d{2}|present|current|now|today|date)",
    re.I,
)
_EXPLICIT_RX = re.compile(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:\w+\s+){0,3}?experience", re.I)
_EDU_LINE = re.compile(
    r"\b(university|college|institute|school|b\.?tech|b\.?e\.?|b\.?sc|m\.?sc|m\.?tech|bachelor|master|mba|phd|degree|cgpa|gpa)\b",
    re.I,
)


def _month_index(month: Optional[str], year: int, default: int) -> int:
    m = _MONTHS.get(month[:3].lower(), default) if month else default
    return year * 12 + (m - 1)


def estimate_experience_years(text: str, today: Optional[date] = None) -> Optional[float]:
    """Estimate total professional experience.

    Uses the larger of (a) an explicit "N years of experience" claim and
    (b) the union of employment date ranges, ignoring lines that look like
    education. Overlapping jobs are merged, so two parallel roles do not
    double-count.
    """
    today = today or date.today()
    now_idx = today.year * 12 + today.month - 1

    explicit = [float(m.group(1)) for m in _EXPLICIT_RX.finditer(text) if float(m.group(1)) <= 45]

    intervals: list[tuple[int, int]] = []
    for line in text.splitlines():
        if _EDU_LINE.search(line):
            continue
        for m in _RANGE_RX.finditer(line):
            m1, y1, m2, y2 = m.groups()
            start = _month_index(m1, int(y1), 1)
            if y2.lower() in {"present", "current", "now", "today", "date"}:
                end = now_idx
            else:
                end = _month_index(m2, int(y2), 12)
            if start <= end <= now_idx + 1 and start > now_idx - 45 * 12:
                intervals.append((start, end))

    span_years = None
    if intervals:
        intervals.sort()
        merged = [list(intervals[0])]
        for s, e in intervals[1:]:
            if s <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        span_years = round(sum(e - s + 1 for s, e in merged) / 12, 1)

    candidates = [v for v in [max(explicit) if explicit else None, span_years] if v is not None]
    return round(max(candidates), 1) if candidates else None


# ------------------------------------------------------------- education ---

_EDU_LEVELS = [
    ("PhD", r"\b(ph\.?d|doctorate)\b"),
    ("Master's", r"\b(master'?s?|m\.?tech|m\.?sc|m\.?s\.?|mba|m\.?e\.?)\b"),
    ("Bachelor's", r"\b(bachelor'?s?|b\.?tech|b\.?sc|b\.?e\.?|b\.?s\.?|b\.?a\.?|bca|bba)\b"),
    ("Diploma", r"\b(diploma|associate degree)\b"),
]


def extract_education(text: str) -> Optional[str]:
    for level, rx in _EDU_LEVELS:
        if re.search(rx, text, re.I):
            return level
    return None


# ------------------------------------------------------- identity & PII ---

_EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RX = re.compile(r"(?:\+?\d[\d\s().-]{8,}\d)")
_URL_RX = re.compile(r"(?:https?://|www\.)\S+|linkedin\.com/\S+|github\.com/\S+", re.I)


def guess_name(text: str) -> Optional[str]:
    """First short line with only letters is usually the candidate's name."""
    for line in text.splitlines()[:6]:
        line = line.strip()
        if not line or _EMAIL_RX.search(line) or any(ch.isdigit() for ch in line):
            continue
        words = line.split()
        if 1 < len(words) <= 4 and all(re.fullmatch(r"[A-Za-z.'-]+", w) for w in words):
            if not extract_skills(line) and not _REQ_HEADER.search(line):
                return line.title() if line.isupper() else line
    return None


def extract_email(text: str) -> Optional[str]:
    m = _EMAIL_RX.search(text)
    return m.group(0) if m else None


def mask_pii(text: str, name: Optional[str] = None) -> str:
    """Remove name, email, phone and profile links for blind screening."""
    out = _EMAIL_RX.sub("[email]", text)
    out = _URL_RX.sub("[link]", out)
    out = _PHONE_RX.sub("[phone]", out)
    if name:
        for part in {name, *name.split()}:
            if len(part) > 2:
                out = re.sub(re.escape(part), "[name]", out, flags=re.I)
    return out
