# PlacementPilot

**Campus Placement Readiness, Skill-Gap Analytics, Adaptive Mock Quizzes & TPO Cohort Intelligence**

PlacementPilot solves the visibility gap in campus placements: final-year students gain an auditable, role-specific readiness score and weekly preparation roadmap, while Training & Placement Offices (TPOs) gain real-time cohort analytics and early at-risk detection.

---

## Demo Credentials

| Role | Email | Password |
| :--- | :--- | :--- |
| **Student** | `student@campus.edu` | `StudentPilot@2026` |
| **TPO / Admin** | `tpo@campus.edu` | `PlacementAdmin@2026` |

*(The login page also includes one-click demo credential autofill buttons for judges.)*

---

## How This Solves the Problem

- **Problem**: Final-year students lack an objective signal of whether their skills, resume, and problem-solving match target placement roles, and TPO cells lack cohort-level data to intervene before placement drives begin.
- **Target Users**: Final-year engineering/CS students (6 branches) and campus Training & Placement Officers (TPOs).
- **Solution**: Combines self-rated role skill matrices, deterministic ATS resume scoring, a 72-question adaptive mock quiz engine, and a priority-weighted weekly study plan generator—rolled up into a TPO cohort intelligence console.
- **Expected Impact Metrics**:
  - 100% transparent skill-gap visibility across 5 industry placement roles.
  - Immediate early-warning flags for at-risk students before company shortlisting begins.
  - Automated weekly study allocation focused on highest-weight skill deficits.

### Hackathon Criteria Mapping

| Hackathon Criterion | Where Satisfied in PlacementPilot |
| :--- | :--- |
| **Real Campus Problem & Dual Roles** | `app/routers/pages.py`, `app/templates/student/*`, `app/templates/admin/dashboard.html` |
| **Transparent Readiness Formula** | `app/services/readiness_service.py` (`compute_readiness_for_user`) |
| **Rule-Based ATS Resume Analyzer** | `app/services/resume_service.py` (`analyze_resume_text`) |
| **Adaptive Mock Quiz (72 Questions)** | `app/seed/questions.json`, `app/services/quiz_service.py` |
| **Weekly Study Plan Algorithm** | `app/services/study_plan_service.py` (`generate_study_plan`) |
| **TPO Cohort Analytics & At-Risk Rule** | `app/services/analytics_service.py`, `app/templates/admin/dashboard.html` |
| **Optional AI Coaching + Fallback** | `app/services/ai_service.py` (Gemini API when `GEMINI_API_KEY` set; deterministic fallback otherwise) |
| **Security & RBAC Hardening** | `app/core/security.py`, `app/routers/deps.py`, `SECURITY.md` |
| **WCAG 2.1 AA Accessibility** | `app/static/css/styles.css`, `app/templates/base.html`, `ACCESSIBILITY.md` |

---

## Architecture

```mermaid
flowchart LR
    Browser["Browser (Jinja2 HTML + Vanilla JS + Chart.js)"] -->|HTTPS / HttpOnly Cookie + X-CSRF-Token| FastAPI["FastAPI App (GZip, CSP, CORS, Rate Limiter)"]
    FastAPI --> Routers["Routers: auth, student, quiz, study_plan, admin, pages"]
    Routers --> Services["Services: readiness, resume, quiz, study_plan, analytics, ai"]
    Services --> Cache["In-Memory TTL Cache (Cohort Analytics)"]
    Services --> ORM["SQLAlchemy 2.0 ORM (Indexed, Eager-Loaded)"]
    ORM --> DB["SQLite (Default) / PostgreSQL (via DATABASE_URL)"]
    Services -.->|Optional GEMINI_API_KEY| Gemini["Google Gemini 2.5 Flash"]
```

---

## Algorithms Explained

### 1. Transparent Readiness Formula (`0–100`)
```text
Overall Readiness = 0.45 * SkillMatchScore + 0.35 * QuizPerformanceScore + 0.20 * ResumeATSScore
```
- **SkillMatchScore**: Weighted average of `min(1, student_proficiency / target_min_proficiency)` across each required skill in the student's chosen `TargetRole`.
- **QuizPerformanceScore**: Difficulty-weighted accuracy across quiz attempts (`Easy=0.85`, `Medium=1.00`, `Hard=1.15`).
- **ResumeATSScore**: Latest rule-based ATS score (`40%` role keywords + `25%` section completeness + `20%` action verbs + `15%` quantified impact metrics, scaled by length factor for short drafts).

### 2. Adaptive Mock Quiz Engine
- **Time Complexity**: `O(Q)` per question selection (`Q` = candidate questions in topic), **Space Complexity**: `O(A)` (`A` = answered IDs in session).
- Starts at **Medium (2)**. Two consecutive correct answers step difficulty up (`2 -> 3`); an incorrect answer steps difficulty down (`3 -> 2 -> 1`) to reinforce fundamentals.

### 3. Personalized Weekly Study Plan Generator
- **Time Complexity**: `O(S log S + W * K)` (`S` = role skills, `W` = weeks, `K` = tasks/week), **Space Complexity**: `O(W * K)`.
- Computes `priority_score = weight_pct * (0.65 * skill_deficit + 0.35 * quiz_deficit + 0.15)` and allocates weekly study hours proportionally to highest-impact deficits.

### 4. At-Risk Student Classification Rule
A student is flagged **At Risk** if any of:
1. `overall_score < 50.0`
2. `quiz_score < 45.0` (with quiz history) or no quiz history with `skill_score < 50.0`
3. `2 or more` high-weight role skills (`weight >= 18%`) lag target proficiency by `>= 2` levels.

---

## Local Setup & Running

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000` (auto-seeds roles, 72 questions, demo accounts, and 20 sample students on first boot).

To run tests and check coverage:
```bash
pytest --cov=app --cov-report=term-missing
ruff check app tests
```

---

## Deployment (Render / Railway / Docker)

### Docker
```bash
docker build -t placement-pilot .
docker run -p 8000:8000 -e ENVIRONMENT=production -e SECRET_KEY="$(openssl rand -hex 32)" placement-pilot
```

### Render / Railway
1. Connect repository as a **Web Service** (Python 3.11+ or Dockerfile).
2. Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. Set environment variables:
   - `ENVIRONMENT=production`
   - `SECRET_KEY=<32+ char random secret>`
   - `DATABASE_URL=<optional PostgreSQL connection string; defaults to SQLite>`
   - `GEMINI_API_KEY=<optional; app works fully without it>`

---

## Screenshot Capture Instructions
1. Start the server (`uvicorn app.main:app`) and open `http://127.0.0.1:8000/login`.
2. Click **Fill Demo Student** -> **Sign In** to capture `/student/dashboard` (Readiness Gauge), `/student/skills`, `/student/resume`, `/student/quiz`, and `/student/study-plan`.
3. Sign out, click **Fill Demo TPO Admin** -> **Sign In** to capture `/admin/dashboard` (Cohort Charts & At-Risk Roster) in both Light and Dark themes.
