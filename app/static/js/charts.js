/* PlacementPilot Chart.js Renderers with Theme Awareness & Accessible Data Tables */

(function () {
  "use strict";

  const chartInstances = [];

  function themeColors() {
    const isDark = document.documentElement.classList.contains("dark");
    return {
      text: isDark ? "#cbd5e1" : "#334155",
      grid: isDark ? "rgba(148, 163, 184, 0.16)" : "rgba(15, 23, 42, 0.08)",
      accent: isDark ? "#60a5fa" : "#1d4ed8",
      success: isDark ? "#4ade80" : "#15803d",
      warning: isDark ? "#fbbf24" : "#b45309",
      danger: isDark ? "#f87171" : "#b91c1c",
    };
  }

  function renderCharts() {
    if (typeof Chart === "undefined") return;
    while (chartInstances.length) {
      chartInstances.pop().destroy();
    }
    const c = themeColors();

    // 1. Readiness Distribution (Admin)
    const distEl = document.getElementById("chart-distribution");
    if (distEl && distEl.dataset.payload) {
      const dist = JSON.parse(distEl.dataset.payload);
      chartInstances.push(
        new Chart(distEl.getContext("2d"), {
          type: "bar",
          data: {
            labels: Object.keys(dist),
            datasets: [
              {
                label: "Students",
                data: Object.values(dist),
                backgroundColor: [c.danger, c.warning, c.accent, c.success],
                borderRadius: 6,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
              x: { ticks: { color: c.text }, grid: { display: false } },
              y: { beginAtZero: true, ticks: { color: c.text, precision: 0 }, grid: { color: c.grid } },
            },
          },
        })
      );
    }

    // 2. Top Skill Gaps (Admin)
    const gapsEl = document.getElementById("chart-gaps");
    if (gapsEl && gapsEl.dataset.payload) {
      const gaps = JSON.parse(gapsEl.dataset.payload);
      chartInstances.push(
        new Chart(gapsEl.getContext("2d"), {
          type: "bar",
          data: {
            labels: gaps.map((g) => g.skill_name),
            datasets: [
              {
                label: "Students with Gap",
                data: gaps.map((g) => g.student_count),
                backgroundColor: c.warning,
                borderRadius: 6,
              },
            ],
          },
          options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
              x: { beginAtZero: true, ticks: { color: c.text, precision: 0 }, grid: { color: c.grid } },
              y: { ticks: { color: c.text }, grid: { display: false } },
            },
          },
        })
      );
    }

    // 3. Quiz Performance by Topic (Admin)
    const topicEl = document.getElementById("chart-topics");
    if (topicEl && topicEl.dataset.payload) {
      const topics = JSON.parse(topicEl.dataset.payload);
      chartInstances.push(
        new Chart(topicEl.getContext("2d"), {
          type: "bar",
          data: {
            labels: topics.map((t) => t.topic),
            datasets: [
              {
                label: "Accuracy (%)",
                data: topics.map((t) => t.avg_accuracy_pct),
                backgroundColor: c.accent,
                borderRadius: 6,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
              x: { ticks: { color: c.text }, grid: { display: false } },
              y: { beginAtZero: true, max: 100, ticks: { color: c.text }, grid: { color: c.grid } },
            },
          },
        })
      );
    }

    // 4. Readiness Trend Over Time (Admin)
    const trendEl = document.getElementById("chart-trend");
    if (trendEl && trendEl.dataset.payload) {
      const trend = JSON.parse(trendEl.dataset.payload);
      chartInstances.push(
        new Chart(trendEl.getContext("2d"), {
          type: "line",
          data: {
            labels: trend.map((p) => p.date),
            datasets: [
              {
                label: "Cohort Avg Readiness",
                data: trend.map((p) => p.avg_readiness),
                borderColor: c.accent,
                backgroundColor: c.accent,
                tension: 0.25,
                pointRadius: 4,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
              x: { ticks: { color: c.text }, grid: { display: false } },
              y: { beginAtZero: true, max: 100, ticks: { color: c.text }, grid: { color: c.grid } },
            },
          },
        })
      );
    }
  }

  document.addEventListener("DOMContentLoaded", renderCharts);
  document.addEventListener("pp:theme-changed", renderCharts);
})();
