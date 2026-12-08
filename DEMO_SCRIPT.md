# PlacementPilot — 2-Minute Judge Demo Script

## 0:00 – 0:25 | The Problem & Landing Page
- Open `/` in the browser.
- **Narration**: "Final-year students rarely know how ready they actually are for target placement roles, and Training & Placement cells have no cohort-wide visibility until interview drives fail. PlacementPilot solves both with transparent scoring and early risk detection."
- Point out the 3-component formula (`45% Skill Match + 35% Quiz Performance + 20% Resume ATS`).

## 0:25 – 1:15 | Student Flow (Demo Student)
1. Click **Sign In** -> **Fill Demo Student** -> **Sign In**.
2. On `/student/dashboard`: show the **Readiness Gauge**, KPI breakdown, and click **Generate Explanation** to demonstrate real-time coaching (via Gemini if configured, or deterministic rule-based fallback).
3. Navigate to **Skills & Gap Matrix** (`/student/skills`): add or update a skill (e.g., `Data Structures & Algorithms` -> Level 4) and show the readiness score and benchmark comparison update.
4. Navigate to **Resume ATS Analyzer** (`/student/resume`): paste a resume snippet or upload a `.txt` file to show instant Keyword Match, Section Completeness, Action Verbs, Impact Metrics, and missing keywords.
5. Navigate to **Adaptive Mock Quiz** (`/student/quiz`): start a 5-question quiz, answer correctly twice to show difficulty adapting upward (`Medium -> Hard`), and note how completion updates the student's readiness snapshot.
6. Navigate to **Weekly Study Plan** (`/student/study-plan`): mark a task `Completed` and point out how tasks are ordered by `weight * deficit`.

## 1:15 – 2:00 | TPO / Admin Flow & Wrap-Up
1. Click **Sign Out**, then **Fill Demo TPO Admin** -> **Sign In**.
2. On `/admin/dashboard`: show the 4 cohort KPIs and 4 Chart.js visualizations (**Readiness Distribution**, **Top Skill Gaps**, **Quiz Accuracy by Topic**, **Cohort Readiness Trend**), opening one **"View accessible data table"** toggle to highlight WCAG 2.1 AA compliance.
3. Filter by **Branch = ECE** or **At-Risk Only**, show the explicit rule-based risk reason on each flagged student, and click **Export Cohort CSV** to download the formula-safe report.
4. Toggle **Dark Theme** in the top bar to finish.
