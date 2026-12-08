# Security Architecture & Threat Mitigations (`SECURITY.md`)

PlacementPilot applies defense-in-depth across authentication, authorization, input handling, data access, and HTTP transport.

## Threats Considered & Mitigations

| Threat / Vulnerability | Mitigation Implemented | Code Location |
| :--- | :--- | :--- |
| **Credential Theft / Weak Password Storage** | Passwords hashed with `bcrypt` (12 salt rounds); minimum 8-character policy enforced by Pydantic. | `app/core/security.py`, `app/schemas/auth.py` |
| **Brute-Force Login & Credential Stuffing** | Sliding-window rate limiter on `/api/auth/login`, `/api/auth/register`, `/api/student/resume/*`, `/api/student/ai-feedback`, and `/api/quiz/start`; 5 consecutive failed logins trigger a 5-minute `423 Locked` account lockout. | `app/core/security.py`, `app/services/auth_service.py` |
| **Session Hijacking / Forgery** | Signed `itsdangerous` timed session tokens stored in `HttpOnly` cookies (`Secure` + `SameSite=None` over HTTPS, `SameSite=Lax` over local HTTP). | `app/core/security.py` |
| **Cross-Site Request Forgery (CSRF)** | Double-submit signed CSRF token (`pp_csrf` cookie matched against `X-CSRF-Token` header) enforced on all state-changing routes via `require_csrf`. | `app/routers/deps.py`, `app/static/js/app.js` |
| **Broken Access Control / Privilege Escalation (RBAC)** | Public signup always forces `role="student"`. Server-side `require_student` and `require_admin` dependencies enforce role separation on every protected API and page route. | `app/routers/deps.py`, `app/services/auth_service.py` |
| **Insecure Direct Object Reference (IDOR)** | Every resource mutation and read (`skills/{id}`, `quiz/{session_id}/*`, `study-plan/{id}`) verifies `resource.user_id == current_user.id` and returns `403 Forbidden` otherwise. | `app/routers/student.py`, `app/routers/quiz.py`, `app/routers/study_plan.py` |
| **SQL Injection** | 100% SQLAlchemy 2.0 ORM parameterized statements; zero raw SQL string interpolation. | `app/services/*`, `app/routers/*` |
| **Cross-Site Scripting (XSS)** | Jinja2 autoescaping enabled across all HTML templates; client-side DOM updates use `textContent` rather than `innerHTML`; strict `Content-Security-Policy` header (`default-src 'self'`). | `app/main.py`, `app/static/js/*`, `app/templates/*` |
| **CSV Formula Injection** | Exported CSV cells beginning with `=`, `+`, `-`, `@`, `\t`, or `\r` are prefixed with `'` via `safe_csv_cell`. | `app/core/security.py`, `app/services/analytics_service.py` |
| **Malicious / Oversized File Uploads** | `.txt`/`.md` extension allowlist, 100 KB byte limit (`413 Payload Too Large`), and strict UTF-8 decoding (`400 Bad Request` for binary payloads). | `app/routers/student.py` |
| **Secret Exposure** | `SECRET_KEY` and optional `GEMINI_API_KEY` are read solely from environment variables via `pydantic-settings` and never exposed to templates or client JS. | `app/core/config.py` |
| **Security Headers & CORS** | Sets `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, and `X-Frame-Options: SAMEORIGIN` (in production); CORS restricted to configured origins. | `app/main.py` |
