"""End-to-end API and HTML page integration tests for student workflows."""


def test_student_profile_and_skills_crud(student_auth):
    """Student can switch target role, add/update skills, and delete skills."""
    s_client, headers = student_auth

    roles = s_client.get("/api/roles").json()
    assert len(roles) >= 5
    da_role = next(r for r in roles if r["slug"] == "data-analyst")

    prof_resp = s_client.put(
        "/api/student/profile",
        json={"target_role_id": da_role["id"], "branch": "IT"},
        headers=headers,
    )
    assert prof_resp.status_code == 200
    assert prof_resp.json()["target_role_title"] == "Data Analyst"

    add_resp = s_client.post(
        "/api/student/skills",
        json={"skill_name": "SQL", "category": "Databases", "proficiency": 4},
        headers=headers,
    )
    assert add_resp.status_code == 200
    skill_id = add_resp.json()["skill"]["id"]

    # Upsert same skill updates rating rather than duplicating
    upd_resp = s_client.post(
        "/api/student/skills",
        json={"skill_name": "sql", "category": "Databases", "proficiency": 5},
        headers=headers,
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["skill"]["id"] == skill_id
    assert upd_resp.json()["skill"]["proficiency"] == 5

    del_resp = s_client.delete(f"/api/student/skills/{skill_id}", headers=headers)
    assert del_resp.status_code == 200


def test_resume_paste_and_upload_updates_readiness(student_auth):
    """Analyzing pasted and uploaded resumes persists history and updates readiness."""
    s_client, headers = student_auth

    before = s_client.get("/api/student/readiness").json()
    assert before["resume_score"] == 0.0

    paste_resp = s_client.post(
        "/api/student/resume/analyze",
        json={
            "raw_text": (
                "Education: B.Tech Computer Science & Engineering, NIT Campus (2023-2027), CGPA 8.7/10. "
                "Skills: Python, SQL, FastAPI, Django, Git, Docker, Pytest, REST API, Data Structures, Algorithms, Linux. "
                "Experience & Projects: Software Engineering Intern at FinStack Labs. Engineered FastAPI microservices "
                "and PostgreSQL queries reducing API p95 latency by 35% across 1,000 daily users. Automated 120 pytest "
                "regression tests and CI/CD workflows, saving 6 hours per week. "
                "Achievements & Certifications: Finalist in Campus Hackathon among 90 teams."
            ),
            "filename": "my_resume.txt",
        },
        headers=headers,
    )
    assert paste_resp.status_code == 200
    assert paste_resp.json()["ats_score"] > 50.0

    upload_resp = s_client.post(
        "/api/student/resume/upload",
        files={
            "file": (
                "resume_v2.md",
                b"# Education\nB.Tech CSE\n# Skills\nPython SQL Git Docker FastAPI\n# Projects\nBuilt APIs 40% faster.",
                "text/markdown",
            )
        },
        headers=headers,
    )
    assert upload_resp.status_code == 200

    history = s_client.get("/api/student/resume/history").json()
    assert len(history) == 2

    after = s_client.get("/api/student/readiness").json()
    assert after["resume_score"] > 0.0
    assert after["overall_score"] > before["overall_score"]


def test_full_adaptive_quiz_session_updates_readiness(student_auth):
    """Complete a 5-question adaptive quiz session and verify readiness updates."""
    s_client, headers = student_auth

    start_resp = s_client.post(
        "/api/quiz/start",
        json={"topic_filter": "Python", "total_questions": 5},
        headers=headers,
    )
    assert start_resp.status_code == 200
    session_id = start_resp.json()["session_id"]

    seen_ids = set()
    for step in range(5):
        next_resp = s_client.get(f"/api/quiz/{session_id}/next")
        assert next_resp.status_code == 200
        data = next_resp.json()
        assert data["completed"] is False
        q = data["question"]
        assert q["id"] not in seen_ids
        seen_ids.add(q["id"])

        ans_resp = s_client.post(
            f"/api/quiz/{session_id}/answer",
            json={"question_id": q["id"], "selected_index": 0},
            headers=headers,
        )
        assert ans_resp.status_code == 200
        assert ans_resp.json()["completed"] is (step == 4)

    done_next = s_client.get(f"/api/quiz/{session_id}/next").json()
    assert done_next["completed"] is True

    history = s_client.get("/api/quiz/history").json()
    assert len(history) == 1
    assert history[0]["status"] == "completed"


def test_study_plan_generation_and_status_toggle(student_auth):
    """Student generates study plan and marks tasks in_progress/completed."""
    s_client, headers = student_auth

    gen_resp = s_client.post(
        "/api/study-plan/generate",
        json={"weekly_hours": 10.0, "weeks": 2},
        headers=headers,
    )
    assert gen_resp.status_code == 200
    items = gen_resp.json()
    assert len(items) == 6

    first_id = items[0]["id"]
    patch_resp = s_client.patch(
        f"/api/study-plan/{first_id}",
        json={"status": "completed"},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "completed"

    fetched = s_client.get("/api/study-plan").json()
    assert any(i["id"] == first_id and i["status"] == "completed" for i in fetched)


def test_student_html_pages_render_cleanly(student_auth):
    """All student Jinja2 pages render with HTTP 200 and accessible landmarks."""
    s_client, _ = student_auth
    for path in [
        "/student/dashboard",
        "/student/skills",
        "/student/resume",
        "/student/quiz",
        "/student/study-plan",
    ]:
        resp = s_client.get(path)
        assert resp.status_code == 200
        assert 'id="main-content"' in resp.text
        assert "Skip to main content" in resp.text


def test_quiz_duplicate_answer_rejected_and_ai_coach_endpoint(student_auth):
    """Answering the same quiz question twice returns 409; AI coach endpoint returns fallback insight."""
    s_client, headers = student_auth
    start = s_client.post(
        "/api/quiz/start",
        json={"topic_filter": "SQL", "total_questions": 5},
        headers=headers,
    ).json()
    sid = start["session_id"]
    q = s_client.get(f"/api/quiz/{sid}/next").json()["question"]

    first = s_client.post(
        f"/api/quiz/{sid}/answer",
        json={"question_id": q["id"], "selected_index": 0},
        headers=headers,
    )
    assert first.status_code == 200

    dup = s_client.post(
        f"/api/quiz/{sid}/answer",
        json={"question_id": q["id"], "selected_index": 1},
        headers=headers,
    )
    assert dup.status_code == 409

    coach = s_client.post("/api/student/ai-feedback", headers=headers)
    assert coach.status_code == 200
    assert coach.json()["source"] in {"rule_based", "gemini_ai"}
    assert len(coach.json()["feedback"]) > 20

