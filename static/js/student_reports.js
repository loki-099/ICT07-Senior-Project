/**
 * student_reports.js — Week grid with upload modal.
 *
 * Responsibilities (FR-W1, FR-W2, FR-W3):
 *  - Fetch GET /api/student/reports/ and render all week slots.
 *  - Open upload modal for weeks that can_upload.
 *  - Client-side checks (extension, ≤ 5 MB) before POST.
 *  - POST /api/student/reports/ with FormData + CSRF header.
 *  - Update the row in-place on success; show server field errors inline.
 */

import { apiFetch, escapeHtml, showToast, setFieldErrors } from "./common.js?v=appearance-1";

const tbody = document.getElementById("reportsRows");
const listUrl = tbody?.dataset.listUrl;
const uploadUrl = tbody?.dataset.uploadUrl;

const uploadModal = document.getElementById("uploadModal");
const uploadForm = document.getElementById("uploadForm");
const uploadWeekInput = document.getElementById("uploadWeekNumber");
const uploadFileInput = document.getElementById("uploadFile");
const uploadContext = document.getElementById("uploadContext");
const uploadSubmit = document.getElementById("uploadSubmit");
const uploadSpinner = document.getElementById("uploadSpinner");
const uploadClientError = document.getElementById("uploadClientError");
const uploadClientErrorMsg = document.getElementById("uploadClientErrorMsg");
const uploadFileError = document.getElementById("uploadFileError");
const summaryBadge = document.getElementById("reportsSummaryBadge");
const alertEl = document.getElementById("reportsAlert");

let bsUploadModal = null;
if (uploadModal) bsUploadModal = new bootstrap.Modal(uploadModal);

// ---------------------------------------------------------------------------
// Status helpers
// ---------------------------------------------------------------------------

const STATUS_BADGE = {
  SUBMITTED: ["text-bg-primary", "Submitted"],
  PASSED: ["text-bg-success", "Passed"],
  REVISE: ["text-bg-warning", "Revise"],
  FAILED: ["text-bg-danger", "Failed"],
  OVERDUE: ["text-bg-danger", "Overdue"],
  NOT_SUBMITTED: ["text-bg-secondary", "Not submitted"],
  UPCOMING: ["text-bg-light text-dark border", "Upcoming"],
};

function statusBadge(status) {
  const [cls, label] = STATUS_BADGE[status] || ["text-bg-secondary", escapeHtml(status)];
  return `<span class="badge ${cls}">${label}</span>`;
}

function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso + (iso.length === 10 ? "T00:00:00" : ""));
  return d.toLocaleDateString("en-PH", { month: "short", day: "numeric", year: "numeric" });
}

// ---------------------------------------------------------------------------
// Render
// ---------------------------------------------------------------------------

function buildRow(slot) {
  const uploadBtnHtml = slot.can_upload
    ? `<button type="button" class="btn btn-outline-primary btn-sm upload-btn"
         data-week="${escapeHtml(String(slot.week_number))}"
         data-week-start="${escapeHtml(slot.week_start)}"
         data-week-end="${escapeHtml(slot.week_end)}">
         <i class="bi bi-upload me-1" aria-hidden="true"></i>${slot.status === "REVISE" ? "Re-upload" : "Upload"}
       </button>`
    : "";
  const downloadBtnHtml = slot.download_url
    ? `<a class="btn btn-outline-secondary btn-sm ms-1" href="${escapeHtml(slot.download_url)}"><i class="bi bi-download me-1" aria-hidden="true"></i>Download</a>`
    : "";

  return `<tr id="report-row-${escapeHtml(String(slot.week_number))}" data-submitted="${Boolean(slot.report_id)}">
    <td><strong>Week ${escapeHtml(String(slot.week_number))}</strong></td>
    <td class="small">${escapeHtml(formatDate(slot.week_start))} – ${escapeHtml(formatDate(slot.week_end))}</td>
    <td class="small">${escapeHtml(formatDate(slot.due_date))}${slot.is_overdue ? ' <span class="text-danger">●</span>' : ""}</td>
    <td>${statusBadge(slot.status)}</td>
    <td class="small text-muted" style="max-width:200px;">${escapeHtml(slot.feedback || "—")}</td>
    <td class="text-end">${uploadBtnHtml}${downloadBtnHtml}</td>
  </tr>`;
}

function renderTable(slots) {
  if (!slots.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">No OJT weeks yet. Your supervisor needs to set your OJT dates first.</td></tr>`;
    summaryBadge.textContent = "0 weeks";
    return;
  }
  tbody.innerHTML = slots.map(buildRow).join("");
  updateSummary();
}

function updateRow(slot) {
  const row = document.getElementById(`report-row-${slot.week_number}`);
  if (!row) return;
  const tmp = document.createElement("tbody");
  tmp.innerHTML = buildRow(slot);
  row.replaceWith(tmp.firstElementChild);
  updateSummary();
}

function updateSummary() {
  const submitted = tbody.querySelectorAll('[data-submitted="true"]').length;
  summaryBadge.textContent = `${submitted} / ${tbody.rows.length} submitted`;
}

// ---------------------------------------------------------------------------
// Load
// ---------------------------------------------------------------------------

async function loadReports() {
  try {
    const res = await apiFetch(listUrl);
    renderTable(res.data.reports || []);
  } catch (err) {
    alertEl.textContent = err.message || "Failed to load reports.";
    alertEl.classList.remove("d-none");
    tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">Error loading reports.</td></tr>`;
  }
}

// ---------------------------------------------------------------------------
// Upload modal
// ---------------------------------------------------------------------------

function openUploadModal(btn) {
  uploadWeekInput.value = btn.dataset.week;
  uploadContext.textContent = `Week ${btn.dataset.week}: ${formatDate(btn.dataset.weekStart)} – ${formatDate(btn.dataset.weekEnd)}`;
  uploadFileInput.value = "";
  uploadFileInput.classList.remove("is-invalid");
  uploadFileError.textContent = "";
  uploadClientError.classList.add("d-none");
  uploadClientErrorMsg.textContent = "";
  bsUploadModal.show();
}

// Client-side checks (FR-W2 — instant feedback)
function clientValidate(file) {
  if (!file) return "Please select a file.";
  if (!file.name.toLowerCase().endsWith(".pdf")) return "File must have a .pdf extension.";
  if (file.size > 5 * 1024 * 1024) return "File exceeds the 5 MB limit.";
  return null;
}

uploadForm?.addEventListener("submit", async (e) => {
  e.preventDefault();
  uploadClientError.classList.add("d-none");
  uploadFileInput.classList.remove("is-invalid");
  uploadFileError.textContent = "";

  const file = uploadFileInput.files[0];
  const clientErr = clientValidate(file);
  if (clientErr) {
    uploadClientError.classList.remove("d-none");
    uploadClientErrorMsg.textContent = clientErr;
    uploadFileInput.classList.add("is-invalid");
    uploadFileError.textContent = clientErr;
    return;
  }

  // Disable submit + show spinner
  uploadSubmit.disabled = true;
  uploadSpinner.classList.remove("d-none");

  try {
    const formData = new FormData(uploadForm);
    const res = await apiFetch(uploadUrl, {
      method: "POST",
      body: formData,
      isForm: true,
    });
    bsUploadModal.hide();
    showToast("Report uploaded successfully.", "success");
    updateRow(res.data.report);
  } catch (err) {
    if (err.payload?.error?.fields) {
      setFieldErrors(uploadForm, err.payload.error.fields);
      const fileErrors = err.payload.error.fields.file;
      if (fileErrors) {
        uploadFileInput.classList.add("is-invalid");
        uploadFileError.textContent = fileErrors.join(" ");
      }
    } else {
      uploadClientError.classList.remove("d-none");
      uploadClientErrorMsg.textContent = err.message || "Upload failed.";
    }
  } finally {
    uploadSubmit.disabled = false;
    uploadSpinner.classList.add("d-none");
  }
});

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

if (tbody && listUrl) {
  tbody.addEventListener("click", (event) => {
    const button = event.target.closest(".upload-btn");
    if (button) openUploadModal(button);
  });
  loadReports();
}
