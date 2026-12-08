"""Integration tests for TPO / Admin cohort analytics, filtering, at-risk rules, and CSV export."""


def test_admin_cohort_analytics_and_filters(admin_auth):
    """Admin retrieves cohort metrics and filters accurately by branch."""
    a_client, _ = admin_auth

    all_resp = a_client.get("/api/admin/analytics")
    assert all_resp.status_code == 200
    data = all_resp.json()
    assert data["total_students"] == 2
    assert "distribution" in data
    assert "top_skill_gaps" in data
    assert len(data["topic_performance"]) == 4

    ece_resp = a_client.get("/api/admin/analytics?branch=ECE")
    assert ece_resp.status_code == 200
    assert ece_resp.json()["total_students"] == 1
    assert ece_resp.json()["at_risk_count"] == 1


def test_admin_pagination_and_risk_only_filter(admin_auth):
    """Paginated student endpoint supports page_size and risk_only filtering."""
    a_client, _ = admin_auth

    page1 = a_client.get("/api/admin/students?page=1&page_size=1").json()
    assert page1["total"] == 2
    assert page1["total_pages"] == 2
    assert len(page1["items"]) == 1

    risk_only = a_client.get("/api/admin/students?risk_only=true").json()
    assert all(item["is_at_risk"] is True for item in risk_only["items"])
    assert any(item["email"] == "bob@test.edu" for item in risk_only["items"])


def test_admin_csv_export_and_dashboard_html(admin_auth):
    """Admin can download CSV export and render TPO dashboard HTML."""
    a_client, _ = admin_auth

    csv_resp = a_client.get("/api/admin/export.csv?branch=ECE")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "Bob Risk" in csv_resp.text
    assert "Alice Student" not in csv_resp.text

    html_resp = a_client.get("/admin/dashboard")
    assert html_resp.status_code == 200
    assert "Cohort Readiness" in html_resp.text
    assert "chart-distribution" in html_resp.text
