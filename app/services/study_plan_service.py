"""Personalized weekly study plan generator prioritizing weakest high-weight skills."""

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import StudyPlanItem, User
from app.services.readiness_service import compute_readiness_for_user

TOPIC_RESOURCES: dict[str, tuple[str, str]] = {
    "SQL": (
        "Practice joins, aggregations, CTEs, and window functions on realistic campus datasets.",
        "Focus on GROUP BY/HAVING, LEFT JOIN edge cases, and indexing fundamentals.",
    ),
    "Python": (
        "Build timed coding drills using hash maps, comprehensions, generators, and OOP patterns.",
        "Review time complexities of list vs dict/deque and write clean pytest unit tests.",
    ),
    "CS Fundamentals": (
        "Solve medium-difficulty DSA problems and revise OS, DBMS, and networking core concepts.",
        "Prioritize trees/graphs, BFS/DFS, normalization, deadlocks, and HTTP/TCP internals.",
    ),
    "Aptitude": (
        "Complete timed quantitative sets covering probability, ratios, permutations, and time-work.",
        "Aim for under 60 seconds per question with accuracy checks.",
    ),
}


def generate_study_plan(
    db: Session,
    user: User,
    weekly_hours: float = 12.0,
    weeks: int = 4,
) -> list[StudyPlanItem]:
    """Generate a prioritized multi-week study roadmap tailored to weakest high-weight skills.

    Priority formula per required skill:
      skill_deficit = max(0, (required_proficiency - current_proficiency) / required_proficiency)
      quiz_deficit  = max(0, (75 - topic_accuracy_pct) / 100)
      priority      = weight_pct * (0.65 * skill_deficit + 0.35 * quiz_deficit + 0.15)

    Time complexity: O(S log S + W * K) where S = required skills (~6), W = weeks, K = tasks/week.
    Space complexity: O(W * K).
    """
    breakdown = compute_readiness_for_user(db, user)
    topic_perf = breakdown.topic_performance

    scored_skills: list[dict] = []
    for gap in breakdown.gap_details:
        topic = gap["quiz_topic"]
        topic_acc = topic_perf.get(topic, {}).get("accuracy_pct", 50.0)
        req_prof = max(1, gap["required_proficiency"])
        skill_deficit = max(0.0, (req_prof - gap["current_proficiency"]) / req_prof)
        quiz_deficit = max(0.0, (75.0 - topic_acc) / 100.0)
        priority_score = round(
            gap["weight"] * (0.65 * skill_deficit + 0.35 * quiz_deficit + 0.15),
            2,
        )
        scored_skills.append(
            {
                "skill_name": gap["skill_name"],
                "topic": topic,
                "priority_score": priority_score,
                "gap_levels": gap["gap_levels"],
                "current_proficiency": gap["current_proficiency"],
                "required_proficiency": req_prof,
            }
        )

    if not scored_skills:
        scored_skills = [
            {
                "skill_name": "Core Problem Solving",
                "topic": "CS Fundamentals",
                "priority_score": 25.0,
                "gap_levels": 2,
                "current_proficiency": 1,
                "required_proficiency": 3,
            },
            {
                "skill_name": "SQL & Data Querying",
                "topic": "SQL",
                "priority_score": 20.0,
                "gap_levels": 2,
                "current_proficiency": 1,
                "required_proficiency": 3,
            },
            {
                "skill_name": "Python Scripting",
                "topic": "Python",
                "priority_score": 18.0,
                "gap_levels": 1,
                "current_proficiency": 2,
                "required_proficiency": 3,
            },
        ]

    scored_skills.sort(key=lambda item: item["priority_score"], reverse=True)

    # Replace previous study plan items cleanly
    db.execute(delete(StudyPlanItem).where(StudyPlanItem.user_id == user.id))

    tasks_per_week = min(3, len(scored_skills))
    created_items: list[StudyPlanItem] = []

    for week in range(1, weeks + 1):
        # Rotate slightly in later weeks while keeping top priority skills dominant
        offset = 0 if week == 1 else (week - 1) % len(scored_skills)
        ordered = scored_skills[offset:] + scored_skills[:offset]
        selected = sorted(ordered[:tasks_per_week], key=lambda x: x["priority_score"], reverse=True)

        total_priority = sum(max(1.0, item["priority_score"]) for item in selected)
        for idx, item in enumerate(selected):
            hours = round(
                max(1.5, (max(1.0, item["priority_score"]) / total_priority) * weekly_hours),
                1,
            )
            topic = item["topic"]
            action_desc, hint = TOPIC_RESOURCES.get(
                topic,
                ("Complete guided practice problems and review weak concepts.", "Take an adaptive quiz after practice."),
            )
            if week == weeks and idx == len(selected) - 1:
                action_title = f"Timed Mock Evaluation & Review: {item['skill_name']}"
                resource_hint = f"Run a 10-question adaptive {topic} quiz and update resume bullet points."
            elif item["gap_levels"] >= 2:
                action_title = f"Close Core Gap in {item['skill_name']} (Level {item['current_proficiency']} -> {item['required_proficiency']})"
                resource_hint = f"{action_desc} {hint}"
            else:
                action_title = f"Advance {item['skill_name']} & Drill Applied Scenarios"
                resource_hint = f"{action_desc} {hint}"

            plan_item = StudyPlanItem(
                user_id=user.id,
                week_number=week,
                skill_name=item["skill_name"],
                topic=topic,
                priority_score=item["priority_score"],
                hours_allocated=hours,
                action_title=action_title,
                resource_hint=resource_hint,
                status="pending",
            )
            db.add(plan_item)
            created_items.append(plan_item)

    db.commit()
    for item in created_items:
        db.refresh(item)
    return created_items
