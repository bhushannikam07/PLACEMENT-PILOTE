"""Optional Gemini AI explanation service with deterministic rule-based fallback."""

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.core.logging import logger
from app.models import ResumeAnalysis, TargetRole, User
from app.services.readiness_service import ReadinessBreakdown


def build_rule_based_feedback(
    user: User,
    role: TargetRole | None,
    breakdown: ReadinessBreakdown,
    latest_resume: ResumeAnalysis | None,
) -> dict:
    """Produce deterministic, structured career readiness coaching without any LLM call."""
    role_title = role.title if role else "Target Placement Role"
    sorted_gaps = sorted(breakdown.gap_details, key=lambda g: (g["gap_levels"], g["weight"]), reverse=True)
    top_gaps = [g for g in sorted_gaps if g["gap_levels"] > 0][:2]

    lines: list[str] = [
        f"Readiness Summary for {role_title}: Your overall readiness stands at {breakdown.overall_score}/100 "
        f"(Skills: {breakdown.skill_score}%, Quiz: {breakdown.quiz_score}%, Resume ATS: {breakdown.resume_score}%)."
    ]

    if top_gaps:
        gap_summary = "; ".join(
            f"{g['skill_name']} (at {g['current_proficiency']}/{g['required_proficiency']}, {g['weight']}% weight)"
            for g in top_gaps
        )
        lines.append(f"Highest-leverage skill gaps to address first: {gap_summary}.")
    else:
        lines.append("Your self-rated skills meet all core role benchmarks—focus on timed adaptive quizzes and project depth.")

    if latest_resume:
        missing = latest_resume.missing_keywords_json[:5]
        if missing:
            lines.append(
                f"Resume keyword alignment is {latest_resume.keyword_match_pct}%. "
                f"Incorporate evidence of {', '.join(missing)} into your project descriptions."
            )
        else:
            lines.append(
                f"Resume ATS score is {latest_resume.ats_score}/100 with strong keyword coverage."
            )
    else:
        lines.append("Upload or paste your resume in the Resume Analyzer to unlock the remaining 20% of your readiness score.")

    return {
        "source": "rule_based",
        "feedback": " ".join(lines),
    }


def generate_ai_coach_feedback(
    user: User,
    role: TargetRole | None,
    breakdown: ReadinessBreakdown,
    latest_resume: ResumeAnalysis | None,
) -> dict:
    """Generate personalized natural-language explanation via Gemini API if configured, else fallback."""
    settings = get_settings()
    fallback = build_rule_based_feedback(user, role, breakdown, latest_resume)

    if not settings.has_gemini_key:
        return fallback

    role_title = role.title if role else "Software Developer"
    gaps_text = ", ".join(
        f"{g['skill_name']} ({g['current_proficiency']}/{g['required_proficiency']}, weight {g['weight']}%)"
        for g in breakdown.gap_details[:6]
    )
    missing_kw = ", ".join(latest_resume.missing_keywords_json[:8]) if latest_resume else "No resume analyzed yet"

    prompt = (
        f"You are a concise campus placement mentor advising a final-year {user.branch} student targeting '{role_title}'.\n"
        f"Current Readiness: {breakdown.overall_score}/100 (Skills {breakdown.skill_score}%, Quizzes {breakdown.quiz_score}%, Resume ATS {breakdown.resume_score}%).\n"
        f"Skill breakdown: {gaps_text}.\n"
        f"Missing resume keywords: {missing_kw}.\n"
        "In 3 short, specific sentences (plain text, no markdown headers), explain why their score is at this level "
        "and name the exact two actions that will raise their placement readiness fastest this week."
    )

    try:
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=220,
            ),
        )
        text = (response.text or "").strip()
        if text:
            return {"source": "gemini_ai", "feedback": text}
    except Exception as exc:
        logger.warning(
            "Gemini API fallback triggered",
            extra={"extra_data": {"error": type(exc).__name__}},
        )

    return fallback
