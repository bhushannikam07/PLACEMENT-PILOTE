"""Rule-based ATS resume scoring and improvement suggestion engine."""

import re
from dataclasses import dataclass

from app.core.security import sanitize_plain_text
from app.models import TargetRole

SECTION_PATTERNS: dict[str, tuple[str, ...]] = {
    "Education": ("education", "university", "college", "b.tech", "b.e.", "bachelor", "cgpa", "gpa"),
    "Experience / Projects": ("experience", "internship", "projects", "work history", "employment"),
    "Skills": ("skills", "technologies", "tech stack", "tools", "programming languages"),
    "Achievements / Certifications": (
        "achievements",
        "certifications",
        "awards",
        "publications",
        "hackathon",
        "summary",
    ),
}

ACTION_VERBS: tuple[str, ...] = (
    "architected",
    "automated",
    "built",
    "created",
    "designed",
    "developed",
    "deployed",
    "engineered",
    "implemented",
    "improved",
    "led",
    "migrated",
    "optimized",
    "queried",
    "reduced",
    "scaled",
    "tested",
    "analyzed",
)

QUANTIFIED_PATTERN = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*%|\b\d+(?:\.\d+)?x\b|\b\d+\s*(?:ms|sec|seconds|hours|users|students|rows|records|requests|projects|tests)\b|\$\s*\d+(?:,\d+)*(?:\.\d+)?[kKmM]?)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ResumeScoreResult:
    """Structured ATS resume evaluation output."""

    ats_score: float
    keyword_match_pct: float
    section_score: float
    verb_score: float
    impact_score: float
    matched_keywords: list[str]
    missing_keywords: list[str]
    suggestions: list[str]
    word_count: int


def analyze_resume_text(raw_text: str, target_role: TargetRole | None) -> ResumeScoreResult:
    """Compute rule-based ATS score (0-100) against a target role's keyword blueprint.

    Time complexity: O(L + K) where L is resume text length and K is keyword count (~20).
    Space complexity: O(L + K).
    """
    cleaned = sanitize_plain_text(raw_text, max_length=30_000)
    words = re.findall(r"[A-Za-z0-9_+#./-]+", cleaned)
    word_count = len(words)

    role_keywords = list(target_role.resume_keywords_json) if target_role else [
        "python", "sql", "git", "api", "testing", "data structures", "algorithms", "linux"
    ]

    if word_count == 0:
        return ResumeScoreResult(
            ats_score=0.0,
            keyword_match_pct=0.0,
            section_score=0.0,
            verb_score=0.0,
            impact_score=0.0,
            matched_keywords=[],
            missing_keywords=role_keywords[:12],
            suggestions=[
                "Your resume text is empty. Paste your resume content or upload a .txt/.md resume file.",
                "Include dedicated Education, Projects/Experience, Skills, and Achievements sections.",
                "Add quantified metrics (e.g., 'reduced latency by 35%') and role-relevant technical keywords.",
            ],
            word_count=0,
        )

    lowered = cleaned.lower()

    matched_keywords: list[str] = []
    missing_keywords: list[str] = []
    for kw in role_keywords:
        kw_lower = kw.lower()
        # Use word-boundary match for short alphanumeric tokens, substring for multi-word/symbol tokens
        if re.fullmatch(r"[a-z0-9]+", kw_lower):
            found = bool(re.search(rf"\b{re.escape(kw_lower)}\b", lowered))
        else:
            found = kw_lower in lowered
        if found:
            matched_keywords.append(kw)
        else:
            missing_keywords.append(kw)

    keyword_match_pct = round((len(matched_keywords) / max(1, len(role_keywords))) * 100.0, 1)

    present_sections: list[str] = []
    missing_sections: list[str] = []
    for section_name, markers in SECTION_PATTERNS.items():
        if any(marker in lowered for marker in markers):
            present_sections.append(section_name)
        else:
            missing_sections.append(section_name)
    section_score = round((len(present_sections) / len(SECTION_PATTERNS)) * 100.0, 1)

    matched_verbs = [verb for verb in ACTION_VERBS if re.search(rf"\b{verb}\b", lowered)]
    verb_score = round(min(100.0, (len(matched_verbs) / 6.0) * 100.0), 1)

    quantified_hits = QUANTIFIED_PATTERN.findall(cleaned)
    impact_score = round(min(100.0, (len(quantified_hits) / 4.0) * 100.0), 1)

    # Length penalty if resume is too short (< 80 words)
    length_factor = min(1.0, word_count / 80.0)
    raw_ats = (
        0.40 * keyword_match_pct
        + 0.25 * section_score
        + 0.20 * verb_score
        + 0.15 * impact_score
    )
    ats_score = round(raw_ats * (0.4 + 0.6 * length_factor), 1)

    suggestions: list[str] = []
    if word_count < 120:
        suggestions.append(
            f"Resume is brief ({word_count} words). Aim for 250-550 words detailing projects, tools, and measurable outcomes."
        )
    if missing_sections:
        suggestions.append(
            f"Add clear headings for missing sections: {', '.join(missing_sections)}."
        )
    if missing_keywords:
        top_missing = ", ".join(missing_keywords[:6])
        role_title = target_role.title if target_role else "your target role"
        suggestions.append(
            f"Incorporate missing {role_title} keywords naturally in project bullets: {top_missing}."
        )
    if len(matched_verbs) < 4:
        suggestions.append(
            "Start project and internship bullet points with strong action verbs such as 'Engineered', 'Optimized', 'Automated', or 'Analyzed'."
        )
    if len(quantified_hits) < 3:
        suggestions.append(
            "Quantify impact with concrete numbers (e.g., 'improved query speed by 42%', 'tested 120+ API endpoints', or 'served 500 users')."
        )
    if not suggestions:
        suggestions.append(
            "Strong ATS alignment! Tailor your top two project bullets to mirror the exact job description you apply to next."
        )

    return ResumeScoreResult(
        ats_score=ats_score,
        keyword_match_pct=keyword_match_pct,
        section_score=section_score,
        verb_score=verb_score,
        impact_score=impact_score,
        matched_keywords=matched_keywords,
        missing_keywords=missing_keywords,
        suggestions=suggestions,
        word_count=word_count,
    )
