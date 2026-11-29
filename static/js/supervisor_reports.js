/**
 * supervisor_reports.js — Reports grading page.
 *
 * Responsibilities (FR-W4):
 *  - Fetch GET /api/supervisor/reports/ with status/student filters and pagination.
 *  - Render table rows with download link and grade button.
 *  - Grade modal: POST /api/supervisor/reports/<id>/grade/ with verdict + feedback.
 *  - Update row in-place on success.
 */

import { apiFetch, escapeHtml, showToast, setFieldErrors } from "./common.js?v=appearance-1";

const tbody = document.getElementById("reportsRows");
const listUrl = tbody?.dataset.listUrl;
const gradeUrlTemplate = tbody?.dataset.gradeUrlTemplate; // e.g. /api/supervisor/reports/0/grade/

const filtersForm = document.getElementById("reportsFilters");
const countBadge = document.getElementById("reportsCount");
const alertEl = document.getElementById("reportsAlert");
const metaEl = document.getElementById("reportsMeta");
const prevBtn = document.getElementById("reportsPrev");
const nextBtn = document.getElementById("reportsNext");

const gradeModal = document.getElementById("gradeModal");
const gradeForm = document.getElementById("gradeForm");
const gradeContext = document.getElementById("gradeContext");
const gradeVerdict = document.getElementById("gradeVerdict");
const gradeFeedback = document.getElementById("gradeFeedback");
const gradeSubmit = document.getElementById("gradeSubmit");

let bsGradeModal = null;
if (gradeModal) bsGradeModal = new bootstrap.Modal(gradeModal);

let currentPage = 1;
let activeFilters = {};
let currentGradeId = null;

// ---------------------------------------------------------------------------
// Status helpers
// ---------------------------------------------------------------------------

const STATUS_BADGE = {
  SUBMITTED: ["text-bg-primary", "Submitted"],
  PASSED: ["text-bg-success", "Passed"],
  REVISE: ["text-bg-warning", "Revise"],
  FAILED: ["text-bg-danger", "Failed"],
};

function statusBadge(status) {
  const [cls, label] = STATUS_BADGE[status] || ["text-bg-secondary", escapeHtml(status)];
  return `<span class="badge ${cls}">${label}</span>`;
}

function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString("en-PH", { month: "short", day: "numeric", year: "numeric" });
}

function gradeUrl(id) {
  return gradeUrlTemplate.replace("/0/", `/${id}/`);
}

// ---------------------------------------------------------------------------
// Render
// ---------------------------------------------------------------------------

function buildRow(report) {
  return `<tr id="report-row-${escapeHtml(report.id)}">
    <td>
      <div>${escapeHtml(report.student.name)}</div>
      <div class="text-muted small">${escapeHtml(report.student.student_number)}</div>
    </td>
    <td>Week ${escapeHtml(String(report.week_number))}</td>
    <td class="small">${escapeHtml(formatDate(report.uploaded_at))}</td>
    <td>${statusBadge(report.status)}</td>
    <td class="small text-muted" style="max-width:200px;">${escapeHtml(report.feedback || "—")}</td>
    <td class="text-end">
      <a class="btn btn-outline-secondary btn-sm me-1"
         href="${escapeHtml(report.download_url)}"><i class="bi bi-download me-1" aria-hidden="true"></i>Download</a>
      <button type="button" class="btn btn-outline-primary btn-sm grade-btn"
              data-id="${escapeHtml(String(report.id))}"
              data-week="${escapeHtml(String(report.week_number))}"
              data-student="${escapeHtml(report.student.name)}"
              data-verdict="${escapeHtml(report.status)}"
              data-feedback="${escapeHtml(report.feedback || "")}">
        Grade
      </button>
    </td>
  </tr>`;
}

function renderTable(reports, meta) {
  if (!reports.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">No reports found.</td></tr>`;
  } else {
    tbody.innerHTML = reports.map(buildRow).join("");
    attachGradeListeners();
  }

  if (meta) {
    countBadge.textContent = `${meta.total} report${meta.total !== 1 ? "s" : ""}`;
    metaEl.textContent = `Page ${meta.page} of ${meta.total_pages} (${meta.total} total)`;
    prevBtn.disabled = meta.page <= 1;
    nextBtn.disabled = meta.page >= meta.total_pages;
  }
}

function updateRow(report) {
  const row = document.getElementById(`report-row-${report.id}`);
  if (!row) return;
  const tmp = document.createElement("tbody");
  tmp.innerHTML = buildRow(report);
  row.replaceWith(tmp.firstElementChild);
  attachGradeListeners();
}

function attachGradeListeners() {
  tbody.querySelectorAll(".grade-btn").forEach((btn) => {
    btn.addEventListener("click", () => openGradeModal(btn));
  });
}

// ---------------------------------------------------------------------------
// Load
// ---------------------------------------------------------------------------

async function loadReports(page = 1) {
  currentPage = page;
  alertEl.classList.add("d-none");
  tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">Loading…</td></tr>`;

  const params = new URLSearchParams({ ...activeFilters, page });
  try {
    const res = await apiFetch(`${listUrl}?${params}`);
    renderTable(res.data.reports || [], res.meta);
  } catch (err) {
    alertEl.textContent = err.message || "Failed to load reports.";
    alertEl.classList.remove("d-none");
    tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">Error loading reports.</td></tr>`;
  }
}

// ---------------------------------------------------------------------------
// Filters
// ---------------------------------------------------------------------------

filtersForm?.addEventListener("submit", (e) => {
  e.preventDefault();
  const data = new FormData(filtersForm);
  activeFilters = {};
  for (const [k, v] of data.entries()) {
    if (v) activeFilters[k] = v;
  }
  loadReports(1);
});

filtersForm?.addEventListener("reset", () => {
  activeFilters = {};
  setTimeout(() => loadReports(1), 0);
});

prevBtn?.addEventListener("click", () => loadReports(currentPage - 1));
nextBtn?.addEventListener("click", () => loadReports(currentPage + 1));

// ---------------------------------------------------------------------------
// Grade modal
// ---------------------------------------------------------------------------

function openGradeModal(btn) {
  currentGradeId = btn.dataset.id;
  gradeContext.textContent = `${btn.dataset.student} — Week ${btn.dataset.week}`;
  gradeVerdict.value = ["PASSED", "REVISE", "FAILED"].includes(btn.dataset.verdict)
    ? btn.dataset.verdict
    : "";
  gradeFeedback.value = btn.dataset.feedback || "";
  gradeVerdict.classList.remove("is-invalid");
  gradeFeedback.classList.remove("is-invalid");
  document.querySelectorAll("[data-error-for]").forEach((el) => {
    el.textContent = "";
  });
  bsGradeModal.show();
}

gradeForm?.addEventListener("submit", async (e) => {
  e.preventDefault();
  gradeVerdict.classList.remove("is-invalid");
  gradeFeedback.classList.remove("is-invalid");
  document.querySelectorAll("[data-error-for]").forEach((el) => {
    el.textContent = "";
  });

  const verdict = gradeVerdict.value;
  const feedback = gradeFeedback.value.trim();

  // Client-side: feedback required for Revise/Failed
  if (!verdict) {
    gradeVerdict.classList.add("is-invalid");
    document.querySelector("[data-error-for='verdict']").textContent = "Please select a verdict.";
    return;
  }
  if ((verdict === "REVISE" || verdict === "FAILED") && feedback.length < 5) {
    gradeFeedback.classList.add("is-invalid");
    document.querySelector("[data-error-for='feedback']").textContent =
      "Feedback is required (at least 5 characters) for Revise and Failed.";
    return;
  }

  gradeSubmit.disabled = true;
  try {
    const res = await apiFetch(gradeUrl(currentGradeId), {
      method: "POST",
      body: { verdict, feedback },
    });
    bsGradeModal.hide();
    showToast("Report graded successfully.", "success");
    updateRow(res.data.report);
  } catch (err) {
    if (err.payload?.error?.fields) {
      setFieldErrors(gradeForm, err.payload.error.fields);
    } else {
      showToast(err.message || "Grade failed.", "danger");
    }
  } finally {
    gradeSubmit.disabled = false;
  }
});

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

if (tbody && listUrl) {
  loadReports(1);
}
